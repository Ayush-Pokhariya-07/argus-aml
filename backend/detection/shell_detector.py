"""
Layered Shell Network Detector
Detects chains of length ≥ 3 passing through low-activity intermediary
accounts (total_tx_count ≤ 3).

Algorithm: DFS through low-activity nodes from each starting node.
Aggressive pruning to avoid path explosion on dense subgraphs.
"""

from __future__ import annotations

from typing import Dict, List, Set, Tuple

from graph.builder import TransactionGraph

SHELL_TX_THRESHOLD = 3   # max tx count to be considered a shell
MIN_CHAIN_LENGTH = 3     # minimum chain length to report


def detect_shell_networks(tg: TransactionGraph, ring_offset: int = 0) -> List[Dict]:
    """
    Returns list of layered-shell ring dicts.
    """
    rings: List[Dict] = []
    ring_counter = ring_offset
    seen_chains: Set[Tuple[str, ...]] = set()

    # Pre-compute shell accounts for O(1) lookup
    shell_accounts: Set[str] = {
        acc for acc in tg.nodes() if tg.get_tx_count(acc) <= SHELL_TX_THRESHOLD
    }

    def _record(path: List[str]) -> None:
        """Record a chain if it is long enough and not seen before."""
        if len(path) < MIN_CHAIN_LENGTH:
            return
        key = tuple(path)
        if key in seen_chains:
            return
        seen_chains.add(key)
        nonlocal ring_counter
        ring_counter += 1
        rings.append(
            {
                "ring_id": f"RING_{ring_counter:03d}",
                "members": list(path),
                "pattern_type": "layered_shell",
                "chain_length": len(path),
                # intermediaries are every node except origin and final
                "intermediaries": path[1:-1],
                # final_beneficiary is the LAST node (ideally non-shell)
                "final_beneficiary": path[-1],
            }
        )

    def _dfs(path: List[str], visited: Set[str]) -> None:
        current = path[-1]
        extended = False
        for neighbor in tg.successors(current):
            if neighbor in visited:
                continue

            if neighbor in shell_accounts:
                # ---- Intermediate/terminal shell node: extend chain ----
                visited.add(neighbor)
                path.append(neighbor)
                # Record every time we reach MIN length (chain can end at shell)
                _record(path)
                if len(path) < 8:  # depth cap
                    _dfs(path, visited)
                path.pop()
                visited.remove(neighbor)
                extended = True
            else:
                # ---- Non-shell terminal: real final beneficiary ----
                # Add, record, then stop — don't recurse through real accounts.
                path.append(neighbor)
                _record(path)
                path.pop()
                extended = True

    for node in tg.nodes():
        # Start DFS from ANY node that has outgoing edges.
        # Shell restriction applies only to INTERMEDIARY nodes, not origins.
        if tg.out_degree(node) > 0:
            _dfs([node], {node})

    return rings


def build_shell_membership(rings: List[Dict]) -> Dict[str, Dict]:
    """
    account_id → {rings: [...], role: "intermediary" | "final_beneficiary" | "origin"}
    """
    membership: Dict[str, Dict] = {}
    for ring in rings:
        origin = ring["members"][0]
        intermediaries = ring.get("intermediaries", [])
        final_ben = ring.get("final_beneficiary")

        for acc in ring["members"]:
            membership.setdefault(acc, {"rings": [], "role": "origin"})
            membership[acc]["rings"].append(ring["ring_id"])
            if acc in intermediaries:
                membership[acc]["role"] = "intermediary"
            elif acc == final_ben and acc != origin:
                membership[acc]["role"] = "final_beneficiary"

    return membership
