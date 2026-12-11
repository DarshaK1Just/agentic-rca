"""Real structured-corpus storage benchmark, distinct from raw text/Drain3 ingestion."""
import argparse,hashlib,json,resource,tempfile,time
from pathlib import Path
from rca.store.duckdb_store import DuckDBStore

p=argparse.ArgumentParser();p.add_argument('parquet',nargs='+');p.add_argument('--output',default='artifacts/real-columnar-results.json');args=p.parse_args()
with tempfile.TemporaryDirectory(prefix='rca-columnar-') as temp:
 store=DuckDBStore(str(Path(temp)/'corpus.duckdb'));store.con.execute("SET memory_limit='1GB'");store.con.execute('SET threads=2')
 store.con.from_parquet(args.parquet,filename=True,file_row_number=True).create_view('source_records')
 start=time.perf_counter()
 store.con.execute("""INSERT INTO events SELECT row_number() OVER (),file_row_number+1,
  to_timestamp(timestamp) AT TIME ZONE 'UTC','HOST-'||coalesce("user",'unknown'),
  'RAW',2,coalesce(component,''),coalesce(content,''),md5(coalesce(content,'')),
  coalesce(content,''),'{}',NULL,regexp_extract(filename,'[^/]+$') FROM source_records""")
 elapsed=time.perf_counter()-start
 count=store.con.execute('SELECT count(*) FROM events').fetchone()[0]
 start=time.perf_counter();groups=store.con.execute('SELECT tenant_id,count(*) FROM events GROUP BY tenant_id').fetchall();group_seconds=time.perf_counter()-start
 start=time.perf_counter();e=store.query_events(tenant_id=groups[0][0],limit=20);query_seconds=time.perf_counter()-start
 store.con.execute('CHECKPOINT')
 report=dict(real_records=count,files=len(args.parquet),canonical_load_seconds=elapsed,
  group_count_seconds=group_seconds,bounded_event_query_seconds=query_seconds,
  database_bytes=(Path(temp)/'corpus.duckdb').stat().st_size,peak_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
  source='https://huggingface.co/datasets/logfit-project/Thunderbird',
  limitations='Real structured records, no replication. Direct canonical SQL import, not raw parser or Drain3. Exact-message hashes are identity groups, not mined templates. RAW severity; anomaly target excluded. No root-cause accuracy claim.')
 Path(args.output).write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True);store.con.close()
