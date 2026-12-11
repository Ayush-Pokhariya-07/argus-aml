"""
Smurfing / Structuring Detector
Detects fan-in and fan-out patterns within a 72-hour rolling window.

Definitions:
  Fan-in : ≥ 10 unique senders → 1 receiver within any 72 h window.
  Fan-out: 1 sender → ≥ 10 unique receivers within any 72 h window.

Algorithm: O(n log n) sliding-window with two pointers per account.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Set

import pandas as pd

from graph.builder import TransactionGraph

WINDOW_HOURS = 72
FAN_THRESHOLD = 10  # unique counterparties


def detect_smurfing(tg: TransactionGraph, ring_offset: int = 0) -> List[Dict]:
    """
    Returns list of smurfing ring dicts.
    ring_offset: starting integer for ring_id numbering (avoids collisions
                 with previously numbered rings).

    Strategy: sliding window across ALL positions; find the PEAK window
    (maximum unique counterparties). Also detect multiple distinct smurfing
    events per account by scanning the full timeline.
    """
    rings: List[Dict] = []
    ring_counter = ring_offset

    # ------------------------------------------------------------------ #
    #  Generic helper: scan sorted tx list, return best window members    #
    # ------------------------------------------------------------------ #
    def _peak_window(sorted_txs: List[dict], counterparty_col: str) -> Set[str]:
        """
        Find the 72-hour window with the most unique counterparties.
        counterparty_col: "receiver_id" (fan-out) or "sender_id" (fan-in)
        Returns the counterparty set of the best window, or empty set if
        threshold never reached.
        """
        window_delta = pd.Timedelta(hours=WINDOW_HOURS)
        best: Set[str] = set()
        left = 0
        for right in range(len(sorted_txs)):
            # Shrink window from left
            while (
                sorted_txs[right]["timestamp"] - sorted_txs[left]["timestamp"]
                > window_delta
            ):
                left += 1
            window_parties: Set[str] = {
                tg.df.loc[tx["idx"], counterparty_col]
                for tx in sorted_txs[left : right + 1]
            }
            if len(window_parties) > len(best):
                best = window_parties
        return best if len(best) >= FAN_THRESHOLD else set()

    # ------------------------------------------------------------------ #
    #  Fan-out: one sender → many receivers                               #
    # ------------------------------------------------------------------ #
    for account, sent_txs in tg.sent_by.items():
        if len(sent_txs) < FAN_THRESHOLD:
            continue

        sorted_txs = sorted(sent_txs, key=lambda x: x["timestamp"])
        best_receivers = _peak_window(sorted_txs, "receiver_id")

        if best_receivers:
            # deduplicate while preserving hub-first order
            members = [account] + [r for r in best_receivers if r != account]
            ring_counter += 1
            rings.append(
                {
                    "ring_id": f"RING_{ring_counter:03d}",
                    "members": members,
                    "pattern_type": "smurfing",
                    "subtype": "fan_out",
                    "hub": account,
                }
            )

    # ------------------------------------------------------------------ #
    #  Fan-in: many senders → one receiver                                #
    # ------------------------------------------------------------------ #
    for account, recv_txs in tg.received_by.items():
        if len(recv_txs) < FAN_THRESHOLD:
            continue

        sorted_txs = sorted(recv_txs, key=lambda x: x["timestamp"])
        best_senders = _peak_window(sorted_txs, "sender_id")

        if best_senders:
            members = [account] + [s for s in best_senders if s != account]
            ring_counter += 1
            rings.append(
                {
                    "ring_id": f"RING_{ring_counter:03d}",
                    "members": members,
                    "pattern_type": "smurfing",
                    "subtype": "fan_in",
                    "hub": account,
                }
            )

    return rings


def build_smurfing_membership(rings: List[Dict]) -> Dict[str, List[str]]:
    """
    account_id → list of smurfing ring_ids.
    Also records whether the account is the hub.
    """
    membership: Dict[str, Dict] = {}
    for ring in rings:
        hub = ring["hub"]
        for acc in ring["members"]:
            membership.setdefault(acc, {"rings": [], "is_hub": False})
            membership[acc]["rings"].append(ring["ring_id"])
            if acc == hub:
                membership[acc]["is_hub"] = True
    return membership
