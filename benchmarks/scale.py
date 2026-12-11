"""Reproducible SQL-storage benchmark; synthetic scale is NOT RCA accuracy evidence."""
import argparse
import json
import os
from pathlib import Path
import platform
import statistics
import tempfile
import time

from rca.store.duckdb_store import DuckDBStore


def run(rows, repeats=5):
    with tempfile.TemporaryDirectory(prefix='rca-scale-') as folder:
        store = DuckDBStore(str(Path(folder) / 'scale.duckdb'))
        store.con.execute("SET memory_limit='4GB'")
        store.con.execute('SET threads=4')
        started = time.perf_counter()
        store.con.execute("""INSERT INTO events SELECT i+1, i+1,
            TIMESTAMP '2026-05-26 12:00:00' + (i % 3600) * INTERVAL '1 second',
            'TENANT-' || CAST(i%1000 AS VARCHAR),
            CASE WHEN i=3252 OR (i BETWEEN 3253 AND 103253 AND i%1000=252) THEN 'ERROR' ELSE 'INFO' END,
            CASE WHEN i=3252 OR (i BETWEEN 3253 AND 103253 AND i%1000=252) THEN 4 ELSE 2 END,
            CASE WHEN i=3252 THEN 'db.DataSource' ELSE 'gateway.Ingress' END,
            CASE WHEN i=3252 THEN 'ConnectionTimeoutException: Timeout waiting for idle connection' ELSE 'Request processed' END,
            CASE WHEN i=3252 THEN 'timeout' WHEN i BETWEEN 3253 AND 103253 AND i%1000=252 THEN 'symptom' ELSE 'normal' END,
            CASE WHEN i=3252 THEN 'ConnectionTimeoutException' ELSE 'Request processed' END,
            '{}', NULL, 'synthetic-scale.log' FROM range(?) t(i)""", [rows])
        ingest = time.perf_counter() - started
        samples=[]
        ids=[]
        for _ in range(repeats):
            started=time.perf_counter()
            result=store.rare_anomalies('TENANT-252', min_level='ERROR')
            samples.append((time.perf_counter()-started)*1000)
            ids=[e.event_id for e in result]
        store.con.execute('CHECKPOINT')
        size=os.path.getsize(Path(folder)/'scale.duckdb')
        store.con.close()
        assert 3253 in ids, 'Known synthetic candidate lost in retrieval'
        return dict(rows=rows,synthetic=True,scope='DuckDB SQL generation + tenant-filtered rare_anomalies; not raw parsing, UI, LLM, or RCA accuracy',
                    generation_seconds=ingest,query_ms=samples,query_median_ms=statistics.median(samples),
                    query_max_ms=max(samples),database_bytes=size,returned_ids=ids)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--rows',type=int,nargs='+',default=[1000000])
    parser.add_argument('--output',default='artifacts/scale-results.json')
    args=parser.parse_args()
    report=dict(platform=platform.platform(),threads=4,memory_limit='4GB',results=[])
    for rows in args.rows:
        result=run(rows);report['results'].append(result)
        Path(args.output).parent.mkdir(parents=True,exist_ok=True)
        Path(args.output).write_text(json.dumps(report,indent=2))
        print(json.dumps(result),flush=True)
