"""RCA Engine — Log Intelligence Console.

Run:  streamlit run src/rca/webapp.py

Sidebar: corpus selector + file-upload auto-ingest + AI engine status + session history.
Home:    how-it-works, 4 sample-prompt cards, custom query.
Result:  ← Overview back-link, metrics, verdict, causal timeline, evidence.
"""
from __future__ import annotations

import datetime
import os
import re
import sys
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

warnings.filterwarnings("ignore")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

import streamlit as st

from rca.agent.llm_provider import llm_available
from rca.config import settings
from rca.pipeline import build_engine
from rca.uploads import SessionUploads
from rca.investigation_view import evidence_roles, source_names, suggested_checks
from rca import ui_theme as ui

# Keep deployments that point directly at this historical entry point working.
if __name__ == "__main__" and os.environ.get("RCA_LEGACY_UI") != "1":
    from rca.react_app import main
    main()
    st.stop()

st.set_page_config(
    page_title="RCA Engine — Log Intelligence Console",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(ui.CSS, unsafe_allow_html=True)

# Safe defaults — overwritten in sidebar once llm_available() is resolved
live = False
provider_label = ""

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
SAMPLE_FILES = ("auth_rate_limit_noise.log", "production_incident_01.log")

# (tag, color, title, description, query)
SAMPLES = [
    ("Trigger extraction", "#F43F5E", "Chronological trigger extraction",
     "A single DB connection-timeout sits beneath 237 downstream 503s — find the "
     "initiator, not the flood.",
     "What caused the 503 errors for TENANT-X around 12:03?"),
    ("Noise demux", "#FB923C", "High-volume noise demultiplexing",
     "TENANT-Z's lone token-validation timeout is buried under TENANT-Y's 1,799-line "
     "rate-limit flood.",
     "Identify any system failures impacting TENANT-Z during the authentication volume spike."),
    ("Cross-tenant triage", "#22D3EE", "Unscoped incident triage",
     "Alerts firing across nine tenants, none named — surface the one genuine outage "
     "and tell the on-call who to page.",
     "We're seeing alerts across multiple tenants — which one is actually down and needs paging?"),
    ("Noise vs fault", "#34D399", "Loudest-tenant red herring",
     "TENANT-Y is the loudest tenant by far, but volume isn't a fault — confirm whether "
     "it's the incident source or just rate-limited clients.",
     "TENANT-Y is throwing thousands of errors — is it the source of the incident or just a side effect?"),
]

st.session_state.setdefault("q", SAMPLES[0][4])
st.session_state.setdefault("view", "home")
st.session_state.setdefault("history", [])
st.session_state.setdefault("result_cache", {})  # query_key → {res, stats}
st.session_state.setdefault("upload_status", [])  # list of upload confirmation messages
if "uploads" not in st.session_state:
    st.session_state["uploads"] = SessionUploads()
st.session_state.setdefault("engines", {})


# ─────────────────────────────── engine cache ───────────────────────────────
def _engine_for(files_key: tuple, with_vectors: bool):
    """Keep data-bearing engines inside the current session, never a global cache."""
    key = (files_key, with_vectors)
    if key not in st.session_state["engines"]:
        st.session_state["engines"][key] = build_engine(list(files_key), with_vectors=with_vectors)
    return st.session_state["engines"][key]


def _run_investigation(query: str, chosen: list, with_vectors: bool, use_llm: bool,
                       on_step=None):
    """Run query via the engine. Results are stored in session-state (not pickle-cached)
    to avoid the UnserializableReturnValueError — RCAResult holds a DuckDB connection."""
    cache_key = f"{query}|{','.join(chosen)}|{with_vectors}|{use_llm}|{settings.provider}"
    if cache_key in st.session_state["result_cache"]:
        return st.session_state["result_cache"][cache_key]

    engine, stats = _engine_for(tuple(chosen), with_vectors)
    res = engine.investigate(query, use_llm=use_llm, on_step=on_step)

    entry = {"res": res, "stats": stats}
    st.session_state["result_cache"][cache_key] = entry
    return entry


def _run_and_store(query: str, chosen: list, with_vectors: bool, use_llm: bool,
                   on_step=None):
    entry = _run_investigation(query, chosen, with_vectors, use_llm, on_step=on_step)
    res, stats = entry["res"], entry["stats"]
    st.session_state["result"] = {"q": query, "res": res, "stats": stats, "sources": list(chosen)}

    ts = datetime.datetime.now().strftime("%H:%M")
    tenant = res.chain.tenant_id or "?"
    answer_short = re.sub(r"^\s*\**\s*", "", res.answer)[:80]
    hist_entry = {"q": query, "tenant": tenant, "answer": answer_short,
                  "ts": ts, "res": res, "stats": stats, "sources": list(chosen)}
    hist = st.session_state["history"]
    if not hist or hist[0]["q"] != query:
        hist.insert(0, hist_entry)
        if len(hist) > 20:
            hist.pop()


# ─────────────────────────────── navigation callbacks ───────────────────────
def _goto(query: str):
    st.session_state["q"] = query
    st.session_state["view"] = "result"
    st.session_state["pending"] = query


def _investigate():
    st.session_state["view"] = "result"
    st.session_state["pending"] = st.session_state["q"]


def _home():
    st.session_state["view"] = "home"
    st.session_state.pop("result", None)
    st.session_state.pop("pending", None)


def _restore(idx: int):
    entry = st.session_state["history"][idx]
    st.session_state["q"] = entry["q"]
    st.session_state["view"] = "result"
    st.session_state["result"] = {"q": entry["q"], "res": entry["res"],
                                   "stats": entry["stats"], "sources": entry.get("sources", [])}


def _delete_hist(idx: int):
    st.session_state["history"].pop(idx)


# ─────────────────────────────── sidebar ────────────────────────────────────
with st.sidebar:
    st.markdown(ui.brand_html(), unsafe_allow_html=True)

    # ── Corpus ──────────────────────────────────────────────────────────────
    available = [os.path.join(DATA_DIR, name) for name in SAMPLE_FILES
                 if os.path.isfile(os.path.join(DATA_DIR, name))]
    available += st.session_state["uploads"].paths()
    st.markdown('<div class="side-label">Corpus</div>', unsafe_allow_html=True)
    chosen = st.multiselect("Log files", available, default=available,
                            format_func=lambda p: os.path.basename(p).split("_", 1)[-1] if p in st.session_state["uploads"].paths() else os.path.basename(p), label_visibility="collapsed")

    # ── Upload log files ─────────────────────────────────────────────────────
    st.markdown('<div class="side-label">Upload logs</div>', unsafe_allow_html=True)
    uploaded = st.file_uploader(
        "Drop .log files", type=["log", "txt"],
        accept_multiple_files=True, label_visibility="collapsed",
        help="Upload any log file — the engine auto-detects the format and ingests immediately.")

    if uploaded:
        newly_added = []
        for uf in uploaded:
            data = uf.getvalue()
            dest, added = st.session_state["uploads"].save(uf.name, data)
            if added:
                newly_added.append((os.path.basename(dest).split("_", 1)[-1], data.count(b"\n")))

        if newly_added:
            # Invalidate caches so the new file auto-loads on next investigate
            st.session_state.pop("warm_key", None)
            st.session_state["engines"].clear()
            st.session_state["result_cache"].clear()
            # Build a friendly upload confirmation message
            msgs = [f"✓ {ui.esc(n)} — {l:,} lines ready" for n, l in newly_added]
            st.session_state["upload_status"] = msgs
            st.rerun()

    # Show upload confirmations (persist until next upload or page clear)
    for msg in st.session_state.get("upload_status", []):
        st.markdown(
            f'<div class="status-row" style="background:rgba(52,211,153,.10);'
            f'border:1px solid rgba(52,211,153,.3);margin-top:6px">'
            f'<span class="dot live"></span><span style="color:#6EE7B7;font-size:.8rem">'
            f'{msg}</span></div>', unsafe_allow_html=True)

    # ── AI Engine ────────────────────────────────────────────────────────────
    st.markdown('<div class="side-label">AI Engine</div>', unsafe_allow_html=True)
    live = llm_available()

    if live:
        # Provider access is opt-in: retrieved evidence can contain sensitive log data.
        use_llm = st.checkbox("Enable AI analysis", value=False,
                              help="Sends the question and selected log evidence to the configured model provider. "
                                   "Only enable this when you are authorized to share that data.")
        st.caption("AI analysis sends the question and selected log evidence to the configured model provider.")
        provider_label = settings.gemini_model if hasattr(settings, "gemini_model") else settings.provider
        if use_llm:
            st.markdown(
                f'<div class="status-row"><span class="dot live"></span>'
                f'<span style="font-size:.82rem">Connected &middot; <b>{ui.esc(provider_label)}</b></span></div>',
                unsafe_allow_html=True)
        else:
            st.markdown(
                '<div class="status-row" style="border-color:rgba(34,211,238,.3)">'
                '<span class="dot" style="background:#22D3EE;box-shadow:0 0 0 4px rgba(34,211,238,.16)"></span>'
                '<span style="font-size:.82rem;color:#67E8F9">Deterministic only &middot; instant</span></div>',
                unsafe_allow_html=True)
    else:
        use_llm = False
        st.markdown(
            '<div class="status-row"><span class="dot off"></span>'
            '<span style="font-size:.82rem;color:var(--muted)">No API key &middot; deterministic mode</span></div>',
            unsafe_allow_html=True)
        st.caption("Set GOOGLE_API_KEY in .env to enable AI synthesis.")

    use_vectors = st.checkbox("Semantic index", value=False,
                              help="Optional vector layer — not needed for the sample scenarios.")

    # Flag if the engine needs warming — actual warming happens in the main area
    # so the sidebar stays visible and the main area shows a proper loading screen.
    warm_key = (tuple(chosen), use_vectors)
    needs_warm = bool(chosen and st.session_state.get("warm_key") != warm_key)

    # ── Navigation (result view only) ────────────────────────────────────────
    if st.session_state["view"] == "result":
        st.markdown('<div class="side-label">Navigation</div>', unsafe_allow_html=True)
        st.button("← Overview", key="nav_back_side", on_click=_home,
                  use_container_width=True)

    # ── History ──────────────────────────────────────────────────────────────
    hist = st.session_state["history"]
    if hist:
        st.markdown('<div class="side-label">History</div>', unsafe_allow_html=True)
        for idx, entry in enumerate(hist):
            st.markdown(
                ui.hist_item_html(entry["q"], entry["tenant"],
                                  entry["answer"], entry["ts"]),
                unsafe_allow_html=True)
            hc1, hc2 = st.columns([0.78, 0.22])
            hc1.button("View", key=f"hv_{idx}", on_click=_restore, args=(idx,),
                       use_container_width=True)
            hc2.button("✕", key=f"hd_{idx}", on_click=_delete_hist, args=(idx,),
                       use_container_width=True, help="Remove from history")

    st.markdown(
        '<div class="side-foot">Deterministic-first RCA &middot; tenant isolation, '
        'template rarity and time ordering support investigation.<br><br>'
        'v1.0 &middot; Confidential</div>', unsafe_allow_html=True)


# ─────────────────────────────── result rendering ───────────────────────────
def render_result(res, stats, sources, chosen):
    """Present observations beside a deliberately qualified interpretation."""
    chain = res.chain
    trigger = chain.trigger
    roles = evidence_roles(chain)
    start, end = chain.window
    tenant = chain.tenant_id or "Not specified"
    st.markdown('<div class="investigation-kicker">INVESTIGATION / LOG ANALYSIS</div>'
                '<h1 class="investigation-title">Investigation brief</h1>'
                f'<p class="investigation-subtitle">{ui.esc(res.query)}</p>',
                unsafe_allow_html=True)
    if set(sources) != set(chosen):
        st.warning("The selected files have changed since this investigation. These results use the original files shown below. Run the investigation again to use the current selection.")
    st.markdown(
        '<div class="scope-strip">'
        f'<div><span>Tenant</span><strong>{ui.esc(tenant)}</strong></div>'
        f'<div><span>Analysis window</span><strong>{ui.esc(start or "Unknown")} → {ui.esc(end or "Unknown")}</strong></div>'
        f'<div><span>Evidence sample</span><strong>{len(res.evidence)} events</strong></div>'
        '<div><span>Data source</span><strong>Logs only</strong></div></div>',
        unsafe_allow_html=True)
    st.caption("Sources: " + (", ".join(source_names(sources)) or "Not recorded") + " · Timestamps as recorded; timezone not established.")
    for warning in res.warnings:
        st.warning(warning)

    left, right = st.columns([0.9, 1.1], gap="large")
    with left:
        st.markdown('<div class="workspace-label">INTERPRETATION</div>', unsafe_allow_html=True)
        if trigger:
            st.markdown(
                '<div class="hypothesis"><div class="hypothesis-label">LEADING HYPOTHESIS</div>'
                f'<h3>Investigate {ui.esc(trigger.component)}</h3>'
                f'<p>A rare {ui.esc(trigger.level)} event was selected as a possible trigger: '
                f'<strong>{ui.esc(trigger.message)}</strong></p>'
                f'<div class="hypothesis-ref">Event {trigger.event_id} · {ui.esc(trigger.ts)}</div></div>',
                unsafe_allow_html=True)
            st.caption("This is a heuristic candidate, not a proven root cause. Temporal order alone does not establish causation.")
        else:
            if "no investigation was run" in res.answer.lower():
                st.error(res.answer)
            else:
                st.info("No leading trigger was identified in the available evidence. This does not prove the service was healthy.")
        if trigger:
            st.markdown('#### Suggested next checks')
            st.caption("Investigation prompts, not verified findings or remediation instructions.")
            for check in suggested_checks(chain.trigger_class):
                st.write("• " + check)
        st.markdown('#### What remains unknown')
        st.write("Why the selected event occurred, whether it caused the reported impact, and whether other sources would change the conclusion.")
        if chain.symptoms:
            order = ("The selected trigger precedes the selected symptoms." if chain.chronology_verified
                     else "The selected events do not establish the expected time order.")
        else:
            order = "No symptom was selected, so trigger-to-symptom ordering cannot be checked."
        st.markdown('#### Sequence check')
        st.write(order + " This check does not establish causation.")
        if chain.notes:
            with st.expander("Analysis notes and exclusions", expanded=True):
                for note in chain.notes:
                    if not note.startswith("Chronology verified"):
                        st.write("• " + note)
        if res.llm_used:
            with st.expander("AI-generated interpretation"):
                st.caption("Generated text may contain unsupported interpretations or recommendations. Check each claim against the logs before acting.")
                st.markdown(res.narrative)

    with right:
        st.markdown('<div class="workspace-label">OBSERVATIONS</div>', unsafe_allow_html=True)
        st.markdown('### Event sequence')
        st.caption("A sample of retrieved events, ordered by timestamp. Labels describe the engine’s selection, not proven causes.")
        if not res.evidence:
            st.info("No evidence lines were retrieved for this investigation.")
        for e in sorted(res.evidence, key=lambda row: (row.ts, row.event_id)):
            role = roles.get(e.event_id, "Context")
            st.markdown(
                f'<div class="event-row"><div class="event-meta"><span>{ui.esc(e.ts)}</span>'
                f'<span class="event-role">{ui.esc(role)}</span><span>{ui.esc(e.level)} · #{e.event_id}</span></div>'
                f'<div class="event-component">{ui.esc(e.component)}</div>'
                f'<div class="event-message">{ui.esc(e.message)}</div></div>', unsafe_allow_html=True)
            with st.expander(f"Inspect event {e.event_id} · source and raw detail"):
                st.code(e.message, language=None)
                st.caption(f"Source: {e.citation()} · Tenant: {e.tenant_id}")
                if e.stack_trace:
                    st.code(e.stack_trace, language=None)
        with st.expander("Processing details"):
            st.write(f"{stats.events:,} log lines ingested · {stats.distinct_templates} templates · {stats.ingest_seconds:.2f}s ingestion")
            st.caption("Counts describe the ingested corpus, not necessarily the incident's impact.")


# ─────────────────────────────── HOME view ──────────────────────────────────
def view_home():
    st.markdown('<div class="home-eyebrow">INVESTIGATION WORKSPACE</div>'
                '<h1 class="home-title">Find the signal.<br>Follow the evidence.</h1>'
                '<p class="home-lead">Turn a noisy log corpus into a focused investigation. '
                'Review each observation before deciding what it means.</p>', unsafe_allow_html=True)
    st.markdown('<div class="home-label">START AN INVESTIGATION</div>', unsafe_allow_html=True)
    st.text_input("Incident question", key="q", placeholder="What happened, to which tenant, and when?")
    st.caption("Include a tenant and an incident time where possible. Choose log files in the sidebar.")
    st.button("Investigate logs", type="primary", on_click=_investigate)
    st.markdown('<div class="home-divider"></div><div class="home-label">EXPLORE THE SAMPLE DATA</div>'
                '<p class="home-support">Try a prepared investigation to see how the evidence is organized.</p>', unsafe_allow_html=True)
    for row in [SAMPLES[:2], SAMPLES[2:]]:
        cols = st.columns(2)
        for col, (tag, color, title, desc, q) in zip(cols, row):
            with col:
                st.markdown(ui.scard_html(tag, color, title, desc, q), unsafe_allow_html=True)
                st.button("Open example", key=f"s_{tag}", on_click=_goto, args=(q,),
                          use_container_width=True)


# ─────────────────────────────── RESULT view ────────────────────────────────
def view_result(chosen, use_vectors, use_llm):
    pending = st.session_state.pop("pending", None)

    # ── Loading state: show ONLY the live-steps panel (hide topbar/question/button)
    # so the whole content area is a clean, opaque progress screen with no bleed. ──
    if pending and chosen:
        title = "Analysing with Gemini…" if use_llm and live else "Investigating…"
        panel = st.empty()
        panel.markdown(ui.investigation_html(None, title, query=pending),
                       unsafe_allow_html=True)

        def _on_step(step: str) -> None:
            panel.markdown(ui.investigation_html(step, title, query=pending),
                           unsafe_allow_html=True)

        try:
            _run_and_store(pending, chosen, use_vectors, use_llm, on_step=_on_step)
        except Exception as e:
            panel.empty()
            st.error(f"Investigation failed: {e}\n\nTry refreshing the page or "
                     f"removing the corpus and re-adding it.")
            st.stop()
        panel.empty()  # clear the loader; results render below

    # ── Normal view (also the post-loading frame): topbar + question + results ──
    tc1, tc2 = st.columns([0.18, 0.82])
    with tc1:
        st.markdown('<div class="back-btn">', unsafe_allow_html=True)
        st.button("← Overview", key="nav_back_top", on_click=_home,
                  use_container_width=True)
        st.markdown('</div>', unsafe_allow_html=True)
    with tc2:
        st.markdown('<div class="topbar"><span class="crumb">Overview&nbsp;/&nbsp;'
                    '<b>Investigation</b></span></div>', unsafe_allow_html=True)

    with st.expander("Edit investigation question", expanded=not bool(st.session_state.get("result"))):
        st.text_input("Incident question", key="q")
        st.button("Investigate", type="primary", on_click=_investigate)

    if pending and not chosen:
        st.session_state.pop("result", None)
        st.markdown(ui.note_html(
            "No log files selected. Pick at least one in the Corpus section of the sidebar."),
            unsafe_allow_html=True)

    stored = st.session_state.get("result")
    if stored:
        render_result(stored["res"], stored["stats"], stored.get("sources", []), chosen)
    elif not pending:
        st.markdown(
            '<div class="empty rise"><div class="ring"><div class="core"></div></div>'
            '<h3>Enter a question and press Investigate</h3>'
            '<p>The engine retrieves evidence and proposes a hypothesis to investigate.</p></div>',
            unsafe_allow_html=True)


# ─────────────────────────────── corpus warm-up (main area) ─────────────────
# Warming happens here (not inside the sidebar block) so the sidebar stays
# visible and the main area shows an informative loading screen instead of
# being blank while the engine ingests the corpus.
if needs_warm:
    st.markdown(
        """
        <div style="display:flex;flex-direction:column;align-items:center;
                    justify-content:center;height:60vh;gap:1.4rem;text-align:center">
          <div style="font-size:2.6rem;animation:spin 1.1s linear infinite;
                      display:inline-block">⚙️</div>
          <div style="font-size:1.25rem;font-weight:600;color:#E8ECF6">
            Loading corpus…
          </div>
          <div style="font-size:.9rem;color:#64748B;max-width:340px">
            Ingesting log files, mining templates and building the structural index.
            This only happens once — queries will be instant afterwards.
          </div>
        </div>
        <style>
          @keyframes spin { from{transform:rotate(0deg)} to{transform:rotate(360deg)} }
        </style>
        """,
        unsafe_allow_html=True,
    )
    try:
        _engine_for(*warm_key)
        st.session_state["warm_key"] = warm_key
        st.session_state["upload_status"] = []
    except Exception as e:
        st.error(f"Failed to load corpus: {e}")
    st.rerun()

# ─────────────────────────────── router ─────────────────────────────────────
# st.empty() clears the previous view DOM instantly on navigation (no ghost content).
screen = st.empty()
with screen.container():
    if st.session_state["view"] == "home":
        view_home()
    else:
        view_result(chosen, use_vectors, use_llm)
