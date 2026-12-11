"""
ARGUS — Graph-Native AML Intelligence Platform — FastAPI Backend
Entry point: uvicorn backend.main:app --reload
"""

from __future__ import annotations

import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx
import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
for _path in (str(BACKEND_DIR), str(REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph.builder import build_graph
from detection.cycle_detector import detect_cycles
from detection.smurf_detector import detect_smurfing
from detection.shell_detector import detect_shell_networks
from scoring.feature_extractor import extract_features
from scoring.risk_scorer import score_accounts
from utils.aggregator import aggregate_rings, build_account_ring_map
from utils.ring_consolidator import consolidate_rings
from utils.validator import clean_and_cast, validate_csv
from ml.features import extract_account_features
from ml.risk_scorer import load_risk_model, predict_risk_score

logger = logging.getLogger("argus.backend")
CPP_ENGINE_PATH = REPO_ROOT / "cpp_engine" / "argus_engine.exe"
XGB_MODEL_PATH = REPO_ROOT / "ml" / "xgb_model.json"
MIN_SUSPICIOUS_SCORE = 30.0
ALERT_THRESHOLD = 75.0
_XGB_MODEL = None

app = FastAPI(
    title="ARGUS — Graph-Native AML Intelligence Platform",
    description="Hybrid C++20 Graph Topology & XGBoost Risk Scoring Engine",
    version="1.0.0",
)

# Allow all origins for development/demo purposes
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class FreezeAccountsRequest(BaseModel):
    account_ids: List[str]


FROZEN_ACCOUNTS: Set[str] = set()
LATEST_ALERTS: List[Dict[str, Any]] = []


# -----------------------------------------------------------------------
# Health check
# -----------------------------------------------------------------------

@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


# -----------------------------------------------------------------------
# Account freeze endpoints
# -----------------------------------------------------------------------

@app.post("/api/v1/accounts/freeze")
def freeze_accounts(payload: FreezeAccountsRequest) -> JSONResponse:
    """
    Store frozen account IDs in an in-memory set and return the current
    frozen count and sorted list of frozen accounts.
    """
    for acc_id in payload.account_ids:
        cleaned = acc_id.strip()
        if cleaned:
            FROZEN_ACCOUNTS.add(cleaned)

    frozen_list = sorted(FROZEN_ACCOUNTS)
    return JSONResponse(
        content={
            "frozen_count": len(frozen_list),
            "frozen_accounts": frozen_list,
        }
    )


@app.post("/api/v1/accounts/unfreeze")
def unfreeze_accounts(payload: FreezeAccountsRequest) -> JSONResponse:
    """
    Remove stripped account IDs from the in-memory frozen set and return
    the updated frozen count and sorted list of frozen accounts.
    """
    FROZEN_ACCOUNTS.difference_update(
        acc_id.strip() for acc_id in payload.account_ids if acc_id.strip()
    )

    frozen_list = sorted(FROZEN_ACCOUNTS)
    return JSONResponse(
        content={
            "frozen_count": len(frozen_list),
            "frozen_accounts": frozen_list,
        }
    )


@app.get("/api/v1/accounts/frozen")
def get_frozen_accounts() -> JSONResponse:
    """
    Return the current list of frozen account IDs.
    """
    frozen_list = sorted(FROZEN_ACCOUNTS)
    return JSONResponse(
        content={
            "frozen_count": len(frozen_list),
            "frozen_accounts": frozen_list,
        }
    )


@app.get("/api/v1/alerts")
def get_alerts() -> JSONResponse:
    """
    Return the latest ranked suspicious account alerts (risk_score >= 75),
    sorted by risk_score descending with live frozen status.
    """
    alerts = [
        {
            "account_id": item["account_id"],
            "risk_score": item["risk_score"],
            "ring_id": item["ring_id"],
            "patterns": item["patterns"],
            "frozen": item["account_id"] in FROZEN_ACCOUNTS,
        }
        for item in LATEST_ALERTS
    ]
    return JSONResponse(content={"alerts": alerts, "count": len(alerts)})


# -----------------------------------------------------------------------
# Core analysis endpoint
# -----------------------------------------------------------------------

@app.post("/analyze")
async def analyze(file: UploadFile = File(...)) -> JSONResponse:
    """
    Accepts a CSV upload and returns the full detection report as JSON.
    """
    if file.filename and not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")

    raw_bytes = await file.read()
    result = _run_analysis_pipeline(raw_bytes, include_elements=False)
    return JSONResponse(content=result)


# -----------------------------------------------------------------------
# Graph topology endpoint (used by frontend Cytoscape visualisation)
# -----------------------------------------------------------------------

@app.post("/graph-data")
async def graph_data(file: UploadFile = File(...)) -> JSONResponse:
    """
    Returns Cytoscape-compatible elements (nodes + edges) together with
    the full analysis so the frontend only needs one upload.
    """
    if file.filename and not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")

    raw_bytes = await file.read()
    result = _run_analysis_pipeline(raw_bytes, include_elements=True)
    return JSONResponse(content=result)


# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

def _get_xgb_model():
    global _XGB_MODEL
    if _XGB_MODEL is None:
        _XGB_MODEL = load_risk_model(str(XGB_MODEL_PATH))
    return _XGB_MODEL


def _run_cpp_engine(raw_bytes: bytes) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """
    Write uploaded CSV bytes to a temporary file, run the C++20 engine, and
    return (parsed_json_or_None, cpp_engine_telemetry_dict).
    """
    fallback_telemetry: Dict[str, Any] = {
        "latency_ms": 0.0,
        "cycles_found": 0,
        "cycle_accounts_count": 0,
        "smurf_accounts_count": 0,
    }
    if not CPP_ENGINE_PATH.exists():
        logger.warning("C++ engine binary not found at %s", CPP_ENGINE_PATH)
        return None, fallback_telemetry

    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp_file:
            tmp_file.write(raw_bytes)
            tmp_path = tmp_file.name

        proc = subprocess.run(
            [str(CPP_ENGINE_PATH), tmp_path],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        cpp_data = json.loads(proc.stdout.strip())
        cycle_accounts = [str(a) for a in cpp_data.get("cycle_accounts", [])]
        smurf_accounts = [str(a) for a in cpp_data.get("smurf_accounts", [])]
        telemetry = {
            "latency_ms": round(float(cpp_data.get("latency_ms", 0.0)), 3),
            "cycles_found": int(cpp_data.get("cycles_found", 0)),
            "cycle_accounts_count": len(cycle_accounts),
            "smurf_accounts_count": len(smurf_accounts),
        }
        return cpp_data, telemetry
    except Exception as exc:
        logger.warning("C++ engine execution failed, falling back to Python: %s", exc)
        return None, fallback_telemetry
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def _append_unique_pattern(patterns_map: Dict[str, List[str]], account_id: str, pattern: str) -> None:
    patterns = patterns_map.setdefault(account_id, [])
    if pattern not in patterns:
        patterns.append(pattern)


def _is_duplicate_ring(
    candidate_members: Set[str],
    candidate_pattern: str,
    existing_rings: List[Dict[str, Any]],
) -> bool:
    for ex in existing_rings:
        if candidate_pattern not in ex.get("pattern_type", ""):
            continue
        ex_set = set(ex.get("member_accounts", []))
        if not ex_set or not candidate_members:
            continue
        inter = len(candidate_members & ex_set)
        if inter / min(len(candidate_members), len(ex_set)) >= 0.70:
            return True
    return False


def _merge_cpp_detections(
    df: pd.DataFrame,
    tg,
    fraud_rings: List[Dict[str, Any]],
    patterns_map: Dict[str, List[str]],
    cpp_cycle_accounts: Optional[List[str]],
    cpp_smurf_accounts: Optional[List[str]],
) -> List[Dict[str, Any]]:
    """
    Merge C++ cycle connected components and smurfing funnel rings into
    fraud_rings while deduplicating against legacy rings.
    """
    merged_rings = list(fraud_rings)

    if cpp_cycle_accounts:
        cycle_nodes = {acc for acc in cpp_cycle_accounts if acc in tg.G}
        if cycle_nodes:
            cycle_sub = tg.G.subgraph(cycle_nodes).to_undirected()
            components = sorted(
                (sorted(comp) for comp in nx.connected_components(cycle_sub) if len(comp) >= 3),
                key=lambda c: c[0],
            )
            for members in components:
                if not _is_duplicate_ring(set(members), "cycle", merged_rings):
                    merged_rings.append(
                        {
                            "ring_id": "",
                            "member_accounts": members,
                            "pattern_type": "cycle",
                            "risk_score": 0.0,
                        }
                    )
                for acc in members:
                    if not any(p.startswith("cycle") for p in patterns_map.get(acc, [])):
                        _append_unique_pattern(patterns_map, acc, "cycle_ring")

    if cpp_smurf_accounts:
        smurf_mask = (df["amount"] >= 8500.0) & (df["amount"] <= 9900.0)
        for hub in sorted(set(cpp_smurf_accounts)):
            hub_mask = smurf_mask & (df["receiver_id"] == hub)
            senders = sorted(set(df.loc[hub_mask, "sender_id"].astype(str)))
            if hub not in tg.G and not senders:
                continue
            members = [hub] + [s for s in senders if s != hub]
            if not _is_duplicate_ring(set(members), "smurfing", merged_rings):
                merged_rings.append(
                    {
                        "ring_id": "",
                        "member_accounts": members,
                        "pattern_type": "smurfing",
                        "risk_score": 0.0,
                    }
                )
            _append_unique_pattern(patterns_map, hub, "smurfing_fan_in_hub")
            for sender in senders:
                if sender != hub:
                    _append_unique_pattern(patterns_map, sender, "smurfing_member")

    return merged_rings


def _run_analysis_pipeline(raw_bytes: bytes, include_elements: bool = False) -> Dict[str, Any]:
    global LATEST_ALERTS
    t_start = time.perf_counter()

    try:
        df = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}")

    valid, msg = validate_csv(df)
    if not valid:
        raise HTTPException(status_code=422, detail=msg)

    df = clean_and_cast(df)
    tg = build_graph(df)

    # ----- Run C++20 Graph Topology Engine (with safe Python fallback) -----
    cpp_data, cpp_telemetry = _run_cpp_engine(raw_bytes)
    cpp_cycle_accounts: Optional[List[str]] = (
        [str(a) for a in cpp_data.get("cycle_accounts", [])] if cpp_data is not None else None
    )
    cpp_smurf_accounts: Optional[List[str]] = (
        [str(a) for a in cpp_data.get("smurf_accounts", [])] if cpp_data is not None else None
    )

    # ----- Legacy pattern detectors + baseline scores -----
    cycle_rings = detect_cycles(tg)
    smurf_rings = detect_smurfing(tg, ring_offset=len(cycle_rings))
    shell_rings = detect_shell_networks(
        tg, ring_offset=len(cycle_rings) + len(smurf_rings)
    )

    legacy_features = extract_features(tg)
    legacy_scores, patterns_map = score_accounts(
        legacy_features, cycle_rings, smurf_rings, shell_rings
    )

    fraud_rings = aggregate_rings(cycle_rings, smurf_rings, shell_rings, legacy_scores)
    fraud_rings = consolidate_rings(fraud_rings, scores=legacy_scores)
    fraud_rings = _merge_cpp_detections(
        df, tg, fraud_rings, patterns_map, cpp_cycle_accounts, cpp_smurf_accounts
    )

    # ----- ML Topological Features + XGBoost Risk Scoring -----
    xgb_scores_map: Dict[str, float] = {}
    try:
        ml_features_df = extract_account_features(
            df,
            cycle_accounts=cpp_cycle_accounts,
            smurf_accounts=cpp_smurf_accounts,
        )
        scored_df = predict_risk_score(
            df,
            model_path=str(XGB_MODEL_PATH),
            model=_get_xgb_model(),
            features_df=ml_features_df,
        )
        for row in scored_df.itertuples(index=False):
            xgb_scores_map[str(row.account_id)] = round(float(row.risk_score), 2)
    except Exception as exc:
        logger.warning("XGBoost risk scoring failed, falling back to baseline scores: %s", exc)

    final_scores: Dict[str, float] = {}
    for acc in tg.nodes():
        try:
            if acc in xgb_scores_map:
                final_scores[acc] = xgb_scores_map[acc]
            else:
                final_scores[acc] = round(float(legacy_scores.get(acc, 0.0)), 2)
        except Exception:
            final_scores[acc] = round(float(legacy_scores.get(acc, 0.0)), 2)

    # Update each ring's risk_score from XGBoost/final member scores and renumber
    for ring in fraud_rings:
        member_scores = [final_scores.get(m, 0.0) for m in ring["member_accounts"]]
        if member_scores:
            if "cycle" in ring.get("pattern_type", ""):
                ring["risk_score"] = round(max(member_scores), 2)
            else:
                ring["risk_score"] = round(sum(member_scores) / len(member_scores), 2)
        else:
            ring["risk_score"] = 0.0

    fraud_rings.sort(key=lambda r: r["risk_score"], reverse=True)
    for idx, ring in enumerate(fraud_rings, start=1):
        ring["ring_id"] = f"RING_{idx:03d}"

    ring_map = build_account_ring_map(fraud_rings)

    accounts = [
        {
            "account_id": acc,
            "suspicion_score": final_scores.get(acc, 0.0),
            "detected_patterns": patterns_map.get(acc, []),
            "ring_id": ring_map.get(acc),
        }
        for acc in tg.nodes()
    ]
    accounts.sort(key=lambda x: x["suspicion_score"], reverse=True)

    suspicious_accounts = [
        {
            "account_id": acc,
            "suspicion_score": score,
            "detected_patterns": patterns_map.get(acc, []),
            "ring_id": ring_map.get(acc),
        }
        for acc, score in final_scores.items()
        if score >= MIN_SUSPICIOUS_SCORE
    ]
    suspicious_accounts.sort(key=lambda x: x["suspicion_score"], reverse=True)

    LATEST_ALERTS = [
        {
            "account_id": acc,
            "risk_score": score,
            "ring_id": ring_map.get(acc),
            "patterns": list(patterns_map.get(acc, [])),
        }
        for acc, score in sorted(
            final_scores.items(), key=lambda kv: kv[1], reverse=True
        )
        if score >= ALERT_THRESHOLD
    ]

    t_end = time.perf_counter()
    processing_time = round(t_end - t_start, 3)

    result: Dict[str, Any] = {
        "accounts": accounts,
        "suspicious_accounts": suspicious_accounts,
        "fraud_rings": fraud_rings,
        "summary": {
            "total_accounts_analyzed": tg.G.number_of_nodes(),
            "suspicious_accounts_flagged": len(suspicious_accounts),
            "fraud_rings_detected": len(fraud_rings),
            "processing_time_seconds": processing_time,
            "cpp_engine": cpp_telemetry,
        },
    }
    if include_elements:
        result["elements"] = _build_cytoscape_elements(tg, final_scores, ring_map)

    return result

def _build_cytoscape_elements(tg, scores: Dict, ring_map: Dict) -> list:
    elements = []
    max_score = max(scores.values()) if scores else 1.0

    # Nodes
    for node in tg.nodes():
        score = scores.get(node, 0.0)
        elements.append(
            {
                "data": {
                    "id": node,
                    "label": node,
                    "suspicion_score": score,
                    "ring_id": ring_map.get(node),
                    "suspicious": score > 0,
                    "score_level": _score_level(score),
                }
            }
        )

    # Edges (one per unique directed pair — aggregated)
    for u, v, data in tg.G.edges(data=True):
        txs = data.get("transactions", [])
        elements.append(
            {
                "data": {
                    "id": f"{u}__{v}",
                    "source": u,
                    "target": v,
                    "total_amount": round(data.get("total_amount", 0), 2),
                    "tx_count": len(txs),
                }
            }
        )

    return elements


def _score_level(score: float) -> str:
    if score >= 70:
        return "high"
    if score >= 30:
        return "medium"
    return "low"
