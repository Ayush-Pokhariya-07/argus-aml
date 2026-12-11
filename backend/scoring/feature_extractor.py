"""
Feature Extractor
Computes per-account structural, flow, and temporal features for the
deterministic risk scoring engine.
All computations are O(n) or O(n log n).
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, List

import numpy as np
import pandas as pd

from graph.builder import TransactionGraph

BURST_WINDOW_HOURS = 6   # window for burst score
VELOCITY_WINDOW_HOURS = 24


def extract_features(tg: TransactionGraph) -> Dict[str, Dict]:
    """
    Returns: account_id → feature dict containing structural, flow,
             temporal, and role-based features.
    """
    features: Dict[str, Dict] = {}

    # Pre-compute clustering coefficients on the underlying undirected graph
    undirected = tg.G.to_undirected()
    clustering = nx_clustering(undirected)

    # Triangle counts (local) via shared neighbour intersection
    triangle_counts = _triangle_counts(tg)

    for node in tg.nodes():
        sent = tg.sent_by.get(node, [])
        recv = tg.received_by.get(node, [])
        all_tx = sent + recv

        # ---- Structural ----
        in_deg = tg.in_degree(node)
        out_deg = tg.out_degree(node)
        total_deg = in_deg + out_deg
        cc = clustering.get(node, 0.0)
        triangles = triangle_counts.get(node, 0)

        # ---- Flow ----
        amounts_sent = [tx["amount"] for tx in sent]
        amounts_recv = [tx["amount"] for tx in recv]
        total_sent = sum(amounts_sent)
        total_recv = sum(amounts_recv)
        amount_ratio = (total_sent / total_recv) if total_recv > 0 else float("inf")

        all_amounts = amounts_sent + amounts_recv
        amount_variance = float(np.var(all_amounts)) if all_amounts else 0.0

        # Uniformity score: low variance relative to mean → structuring signal
        mean_amt = float(np.mean(all_amounts)) if all_amounts else 1.0
        cv = (math.sqrt(amount_variance) / mean_amt) if mean_amt > 0 else 0.0
        uniformity_score = max(0.0, 1.0 - cv)  # 1.0 = perfectly uniform

        # ---- Temporal ----
        if len(all_tx) < 2:
            time_span_hours = 0.0
            tx_velocity = 0.0
            max_tx_72h = len(all_tx)
            burst_score = 0.0
        else:
            timestamps = sorted(tx["timestamp"] for tx in all_tx)
            time_span_hours = (timestamps[-1] - timestamps[0]).total_seconds() / 3600.0
            tx_velocity = (
                len(all_tx) / time_span_hours if time_span_hours > 0 else float(len(all_tx))
            )
            max_tx_72h = _max_tx_in_window(timestamps, 72)
            burst_score = _burst_score(timestamps, BURST_WINDOW_HOURS)

        # ---- Role flags ----
        aggregator_flag = in_deg > 10 and in_deg > out_deg * 2
        distributor_flag = out_deg > 10 and out_deg > in_deg * 2
        shell_flag = tg.get_tx_count(node) <= 3

        # ---- Unique counterparties ----
        unique_senders = len({tg.df.loc[tx["idx"], "sender_id"] for tx in recv})
        unique_receivers = len({tg.df.loc[tx["idx"], "receiver_id"] for tx in sent})

        features[node] = {
            # Structural
            "in_degree": in_deg,
            "out_degree": out_deg,
            "total_degree": total_deg,
            "clustering_coefficient": round(cc, 4),
            "local_triangle_count": triangles,
            "number_of_cycles_participated": 0,  # filled in by scorer
            "ring_count": 0,                     # filled in by scorer
            # Flow
            "total_amount_sent": round(total_sent, 2),
            "total_amount_received": round(total_recv, 2),
            "amount_ratio": round(amount_ratio, 4) if math.isfinite(amount_ratio) else 999.0,
            "amount_variance": round(amount_variance, 2),
            "uniformity_score": round(uniformity_score, 4),
            # Temporal
            "tx_velocity": round(tx_velocity, 4),
            "max_tx_within_72h": max_tx_72h,
            "time_span_hours": round(time_span_hours, 2),
            "burst_score": round(burst_score, 4),
            # Role
            "aggregator_flag": aggregator_flag,
            "distributor_flag": distributor_flag,
            "shell_flag": shell_flag,
            # Counterparty diversity (used for merchant dampening)
            "unique_senders": unique_senders,
            "unique_receivers": unique_receivers,
        }

    return features


# -----------------------------------------------------------------------
# Private helpers
# -----------------------------------------------------------------------

def nx_clustering(G) -> Dict[str, float]:
    """Compute clustering coefficient for all nodes via networkx."""
    import networkx as nx
    return nx.clustering(G)


def _triangle_counts(tg: TransactionGraph) -> Dict[str, int]:
    """
    Approximate local triangle count per node using intersection of
    neighbour sets (undirected interpretation).
    O(sum of degrees²) — acceptable for sparse graphs.
    """
    counts: Dict[str, int] = defaultdict(int)
    G = tg.G
    for node in G.nodes():
        neighbors = set(G.successors(node)) | set(G.predecessors(node))
        for nb in neighbors:
            nb_neighbors = set(G.successors(nb)) | set(G.predecessors(nb))
            shared = neighbors & nb_neighbors
            counts[node] += len(shared)
        # Each triangle counted 2× per node
        counts[node] = counts[node] // 2
    return counts


def _max_tx_in_window(timestamps: List, window_hours: float) -> int:
    """Sliding window maximum tx count in window_hours."""
    window_delta = pd.Timedelta(hours=window_hours)
    max_count = 1
    left = 0
    for right in range(len(timestamps)):
        while timestamps[right] - timestamps[left] > window_delta:
            left += 1
        max_count = max(max_count, right - left + 1)
    return max_count


def _burst_score(timestamps: List, window_hours: float) -> float:
    """
    Ratio of max tx in short window to total tx count.
    1.0 = all transactions clustered in one burst.
    """
    if len(timestamps) < 2:
        return 0.0
    max_in_window = _max_tx_in_window(timestamps, window_hours)
    return max_in_window / len(timestamps)
