"""
Deterministic Risk Scoring Engine
No machine learning — pure weighted rule-based scoring with diminishing
returns per category, per-category caps, and density-aware dampening.

Design principles:
  1. Diminishing returns — each additional signal in the same category
     contributes less: weight_n = base * (DECAY ^ (n-1))
  2. Per-category caps — prevent a single category from dominating:
       Cycles    max 55
       Smurfing  max 45
       Shell     max 25
       Behavioural max 25
  3. Density dampening — accounts in naturally dense subgraphs
     (degree > mean + 1.5σ) get a 0.80 multiplier on cycle contribution.
  4. Merchant dampening — existing rule retained.

Target score tiers:
  Hub mule (smurf hub + cycles): 80–100
  Multi-cycle members           : 60–85
  Shell intermediaries          : 45–65
  Single-pattern signals        : 25–50
  Clean / noise                 : 0
"""

from __future__ import annotations

import math
import statistics
from typing import Dict, List, Tuple

from detection.cycle_detector import build_cycle_membership
from detection.smurf_detector import build_smurfing_membership
from detection.shell_detector import build_shell_membership

# -----------------------------------------------------------------------
# Base weights (first occurrence of each signal)
# -----------------------------------------------------------------------
W_CYCLE = {3: 40, 4: 35, 5: 30}      # first cycle; subsequent decay by CYCLE_DECAY
CYCLE_DECAY = 0.45                     # each extra cycle adds DECAY × prev contribution
CYCLE_CAP = 55.0

W_SMURF_FAN_IN_HUB = 45
W_SMURF_FAN_OUT_HUB = 40
W_SMURF_MEMBER = 20
SMURF_CAP = 45.0

W_SHELL_INTERMEDIARY = 25
W_SHELL_FINAL_BEN = 18
SHELL_DECAY = 0.5                      # diminishing returns for multiple shell chains
SHELL_CAP = 25.0

W_HIGH_CC = 8
W_HIGH_BURST = 12
W_HIGH_UNIFORMITY = 8
W_HIGH_VELOCITY = 8
BEHAVIOURAL_CAP = 25.0

DENSITY_DAMPEN = 0.80                  # applied to cycle score when node is in dense zone
GRAPH_DENSE_THRESHOLD = 8.0            # mean_degree above this → whole graph is "normally dense"
GRAPH_DENSE_DAMPEN = 0.50             # halve cycle contribution in dense graphs
MERCHANT_DAMPEN = 0.70
MERCHANT_MIN_HOURS = 720               # 30 days
MERCHANT_MIN_UNIQUE_RECV = 50
MERCHANT_SMURF_DAMPEN = 0.15          # 85% reduction for merchant smurfing false-positives
MERCHANT_MIN_UNIQUE_SENDERS = 15      # Minimum unique senders for merchant classification
SCORE_CAP = 100.0


