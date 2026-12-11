"""
Ring Consolidator — Fraud Community Merge
------------------------------------------
Converts pattern-centric ring fragments into community-centric fraud rings.

After the detectors run, the same physical laundering network often
produces several partial rings (a cycle, a smurfing fan, a shell chain)
that all share a central hub account.  This module unifies them into ONE
community ring per fraud ecosystem.

Four-phase merge pipeline (all operate on union-find, repeated until stable):

  Phase 1 — Hub-centric force merge
    Any node that appears in rings from ≥ 2 distinct pattern types is a
    "cross-pattern hub".  ALL rings that contain this hub are force-merged
    regardless of overlap ratio.  This is the primary mechanism: a smurf
    hub that also participates in a cycle and a shell chain pulls all three
    into a single community.

  Phase 2 — Overlap-ratio merge (0.70 on min-size)
    Two rings merge when:
        len(A ∩ B) / min(len(A), len(B))  >=  OVERLAP_MIN_RATIO
    Using min instead of union (Jaccard) means a small ring that is
    fully absorbed by a larger one is always merged.

  Phase 3 — Shell chain consolidation
    Two layered_shell rings merge when the last member of ring A (sorted)
    equals the first member of ring B.  Prevents sliding-window shell
    fragments from remaining as separate rings.

  Phase 4 — Iterative convergence
    Phases 1–3 run in a loop until no further merge happens.

Final ring composition:
    member_accounts = union of all merged rings' members
    pattern_type    = alphabetically sorted, "+"-joined unique pattern types
    risk_score      = maximum member score across the community
"""

from __future__ import annotations

from itertools import combinations
from typing import Dict, List, Optional, Set

OVERLAP_MIN_RATIO = 0.70   # Phase 2: shared / min(|A|,|B|)


def consolidate_rings(
    rings: List[Dict],
    scores: Optional[Dict[str, float]] = None,
) -> List[Dict]:
    """
    Merge rings into fraud communities and return final numbered list.
    Input rings must have keys: member_accounts, pattern_type, risk_score.
    """
    if not rings:
        return rings

    scores = scores or {}
    n = len(rings)

    # ── Union-Find ───────────────────────────────────────────────────────
    parent = list(range(n))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[rb] = ra

    # ── Iterative merge until stable ─────────────────────────────────────
    changed = True
    while changed:
        changed = False

        # Snapshot current sets for this iteration
        sets = [set(rings[i]["member_accounts"]) for i in range(n)]
        ptypes = [rings[i]["pattern_type"] for i in range(n)]

        # ── Phase 1: Hub-centric force merge ─────────────────────────────
        # Build: node → set of (ring_index, pattern_type) pairs
        node_patterns: Dict[str, Set[str]] = {}
        node_rings:    Dict[str, List[int]] = {}
        for i in range(n):
            root = _find(i)
            for node in sets[i]:
                node_patterns.setdefault(node, set()).add(ptypes[i])
                node_rings.setdefault(node, [])
                if root not in node_rings[node]:
                    node_rings[node].append(i)

        # Force-merge all rings sharing a cross-pattern hub
        for node, pats in node_patterns.items():
            if len(pats) >= 2:
                indices = node_rings[node]
                for k in range(1, len(indices)):
                    ra = _find(indices[0])
                    rb = _find(indices[k])
                    if ra != rb:
                        _union(ra, rb)
                        changed = True

        # ── Phase 2: Overlap-ratio merge ─────────────────────────────────
        for i, j in combinations(range(n), 2):
            if _find(i) == _find(j):
                continue
            si, sj = sets[i], sets[j]
            inter = len(si & sj)
            if inter == 0:
                continue
            ratio = inter / min(len(si), len(sj))
            if ratio >= OVERLAP_MIN_RATIO:
                _union(i, j)
                changed = True

        # ── Phase 3: Shell chain consolidation ───────────────────────────
        # Two shell rings merge when the sorted-last node of A == sorted-first of B
        shell_rings = [
            (i, sorted(sets[i]))
            for i in range(n)
            if "layered_shell" in ptypes[i]
        ]
        for (i, sorted_i), (j, sorted_j) in combinations(shell_rings, 2):
            if _find(i) == _find(j):
                continue
            if sorted_i[-1] == sorted_j[0] or sorted_j[-1] == sorted_i[0]:
                _union(i, j)
                changed = True

    # ── Build communities ────────────────────────────────────────────────
    clusters: Dict[int, List[int]] = {}
    for i in range(n):
        clusters.setdefault(_find(i), []).append(i)

    merged: List[Dict] = []
    for cluster_indices in clusters.values():
        all_members: Set[str] = set()
        max_risk = 0.0
        pattern_types_seen: List[str] = []

        for ci in cluster_indices:
            r = rings[ci]
            all_members.update(r["member_accounts"])
            if r["risk_score"] > max_risk:
                max_risk = r["risk_score"]
            for pt in r["pattern_type"].split("+"):
                if pt not in pattern_types_seen:
                    pattern_types_seen.append(pt)

        # Re-score community: max of individual member scores
        community_score = max(
            (scores.get(m, max_risk) for m in all_members),
            default=max_risk,
        )
        community_score = round(max(community_score, max_risk), 2)

        pattern_label = (
            pattern_types_seen[0]
            if len(pattern_types_seen) == 1
            else "+".join(sorted(set(pattern_types_seen)))
        )

        merged.append({
            "member_accounts": sorted(all_members),
            "pattern_type":    pattern_label,
            "risk_score":      community_score,
        })

    # ── Final numbering ──────────────────────────────────────────────────
    merged.sort(key=lambda r: r["risk_score"], reverse=True)
    return [
        {
            "ring_id":         f"RING_{seq:03d}",
            "member_accounts": r["member_accounts"],
            "pattern_type":    r["pattern_type"],
            "risk_score":      r["risk_score"],
        }
        for seq, r in enumerate(merged, start=1)
    ]


def _jaccard(a: Set[str], b: Set[str]) -> float:  # kept for compatibility
    if not a and not b:
        return 1.0
    u = len(a | b)
    return len(a & b) / u if u else 0.0
