# RCA Engine

Evidence-first log investigation with a React/TypeScript console and a Python engine, hosted by Streamlit.

[Live app](https://agentic-rca-rtaycfsfedaxlcrpvkvv9z.streamlit.app/)

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The compiled React component is included in `frontend/dist`; Node is needed only when changing the frontend. To rebuild it:

```bash
cd frontend
npm ci
npm run build
```

## Investigate

Select log sources and enter a question, or click **Run scenario** to select bundled sample logs automatically. Scenarios wait for background indexing and then execute. **Use sample logs** recovers an empty selection. Prepared scenarios never include uploaded files implicitly.

DuckDB stores canonical log events. Drain3 mines templates, deterministic rules compare possible triggers, and evidence remains traceable to source lines. A ranking is a hypothesis, not proof of causation. Ambiguous candidates and unknown severity can yield an explicit abstention. Optional ChromaDB semantic retrieval and model-assisted interpretation can be enabled in the console. AI analysis sends selected evidence to the configured provider and is opt-in.

## Storage and jobs

Uploads are private to the session. A bounded local worker pool builds disk-backed DuckDB corpora and atomically publishes completed artifacts. Set `RCA_WORKSPACE_DIR` to a private durable volume on self-hosted infrastructure. Default: `.rca-workspaces`.

This repository does not currently connect to Supabase or Postgres. Streamlit-host-local files are not a substitute for a managed storage service or backup. Authenticated cross-session workspace recovery and restart-safe distributed workers require an additional backend integration.

See [background ingestion](docs/BACKGROUND-INGESTION.md), [deployment status](docs/PRODUCTION-STATUS.md), and [React console](docs/REACT-CONSOLE.md).

## Streamlit Cloud

Use repository `DarshaK1Just/agentic-rca`, branch `main`, entry point **`streamlit_app.py`**. The committed frontend assets are served by Python; no separate Node server is needed. Model credentials belong in the app's Secrets settings, never in Git. Use `.streamlit/secrets.toml.example` for configuration names. No key is required for deterministic investigations.

`RCA_LEGACY_UI=1` enables the previous Streamlit interface as a rollback option. The existing entry point remains unchanged.

## Verify

```bash
PYTHONPATH=src pytest -q
cd frontend
npm run build
# With the local Streamlit app running on port 8503:
npm run test:e2e
```

Browser tests use Chrome at `/usr/bin/google-chrome`; set `CHROME_BIN` for another installation.

Measured throughput and real-dataset coverage are documented in [benchmarks](benchmarks/DATASETS.md). Synthetic and real, raw and structured, storage and RCA accuracy tests are reported separately. No sub-millisecond end-to-end latency or perfect diagnosis is claimed.

[Architecture](ARCHITECTURE.md) and [design](DESIGN.md) retain the original prototype context; current implementation takes precedence where behavior differs.