def score_accounts(
    features: Dict[str, Dict],
    cycle_rings: List[Dict],
    smurf_rings: List[Dict],
    shell_rings: List[Dict],
) -> Tuple[Dict[str, float], Dict[str, List[str]]]:
    """
    Returns:
        scores        : account_id → suspicion_score (0–100, 2dp)
        patterns_map  : account_id → list of pattern label strings
    """
    cycle_membership = build_cycle_membership(cycle_rings)
    smurf_membership = build_smurfing_membership(smurf_rings)
    shell_membership = build_shell_membership(shell_rings)

    # Pre-compute graph-wide degree stats for density dampening
    degrees = [f["total_degree"] for f in features.values()]
    mean_deg = statistics.mean(degrees) if degrees else 0.0
    std_deg = statistics.stdev(degrees) if len(degrees) > 1 else 0.0
    dense_threshold = mean_deg + 1.5 * std_deg
    # Graph is globally dense when average degree exceeds threshold
    graph_is_dense = mean_deg > GRAPH_DENSE_THRESHOLD

    # Median variance for merchant dampening
    variances = [f["amount_variance"] for f in features.values()]
    median_variance = _median(variances) if variances else 0.0

    scores: Dict[str, float] = {}
    patterns_map: Dict[str, List[str]] = {}

    for acc, feat in features.items():
        patterns: List[str] = []

        # ============================================================
        # 1. CYCLE CONTRIBUTION  (diminishing returns + density check)
        # ============================================================
        cycle_score = 0.0
        if acc in cycle_membership:
            ring_ids = cycle_membership[acc]
            # Collect per-length counts and accumulate with decay
            seen_lengths: Dict[int, int] = {}
            for ring_id in ring_ids:
                ring = _find_ring(ring_id, cycle_rings)
                if ring:
                    clen = ring.get("cycle_length", 3)
                    count = seen_lengths.get(clen, 0)
                    base = W_CYCLE.get(clen, 30)
                    contribution = base * (CYCLE_DECAY ** count)
                    cycle_score += contribution
                    seen_lengths[clen] = count + 1
                    if count == 0:  # only label the first occurrence per length
                        patterns.append(f"cycle_length_{clen}")

            cycle_score = min(CYCLE_CAP, cycle_score)

            # Graph-level density dampening: whole network is dense → cycles are expected
            if graph_is_dense:
                cycle_score *= GRAPH_DENSE_DAMPEN
                _add_unique(patterns, "graph_density_dampening_applied")

            # Node-level density dampening: node is above-average in an already-normal graph
            elif feat.get("total_degree", 0) > dense_threshold:
                cycle_score *= DENSITY_DAMPEN
                _add_unique(patterns, "density_dampening_applied")

            features[acc]["number_of_cycles_participated"] = len(ring_ids)
            features[acc]["ring_count"] = len(ring_ids)

        # ============================================================
        # 2. SMURFING CONTRIBUTION  (capped, merchant dampening applied)
        # ============================================================
        smurf_score = 0.0
        merchant_smurfing_dampen_applied = False
        
        if acc in smurf_membership:
            info = smurf_membership[acc]
            
            # Check if this is a terminal sink merchant before scoring
            is_terminal_sink = _is_terminal_sink(acc, feat, cycle_membership, shell_membership)
            is_merchant = _is_merchant_like_enhanced(feat, median_variance)
            
            # Apply merchant classification BEFORE scoring
            is_likely_merchant = is_terminal_sink and is_merchant
            
            for ring_id in info["rings"]:
                ring = _find_ring(ring_id, smurf_rings)
                if ring:
                    if info["is_hub"]:
                        pts = W_SMURF_FAN_IN_HUB if ring.get("subtype") == "fan_in" else W_SMURF_FAN_OUT_HUB
                        
                        # Apply aggressive merchant dampening to smurfing hubs
                        if is_likely_merchant:
                            pts *= MERCHANT_SMURF_DAMPEN
                            merchant_smurfing_dampen_applied = True
                        
                        _add_unique(patterns, f"smurfing_{ring.get('subtype','')}_hub")
                    else:
                        pts = W_SMURF_MEMBER
                        _add_unique(patterns, "smurfing_member")
                    smurf_score = min(SMURF_CAP, smurf_score + pts)
            
            # Add detailed pattern labels for debugging
            if is_likely_merchant:
                _add_unique(patterns, "merchant_terminal_sink_detected")
            if merchant_smurfing_dampen_applied:
                _add_unique(patterns, "merchant_smurfing_dampening_applied")

        # ============================================================
        # 3. SHELL NETWORK CONTRIBUTION  (diminishing returns)
        # ============================================================
        shell_score = 0.0
        if acc in shell_membership:
            info = shell_membership[acc]
            role = info.get("role", "origin")
            for i, _ in enumerate(info["rings"]):
                if role == "intermediary":
                    shell_score += W_SHELL_INTERMEDIARY * (SHELL_DECAY ** i)
                    _add_unique(patterns, "shell_intermediary")
                elif role == "final_beneficiary":
                    shell_score += W_SHELL_FINAL_BEN * (SHELL_DECAY ** i)
                    _add_unique(patterns, "shell_final_beneficiary")
            shell_score = min(SHELL_CAP, shell_score)

        # ============================================================
        # 4. BEHAVIOURAL SIGNALS  (combined cap)
        # ============================================================
        behav_score = 0.0
        tx_count = feat.get("total_degree", 0)

        if feat.get("clustering_coefficient", 0) > 0.5:
            behav_score += W_HIGH_CC
            patterns.append("high_clustering_coefficient")

        if tx_count >= 3 and feat.get("burst_score", 0) > 0.7:
            behav_score += W_HIGH_BURST
            patterns.append("high_burst_score")

        if tx_count >= 5 and feat.get("uniformity_score", 0) > 0.8:
            behav_score += W_HIGH_UNIFORMITY
            patterns.append("high_uniformity_score")

        if tx_count >= 3 and feat.get("tx_velocity", 0) > 10:
            behav_score += W_HIGH_VELOCITY
            patterns.append("high_velocity")

        behav_score = min(BEHAVIOURAL_CAP, behav_score)

        # ============================================================
        # 5. COMBINE & NORMALISE
        # ============================================================
        raw_score = cycle_score + smurf_score + shell_score + behav_score

        # Merchant dampening
        if _is_merchant_like(feat, median_variance):
            raw_score *= MERCHANT_DAMPEN
            patterns.append("merchant_dampening_applied")

        final_score = min(SCORE_CAP, max(0.0, raw_score))
        scores[acc] = round(final_score, 2)
        patterns_map[acc] = list(dict.fromkeys(patterns))

    return scores, patterns_map


