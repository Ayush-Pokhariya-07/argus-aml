# ARGUS — Graph-Native AML Intelligence Platform

**Hybrid C++20 Graph Topology & XGBoost Risk Scoring Engine**

> **Tech Stack:** C++20 · FastAPI · NetworkX · XGBoost · scikit-learn · Pandas · React 18 · TypeScript · Cytoscape.js

---

## Overview

**ARGUS** is a graph-native Anti-Money Laundering (AML) intelligence platform that combines a native **C++20 topological detection engine** with **NetworkX centrality features**, a trained **XGBoost risk scorer**, and an interactive **React + Cytoscape.js investigation dashboard**.

### End-to-End Hybrid Pipeline (Phase I)

1. **C++20 Graph Topology Engine (`cpp_engine/engine.cpp` -> `cpp_engine/argus_engine.exe`)**
   - Invoked from FastAPI via `subprocess.run` on uploaded CSVs (with a safe Python fallback if the binary is unavailable).
   - **Bounded Cycle DFS (Length 3–6):** Detects simple directed circular layering chains while pruning hops with `time_diff < 0`, `time_diff > 72 * 3600` seconds, or value-retention ratio `(amount_out / amount_in) < 0.80`.
   - **48-Hour Smurf Funnel Detection (`detect_smurf_funnels`):** Flags receiver hubs collecting transfers from `>= 10` distinct senders with structured amounts in `$8,500.0–$9,900.0` inside any 48-hour sliding window.
   - Outputs `cycle_accounts`, `smurf_accounts`, `cycles_found`, and `latency_ms` (`std::chrono::high_resolution_clock`).
2. **Ring Merging & Deduplication (`backend/main.py`)**
   - Groups C++ `cycle_accounts` into connected components on the transaction graph to surface distinct layering rings (`cycle`), and expands each C++ smurf hub with its incoming `$8,500–$9,900` senders into `smurfing` rings, deduplicating against legacy detectors (`cycle_detector.py`, `smurf_detector.py`, `shell_detector.py`).
3. **Topological Feature Extraction & XGBoost Risk Scoring (`ml/features.py`, `ml/risk_scorer.py`)**
   - Extracts 10 structural, flow, temporal, and topological features (`in_degree`, `out_degree`, `in_out_ratio`, `avg_in_amount`, `max_in_amount`, `tx_velocity_24h`, `pagerank`, `betweenness_centrality`, `cycle_flag`, `smurf_flag`), injecting C++ `cycle_accounts` and `smurf_accounts` directly.
   - Scores every account `0–100` with `ml/xgb_model.json` via `predict_risk_score()` (flagging alerts at `>= 75.0`, with safe fallback to legacy rule-based scoring) and updates ring `risk_score` values (`max` for `cycle`, `mean` for `smurfing`/other).
4. **Interactive React + Cytoscape.js Analyst Workbench (`frontend/`)**
   - Displays summary metrics including live **C++20 Engine Latency** (`cpp_engine.latency_ms` in `ms`), color-coded risk badges (**red** for `> 80`, **amber** for `50–80`, **green** for `< 50`), and interactive subgraph isolation.
   - Supports a full **Freeze Entire Ring** / **🔓 Unfreeze Ring** analyst workflow backed by `POST /api/v1/accounts/freeze`, `POST /api/v1/accounts/unfreeze`, and `GET /api/v1/accounts/frozen`, updating `.frozen-node` dark/slate borders, `'🔒 '` node label prefixes in Cytoscape, and live frozen count badges across the UI.

### Architecture Diagram

```mermaid
flowchart TD
    User(["👤 AML Analyst"])
    Upload["📁 CSV Upload\n(React + Vite Frontend)"]
    API["⚡ FastAPI Backend\nPOST /analyze · POST /graph-data"]
    Validator["🔍 CSV Validator\nSchema · Types · Timestamps"]
    Cpp["⚙️ C++20 Engine\ncpp_engine/argus_engine.exe\nBounded DFS 3-6 · 48h Smurf Funnel"]
    Legacy["🕸️ NetworkX TransactionGraph\n+ Legacy Ring Consolidation"]
    MLFeat["📊 ml/features.py\nPageRank · Betweenness · 24h Velocity\n+ C++ Cycle/Smurf Flags"]
    XGB["🤖 ml/risk_scorer.py\nXGBClassifier (ml/xgb_model.json)\n0-100 Score · Alerts >= 75"]
    State["🧠 In-Memory State\nLATEST_ALERTS · FROZEN_ACCOUNTS"]
    UI["🌐 React + Cytoscape.js Dashboard\nSummaryCards · GraphView · RingTable\nFreeze / Unfreeze Ring Workflow"]

    User --> Upload
    Upload -->|"multipart/form-data"| API
    API --> Validator
    Validator --> Cpp
    Validator --> Legacy
    Cpp -->|"cycle_accounts · smurf_accounts · latency_ms"| Legacy
    Cpp -->|"cycle/smurf flags"| MLFeat
    Legacy --> MLFeat
    MLFeat --> XGB
    XGB --> State
    State -->|"JSON + Cytoscape elements"| UI
    UI -->|"POST freeze / unfreeze"| State

    style Cpp fill:#1e3a5f,stroke:#3b82f6,color:#fff
    style XGB fill:#2a2a3a,stroke:#a78bfa,color:#fff
    style UI fill:#1a3a2a,stroke:#22c55e,color:#fff
```

