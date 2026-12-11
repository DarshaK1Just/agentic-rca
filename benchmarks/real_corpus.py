"""Benchmark real Thunderbird Parquet records without leaking anomaly labels.

The public mirror structures Loghub text. Canonical JSON is a format adapter, not
synthetic replication. Host/user is retained as HOST-* grouping, not customer tenancy.
"""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import tempfile
import time

import duckdb
from rca.pipeline import build_engine

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('parquet',nargs='+');p.add_argument('--limit',type=int)
    p.add_argument('--output',default='artifacts/real-corpus-results.json');args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='rca-real-corpus-') as temp:
        temp=Path(temp);raw=temp/'thunderbird-adapted.jsonl'
        con=duckdb.connect();start=time.perf_counter()
        # Severity is absent in this mirror: leave RAW rather than infer it from
        # an anomaly label (which would leak the target into the input).
        query="""SELECT CAST(to_timestamp(timestamp) AT TIME ZONE 'UTC' AS VARCHAR) AS ts,
            'HOST-' || coalesce("user",'unknown') AS tenant,
            'RAW' AS level, coalesce(component,'') AS component,
            coalesce(content,'') AS message FROM source_records"""
        if args.limit:query+=f' LIMIT {int(args.limit)}'
        con.from_parquet(args.parquet).create_view("source_records")
        destination = str(raw).replace("'", "''")
        con.execute(f"COPY ({query}) TO '{destination}' (FORMAT JSON)")
        count=con.execute('SELECT count(*) FROM read_json_auto(?)',[str(raw)]).fetchone()[0]
        preparation=time.perf_counter()-start;con.close()
        start=time.perf_counter();engine,stats=build_engine([str(raw)],db_path=str(temp/'corpus.duckdb'))
        elapsed=time.perf_counter()-start
        start=time.perf_counter();result=engine.investigate('What failures are observed?',use_llm=False);investigation=time.perf_counter()-start
        report=dict(source='https://huggingface.co/datasets/logfit-project/Thunderbird',
            provenance='Loghub Thunderbird real records; canonical JSON format adapter, no duplication',
            files=[dict(name=Path(f).name,sha256=hashlib.sha256(Path(f).read_bytes()).hexdigest()) for f in args.parquet],
            records=count,ingested_events=stats.events,preparation_seconds=preparation,ingestion_wall_seconds=elapsed,
            records_per_second=stats.events/elapsed,templates=stats.distinct_templates,
            source_bytes=raw.stat().st_size,database_bytes=(temp/'corpus.duckdb').stat().st_size,
            peak_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            investigation_seconds=investigation,answer=result.answer,
            limitations='No severity field in mirror: RAW preserved; anomaly labels excluded. Tests throughput/storage, not diagnostic correctness. Host grouping is not authenticated tenancy.')
        Path(args.output).write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
        engine.tools.store.con.close()
