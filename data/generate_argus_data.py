import os
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from faker import Faker

SEED = 42
random.seed(SEED)
np.random.seed(SEED)
fake = Faker()
Faker.seed(SEED)

NUM_ACCOUNTS = 5000
NUM_TRANSACTIONS = 50000
BASE_TIME = datetime(2026, 11, 1, 8, 0, 0)


def generate_accounts(n: int = NUM_ACCOUNTS) -> pd.DataFrame:
    devices = [f"DEV-{i:04d}" for i in range(1, 1801)]
    ips = [f"192.168.{i // 254 + 1}.{i % 254 + 1}" for i in range(1, 1801)]

    rows = []
    for idx in range(n):
        acc_id = f"ACC_{idx + 1:05d}"
        rows.append({
            "account_id": acc_id,
            "holder_name": fake.name(),
            "account_type": random.choice(["SAVINGS", "CHECKING", "BUSINESS"]),
            "device_id": random.choice(devices),
            "ip_address": random.choice(ips),
            "ground_truth_label": "normal",
        })
    return pd.DataFrame(rows)


def generate_transactions(accounts_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    all_ids = accounts_df["account_id"].tolist()
    tx_rows = []
    tx_counter = 1

    # 1. 95% Normal transactions = 47,500 txns ($10 - $5,000, power-law / Pareto distribution)
    normal_count = int(NUM_TRANSACTIONS * 0.95)
    normal_pool = all_ids[:4650]
    for _ in range(normal_count):
        sender, receiver = random.sample(normal_pool, 2)
        amt = float(np.clip(np.random.pareto(a=2.5) * 250 + 10, 10.0, 5000.0))
        ts = BASE_TIME + timedelta(minutes=random.randint(0, 60 * 24 * 14))
        tx_rows.append({
            "transaction_id": f"TX_{tx_counter:06d}",
            "sender_id": sender,
            "receiver_id": receiver,
            "amount": round(amt, 2),
            "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "label": "normal",
            "ring_id": "NONE",
        })
        tx_counter += 1

    # 2. 3% Fan-in smurfing = 1,500 txns (5 aggregators x 30 smurfs x 10 deposits = 1,500)
    # Amounts $8,500 - $9,900 inside a 48-hour window
    smurf_pool = all_ids[4650:4850]
    aggregators = random.sample(smurf_pool, 5)
    remaining_smurf_pool = [a for a in smurf_pool if a not in aggregators]

    smurf_ring_accounts = set(aggregators)
    for r_idx, agg in enumerate(aggregators):
        ring_name = f"SMURF_RING_{r_idx + 1}"
        smurfs = random.sample(remaining_smurf_pool, 30)
        smurf_ring_accounts.update(smurfs)
        ring_start = BASE_TIME + timedelta(days=r_idx * 2, hours=2)

        for smurf in smurfs:
            for _ in range(10):
                amt = round(random.uniform(8500.0, 9900.0), 2)
                ts = ring_start + timedelta(minutes=random.randint(0, 48 * 60))
                tx_rows.append({
                    "transaction_id": f"TX_{tx_counter:06d}",
                    "sender_id": smurf,
                    "receiver_id": agg,
                    "amount": amt,
                    "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "label": "smurf_ring",
                    "ring_id": ring_name,
                })
                tx_counter += 1

    # 3. 2% Circular layering = 1,000 txns (20 directed cycles of length 3-5, repeated rounds)
    # 88% - 95% retention per hop within 72 hours
    layer_pool = all_ids[4850:5000]
    layer_ring_accounts = set()
    used_layer_cursor = 0
    target_layer_txns = NUM_TRANSACTIONS - len(tx_rows)
    cycle_lengths = [random.randint(3, 5) for _ in range(20)]
    base_tx_per_cycle = target_layer_txns // 20

    for c_idx, c_len in enumerate(cycle_lengths):
        ring_name = f"LAYER_RING_{c_idx + 1}"
        cycle_nodes = layer_pool[used_layer_cursor:used_layer_cursor + c_len]
        if len(cycle_nodes) < c_len:
            cycle_nodes = random.sample(layer_pool, c_len)
        else:
            used_layer_cursor += c_len

        layer_ring_accounts.update(cycle_nodes)
        ring_start = BASE_TIME + timedelta(hours=c_idx * 12)

        tx_in_this_ring = (
            base_tx_per_cycle
            if c_idx < 19
            else (target_layer_txns - len([x for x in tx_rows if x["label"] == "layering_ring"]))
        )
        round_num = 0
        made_in_ring = 0

        while made_in_ring < tx_in_this_ring:
            curr_amt = round(random.uniform(12000.0, 45000.0), 2)
            round_start = ring_start + timedelta(hours=round_num * 6)
            for hop in range(c_len):
                if made_in_ring >= tx_in_this_ring:
                    break
                src = cycle_nodes[hop]
                dst = cycle_nodes[(hop + 1) % c_len]
                retention = random.uniform(0.88, 0.95)
                curr_amt = round(curr_amt * retention, 2)
                ts = round_start + timedelta(hours=hop * random.randint(2, 12))
                if (ts - round_start) > timedelta(hours=72):
                    ts = round_start + timedelta(hours=71)

                tx_rows.append({
                    "transaction_id": f"TX_{tx_counter:06d}",
                    "sender_id": src,
                    "receiver_id": dst,
                    "amount": curr_amt,
                    "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "label": "layering_ring",
                    "ring_id": ring_name,
                })
                tx_counter += 1
                made_in_ring += 1
            round_num += 1

    accounts_df.loc[accounts_df["account_id"].isin(smurf_ring_accounts), "ground_truth_label"] = "smurf_ring"
    accounts_df.loc[accounts_df["account_id"].isin(layer_ring_accounts), "ground_truth_label"] = "layering_ring"

    tx_df = pd.DataFrame(tx_rows).sample(frac=1.0, random_state=SEED).reset_index(drop=True)

    # Smaller subset (~1,500 rows) so Cytoscape renders smoothly during live demo
    smurf_demo_tx = tx_df[tx_df["ring_id"].isin(["SMURF_RING_1", "SMURF_RING_2"])]
    layer_demo_tx = tx_df[tx_df["ring_id"].isin(["LAYER_RING_1", "LAYER_RING_2", "LAYER_RING_3", "LAYER_RING_4"])]
    normal_demo_tx = tx_df[tx_df["label"] == "normal"].head(900)
    demo_df = pd.concat([smurf_demo_tx, layer_demo_tx, normal_demo_tx], ignore_index=True)
    demo_df = demo_df.sample(frac=1.0, random_state=SEED).reset_index(drop=True)

    return accounts_df, tx_df, demo_df


def main():
    os.makedirs("data", exist_ok=True)
    acc_df = generate_accounts(NUM_ACCOUNTS)
    acc_df, tx_df, demo_df = generate_transactions(acc_df)

    acc_path = os.path.join("data", "accounts.csv")
    tx_path = os.path.join("data", "transactions.csv")
    demo_path = os.path.join("data", "demo_transactions.csv")

    acc_df.to_csv(acc_path, index=False)
    tx_df.to_csv(tx_path, index=False)
    demo_df.to_csv(demo_path, index=False)

    print("=== ARGUS SYNTHETIC DATASET GENERATED ===")
    print(f"Total Accounts     : {len(acc_df)}")
    print(f"Total Transactions : {len(tx_df)}")
    print("Transaction Breakdown:")
    print(tx_df["label"].value_counts().to_dict())
    print(f"Demo CSV Rows      : {len(demo_df)} (saved to {demo_path})")


if __name__ == "__main__":
    main()