### Phase-II Roadmap

- **Persistent Graph Store (Neo4j + GDS):** Replace ephemeral in-memory `FROZEN_ACCOUNTS` / `LATEST_ALERTS` and single-session graphs with persistent Neo4j storage and Neo4j Graph Data Science (GDS) community/embedding pipelines.
- **In-Process `pybind11` Bindings:** Replace temporary-file `subprocess.run` invocation of `argus_engine.exe` with native `pybind11` C++20 bindings for zero-copy DataFrame/edge-list ingestion directly inside the FastAPI worker.

---

## Directory Structure

```text
argus-aml/
├── backend/
│   ├── main.py                      # FastAPI app (/analyze, /graph-data, /api/v1/*)
│   ├── requirements.txt             # Core FastAPI / Pandas / NetworkX dependencies
│   ├── graph/
│   │   └── builder.py               # TransactionGraph (NetworkX DiGraph + lookups)
│   ├── detection/
│   │   ├── cycle_detector.py        # Legacy DFS cycle detector
│   │   ├── smurf_detector.py        # Legacy sliding-window smurfing detector
│   │   └── shell_detector.py        # Layered shell chain detector
│   ├── scoring/
│   │   ├── feature_extractor.py     # Legacy rule-engine feature extractor
│   │   └── risk_scorer.py           # Legacy rule-based fallback scorer
│   └── utils/
│       ├── validator.py             # CSV schema validation & type casting
│       ├── aggregator.py            # Ring aggregation & primary ring mapping
│       └── ring_consolidator.py     # Multi-phase community ring consolidation
├── cpp_engine/
│   ├── engine.cpp                   # C++20 bounded DFS & 48h smurf funnel engine
│   └── argus_engine.exe             # Compiled native binary invoked by FastAPI
├── data/
│   ├── generate_argus_data.py       # Synthetic 50k txn + demo dataset generator
│   ├── accounts.csv                 # Generated synthetic account metadata (5,000 rows)
│   ├── transactions.csv             # Full synthetic transaction benchmark (50,000 rows)
│   └── demo_transactions.csv        # Demo subset (1,700 rows: 4 layering + 2 smurf rings)
├── ml/
│   ├── features.py                  # Topological & behavioral feature engineering
│   ├── risk_scorer.py               # XGBoost training & predict_risk_score()
│   └── xgb_model.json               # Pre-trained XGBClassifier model artifact
├── frontend/
│   ├── index.html                   # App metadata & browser title
│   ├── package.json                 # React, Vite, Tailwind, Cytoscape.js deps
│   ├── vite.config.ts               # Vite dev server config (port 8080)
│   └── src/
│       ├── App.tsx                  # Root router & providers
│       ├── pages/
│       │   └── Index.tsx            # Upload flow, state management & freeze/unfreeze handlers
│       ├── lib/
│       │   └── risk.ts              # Shared >80 red / 50-80 amber / <50 green badge helpers
│       └── components/
│           ├── HeaderBar.tsx        # App bar, API status, JSON export & live frozen count
│           ├── SummaryCards.tsx     # Summary KPIs including live C++20 Engine Latency
│           ├── GraphView.tsx        # Cytoscape.js canvas, subgraph header & freeze toggle
│           ├── RingSidebar.tsx      # Selectable fraud rings & risk legend
│           ├── RingTable.tsx        # Expandable ring table with Freeze/Unfreeze Ring
│           ├── SuspiciousAccounts.tsx # Searchable/sortable flagged accounts table
│           ├── AccountTooltip.tsx   # Node inspection card with frozen indicator
│           └── Upload.tsx           # Drag-and-drop CSV upload
├── argus_report.py                  # CLI analysis report formatter
├── generate_sample.py               # Small 500-row sample CSV generator
├── parse_result.py                  # Stdin JSON summary printer
├── sample_transactions.csv          # Small sample transaction CSV
├── render.yaml                      # Render deployment blueprint
├── vercel.json                      # Vercel frontend deployment config
└── README.md
```

