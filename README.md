# RCA Engine

**Follow the evidence from a noisy log stream to a defensible incident hypothesis.**

RCA Engine is an investigation workspace for engineers debugging interleaved, multi-tenant logs. It combines deterministic parsing, template mining, tenant-scoped retrieval, and competing-hypothesis ranking with a React console. Optional model-assisted interpretation helps explain the retrieved evidence; the engine also runs without an API key.

[Open the live console](https://agentic-rca-rtaycfsfedaxlcrpvkvv9z.streamlit.app/) · [Architecture](#architecture) · [Quick start](#quick-start) · [Benchmarks](#measured-performance) · [Deployment](#deployment)

![RCA Engine investigation console showing an observed event sequence and its source evidence](artifacts/visual/after-trace-desktop.png)

> A candidate is a hypothesis to investigate. Event ordering, a matching failure signature, and a valid source reference do not independently prove causation.

## What you can do

- **Investigate a specific tenant and time.** Ask a question in plain English, then inspect the actual analysis scope alongside the result.
- **Separate repeated patterns from rare events.** Drain3 template mining and DuckDB queries reduce the evidence set before optional model interpretation.
- **Compare explanations.** Candidate rankings expose supporting rules, temporal contradictions, missing evidence, and checks that could disconfirm an explanation.
- **Inspect original evidence.** Select a trace node to open its matching event, source line, component, timestamp, and available stack trace.
- **Review and export.** Add human review flags, notes, and a verification checklist; export the investigation and annotations as JSON.
- **Explore tenant activity.** View actual indexed event/error counts and a timestamp distribution of the retrieved evidence sample.
- **Index in the background.** A bounded worker pool builds disk-backed corpora while the console remains available for navigation.

The engine can abstain when competing candidates are similarly supported or the available severity information cannot support failure classification. Ranking points are uncalibrated heuristics, not confidence probabilities.

## Quick start

### Requirements

- Python **3.10+**, as declared in the project metadata.
- Node.js **22** for frontend development or the supplied container build. Node is not needed to serve the committed frontend assets.
- A model-provider key only if you want AI-assisted interpretation.

```bash
git clone https://github.com/DarshaK1Just/agentic-rca.git
cd agentic-rca

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e . --no-deps

streamlit run streamlit_app.py
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1` instead.

Open the URL printed by Streamlit. The React production bundle is already included in `frontend/dist`, so the default startup does not require a frontend build or a separate Node server.

**Dependency note:** the current requirements also install the optional semantic stack, including ChromaDB and sentence-transformers. Installation and model downloads can be substantial. The semantic index is disabled by default; the current hypothesis-ranking path uses structural queries and does not require embeddings.

### Run your first investigation

1. Click **Run scenario** on a prepared investigation. The server selects the bundled sample logs, waits for background ingestion, and executes the question.
2. Open **Event trace** to inspect the observed sequence, evidence, interpretation, and candidate explanations.
3. Select an event to inspect its source detail. Review competing explanations and missing telemetry before deciding what to do.
4. Add a review flag or note, then use **Export trace** to download the result as JSON.

For your own data, upload `.log` or `.txt` files, select the intended corpus, and enter an incident question. The interface accepts up to **200 MB per file** and the backend accepts up to **10 files per upload action**. These are interface limits, not guarantees of throughput or deployment capacity.

**Nothing selected?** Click **Use sample logs**, or run a prepared scenario directly. Prepared scenarios select bundled logs only; they do not implicitly include uploaded files. Changing the selected corpus cancels a queued investigation.

## Included scenarios

| Scenario | Investigation question | What to inspect |
| --- | --- | --- |
| Trigger extraction | What caused the 503 errors for TENANT-X around 12:03? | Connection acquisition timeout, surrounding resource pressure, breaker transition, and later errors. |
| Noise demultiplexing | What failures affected TENANT-Z during the authentication spike? | A rare tenant-specific timeout amid another tenant's high-volume activity. |
| Tenant triage | Which tenant needs investigation when no tenant is named? | The heuristic tenant selection and its supporting evidence. |
| Noise versus fault | What does TENANT-Y's high error volume actually show? | Whether repetitive rejection traffic supports a system-failure hypothesis. |

The bundled scenarios exercise known fixtures. Success on them is not a measurement of accuracy on unfamiliar production incidents.

## Architecture

```text
React / TypeScript console
        │  Session actions and result payloads
        ▼
Streamlit Python host
        │
        ├── Private temporary uploads
        ├── Bounded background ingestion workers
        │       └── Parser → Drain3 → batched load → atomic corpus publication
        └── Read-only DuckDB corpus connection
                └── Scoped retrieval → candidate comparison → bounded evidence
                        ├── Deterministic investigation report
                        └── Optional model-assisted interpretation
```

| Layer | Implementation | Responsibility |
| --- | --- | --- |
| Console | React, TypeScript, Vite | Investigation input, trace/evidence views, charts, review annotations, exports. |
| Application host | Streamlit custom component | Server-side actions, session state, upload validation, ingestion status, history. |
| Ingestion | Streaming reader, parsers, Drain3 | Logical records, stack traces, field extraction, shared corpus template mining, bounded batches. |
| Structural storage | DuckDB | Canonical events, tenant/time filtering, template counts, evidence retrieval. |
| Background work | Local bounded thread pool | Deduplicated corpus builds, retries, source snapshots, atomic artifact publication. |
| Investigation | Rule-based ranking and LangGraph orchestration, with a linear fallback | Retrieval planning, competing hypotheses, contradictions, and abstention. |
| Optional semantics | ChromaDB and sentence-transformers | Local template embeddings and semantic indexing. |
| Optional language model | Gemini, OpenRouter, or Ollama configuration | Retrieval planning and interpretation when AI analysis is enabled. |

### Scope and evidence boundaries

- A supported clock-time hint resolves to a disclosed **±15-minute window** when the date is explicit or unambiguous in the selected logs. Ambiguous dates, invalid times, and unsupported multi-time ranges stop the investigation instead of silently searching another window.
- With no clock-time hint, retrieval may search the available corpus timeline. Inspect the displayed scope.
- Timestamps are presented as recorded. A missing timezone is not inferred by the console.
- The evidence set is bounded. Displayed events are a sample, not a complete incident timeline or an impact estimate.
- Candidate comparison uses severity, rule signatures, stack traces, and temporal relationships. It does not establish a dependency mechanism or rule out an unobserved cause.
- Citation checks establish that referenced event IDs exist in the retrieved set. They do not establish that every claim is supported by its citation.
- When all records have unknown `RAW` severity, the engine explicitly declines to draw a root-cause conclusion.

## Configuration

For local development, copy `.env.example` to `.env` and fill only the settings you need. Keep credentials out of Git. For Streamlit Cloud, use the app's Secrets settings and the names shown in [the example secrets file](.streamlit/secrets.toml.example).

| Setting | Purpose |
| --- | --- |
| `RCA_LLM_PROVIDER` | Select `gemini`, `openrouter`, or `ollama`. This selects one provider; it does not configure automatic provider failover. |
| `GOOGLE_API_KEY`, `RCA_GEMINI_MODEL` | Gemini credentials and model selection. |
| `RCA_GEMINI_BASE_URL` | Optional OpenAI-compatible Gemini endpoint. |
| `OPENROUTER_API_KEY`, `RCA_OPENROUTER_MODEL` | OpenRouter credentials and model selection. |
| `RCA_OLLAMA_BASE_URL`, `RCA_OLLAMA_MODEL` | Ollama endpoint and model selection. |
| `RCA_EMBED_MODEL` | Local embedding model used by the optional semantic index. |
| `RCA_WORKSPACE_DIR` | Root directory for private disk-backed corpus artifacts. Defaults to `.rca-workspaces`. |
| `RCA_LEGACY_UI=1` | Use the previous native Streamlit interface as a rollback option. |

**AI analysis is opt-in in the web console.** Enabling it sends the question and selected evidence/analysis context to the configured provider. Use data you are authorized to share. Disabling AI analysis prevents model calls in the investigation path. Local Ollama use still requires a running, reachable model server.

## Command-line use

The editable package installation in the quick start enables the `rca` command:

```bash
rca profile data/production_incident_01.log

rca investigate data/production_incident_01.log \
  --query "What caused the 503 errors for TENANT-X around 12:03?"
```

`profile` is deterministic. CLI `investigate` uses the configured model provider when available; without a configured provider, it uses the deterministic path. The console's AI checkbox does not control separate CLI processes.

For existing environments without an editable installation, use `PYTHONPATH=src python -m rca.cli` in place of `rca`.

## Storage, isolation, and retention

Ingestion uses corpus-wide event IDs and shared template mining across files. A content fingerprint identifies each corpus revision. Completed builds publish a DuckDB file and metadata atomically; a fresh read-only connection serves investigations after the worker closes its write connection. Reusing a completed artifact does not append the input again.

Every browser session receives a private workspace. Browser actions resolve opaque file IDs against that session's catalog rather than accepting arbitrary server paths. Temporary upload files and data-bearing engines are not shared through a global session cache.

**Temporary uploads do not mean temporary canonical data.** Raw upload cleanup is best effort; the published database retains event content until an operator removes it. Review flags and investigation history are session state, not a durable collaborative case-management system. Export annotations if you need to retain them.

The current implementation has no Supabase/Postgres connection, managed object storage, account-to-workspace ownership mapping, or authenticated cross-session recovery. Local persistence is not a backup service. See [background ingestion and storage](docs/BACKGROUND-INGESTION.md) for the precise boundaries.

## Measured performance

Recorded local measurements use different workloads and must be interpreted separately:

| Workload | Records | Observed result | What it measures |
| --- | ---: | --- | --- |
| Real Thunderbird records adapted to canonical JSON | 2,854,219 | 114.09 s ingestion; approximately 25,016 records/s | Parsing, Drain3 mining, batched loading, and index creation for one adapted real shard. |
| Real prestructured Thunderbird records | 25,687,971 | 62.12 s canonical import | Direct SQL import; bypasses the raw parser and Drain3. |
| Bounded event query on that real structured corpus | 25,687,971 in storage | 343.50 ms | One bounded query, not end-to-end investigation latency or a production percentile. |
| Repetitive synthetic SQL records | 70,000,000 | 3.35 ms median scoped rare-event query across five samples | An easy, compressible storage workload with favorable pruning. |

The real mirror lacks a severity field. Its anomaly targets were excluded from diagnostic inputs and `RAW` severity was retained. These runs therefore measure ingestion/storage, **not root-cause accuracy**. The recorded raw-corpus run exposed a misleading no-errors response; the current engine now explicitly abstains on all-RAW inputs.

The synthetic result does not demonstrate raw-text ingestion at 70 million records, generalize to arbitrary distributions, or establish sub-millisecond end-to-end latency. No calibrated production RCA accuracy or “50×” capability improvement has been measured.

For reproducible scripts, dataset attribution, checksums, workload details, and remaining constraints, see:

- [Benchmark methodology and datasets](benchmarks/DATASETS.md)
- [Real text-ingestion results](artifacts/real-corpus-results.json)
- [Real structured-corpus results](artifacts/real-columnar-results.json)
- [Synthetic storage results](artifacts/scale-results.json)
- [Real-data provenance manifest](artifacts/real-data-manifest.json)

## Development and verification

```bash
# Python tests
python -m pip install pytest
PYTHONPATH=src pytest -q

# Frontend type check and production bundle
cd frontend
npm ci
npm run build
```

To run the browser tests, start the actual application on port `8503` from the repository root:

```bash
streamlit run streamlit_app.py --server.port 8503 --server.headless true
```

Then, in another terminal:

```bash
cd frontend
npm run test:e2e
```

Browser tests use Chrome at `/usr/bin/google-chrome` by default. Set `CHROME_BIN` to your browser executable when needed.

Release verification for code commit `12d77e3` recorded **66 Python tests and nine browser tests passing**, plus a successful frontend production build. Coverage includes all four scenarios, recovery from an empty corpus, evidence export, upload isolation, review-state behavior, and keyboard/responsive interactions. These checks do not constitute a full accessibility audit or a production load/accuracy evaluation.

### Repository map

```text
streamlit_app.py          Main application entry point
app.py                   Compatibility entry point
frontend/src/            React console, analytics, and human review UI
frontend/dist/           Committed production assets served by Streamlit
src/rca/react_app.py      Component bridge and server-side session actions
src/rca/ingestion_jobs.py Background jobs and persistent corpus artifacts
src/rca/ingest/           Readers, format parsers, normalization, template mining
src/rca/store/            DuckDB storage and optional vector index
src/rca/agent/            Retrieval tools, orchestration, provider configuration
src/rca/synth/            Hypothesis comparison, reporting, reference checks
data/                    Bundled demonstration logs
tests/                   Python regression tests
frontend/tests/          Browser regression tests
benchmarks/              Public-data and synthetic benchmark runners
docs/                    Deployment, storage, and frontend notes
```

## Deployment

### Streamlit Community Cloud

Use repository **`DarshaK1Just/agentic-rca`**, branch **`main`**, and entry point **`streamlit_app.py`**. The compiled frontend is committed, so Cloud does not need a separate Node server or a frontend build step. Compatibility entry points remain available for existing deployments.

Store provider credentials in the deployment's Secrets settings. Deterministic investigations need no API key. Verify a scenario after updating the app, including its source evidence and ingestion status.

Host-local DuckDB files are not managed durable storage. Do not treat the public demo as an authenticated customer-data service or assume files survive infrastructure replacement.

### Container staging

A multi-stage [Dockerfile](Dockerfile) builds the console and runs Streamlit as a non-root user. [Compose](compose.yaml) binds the service to `127.0.0.1:8501` and mounts a named corpus volume at `/var/lib/rca`.

The Compose configuration has been validated; a container image build has not been verified. Authentication, TLS ingress, backups, retention, and restart-safe job ownership must be configured for the chosen infrastructure before production use.

### Production boundary

The current application is a working investigation pilot with local persistence. Production work remains for:

- Authenticated workspace ownership and durable cross-session recovery.
- Managed object storage, streaming large-file uploads, quotas, retention, and off-host backups.
- A durable job queue with restart recovery and cancellation.
- Operational monitoring, concurrency/load testing, and deployment-specific resource limits.
- Held-out, labeled incident evaluation and corroborating metrics, traces, and deployment context.

Model weights have not been trained by this project. Better prompting and heuristic ranking should be evaluated against labeled incidents before being treated as diagnostic improvements. Mitigation content is for human review; the application does not execute remediation.

## Further reading and attribution

- [Background ingestion and storage](docs/BACKGROUND-INGESTION.md)
- [React console implementation](docs/REACT-CONSOLE.md)
- [Production status](docs/PRODUCTION-STATUS.md)
- [Hypothesis comparison screenshot](artifacts/visual/hypothesis-review.png)
- [Tenant-count visualization](artifacts/visual/tenant-chart.png)
- [Loghub public log datasets](https://github.com/logpai/loghub) and the [Thunderbird mirror](https://huggingface.co/datasets/logfit-project/Thunderbird)

The original [architecture](ARCHITECTURE.md) and [design](DESIGN.md) documents describe earlier prototype decisions. Current code and the operational notes above take precedence where behavior differs.

No project-wide license file is currently included. Public benchmark datasets remain subject to their respective source terms and attribution requirements.
