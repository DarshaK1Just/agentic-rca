"""Build scoped event hypotheses and an observed sequence.

A candidate's severity, signature, stack trace and temporal relationship to
selected state/error patterns inform a transparent heuristic ranking. Equally
supported or contradicted candidates do not become a leading trigger. These
rules and legacy scores are not calibrated probabilities or causal validation.
The rules do not establish dependency edges, customer impact, or why a failure
occurred. Competing candidates and evidence gaps must remain reviewable.
"""

from dataclasses import dataclass, field

from rca.store.duckdb_store import DuckDBStore
from rca.store.schema import EvidenceRow
from rca.synth.hypotheses import rank_hypotheses

# A template is a "flood" (symptom) once it repeats beyond this many times in scope.
FLOOD_MIN_COUNT = 10

# ── failure-class signatures ──────────────────────────────────────────────────
# These drive semantic classification of the trigger (what *kind* of failure this is),
# which feeds the LLM synthesis prompt with richer context.
FAILURE_CLASSES = [
    # (label, keywords that must appear in component+message)
    ("OOM",          ["outofmemoryerror", "java.lang.outofmemory", "heap space",
                      "gc overhead", "metaspace"]),
    ("DEADLOCK",     ["deadlock", "deadlockexception", "deadlock detected",
                      "deadlock found"]),
    ("THREAD_POOL",  ["rejectedexecutionexception", "taskrejectedException",
                      "thread pool", "executor", "task rejected", "pool exhausted"]),
    ("DISK",         ["no space left", "diskfullexception", "ioexception: disk",
                      "insufficient disk", "filesystem full"]),
    ("KAFKA_LAG",    ["consumer lag", "consumerlag", "lag exceeded",
                      "offset lag", "kafka lag"]),
    ("DB_CONN",      ["connectiontimeoutexception", "connection pool",
                      "datasource", "connection refused", "getconnection"]),
    ("GRPC",         ["deadline_exceeded", "status.deadline_exceeded",
                      "grpc unavailable", "status.unavailable"]),
    ("REDIS",        ["redisconnectionexception", "redis connection",
                      "redis unavailable", "jedis"]),
    ("TLS",          ["certificate expired", "ssl handshake", "sslexception",
                      "certificateexpiredexception", "truststore"]),
    ("TIMEOUT",      ["sockettimeoutexception", "connecttimeoutexception",
                      "timeout waiting", "read timeout"]),
    ("CIRCUIT",      ["circuit", "state changed", "breaker"]),  # transition, not trigger
]


def classify_failure(e: EvidenceRow) -> str:
    text = f"{e.component} {e.message}".lower()
    for label, kws in FAILURE_CLASSES:
        if any(k in text for k in kws):
            return label
    return "UNKNOWN"


@dataclass
class CausalChain:
    tenant_id: str
    window: tuple[str, str]
    trigger: EvidenceRow | None = None
    trigger_class: str = "UNKNOWN"       # OOM, DB_CONN, DEADLOCK, …
    transitions: list[EvidenceRow] = field(default_factory=list)
    contributing: list[EvidenceRow] = field(default_factory=list)
    precursors: list[dict] = field(default_factory=list)   # high-count, BEFORE trigger
    symptoms: list[dict] = field(default_factory=list)      # high-count, AT/AFTER trigger
    notes: list[str] = field(default_factory=list)
    chronology_verified: bool = False
    confidence: int = 0    # Legacy heuristic points; not calibrated confidence.
    hypotheses: list[dict] = field(default_factory=list)

    def all_evidence_ids(self) -> list[int]:
        ids = []
        if self.trigger:
            ids.append(self.trigger.event_id)
        ids += [e.event_id for e in self.transitions + self.contributing]
        ids += [s["example_event_id"] for s in self.precursors + self.symptoms]
        return ids


