"""React console hosted by Streamlit; all data operations stay in Python."""
from __future__ import annotations

import base64
from datetime import datetime
from pathlib import Path
import re
import os

import streamlit as st
import streamlit.components.v1 as components

from rca.agent.llm_provider import llm_available
from rca.investigation_view import evidence_roles
from rca.ingestion_jobs import IngestionJobs, private_workspace, open_corpus
from rca.uploads import SessionUploads

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ('auth_rate_limit_noise.log', 'production_incident_01.log')
MAX_UPLOAD = 200 * 1024 * 1024
SCENARIO_QUERIES = (
    'What caused the 503 errors for TENANT-X around 12:03?',
    'Identify any system failures impacting TENANT-Z during the authentication volume spike.',
    "We're seeing alerts across multiple tenants — which one needs investigation?",
    'TENANT-Y is throwing thousands of errors — what does the evidence show?',
)


def sample_selection(catalog):
    selected = [key for key, path in catalog.items() if Path(path).name in SAMPLES]
    if len(selected) != len(SAMPLES):
        raise ValueError('Bundled sample logs are unavailable. Select or upload your own logs.')
    return selected


def scenario_query(index):
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(SCENARIO_QUERIES):
        raise ValueError('Choose one of the available sample scenarios.')
    return SCENARIO_QUERIES[index]


def run_and_store(ss, engine, stats, chosen, query):
    result = engine.investigate(query, use_llm=ss.console_ai)
    payload = serialize_result(result, stats, chosen)
    ss.console_result = payload
    ss.console_query = query
    ss.console_history.insert(0, dict(q=query, tenant=result.chain.tenant_id,
        ts=datetime.now().strftime('%H:%M'), result=payload, selected=list(ss.console_selected)))
    ss.console_history = ss.console_history[:20]


def display_name(path):
    return re.sub(r'^[a-f0-9]{64}_', '', Path(path).name)


def serialize_result(result, stats, sources):
    roles = evidence_roles(result.chain)
    return dict(query=result.query, answer=result.answer, tenant=result.chain.tenant_id,
        window=list(result.chain.window), trigger_id=result.chain.trigger.event_id if result.chain.trigger else None,
        evidence=[dict(e.model_dump(), role=roles.get(e.event_id, 'Context')) for e in result.evidence],
        notes=result.chain.notes + result.warnings, llm_used=result.llm_used,
        hypotheses=getattr(result.chain, 'hypotheses', []),
        narrative=result.narrative, sources=[display_name(p) for p in sources],
        stats=dict(events=stats.events, templates=stats.distinct_templates, ingest_seconds=stats.ingest_seconds))


def selected_paths(ids, catalog):
    """Resolve only session-owned opaque IDs, never paths submitted by the browser."""
    if not isinstance(ids, list) or not all(isinstance(i, str) and i in catalog for i in ids):
        raise ValueError('Choose files from the current session corpus.')
    return list(dict.fromkeys(catalog[i] for i in ids))


@st.cache_resource(show_spinner=False)
def ingestion_manager():
    # Only executor/job metadata is shared; artifacts are namespaced by private session workspace.
    return IngestionJobs(workers=2, max_pending=4)


@st.fragment(run_every=1)
def poll_ingestion(manager, job_id):
    if manager.status(job_id)['state'] not in ('queued', 'running'):
        st.rerun()


