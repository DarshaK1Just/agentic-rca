# Scale and diagnostic evaluation

These are independent test axes. Storage throughput, parser coverage, and labeled root-cause accuracy must not be combined into a single score.

## Public sources verified

- Loghub: https://github.com/logpai/loghub . Spark has 33,236,604 records; HDFS_v2 has 71,118,073; Thunderbird has 211,212,192. Those corpora are useful for parsing/throughput and anomaly detection. An anomaly label does not establish a causal root.
- RCAEval: https://github.com/phamquiluan/RCAEval . The project reports nine datasets and 735 failure cases with an evaluation framework. Use held-out labeled cases and service-level ranking metrics. This application's current heuristic has not been evaluated on that suite.
- HDFS smoke fixture source: https://github.com/logpai/loghub/blob/master/HDFS/HDFS_2k.log . Attribution/license: https://github.com/logpai/loghub/blob/master/LICENSE . The fixture is used for compatibility testing only.

## Benchmark reproduction

`PYTHONPATH=src python benchmarks/scale.py --rows 1000000 25000000 50000000 70000000`

Results include exact workload, individual timings and file size. SQL-generated repetitive rows test storage retrieval only. These are deliberately compressible with an early error cluster: zone-map pruning makes rare-event retrieval easy. They do not test arbitrary log messages, raw parsing, realistic broad time distributions, concurrent tenants, network requests or model inference. Five samples are insufficient for a reliable production p99; median and maximum are reported instead.

## Deployment architecture needed for 70M raw records

Keep the React interface as a client. Bulk ingestion should use an authenticated upload endpoint/object storage and bounded background jobs; the current base64 component upload path is unsuitable for multi-gigabyte corpora. Persist partitioned canonical data and precomputed tenant/time/template summaries. Query a bounded scope with a bounded evidence result. Support cancellation, concurrency admission and explicit memory/disk budgets. Streamlit remains a presentation host, not the large-scale ingestion worker.

Do not claim sub-ms end-to-end latency, calibrated confidence, perfect causality or production 70M support from these tests. Any remediation execution needs explicit authorization and an independently validated runbook; the UI provides review/checklists only.

## Measurements from this run

| Synthetic SQL rows | Generation seconds | Scoped rare-query median ms |
|---:|---:|---:|
| 1,000,000 | 1.29 | 3.88 |
| 25,000,000 | 22.46 | 4.23 |
| 50,000,000 | 46.75 | 3.00 |
| 70,000,000 | 54.78 | 3.35 |

The independent physical-text benchmark parsed/mined/loaded/indexed 100,000 repetitive synthetic records (8.68 MB) in 1.97 seconds. Public HDFS sample after reader fix: 2,000 records, 1,920 INFO and 80 WARN, measured .239 seconds in this run. Machine/process contention affects timing; these are observations, not SLOs. See artifacts JSON for exact samples and workload limits.

## Real-corpus run

Mirror: https://huggingface.co/datasets/logfit-project/Thunderbird . The first nine shards contain 25,687,971 actual records. `artifacts/real-data-manifest.json` records revision, sizes and checksums. No records were duplicated to achieve the reported count.

Two separate paths were tested:

- One real shard, 2,854,219 records, adapted to canonical JSON with original content/timestamp and host grouping, then passed through parser/Drain3/batched loading/index creation: 114.09 seconds, ~25,016 records/second. Historical measured investigation returned no WARN/ERROR because severity was absent; this exposed a coverage bug, now fixed to explicitly abstain when all events are RAW.
- Nine real prestructured shards, 25,687,971 records: canonical SQL import 62.12 seconds, tenant aggregation .08565 seconds, bounded event query .34350 seconds. Exact-message identity hashes used, not mined templates. This path does not measure raw text parsing or semantic indexing.

The mirror contains anomaly targets but not a severity field. Targets were excluded from inputs and RAW severity retained; no causal/root-cause accuracy claim follows. Host grouping is not customer tenancy. Scripts: `benchmarks/real_corpus.py` and `benchmarks/real_columnar.py`. Raw downloads remain outside the repository in /tmp/rca-public-data.
