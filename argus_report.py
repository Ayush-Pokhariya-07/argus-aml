"""
ARGUS — AML Detection Report Generator
Run: python3 rift_report.py
"""
import json, statistics, textwrap, sys
from collections import Counter
from datetime import datetime

src = sys.argv[1] if len(sys.argv) > 1 else "/tmp/argus_result.json"
with open(src) as f:
    d = json.load(f)

s   = d["summary"]
rings = d["fraud_rings"]
accts = d["suspicious_accounts"]

DIVIDER = "=" * 72
DIV2    = "-" * 72

# ── helpers ──────────────────────────────────────────────────────────────

def bar(score, width=30):
    filled = int(round(score / 100 * width))
    return "[" + "█" * filled + "░" * (width - filled) + f"] {score:5.1f}"

def risk_label(score):
    if score >= 80: return "CRITICAL"
    if score >= 60: return "HIGH    "
    if score >= 40: return "MEDIUM  "
    if score >= 20: return "LOW     "
    return "MINIMAL "

def risk_color_label(score):
    if score >= 80: return "🔴 CRITICAL"
    if score >= 60: return "🟠 HIGH"
    if score >= 40: return "🟡 MEDIUM"
    if score >= 20: return "🔵 LOW"
    return "⚪ MINIMAL"

# ── HEADER ────────────────────────────────────────────────────────────────

print(DIVIDER)
print("   ARGUS — GRAPH-NATIVE AML INTELLIGENCE  |  ANALYSIS REPORT")
print(f"   Generated : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print(f"   Dataset   : {src}")
print(DIVIDER)

# ── 1. EXECUTIVE SUMMARY ────────────────────────────────────────────────

print("\n▶  1. EXECUTIVE SUMMARY\n" + DIV2)
print(f"   Total accounts analysed   : {s['total_accounts_analyzed']}")
print(f"   Suspicious accounts       : {s['suspicious_accounts_flagged']}  "
      f"({s['suspicious_accounts_flagged']/s['total_accounts_analyzed']*100:.1f}% of total)")
print(f"   Fraud rings detected      : {s['fraud_rings_detected']}")
print(f"   Processing time           : {s['processing_time_seconds']} s")

scores_all = [a["suspicion_score"] for a in accts]
if scores_all:
    tiers = {"CRITICAL(≥80)": 0, "HIGH(60-79)": 0, "MEDIUM(40-59)": 0, "LOW(20-39)": 0}
    for sc in scores_all:
        if sc >= 80:   tiers["CRITICAL(≥80)"] += 1
        elif sc >= 60: tiers["HIGH(60-79)"]   += 1
        elif sc >= 40: tiers["MEDIUM(40-59)"] += 1
        else:          tiers["LOW(20-39)"]    += 1
    print(f"\n   Score Distribution  —  min={min(scores_all):.0f}  max={max(scores_all):.0f}"
          f"  mean={statistics.mean(scores_all):.1f}  median={statistics.median(scores_all):.1f}")
    for tier, cnt in tiers.items():
        pct = cnt/len(scores_all)*100 if scores_all else 0
        print(f"     {tier:20s}  {cnt:3d} accounts  ({pct:.0f}%)")

# ── 2. PATTERN BREAKDOWN ────────────────────────────────────────────────

print("\n▶  2. PATTERN TYPE BREAKDOWN\n" + DIV2)
type_counts = Counter(r["pattern_type"] for r in rings)
for pt, cnt in sorted(type_counts.items(), key=lambda x: -x[1]):
    ring_scores = [r["risk_score"] for r in rings if r["pattern_type"] == pt]
    print(f"   {pt:35s}  {cnt:3d} ring(s)  avg_score={statistics.mean(ring_scores):.1f}")

# ── 3. FRAUD RINGS (all) ────────────────────────────────────────────────

print(f"\n▶  3. FRAUD RINGS  ({len(rings)} total)\n" + DIV2)
for r in rings:
    members_str = ", ".join(r["member_accounts"])
    wrapped = textwrap.fill(members_str, width=60,
                            initial_indent="        ",
                            subsequent_indent="        ")
    print(f"   {r['ring_id']}  |  {r['pattern_type']:30s}  |  score={r['risk_score']:5.1f}")
    print(f"   Members ({len(r['member_accounts'])}):")
    print(wrapped)
    print()

# ── 4. SUSPICIOUS ACCOUNTS  (all, sorted desc) ─────────────────────────

print(f"\n▶  4. SUSPICIOUS ACCOUNTS  ({len(accts)} total)\n" + DIV2)
print(f"   {'Account':15s}  {'Risk':10s}  {'Score':>5s}   Detected Patterns")
print("   " + "-" * 66)
for a in accts:
    pats = ", ".join(a["detected_patterns"]) if a["detected_patterns"] else "—"
    print(f"   {a['account_id']:15s}  {risk_label(a['suspicion_score'])}  "
          f"{a['suspicion_score']:5.1f}   {pats}")

# ── 5. TOP 10 HIGH-RISK ACCOUNTS (detailed) ────────────────────────────

print(f"\n▶  5. TOP 10 HIGH-RISK ACCOUNTS  (detailed)\n" + DIV2)
for i, a in enumerate(accts[:10], 1):
    print(f"   #{i:02d}  {a['account_id']}   {risk_color_label(a['suspicion_score'])}")
    print(f"        Score      : {bar(a['suspicion_score'])}")
    print(f"        Ring       : {a.get('ring_id', 'N/A')}")
    pats = a["detected_patterns"]
    print(f"        Patterns   : {len(pats)}")
    for p in pats:
        print(f"                     › {p}")
    print()

# ── 6. RISK SCORE HISTOGRAM ────────────────────────────────────────────

print(f"\n▶  6. SCORE HISTOGRAM  (all {len(accts)} suspicious accounts)\n" + DIV2)
buckets = [0]*10
for sc in scores_all:
    idx = min(9, int(sc // 10))
    buckets[idx] += 1
for i, cnt in enumerate(buckets):
    label = f"  {i*10:3d}-{i*10+9:3d}"
    bar_str = "█" * cnt
    print(f"   {label}  {bar_str:30s} {cnt}")

# ── 7. NETWORK CONNECTIVITY INSIGHT ────────────────────────────────────

print(f"\n▶  7. NETWORK CONNECTIVITY INSIGHT\n" + DIV2)
account_ring_count = Counter()
for r in rings:
    for m in r["member_accounts"]:
        account_ring_count[m] += 1
multi_ring = [(acc, cnt) for acc, cnt in account_ring_count.items() if cnt > 1]
multi_ring.sort(key=lambda x: -x[1])
print(f"   Accounts appearing in multiple rings: {len(multi_ring)}")
print(f"   (High: more rings = more central to laundering network)\n")
for acc, cnt in multi_ring[:10]:
    score_entry = next((a for a in accts if a["account_id"] == acc), None)
    sc = score_entry["suspicion_score"] if score_entry else 0
    print(f"   {acc:15s}  in {cnt:2d} ring(s)  suspicion_score={sc:.1f}")

print("\n" + DIVIDER)
print("   END OF REPORT")
print(DIVIDER)