def _is_merchant_like(feat: Dict, median_variance: float) -> bool:
    """Original merchant detection for general dampening."""
    return (
        feat.get("distributor_flag", False)
        and feat.get("time_span_hours", 0) > MERCHANT_MIN_HOURS
        and feat.get("amount_variance", 0) > median_variance
        and feat.get("unique_receivers", 0) > MERCHANT_MIN_UNIQUE_RECV
    )


def _is_terminal_sink(
    acc: str,
    feat: Dict,
    cycle_membership: Dict,
    shell_membership: Dict
) -> bool:
    """
    Detect if account behaves as a terminal merchant sink:
    - Low outgoing activity (≤5 outgoing txs - allows for supplier payments, taxes, etc.)
    - Not participating in layered shell patterns
    - Not part of downstream cycles
    """
    outgoing_tx_count = feat.get("out_degree", 0)
    incoming_tx_count = feat.get("in_degree", 0)
    no_shell_pattern = acc not in shell_membership
    no_cycle_pattern = acc not in cycle_membership
    
    # Terminal sink: receives much more than it sends
    is_sink_ratio = incoming_tx_count > outgoing_tx_count * 3
    
    return (
        outgoing_tx_count <= 5
        and is_sink_ratio
        and no_shell_pattern
        and no_cycle_pattern
    )


def _is_merchant_like_enhanced(feat: Dict, median_variance: float) -> bool:
    """
    Enhanced merchant detection for smurfing false-positive reduction:
    - Aggregator flag (high fan-in, low fan-out ratio)
    - Many unique senders (diverse customer base)
    Note: Removed variance requirement as merchants can have varying patterns
    """
    is_aggregator = feat.get("aggregator_flag", False)
    unique_senders = feat.get("unique_senders", 0)
    
    return (
        is_aggregator
        and unique_senders >= MERCHANT_MIN_UNIQUE_SENDERS
    )


def _find_ring(ring_id: str, rings: List[Dict]):
    for r in rings:
        if r["ring_id"] == ring_id:
            return r
    return None


def _add_unique(lst: List[str], item: str) -> None:
    if item not in lst:
        lst.append(item)


def _median(values: List[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    mid = len(s) // 2
    if len(s) % 2 == 0:
        return (s[mid - 1] + s[mid]) / 2
    return s[mid]
