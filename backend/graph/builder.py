"""
Graph Builder Module
Constructs a directed transaction graph (NetworkX DiGraph) from a validated
transactions DataFrame.  Node/edge attributes and precomputed lookup
structures are stored here for use by all downstream detectors.
"""

from __future__ import annotations

import networkx as nx
import pandas as pd
from collections import defaultdict
from typing import Dict, List, Tuple


class TransactionGraph:
    """
    Wraps a NetworkX DiGraph with enriched lookup structures so
    detectors can operate in O(1) / O(deg) time.
    """

    def __init__(self, df: pd.DataFrame):
        self.df = df.copy().reset_index(drop=True)
        self.G: nx.DiGraph = nx.DiGraph()

        # account → sorted list of (timestamp, tx_index)
        self.tx_by_account: Dict[str, List[Tuple]] = defaultdict(list)

        # account → list of tx as sender
        self.sent_by: Dict[str, List[dict]] = defaultdict(list)

        # account → list of tx as receiver
        self.received_by: Dict[str, List[dict]] = defaultdict(list)

        # account → total tx count (both directions)
        self.tx_count: Dict[str, int] = defaultdict(int)

        # Build everything in a single O(n) pass
        self._build()

    # ------------------------------------------------------------------
    # Internal construction
    # ------------------------------------------------------------------

    def _build(self) -> None:
        df = self.df

        # Add every account as a node first (ensures isolates are present)
        all_accounts = set(df["sender_id"]) | set(df["receiver_id"])
        for acc in all_accounts:
            self.G.add_node(acc)

        for row in df.itertuples(index=True):
            idx = row.Index
            sender = row.sender_id
            receiver = row.receiver_id
            amount = row.amount
            ts = row.timestamp

            tx_record = {
                "transaction_id": row.transaction_id,
                "amount": amount,
                "timestamp": ts,
                "idx": idx,
            }

            # ---- Add / update edge ----
            if self.G.has_edge(sender, receiver):
                # Accumulate multi-edge data in an edge attribute list
                self.G[sender][receiver]["transactions"].append(tx_record)
                self.G[sender][receiver]["total_amount"] += amount
            else:
                self.G.add_edge(
                    sender,
                    receiver,
                    transactions=[tx_record],
                    total_amount=amount,
                )

            # ---- Lookup structures ----
            self.sent_by[sender].append(tx_record)
            self.received_by[receiver].append(tx_record)
            self.tx_by_account[sender].append((ts, idx))
            self.tx_by_account[receiver].append((ts, idx))
            self.tx_count[sender] += 1
            self.tx_count[receiver] += 1

        # Sort temporal lists once
        for acc in self.tx_by_account:
            self.tx_by_account[acc].sort(key=lambda x: x[0])

    # ------------------------------------------------------------------
    # Convenience helpers used by detectors
    # ------------------------------------------------------------------

    def nodes(self) -> List[str]:
        return list(self.G.nodes())

    def in_degree(self, node: str) -> int:
        return self.G.in_degree(node)

    def out_degree(self, node: str) -> int:
        return self.G.out_degree(node)

    def successors(self, node: str) -> List[str]:
        return list(self.G.successors(node))

    def predecessors(self, node: str) -> List[str]:
        return list(self.G.predecessors(node))

    def get_tx_count(self, node: str) -> int:
        return self.tx_count.get(node, 0)


def build_graph(df: pd.DataFrame) -> TransactionGraph:
    """
    Public factory.  Accepts a cleaned DataFrame (from validator) and
    returns a fully constructed TransactionGraph.
    """
    return TransactionGraph(df)
