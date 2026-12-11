"""
ARGUS — Graph-Native AML Intelligence Platform — FastAPI Backend
Entry point: uvicorn backend.main:app --reload
"""

from __future__ import annotations

import io
import time
from typing import Any, Dict, List, Set

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from graph.builder import build_graph
from detection.cycle_detector import detect_cycles
from detection.smurf_detector import detect_smurfing
from detection.shell_detector import detect_shell_networks
from scoring.feature_extractor import extract_features
from scoring.risk_scorer import score_accounts
from utils.aggregator import aggregate_rings, build_account_ring_map
from utils.ring_consolidator import consolidate_rings
from utils.validator import clean_and_cast, validate_csv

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


# -----------------------------------------------------------------------
# Core analysis endpoint
# -----------------------------------------------------------------------

@app.post("/analyze")
async def analyze(file: UploadFile = File(...)) -> JSONResponse:
    """
    Accepts a CSV upload and returns the full detection report as JSON.
    """
    t_start = time.perf_counter()

    # ----- Read CSV -----
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")

    raw_bytes = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}")

    # ----- Validate -----
    valid, msg = validate_csv(df)
    if not valid:
        raise HTTPException(status_code=422, detail=msg)

    df = clean_and_cast(df)

    # ----- Build graph -----
    tg = build_graph(df)

    # ----- Detect patterns -----
    cycle_rings = detect_cycles(tg)
    smurf_rings = detect_smurfing(tg, ring_offset=len(cycle_rings))
    shell_rings = detect_shell_networks(
        tg, ring_offset=len(cycle_rings) + len(smurf_rings)
    )

    # ----- Extract features -----
    features = extract_features(tg)

    # ----- Score accounts -----
    scores, patterns_map = score_accounts(features, cycle_rings, smurf_rings, shell_rings)

    # ----- Aggregate rings -----
    fraud_rings = aggregate_rings(cycle_rings, smurf_rings, shell_rings, scores)

    # ----- Consolidate overlapping rings (Jaccard ≥ 0.60) -----
    fraud_rings = consolidate_rings(fraud_rings, scores=scores)

    ring_map = build_account_ring_map(fraud_rings)

    MIN_SUSPICIOUS_SCORE = 30

    # ----- Build all accounts list -----
    accounts = []
    for acc in tg.nodes():
        score = scores.get(acc, 0.0)
        accounts.append(
            {
                "account_id": acc,
                "suspicion_score": score,
                "detected_patterns": patterns_map.get(acc, []),
                "ring_id": ring_map.get(acc),
            }
        )
    # Sort by score descending
    accounts.sort(key=lambda x: x["suspicion_score"], reverse=True)

    # ----- Build suspicious_accounts list -----
    suspicious_accounts = []
    for acc, score in scores.items():
        if score >= MIN_SUSPICIOUS_SCORE:
            suspicious_accounts.append(
                {
                    "account_id": acc,
                    "suspicion_score": score,
                    "detected_patterns": patterns_map.get(acc, []),
                    "ring_id": ring_map.get(acc),
                }
            )

    # Sort descending by suspicion_score
    suspicious_accounts.sort(key=lambda x: x["suspicion_score"], reverse=True)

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
        },
    }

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
    # Re-use the full analysis — replicate rather than call self to keep
    # FastAPI routing clean.
    t_start = time.perf_counter()

    raw_bytes = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}")

    valid, msg = validate_csv(df)
    if not valid:
        raise HTTPException(status_code=422, detail=msg)

    df = clean_and_cast(df)
    tg = build_graph(df)

    cycle_rings = detect_cycles(tg)
    smurf_rings = detect_smurfing(tg, ring_offset=len(cycle_rings))
    shell_rings = detect_shell_networks(
        tg, ring_offset=len(cycle_rings) + len(smurf_rings)
    )
    features = extract_features(tg)
    scores, patterns_map = score_accounts(features, cycle_rings, smurf_rings, shell_rings)
    fraud_rings = aggregate_rings(cycle_rings, smurf_rings, shell_rings, scores)
    fraud_rings = consolidate_rings(fraud_rings, scores=scores)
    ring_map = build_account_ring_map(fraud_rings)

    # Build Cytoscape elements
    elements = _build_cytoscape_elements(tg, scores, ring_map)

    # Build all accounts list
    accounts = []
    for acc in tg.nodes():
        score = scores.get(acc, 0.0)
        accounts.append(
            {
                "account_id": acc,
                "suspicion_score": score,
                "detected_patterns": patterns_map.get(acc, []),
                "ring_id": ring_map.get(acc),
            }
        )
    accounts.sort(key=lambda x: x["suspicion_score"], reverse=True)

    # Suspicious accounts list
    suspicious_accounts = []
    for acc, score in scores.items():
        if score >= 30:
            suspicious_accounts.append(
                {
                    "account_id": acc,
                    "suspicion_score": score,
                    "detected_patterns": patterns_map.get(acc, []),
                    "ring_id": ring_map.get(acc),
                }
            )
    suspicious_accounts.sort(key=lambda x: x["suspicion_score"], reverse=True)

    t_end = time.perf_counter()
    processing_time = round(t_end - t_start, 3)

    return JSONResponse(
        content={
            "elements": elements,
            "accounts": accounts,
            "suspicious_accounts": suspicious_accounts,
            "fraud_rings": fraud_rings,
            "summary": {
                "total_accounts_analyzed": tg.G.number_of_nodes(),
                "suspicious_accounts_flagged": len(suspicious_accounts),
                "fraud_rings_detected": len(fraud_rings),
                "processing_time_seconds": processing_time,
            },
        }
    )


# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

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
