"""
Cycle Detector
Detects canonical simple directed cycles of length 3–5.

Algorithm:
  1. Anchor-pruned DFS — neighbor_id < start_id is skipped, so each
     cycle is discovered exactly once (anchored at its lex-smallest node).

  2. Frozenset canonical key — `frozenset(visited)` is the unique node-set
     key.  A seen-set removes exact duplicates immediately.

  3. Overlap filter (0.75) — if a new candidate shares ≥ 75 % of its
     own nodes with any already-accepted cycle it is discarded.  Collapses
     near-subset / superset structural variants.

  4. Primary-hub deduplication — every accepted cycle has a "primary hub":
     the node that appears most frequently across ALL accepted cycles
     (ties broken by lex order).  Only ONE representative is kept per
     unique primary hub: the shortest cycle that has that hub, then
     lex-smallest members on tie.

     This guarantees that a single fraud account routing money through
     many distinct paths produces exactly ONE cycle ring, not dozens.

  5. Post-DFS ring assignment — ring_ids are assigned only after all
     traversal and filtering is done.

  STRICTLY FORBIDDEN: BFS expansion, connected-component unions that
  grow ring membership, neighbor-score propagation, or any membership
  beyond the exact cycle nodes.
"""

from __future__ import annotations

from collections import Counter
from typing import Dict, FrozenSet, List, Set

from graph.builder import TransactionGraph

MIN_CYCLE_LEN     = 3
MAX_CYCLE_LEN     = 5
OVERLAP_THRESHOLD = 0.75   # Step 3: discard new if ≥75% covered by an existing
MAX_RAW_CYCLES    = 5000   # hard DFS cap before filters


def detect_cycles(tg: TransactionGraph) -> List[Dict]:
    """
    Return a list of detected cycle rings, each dict:
    {
        "ring_id":      "RING_XXX",
        "members":      [...account_ids...],   # exactly the cycle nodes
        "pattern_type": "cycle",
        "cycle_length": int,
    }

    Each ring is the single best representative of one fraud hub.
    Ring membership is ONLY the exact nodes of that canonical simple cycle.
    """
    # ── Precompute ───────────────────────────────────────────────────────
    nodes = list(tg.nodes())
    out_adj: Dict[str, List[str]] = {n: list(tg.successors(n)) for n in nodes}
    in_deg:  Dict[str, int]       = {n: tg.in_degree(n)        for n in nodes}
    out_deg: Dict[str, int]       = {n: tg.out_degree(n)       for n in nodes}
    sorted_nodes = sorted(nodes)

    # ── Step 1 & 2: Anchor-pruned DFS + frozenset dedup ──────────────────
    raw_seen:   Set[FrozenSet[str]] = set()
    raw_cycles: List[FrozenSet[str]] = []

    def _dfs(start: str, current: str, depth: int, visited: Set[str]) -> None:
        if len(raw_cycles) >= MAX_RAW_CYCLES or depth > MAX_CYCLE_LEN:
            return
        for neighbor in out_adj[current]:
            if len(raw_cycles) >= MAX_RAW_CYCLES:
                return
            if neighbor < start:
                continue                       # anchor pruning
            if neighbor == start:
                if depth >= MIN_CYCLE_LEN:
                    key: FrozenSet[str] = frozenset(visited)
                    if key not in raw_seen:
                        raw_seen.add(key)
                        raw_cycles.append(key)
                continue
            if neighbor not in visited:
                visited.add(neighbor)
                _dfs(start, neighbor, depth + 1, visited)
                visited.discard(neighbor)

    for start in sorted_nodes:
        if len(raw_cycles) >= MAX_RAW_CYCLES:
            break
        if in_deg[start] == 0 or out_deg[start] == 0:
            continue
        _dfs(start, start, depth=1, visited={start})

    if not raw_cycles:
        return []

    # ── Step 3: Overlap filter ───────────────────────────────────────────
    overlap_passed: List[FrozenSet[str]] = []
    for candidate in raw_cycles:
        if not any(
            len(ex & candidate) / len(candidate) >= OVERLAP_THRESHOLD
            for ex in overlap_passed
        ):
            overlap_passed.append(candidate)

    if not overlap_passed:
        return []

    # ── Step 4: Primary-hub deduplication ───────────────────────────────
    # Count how often each node appears across all accepted cycles.
    node_freq: Counter = Counter(n for cy in overlap_passed for n in cy)

    def _hub_of(cy: FrozenSet[str]) -> str:
        """The highest-frequency node in the cycle; lex order on ties."""
        return max(cy, key=lambda n: (node_freq[n], n))

    def _cycle_sort_key(cy: FrozenSet[str]):
        """Prefer shorter cycles; lex-smallest sorted members on tie."""
        return (len(cy), sorted(cy))

    # Sort cycles so shortest/lex-first is processed first → it becomes
    # the representative when we see a hub for the first time.
    overlap_passed.sort(key=_cycle_sort_key)

    seen_hubs: Set[str] = set()
    representatives: List[FrozenSet[str]] = []
    for cy in overlap_passed:
        hub = _hub_of(cy)
        if hub not in seen_hubs:
            seen_hubs.add(hub)
            representatives.append(cy)

    # ── Step 5: Post-DFS ring assignment ─────────────────────────────────
    rings: List[Dict] = []
    for seq, node_set in enumerate(representatives, start=1):
        members = sorted(node_set)
        rings.append({
            "ring_id":      f"RING_{seq:03d}",
            "members":      members,
            "pattern_type": "cycle",
            "cycle_length": len(members),
        })

    return rings


def build_cycle_membership(rings: List[Dict]) -> Dict[str, List[str]]:
    """
    Returns mapping: account_id → list of ring_ids it participates in.
    Only accounts that are literal members of a canonical cycle are listed.
    """
    membership: Dict[str, List[str]] = {}
    for ring in rings:
        for acc in ring["members"]:
            membership.setdefault(acc, [])
            membership[acc].append(ring["ring_id"])
    return membership
