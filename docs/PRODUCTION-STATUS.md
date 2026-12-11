# Deployment status

Implemented local foundation: React console hosted by Streamlit, session-isolated uploads, bounded background workers, reusable disk-backed canonical corpora, read-only query handles, competing hypotheses with abstention, review flags, trace export and measured charts. Prompt discipline compares alternatives and requests disconfirming evidence; model weights were not trained.

Verified locally: Python regression tests, real Chrome interactions, responsive layout, production frontend compilation, Compose configuration, parser compatibility and real-data ingestion/storage benchmarks. Corpus artifacts live under RCA_WORKSPACE_DIR; mount a private durable volume. Tests do not establish production RCA accuracy.

A fully managed production service still requires the user's hosting decision and configuration of account identity/workspace ownership, durable queue recovery, retention/quotas/backups, TLS ingress, monitoring and deployment secrets. Do not expose the pilot publicly as an authenticated multi-tenant service. Container staging binds to localhost. Docker image build and deployment remain unverified.

Public dataset provenance and all measured limits are in benchmarks/DATASETS.md. No claim that a synthetic storage benchmark equals raw ingestion or diagnostic accuracy is supported. The large real mirror lacks severity, so anomaly targets were withheld and RAW inputs now explicitly abstain instead of reporting system health.