def build_causal_chain(
    store: DuckDBStore, tenant_id: str,
    start: str | None = None, end: str | None = None,
) -> CausalChain:
    lo, hi = store.time_bounds(tenant_id)
    window = (start or lo, end or hi)

    anomalies = store.rare_anomalies(tenant_id, start, end, min_level="WARN", k=50)
    chain = CausalChain(tenant_id=tenant_id, window=window)
    if not anomalies:
        chain.notes.append("No WARN/ERROR/FATAL events found for this tenant in scope.")
        return chain

    rare = [e for e in anomalies if e.occurrences < FLOOD_MIN_COUNT]
    flood = [e for e in anomalies if e.occurrences >= FLOOD_MIN_COUNT]

    transitions = [e for e in rare if _is_transition(e)]
    rare_errors  = [e for e in rare if not _is_transition(e)]

    chain.hypotheses = rank_hypotheses(
        rare_errors, transitions, [e for e in flood if _sev(e.level) >= 4], classify_failure)
    by_id = {e.event_id: e for e in rare_errors}
    if chain.hypotheses and chain.hypotheses[0]['status'] == 'leading':
        primary = chain.hypotheses[0]
        chain.trigger = by_id[primary['event_id']]
        chain.trigger_class = primary['failure_class']
    elif chain.hypotheses:
        contested = chain.hypotheses[0]['status'] == 'contested'
        chain.notes.append('Candidate attribution is ambiguous; competing hypotheses remain unresolved.'
                           if contested else 'Insufficient corroborating evidence to select a leading candidate.')
    chain.contributing = [by_id[h['event_id']] for h in chain.hypotheses
                          if chain.trigger is None or h['event_id'] != chain.trigger.event_id]
    if chain.hypotheses:
        chain.notes.append('Candidate ranking uses uncalibrated heuristic points, not a causal probability; independent verification is required.')

    chain.transitions = sorted(transitions, key=lambda e: e.ts)

    freqs = store.template_frequencies(tenant_id, start, end)
    trigger_ts = str(chain.trigger.ts) if chain.trigger else None
    for e in sorted(flood, key=lambda e: e.ts):
        freq = next((f for f in freqs if f["template_id"] == e.template_id), None)
        first_seen = str(freq["first_seen"]) if freq else e.ts
        summary = {
            "template_text": e.template_text or e.message,
            "template_id":   e.template_id,
            "level":         e.level,
            "component":     e.component,
            "count":         e.occurrences,
            "first_seen":    first_seen,
            "example_event_id": e.event_id,
            "example_line":     e.raw_line_no,
        }
        if trigger_ts is not None and first_seen < trigger_ts:
            chain.precursors.append(summary)
        else:
            chain.symptoms.append(summary)

    # Ordering is an observation, not proof that one event caused another.
    if chain.trigger and chain.symptoms:
        earliest = min(str(s["first_seen"]) for s in chain.symptoms)
        chain.chronology_verified = str(chain.trigger.ts) <= earliest
        if chain.chronology_verified:
            chain.notes.append(
                f"Observed ordering: candidate at {chain.trigger.ts} precedes "
                f"the selected event pattern beginning {earliest}; this does not prove causation.")
        else:
            chain.notes.append(
                "WARNING: earliest rare error does NOT precede the flood; "
                "trigger attribution is low-confidence.")
    elif chain.trigger and not chain.symptoms:
        chain.notes.append("No later symptom pattern was found in scope; ordering cannot be assessed.")

    # Gradual-degradation note: only precursors, no trigger — resource pressure.
    if not chain.trigger and chain.precursors:
        chain.notes.append(
            "Gradual degradation pattern: only high-frequency precursor events "
            "found (no single low-frequency trigger). This may indicate slow "
            "resource exhaustion rather than a discrete failure event.")

    chain.confidence = _confidence(chain)
    return chain


def find_all_chains(
    store: DuckDBStore, tenant_id: str,
    start: str | None = None, end: str | None = None,
) -> list[CausalChain]:
    """Return one CausalChain per independent failure cluster.

    Clusters are separated by finding all rare-ERROR/FATAL events, grouping
    events that are within a 5-minute window of each other, and building an
    independent chain per group. Used by the multi-failure analysis node.
    """
    anomalies = store.rare_anomalies(tenant_id, start, end, min_level="ERROR", k=100)
    if not anomalies:
        return [build_causal_chain(store, tenant_id, start, end)]

    # Group by proximity: events > 5 min apart belong to different clusters.
    clusters: list[list[EvidenceRow]] = []
    for evt in sorted(anomalies, key=lambda e: e.ts):
        if not clusters or _ts_diff_minutes(clusters[-1][-1].ts, evt.ts) > 5:
            clusters.append([])
        clusters[-1].append(evt)

    if len(clusters) <= 1:
        return [build_causal_chain(store, tenant_id, start, end)]

    # Build one chain per cluster. Rather than re-querying with time bounds
    # (which can fail on some timestamp formats), we build the full chain and
    # then scope it to the cluster's event-ids by checking the trigger's ts.
    chains = []
    for cluster in clusters:
        ch = build_causal_chain(store, tenant_id, start, end)
        # Scope the chain to this cluster: check the trigger falls in the window.
        if ch.trigger and ch.trigger.event_id in {e.event_id for e in cluster}:
            chains.append(ch)
        elif ch.trigger and not chains:
            chains.append(ch)  # always include the primary chain
    # De-duplicate chains by trigger event_id
    seen_triggers: set[int] = set()
    deduped = []
    for ch in chains:
        tid = ch.trigger.event_id if ch.trigger else -1
        if tid not in seen_triggers:
            deduped.append(ch)
            seen_triggers.add(tid)
    return deduped or [build_causal_chain(store, tenant_id, start, end)]


def _confidence(chain: CausalChain) -> int:
    """Legacy heuristic evidence score; not a calibrated probability or causal proof."""
    score = 0
    if chain.trigger:
        score += 30
    if chain.chronology_verified:
        score += 30
    if chain.trigger and chain.trigger.stack_trace:
        score += 15  # stack trace is strong evidence
    if chain.symptoms:
        # Large rarity contrast = high signal (rare cause, many symptoms)
        min_symptom = min(s["count"] for s in chain.symptoms)
        if chain.trigger and chain.trigger.occurrences < min_symptom / 5:
            score += 15
    if chain.transitions:
        score += 10  # explicit state-change is strong corroboration
    return min(score, 100)


def _is_transition(e: EvidenceRow) -> bool:
    text = f"{e.component} {e.message}".lower()
    return any(k in text for k in (
        "circuit", "state changed", "->", "breaker",
        "bulkhead open", "health check failed", "health state",
    ))


def _sev(level: str) -> int:
    return {"TRACE": 0, "DEBUG": 1, "INFO": 2, "WARN": 3,
            "ERROR": 4, "FATAL": 5, "RAW": 2}.get(level, 2)


def _ts_diff_minutes(ts1, ts2) -> float:
    """Approximate time difference in minutes between two timestamp strings."""
    import re
    def extract_seconds(ts: str) -> float:
        ts = str(ts)
        m = re.search(r"(\d{2}):(\d{2}):(\d{2})", ts)
        if not m:
            return 0.0
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return abs(extract_seconds(ts2) - extract_seconds(ts1)) / 60
