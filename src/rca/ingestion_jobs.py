"""Bounded local ingestion jobs with atomic, reusable DuckDB artifacts.

This is a single-process worker, not a distributed task queue. Each browser session
owns a random workspace; callers must not accept workspace paths from clients.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import shutil
from threading import Lock
import uuid

import duckdb

from rca.pipeline import BuildStats, build_engine
from rca.agent.graph import RCAEngine
from rca.agent.tools import RetrievalTools
from rca.store.duckdb_store import DuckDBStore
from rca.store.vector_store import TemplateVectorIndex

SCHEMA_VERSION = 'corpus-v3'


def private_workspace(root: str | Path) -> Path:
    root = Path(root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = root / uuid.uuid4().hex
    path.mkdir(mode=0o700)
    return path


def fingerprint(paths: list[str]) -> str:
    digest = hashlib.sha256(SCHEMA_VERSION.encode())
    for name in paths:
        # Source name affects provenance; bytes affect corpus identity.
        label = Path(name).name.encode()
        digest.update(len(label).to_bytes(8, 'big'))
        digest.update(label)
        digest.update(Path(name).stat().st_size.to_bytes(8, 'big'))
        with open(name, 'rb') as source:
            for block in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(block)
    return digest.hexdigest()


def _ready(path: Path) -> bool:
    return (path / 'corpus.duckdb').is_file() and (path / 'stats.json').is_file()


def open_corpus(path: str | Path, with_vectors=False):
    """Open a fresh reader on this thread; never reuse a worker's connection."""
    path = Path(path)
    stats = BuildStats(**json.loads((path / 'stats.json').read_text()))
    store = DuckDBStore.__new__(DuckDBStore)
    store.con = duckdb.connect(str(path / 'corpus.duckdb'), read_only=True)
    store._ingestion_counts = None
    store.con.execute("SET memory_limit='1GB'")
    store.con.execute("SET threads=2")
    vectors = None
    if with_vectors:
        vectors = TemplateVectorIndex()
        vectors.build(store)
    return RCAEngine(RetrievalTools(store=store, vectors=vectors)), stats


class IngestionJobs:
    def __init__(self, workers=2, max_pending=4):
        self.executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='rca-ingest')
        self.max_pending = max_pending
        self.lock = Lock()
        self.jobs = {}

    def submit(self, paths: list[str], workspace: str | Path) -> str:
        workspace = Path(workspace).resolve()
        # Hashing is streamed, bounded memory; repeated submissions use metadata cache in UI.
        key = fingerprint(paths)
        target = workspace / key
        job_id = str(target)
        with self.lock:
            previous = self.jobs.get(job_id)
            if previous and not previous['future'].done():
                return job_id
            if _ready(target):
                return job_id
            active = sum(not job['future'].done() for job in self.jobs.values())
            if active >= self.max_pending:
                raise ValueError('Ingestion capacity is busy. Retry when a running job finishes.')
            # Failed builds can be explicitly resubmitted; no partial artifacts reused.
            state = {'state': 'queued', 'error': ''}
            future = self.executor.submit(self._build, paths, workspace, target, state)
            self.jobs[job_id] = dict(future=future, state=state)
            # Finished jobs need not remain in process memory; durable artifacts are authoritative.
            for old in list(self.jobs):
                if old != job_id and self.jobs[old]['future'].done():
                    del self.jobs[old]
        return job_id

    def status(self, job_id: str) -> dict:
        target = Path(job_id)
        if _ready(target):
            return dict(state='ready', error='')
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return dict(state='missing', error='Ingestion job is unavailable; retry ingestion.')
            # A failed worker may still be cleaning its staging directory. Do not
            # advertise retryability until the Future has actually completed.
            if job['state']['state'] == 'failed' and not job['future'].done():
                return dict(state='running', error='')
            return dict(job['state'])

    @staticmethod
    def _build(paths, workspace, target, state):
        staging = workspace / (target.name + '.building-' + uuid.uuid4().hex)
        engine = None
        try:
            state['state'] = 'running'
            staging.mkdir(mode=0o700)
            # Snapshot inputs: temp uploads cannot disappear mid-ingestion; do not append old DBs.
            inputs = staging / 'inputs'
            inputs.mkdir(mode=0o700)
            snapshots=[]
            for i, name in enumerate(paths):
                destination = inputs / f'{i}-{Path(name).name}'
                shutil.copyfile(name, destination)
                destination.chmod(0o600)
                snapshots.append(str(destination))
            # A source can change after submit hashing. Never publish bytes under an
            # old fingerprint; retry from the new source revision instead.
            actual = hashlib.sha256(SCHEMA_VERSION.encode())
            for original, snapshot in zip(paths, snapshots):
                label = Path(original).name.encode()
                actual.update(len(label).to_bytes(8, 'big'))
                actual.update(label)
                actual.update(Path(snapshot).stat().st_size.to_bytes(8, 'big'))
                with open(snapshot, 'rb') as source:
                    for block in iter(lambda: source.read(1024 * 1024), b''):
                        actual.update(block)
            if actual.hexdigest() != target.name:
                raise ValueError('Sources changed while queued.')
            engine, stats = build_engine(snapshots, db_path=str(staging / 'corpus.duckdb'))
            # Preserve original source basenames after unique snapshot names avoided collisions.
            for i, name in enumerate(paths):
                engine.tools.store.con.execute('UPDATE events SET source_file=? WHERE source_file=?',
                    [Path(name).name, Path(snapshots[i]).name])
            stats.files = [Path(name).name for name in paths]
            engine.tools.store.con.execute('CHECKPOINT')
            engine.tools.store.con.close()
            engine = None
            (staging / 'corpus.duckdb').chmod(0o600)
            (staging / 'stats.json').write_text(json.dumps(asdict(stats)))
            (staging / 'stats.json').chmod(0o600)
            # The corpus is reusable without retaining copies of the raw input files.
            shutil.rmtree(inputs)
            os.replace(staging, target)
            state['state'] = 'ready'
        except Exception:
            state['state'] = 'failed'
            state['error'] = 'Ingestion failed. Check the files and available disk space, then retry.'
        finally:
            if engine:
                engine.tools.store.con.close()
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    def close(self):
        self.executor.shutdown(wait=True)
