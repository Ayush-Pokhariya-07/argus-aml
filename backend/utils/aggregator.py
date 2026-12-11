"""
Ring Aggregator
Combines all detected rings, re-numbers them sequentially to avoid
ID collisions, and computes per-ring risk scores.
"""

from __future__ import annotations

from typing import Dict, List


def aggregate_rings(
    cycle_rings: List[Dict],
    smurf_rings: List[Dict],
    shell_rings: List[Dict],
    scores: Dict[str, float],
) -> List[Dict]:
    """
    Merge rings from all detectors, renumber sequentially, compute
    average member suspicion score per ring.

    Returns list of fraud_ring dicts matching the required JSON schema:
    {
        "ring_id": "RING_001",
        "member_accounts": [...],
        "pattern_type": "cycle" | "smurfing" | "layered_shell",
        "risk_score": float
    }
    """
    all_rings = cycle_rings + smurf_rings + shell_rings

    # Pre-filter: drop rings whose risk is below the noise floor.
    # Cycle rings are now representative canonical loops (3–5 nodes).
    # A pure-cycle ring scores ~40 from cycle contribution alone; that's
    # noise from background structure.  We only surface cycle rings when
    # the hub account carries multi-pattern evidence (cycle + smurfing /
    # shell), which pushes the max member score above 50.
    # Smurf and shell rings retain the lower 30-point floor (average based).
    CYCLE_MIN_SCORE  = 50.0   # cycle ring: max member score threshold
    DEFAULT_MIN_SCORE = 30.0  # smurf / shell ring: average member score threshold

    # Renumber sequentially to guarantee no duplicate ring IDs in output
    output: List[Dict] = []
    for idx, ring in enumerate(all_rings, start=1):
        members = ring["members"]
        member_scores = [scores.get(m, 0.0) for m in members]
        # Cycle rings: risk = MAX member score (hub-anchored).
        # Smurf/shell rings: risk = AVERAGE member score (all members complicit).
        if ring["pattern_type"] == "cycle":
            ring_risk = round(max(member_scores), 2) if member_scores else 0.0
            min_score = CYCLE_MIN_SCORE
        else:
            ring_risk = (
                round(sum(member_scores) / len(member_scores), 2) if member_scores else 0.0
            )
            min_score = DEFAULT_MIN_SCORE
        if ring_risk < min_score:
            continue
        output.append(
            {
                "ring_id": f"RING_{idx:03d}",
                "member_accounts": members,
                "pattern_type": ring["pattern_type"],
                "risk_score": ring_risk,
            }
        )

    # Sort by risk_score descending and cap output
    output.sort(key=lambda r: r["risk_score"], reverse=True)
    output = output[:50]   # cap: prevents hundreds of cycle permutations flooding output

    return output


def build_account_ring_map(fraud_rings: List[Dict]) -> Dict[str, str]:
    """
    Returns: account_id → primary ring_id (highest risk ring).
    If an account appears in multiple rings, the one with the highest
    risk_score wins.
    """
    ring_map: Dict[str, str] = {}
    for ring in fraud_rings:  # Already sorted desc by risk_score
        for acc in ring["member_accounts"]:
            if acc not in ring_map:
                ring_map[acc] = ring["ring_id"]
    return ring_map