---

## Local Setup & Run Commands

### Prerequisites

- **C++ Compiler:** `g++` with C++20 support (or MinGW `g++` on Windows)
- **Python:** 3.11+ (project `.python-version` / tested on Python 3.12–3.13)
- **Node.js:** 18+

### 1. Compile the C++20 Engine

```bash
# From project root (standard C++20 toolchain)
g++ -O3 -std=c++20 cpp_engine/engine.cpp -o cpp_engine/argus_engine.exe
```

> **Note:** On legacy MinGW GCC 6.x on Windows where `-std=c++20` is unavailable, `cpp_engine/engine.cpp` also compiles cleanly with `g++ -O3 -std=c++14 -Wall -Wextra cpp_engine/engine.cpp -o cpp_engine/argus_engine.exe`.

### 2. Install Backend & ML Dependencies

```bash
# From project root
pip install -r backend/requirements.txt xgboost scikit-learn faker
```

### 3. Generate Synthetic Data & Train the XGBoost Model

```bash
# From project root: generates data/accounts.csv, data/transactions.csv, data/demo_transactions.csv
python data/generate_argus_data.py

# Trains XGBClassifier and saves ml/xgb_model.json
python -m ml.risk_scorer
```

### 4. Start the FastAPI Backend

```bash
cd backend
uvicorn main:app --reload --port 8000
```

- API base URL: `http://localhost:8000`
- Interactive Swagger docs: `http://localhost:8000/docs`

### 5. Start the Frontend Dashboard

```bash
cd frontend
npm install
npm run dev
```

- Frontend URL (Vite `vite.config.ts`): `http://localhost:8080`
- Set `VITE_API_URL=http://localhost:8000` (default fallback in `frontend/src/pages/Index.tsx`).
- Upload `data/demo_transactions.csv` in the UI to inspect all 6 fraud rings, XGBoost risk scores, C++20 latency telemetry, and interactive ring freezing/unfreezing.

---

## API Endpoints

| Method | Path | Request / Input | Response Keys | Description |
|--------|------|-----------------|---------------|-------------|
| `GET` | `/health` | — | `status` | Liveness check (`{"status": "ok"}`) |
| `POST` | `/analyze` | `multipart/form-data` (`file`: `.csv`) | `accounts`, `suspicious_accounts`, `fraud_rings`, `summary` (incl. `cpp_engine`) | Runs C++20 engine + legacy consolidation + XGBoost scoring |
| `POST` | `/graph-data` | `multipart/form-data` (`file`: `.csv`) | `elements`, `accounts`, `suspicious_accounts`, `fraud_rings`, `summary` (incl. `cpp_engine`) | Full analysis plus Cytoscape-compatible graph nodes & edges |
| `GET` | `/api/v1/alerts` | — | `alerts` (`account_id`, `risk_score`, `ring_id`, `patterns`, `frozen`), `count` | Ranked high-risk alerts (`risk_score >= 75`) sorted descending |
| `POST` | `/api/v1/accounts/freeze` | JSON `{"account_ids": ["..."]}` | `frozen_count`, `frozen_accounts` | Adds stripped IDs to in-memory `FROZEN_ACCOUNTS` set |
| `POST` | `/api/v1/accounts/unfreeze` | JSON `{"account_ids": ["..."]}` | `frozen_count`, `frozen_accounts` | Removes stripped IDs from `FROZEN_ACCOUNTS` |
| `GET` | `/api/v1/accounts/frozen` | — | `frozen_count`, `frozen_accounts` | Returns the current sorted list of frozen account IDs |

---

## Verified Phase-I Benchmarks

| Benchmark / Dataset | Scale | Observed Result |
|---------------------|-------|-----------------|
| **Full Benchmark (`data/transactions.csv`)** | 50,000 transactions (5,000 accounts) | C++20 engine scanned in **~242–252 ms** (`242.477 ms` observed), detecting **31 cycles** and **5 smurfing funnel hubs** |
| **Demo Dataset (`data/demo_transactions.csv`)** | 1,700 transactions (1,573 accounts) | Surfacing **6/6 ground-truth fraud rings** (**4** layering `cycle` rings + **2** `smurfing` rings), **74** suspicious accounts flagged (`72` alerts `>= 75`), C++20 latency **~6–11 ms** (`6.387 ms` standalone, `8.043 ms` via FastAPI subprocess) |

---

## Platform

ARGUS — Graph-Native AML Intelligence Platform · Hybrid C++20 Graph Topology & XGBoost Risk Scoring Engine
