# Background ingestion and persistent local corpus storage

The React console submits corpus ingestion to a process-local, bounded worker pool (two workers, four pending/running jobs maximum). The UI renders before parsing finishes and polls job state while a build is pending. A completed corpus is opened using a new, read-only DuckDB connection on the application thread. Worker connections are closed before artifact publication; connections are never handed between worker and UI.

The default artifact root is `.rca-workspaces` at the project root. Override it with `RCA_WORKSPACE_DIR` on a persistent private volume for durability across server restarts. Every browser session receives a random private workspace directory. A corpus fingerprint includes source basenames, bytes and the internal schema version. Completed artifacts are reused in the same workspace; repeated submission does not append duplicate rows. Failed staging builds are removed and can be retried. A successful DB and JSON stats artifact are atomically published together by directory rename.

This does **not** provide authenticated cross-session resume: browser refresh/new identity creates a different workspace, and there is no user account-to-workspace mapping. Files survive reruns and can be reopened by server-side tooling, but retention and administrator cleanup need an explicit deployment policy. Raw upload files are still session-temporary; canonical event content persists in the corpus DB. Do not claim ephemeral uploads imply ephemeral canonical data.

This local executor does not survive process termination mid-job and is not a distributed queue. Artifact copies and content hashing require I/O; ingestion is batched, but Drain3 template state and indexes still grow. Optional semantic indexing is initialized against a completed corpus on the app thread, not persisted by these jobs. A production service still needs durable queue ownership, authentication, quotas, cancellation, object storage streaming uploads, telemetry, and operational retention controls.

## Container staging

`Dockerfile` builds the React component in a Node stage and runs Streamlit as a non-root Python user. `compose.yaml` binds to localhost and mounts named volume `corpus-data` at `/var/lib/rca`. This is a deployment candidate, not an assertion that a production deployment was completed. Optional vector dependencies in requirements make the image relatively large. Supply model credentials through deployment secrets, never the image.

Authentication, TLS ingress, durable job recovery after process death, storage quotas, retention/backup schedules and an account-to-workspace mapping must be configured for the selected hosting target. Until those exist, use this as a private pilot. Named volumes preserve local corpus files; they are not off-host backups.
