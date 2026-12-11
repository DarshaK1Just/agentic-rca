"""One-call wiring of the whole stack: log file(s) → ready-to-query RCAEngine.

Shared by the CLI and the Streamlit UI so both exercise the identical path:
    ingest (deterministic) → load DuckDB → [optional] build vector index → RCAEngine
"""

import time
from dataclasses import dataclass

from rca.agent.graph import RCAEngine
from rca.agent.tools import RetrievalTools
from rca.ingest.normalize import iter_events
from rca.ingest.drain_miner import DrainMiner
from rca.store.duckdb_store import DuckDBStore
from rca.store.vector_store import TemplateVectorIndex


@dataclass
class BuildStats:
    files: list[str]
    events: int
    distinct_templates: int
    ingest_seconds: float
    vectors_indexed: int = 0


def build_engine(
    log_paths: list[str], with_vectors: bool = False, db_path: str = ":memory:",
    *, batch_size: int = 10_000,
) -> tuple[RCAEngine, BuildStats]:
    """Build a corpus with bounded event batches, without materializing each file.

    Batch size bounds the transient Python event/DataFrame load, not Drain3's
    template state or the DuckDB database. Use a disk-backed db_path when needed.
    """
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size < 1:
        raise ValueError("batch_size must be a positive integer")
    t0 = time.time()
    store = DuckDBStore(db_path)
    # Bound per-corpus engine resources; DuckDB may spill to its local temp files.
    store.con.execute("SET memory_limit='1GB'")
    store.con.execute("SET threads=2")
    total = 0
    event_id = store.con.execute("SELECT coalesce(max(event_id), 0) FROM events").fetchone()[0]
    # A fresh mining run cannot reuse the prior run's cluster IDs on append.
    template_prefix = f"R{event_id}:" if event_id else ""
    miner = DrainMiner()
    batch = []
    for p in log_paths:
        for event in iter_events(p, miner=miner, start_event_id=event_id):
            event_id = event.event_id
            if template_prefix:
                event.template_id = template_prefix + event.template_id
            batch.append(event)
            if len(batch) >= batch_size:
                total += store.load_events(batch)
                batch.clear()
    if batch:
        total += store.load_events(batch)
        batch.clear()
    # Build indexes ONCE after all files are loaded (not per-file).
    store.build_indexes()
    ingest_seconds = time.time() - t0

    distinct = store.con.execute(
        "SELECT count(DISTINCT template_id) FROM events").fetchone()[0]

    vectors = None
    n_vec = 0
    if with_vectors:
        vectors = TemplateVectorIndex()
        n_vec = vectors.build(store)

    engine = RCAEngine(RetrievalTools(store=store, vectors=vectors))
    stats = BuildStats(
        files=[p.split("\\")[-1].split("/")[-1] for p in log_paths],
        events=total, distinct_templates=distinct,
        ingest_seconds=round(ingest_seconds, 3), vectors_indexed=n_vec,
    )
    return engine, stats
