import time
import networkx as nx
import numpy as np
import pandas as pd

FEATURE_COLUMNS = [
    "in_degree",
    "out_degree",
    "in_out_ratio",
    "avg_in_amount",
    "max_in_amount",
    "tx_velocity_24h",
    "pagerank",
    "betweenness_centrality",
    "cycle_flag",
    "smurf_flag",
]


def _max_24h_from_sorted_ns(ts_ns: np.ndarray) -> float:
    """Fast two-pointer sliding window over sorted int64 nanosecond timestamps."""
    n = len(ts_ns)
    if n == 0:
        return 0.0
    if n == 1:
        return 1.0
    window_ns = np.int64(24 * 3600 * 1_000_000_000)
    best = 1
    left = 0
    for right in range(n):
        while ts_ns[right] - ts_ns[left] > window_ns:
            left += 1
        curr = right - left + 1
        if curr > best:
            best = curr
    return float(best)


def _compute_all_velocities_24h(df: pd.DataFrame, sorted_accounts: list[str]) -> dict[str, float]:
    """Compute max 24h transaction burst per account quickly using NumPy arrays."""
    vel_map = {acc: 0.0 for acc in sorted_accounts}
    if df.empty:
        return vel_map

    ts_ns_all = pd.to_datetime(df["parsed_ts"]).astype("int64").to_numpy()
    senders = df["sender_id"].to_numpy()
    receivers = df["receiver_id"].to_numpy()

    acc_events_ns: dict[str, list[np.ndarray]] = {}
    for s, r, t in zip(senders, receivers, ts_ns_all):
        acc_events_ns.setdefault(s, []).append(t)
        if r != s:
            acc_events_ns.setdefault(r, []).append(t)

    for acc, ev_list in acc_events_ns.items():
        arr = np.sort(np.asarray(ev_list, dtype=np.int64))
        vel_map[acc] = _max_24h_from_sorted_ns(arr)

    return vel_map


def _detect_bounded_cycle_accounts(G: nx.DiGraph, max_start_nodes: int = 150, max_pops_per_start: int = 400) -> set[str]:
    """Fast bounded cycle detection (lengths 3-6) with per-start iteration cap."""
    both_dir_nodes = [n for n in G.nodes() if G.in_degree(n) > 0 and G.out_degree(n) > 0]
    if not both_dir_nodes:
        return set()

    sub_G = G.subgraph(both_dir_nodes)
    cycle_accounts: set[str] = set()
    start_nodes = list(sub_G.nodes())[:max_start_nodes]

    for start_node in start_nodes:
        stack = [(start_node, [start_node])]
        pops = 0
        while stack and pops < max_pops_per_start:
            curr, path = stack.pop()
            pops += 1
            if len(path) >= 6:
                continue
            for nxt in sub_G.successors(curr):
                if nxt == start_node and 3 <= len(path) <= 6:
                    cycle_accounts.update(path)
                elif nxt not in path and len(path) < 6:
                    stack.append((nxt, path + [nxt]))

    return cycle_accounts