def main():
    st.set_page_config(page_title='RCA Engine · Investigation console', layout='wide', initial_sidebar_state='collapsed')
    st.markdown('''<style>
    .block-container{max-width:none;padding:0!important;}header,footer,#MainMenu{display:none!important}
    [data-testid="stAppViewContainer"]{background:#0c1117}iframe{border:0;display:block}
    </style>''', unsafe_allow_html=True)
    ss = st.session_state
    if 'console_uploads' not in ss:
        ss.console_uploads = SessionUploads()
        ss.console_engines = {}
        ss.console_history = []
        ss.console_selected = None
        ss.console_ai = False
        ss.console_vectors = False
        ss.console_result = None
        ss.console_error = ''
        ss.console_seen = []
        ss.console_workspace = str(private_workspace(os.environ.get('RCA_WORKSPACE_DIR', ROOT / '.rca-workspaces')))
        ss.console_jobs = {}
        ss.console_tenants = {}
    ss.setdefault("console_pending_query", None)
    paths = [str(ROOT / 'data' / name) for name in SAMPLES if (ROOT / 'data' / name).is_file()]
    paths += ss.console_uploads.paths()
    # IDs are stable within this session and disclose no server path.
    catalog = {f'file-{i}': path for i, path in enumerate(paths)}
    if ss.console_selected is None:
        ss.console_selected = list(catalog)
    chosen = selected_paths(ss.console_selected, catalog)
    tenants = []
    stats = None
    engine = None
    manager = ingestion_manager()
    ingestion = dict(state='idle', error='')
    job_id = None
    key = None
    if chosen:
        # Path metadata avoids re-hashing unchanged GB-size sources on every rerun.
        key = tuple((path, Path(path).stat().st_size, Path(path).stat().st_mtime_ns) for path in chosen)
        try:
            if key not in ss.console_jobs:
                ss.console_jobs[key] = manager.submit(chosen, ss.console_workspace)
            job_id = ss.console_jobs[key]
            ingestion = manager.status(job_id)
            if ingestion['state'] == 'ready':
                engine_key = (job_id, ss.console_vectors)
                if engine_key not in ss.console_engines:
                    # Historical results store payloads; idle DB handles need not accumulate.
                    for previous, (old_engine, _) in list(ss.console_engines.items()):
                        old_engine.tools.store.con.close()
                        del ss.console_engines[previous]
                    ss.console_engines[engine_key] = open_corpus(job_id, with_vectors=ss.console_vectors)
                engine, stats = ss.console_engines[engine_key]
                if stats.events == 0:
                    raise ValueError('The selected files contain no ingestible events.')
                if job_id not in ss.console_tenants:
                    rows = engine.tools.store.con.execute("""SELECT tenant_id, count(*),
                        count(*) FILTER (WHERE level IN ('ERROR','FATAL')),
                        count(*) FILTER (WHERE level='WARN') FROM events GROUP BY tenant_id ORDER BY tenant_id""").fetchall()
                    ss.console_tenants[job_id] = [dict(tenant=r[0], events=r[1], errors=r[2], warnings=r[3]) for r in rows]
                tenants = ss.console_tenants[job_id]
            elif ingestion['state'] in ('failed', 'missing'):
                ss.console_error = ingestion['error']
        except Exception as exc:
            ss.console_error = str(exc) if isinstance(exc, ValueError) else 'The selected corpus could not be opened. Check files, disk capacity and engine settings.'
            ingestion = dict(state='failed', error=ss.console_error)
    console = components.declare_component('rca_console', path=str(ROOT / 'frontend' / 'dist'))
    event = console(files=[dict(id=i, name=display_name(p), size=Path(p).stat().st_size) for i,p in catalog.items()],
        selected=ss.console_selected, query=ss.get('console_query', 'What caused the 503 errors for TENANT-X around 12:03?'),
        result=ss.console_result, tenants=tenants,
        history=[dict(q=h['q'], tenant=h['tenant'], ts=h['ts']) for h in ss.console_history],
        ai_available=llm_available(), ai_enabled=ss.console_ai, vectors_enabled=ss.console_vectors,
        error=ss.console_error, ingestion=ingestion, pending=bool(ss.console_pending_query), key='react-console', default=None)
    if job_id and ingestion['state'] in ('queued', 'running'):
        poll_ingestion(manager, job_id)
    if not isinstance(event, dict) or not event.get('id') or event['id'] in ss.console_seen:
        if ss.console_pending_query:
            if engine is not None and ingestion['state'] == 'ready':
                query = ss.console_pending_query
                ss.console_pending_query = None
                try:
                    run_and_store(ss, engine, stats, chosen, query)
                except Exception:
                    ss.console_error = 'The investigation failed. Retry the scenario or select different logs.'
            elif ingestion['state'] in ('failed', 'missing'):
                ss.console_pending_query = None
            if not ss.console_pending_query:
                st.rerun()
        return
    ss.console_seen = (ss.console_seen + [event['id']])[-100:]
    ss.console_error = ''
    try:
        action = event.get('type')
        if action == 'use_samples':
            ss.console_selected = sample_selection(catalog)
            ss.console_pending_query = None
            ss.console_result = None
        elif action == 'run_scenario':
            query = scenario_query(event.get('index'))
            ss.console_selected = sample_selection(catalog)
            ss.console_pending_query = query
            ss.console_query = query
            ss.console_result = None
        elif action == 'retry_ingestion':
            if key is not None:
                ss.console_jobs.pop(key, None)
        elif action == 'select_files':
            ss.console_pending_query = None
            selected_paths(event.get('selected'), catalog)
            ss.console_selected = event['selected']
            ss.console_result = None
        elif action == 'upload':
            ss.console_pending_query = None
            files = event.get('files', [])
            if not isinstance(files, list) or len(files) > 10:
                raise ValueError('Upload up to 10 log files at a time.')
            for file in files:
                if Path(file['name']).suffix.lower() not in ('.log', '.txt'):
                    raise ValueError('Only .log and .txt files are supported.')
                if len(file['base64']) > MAX_UPLOAD * 4 / 3 + 8:
                    raise ValueError('Each upload must be 200 MB or smaller.')
                content = base64.b64decode(file['base64'], validate=True)
                if len(content) > MAX_UPLOAD:
                    raise ValueError('Each upload must be 200 MB or smaller.')
                ss.console_uploads.save(file['name'], content)
            ss.console_selected = None
            ss.console_result = None
        elif action == 'settings':
            ss.console_ai = bool(event.get('ai_enabled')) and llm_available()
            ss.console_vectors = bool(event.get('vectors_enabled'))
        elif action == 'restore':
            ss.console_pending_query = None
            entry = ss.console_history[int(event['index'])]
            ss.console_result = entry['result']
            ss.console_selected = entry['selected']
            ss.console_query = entry['q']
        elif action == 'investigate':
            ss.console_result = None
            query = str(event.get('query', '')).strip()
            if not query or len(query) > 4000:
                raise ValueError('Enter an incident question of up to 4,000 characters.')
            submitted = event.get('selected', ss.console_selected)
            submitted_paths = selected_paths(submitted, catalog)
            if not submitted_paths:
                raise ValueError('Select at least one log file before investigating.')
            ss.console_query = query
            if submitted != ss.console_selected:
                # Component messages can arrive faster than selection acknowledgement.
                # Queue against the submitted scope instead of running the old corpus.
                ss.console_selected = submitted
                ss.console_pending_query = query
            else:
                if engine is None:
                    raise ValueError('Ingestion is still running or failed. Wait for the corpus to become ready, or retry ingestion.')
                run_and_store(ss, engine, stats, chosen, query)
    except Exception as exc:
        ss.console_error = str(exc) if isinstance(exc, (ValueError, KeyError)) else 'The operation failed. Check the selected files and try again.'
    st.rerun()


if __name__ == "__main__":
    main()