def extract_account_features(
    tx_df: pd.DataFrame,
    accounts_df: pd.DataFrame | None = None,
    cycle_accounts: set[str] | list[str] | None = None,
    smurf_accounts: set[str] | list[str] | None = None,
) -> pd.DataFrame:
    """Compute per-account graph and behavioral features from a transactions DataFrame."""
    if tx_df.empty:
        return pd.DataFrame(columns=["account_id"] + FEATURE_COLUMNS)

    df = tx_df.copy()
    df["sender_id"] = df["sender_id"].astype(str)
    df["receiver_id"] = df["receiver_id"].astype(str)
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    df["parsed_ts"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["parsed_ts"]).copy()

    account_ids = set(df["sender_id"]).union(set(df["receiver_id"]))
    if accounts_df is not None and not accounts_df.empty and "account_id" in accounts_df.columns:
        account_ids.update(accounts_df["account_id"].astype(str).tolist())
    sorted_accounts = sorted(account_ids)

    G = nx.DiGraph()
    G.add_nodes_from(sorted_accounts)

    edge_stats = (
        df.groupby(["sender_id", "receiver_id"], as_index=False)
        .agg(tx_count=("amount", "count"), total_amount=("amount", "sum"))
    )
    edges_to_add = [
        (r.sender_id, r.receiver_id, {"weight": float(r.total_amount), "tx_count": int(r.tx_count)})
        for r in edge_stats.itertuples(index=False)
    ]
    G.add_edges_from(edges_to_add)

    pagerank_scores = nx.pagerank(G, alpha=0.85, max_iter=100) if len(G) > 0 else {}
    k_sample = min(100, len(G))
    betweenness_scores = (
        nx.betweenness_centrality(G, k=k_sample, normalized=True, seed=42)
        if k_sample > 1
        else {node: 0.0 for node in G.nodes()}
    )

    in_grouped = df.groupby("receiver_id")["amount"].agg(["mean", "max"])
    velocity_map = _compute_all_velocities_24h(df, sorted_accounts)

    smurf_tx_mask = (df["amount"] >= 8500.0) & (df["amount"] <= 9900.0)
    if smurf_accounts is not None:
        flagged_aggregators = {str(a) for a in smurf_accounts}
    else:
        smurf_candidates = df[smurf_tx_mask].groupby("receiver_id")["sender_id"].nunique()
        flagged_aggregators = set(smurf_candidates[smurf_candidates >= 10].index)

    flagged_smurf_senders = set(
        df[smurf_tx_mask & df["receiver_id"].isin(flagged_aggregators)]["sender_id"]
    )
    resolved_smurf_accounts = flagged_aggregators.union(flagged_smurf_senders)

    if cycle_accounts is not None:
        resolved_cycle_accounts = {str(a) for a in cycle_accounts}
    else:
        resolved_cycle_accounts = _detect_bounded_cycle_accounts(G)

    in_deg_map = dict(G.in_degree())
    out_deg_map = dict(G.out_degree())
    in_mean_map = in_grouped["mean"].to_dict() if not in_grouped.empty else {}
    in_max_map = in_grouped["max"].to_dict() if not in_grouped.empty else {}

    rows = []
    for acc_id in sorted_accounts:
        in_deg = int(in_deg_map.get(acc_id, 0))
        out_deg = int(out_deg_map.get(acc_id, 0))
        in_out_ratio = round(float(in_deg) / float(max(out_deg, 1)), 4)

        rows.append({
            "account_id": acc_id,
            "in_degree": in_deg,
            "out_degree": out_deg,
            "in_out_ratio": in_out_ratio,
            "avg_in_amount": round(float(in_mean_map.get(acc_id, 0.0)), 2),
            "max_in_amount": round(float(in_max_map.get(acc_id, 0.0)), 2),
            "tx_velocity_24h": velocity_map.get(acc_id, 0.0),
            "pagerank": float(pagerank_scores.get(acc_id, 0.0)),
            "betweenness_centrality": float(betweenness_scores.get(acc_id, 0.0)),
            "cycle_flag": 1 if acc_id in resolved_cycle_accounts else 0,
            "smurf_flag": 1 if acc_id in resolved_smurf_accounts else 0,
        })

    features_df = pd.DataFrame(rows)

    if accounts_df is not None and not accounts_df.empty and "ground_truth_label" in accounts_df.columns:
        label_map = dict(
            zip(
                accounts_df["account_id"].astype(str),
                (accounts_df["ground_truth_label"].astype(str) != "normal").astype(int),
            )
        )
        features_df["is_suspicious"] = features_df["account_id"].map(label_map).fillna(0).astype(int)

    return features_df


if __name__ == "__main__":
    t0 = time.perf_counter()
    tx = pd.read_csv("data/transactions.csv")
    acc = pd.read_csv("data/accounts.csv")
    feats = extract_account_features(tx, acc)
    elapsed = time.perf_counter() - t0
    print(f"Extracted feature shape: {feats.shape} in {elapsed:.2f}s")
    print("Cycle flagged accounts:", int(feats["cycle_flag"].sum()))
    print("Smurf flagged accounts:", int(feats["smurf_flag"].sum()))
    print(feats.head(5).to_string(index=False))