import { TenantChart, EvidenceChart, Hypotheses } from "./Analytics";
import { ReviewPanel, type Review } from "./ReviewPanel";
import { scenarios } from "./scenarios";
import type { Args } from "./types";
import { Icon } from "./Icon";
import React, { useState, useEffect, useCallback } from "react";
import { createRoot } from "react-dom/client";
import {
  Streamlit,
  withStreamlitConnection,
  ComponentProps,
} from "streamlit-component-lib";
import "./style.css";
const tabs = [
  "Playground",
  "Event trace",
  "Tenant overview",
  "Engine settings",
];
function App({ args }: ComponentProps) {
  const a = args as Args;
  const [tab, setTab] = useState(0);
  const [query, setQuery] = useState(a.query || "");
  const [selected, setSelected] = useState(a.selected || []);
  const [busy, setBusy] = useState(false);
  const [find, setFind] = useState("");
  const [mobile, setMobile] = useState(false);
  const [localError, setLocalError] = useState("");
  const [review, setReview] = useState<Review | null>(null);
  const updateReview = useCallback((value: Review) => setReview(value), []);
  const r = a.result;
  const isBusy = busy || !!a.pending;
  const ingestionReady = !a.ingestion || a.ingestion.state === "ready";
  const resultKey = JSON.stringify(
    r
      ? [
          r.query,
          r.tenant,
          r.window,
          r.sources,
          r.evidence.map((e) => [e.event_id, e.ts, e.message]),
        ]
      : null,
  );
  useEffect(() => {
    setReview(null);
  }, [resultKey]);
  const files = a.files || [];
  const tenants = a.tenants || [];
  useEffect(() => setQuery(a.query || ""), [a.query]);
  useEffect(() => setSelected(a.selected || []), [JSON.stringify(a.selected)]);
  useEffect(() => setBusy(false), [args]);
  useEffect(() => {
    const resize = () =>
      Streamlit.setFrameHeight(
        Math.max(960, document.documentElement.scrollHeight),
      );
    const o = new ResizeObserver(resize);
    o.observe(document.body);
    resize();
    return () => o.disconnect();
  }, []);
  function send(type: string, payload: object = {}) {
    Streamlit.setComponentValue({
      id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      type,
      ...payload,
    });
  }
  function investigate(q = query) {
    if (!ingestionReady) {
      setLocalError("Wait for ingestion to finish before investigating.");
      return;
    }
    if (!selected.length) {
      setLocalError("Select at least one log file before investigating.");
      return;
    }
    if (!q.trim()) {
      setLocalError("Enter an incident question.");
      return;
    }
    setLocalError("");
    setBusy(true);
    setQuery(q);
    send("investigate", { query: q, selected });
  }
  function toggle(id: string) {
    const next = selected.includes(id)
      ? selected.filter((x) => x !== id)
      : [...selected, id];
    setSelected(next);
    send("select_files", { selected: next });
  }
  async function upload(list: FileList | null) {
    if (!list) return;
    const fs = Array.from(list);
    if (fs.some((f) => f.size > 200 * 1024 * 1024)) {
      setLocalError("Each uploaded file must be smaller than 200 MB.");
      return;
    }
    const payload = await Promise.all(
      fs.map(
        (f) =>
          new Promise<{ name: string; base64: string }>((resolve, reject) => {
            const rd = new FileReader();
            rd.onload = () =>
              resolve({
                name: f.name,
                base64: String(rd.result).split(",")[1],
              });
            rd.onerror = reject;
            rd.readAsDataURL(f);
          }),
      ),
    );
    send("upload", { files: payload });
  }
  function exportResult() {
    if (!r) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify({ ...r, human_review: review }, null, 2)], {
        type: "application/json",
      }),
    );
    const el = document.createElement("a");
    el.href = url;
    el.download = "rca-investigation.json";
    el.click();
    URL.revokeObjectURL(url);
  }
  const evidence = [...(r?.evidence || [])]
    .sort((a, b) => a.ts.localeCompare(b.ts) || a.event_id - b.event_id)
    .filter((e) =>
      `${e.message} ${e.component} ${e.event_id}`
        .toLowerCase()
        .includes(find.toLowerCase()),
    );
  const trigger = r?.evidence.find((e) => e.event_id === r.trigger_id);
  function inspectEvent(eventId: number) {
    setFind("");
    requestAnimationFrame(() => {
      const event = document.getElementById(
        `event-${eventId}`,
      ) as HTMLDetailsElement | null;
      if (event) {
        event.open = true;
        event.scrollIntoView({ behavior: "smooth", block: "center" });
        event.querySelector("summary")?.focus();
      }
    });
  }
  const total = tenants.reduce((n, t) => n + t.events, 0);
  return (
    <div className="console">
      <div className="globalbar">
        <span className="deployment">
          <span className="tiny-dot" /> RCA Engine{" "}
          <span className="muted">/ Investigation console</span>
        </span>
        <div className="global-status">
          <span className="status-dot" />
          {isBusy ? "Investigation running" : "Local evidence workspace"}
          <span className="separator" />
          Streamlit host
        </div>
      </div>
      <aside className={mobile ? "sidebar open" : "sidebar"}>
        <div className="brand">
          <div className="brand-icon">
            <Icon kind="chip" />
          </div>
          <div>
            <strong>RCA ENGINE</strong>
            <small>Log intelligence console</small>
          </div>
          <button
            className="close-menu"
            onClick={() => setMobile(false)}
            aria-label="Close menu"
          >
            ×
          </button>
        </div>
        <section className="side-section">
          <div className="section-title">
            Multi-tenant corpus <span>{files.length}</span>
          </div>
          <div className="file-list">
            {files.map((f, i) => (
              <label
                className={`file-card ${selected.includes(f.id) ? "selected" : ""}`}
                key={f.id}
                style={
                  {
                    "--file-color": ["#f4b54c", "#ef7773", "#53cce1"][i % 3],
                  } as React.CSSProperties
                }
              >
                <input
                  type="checkbox"
                  checked={selected.includes(f.id)}
                  onChange={() => toggle(f.id)}
                />
                <div>
                  <strong>{f.name.replace(/\.log$/, "")}</strong>
                  <small>
                    {f.size > 1024 * 1024
                      ? `${(f.size / 1024 / 1024).toFixed(1)} MB`
                      : `${Math.round(f.size / 1024)} KB`}{" "}
                    <span>Log source</span>
                  </small>
                </div>
                <span className="file-check">
                  {selected.includes(f.id) ? "✓" : "+"}
                </span>
              </label>
            ))}
          </div>
        </section>
        <section className="side-section">
          <div className="section-title">Ingestion</div>
          <label
            className="upload-zone"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              upload(e.dataTransfer.files);
            }}
          >
            <Icon kind="upload" />
            <strong>Drop logs or browse files</strong>
            <span>.log, .txt · up to 200 MB per file</span>
            <span>Stored within this session</span>
            <input
              type="file"
              multiple
              accept=".log,.txt"
              onChange={(e) => upload(e.target.files)}
            />
          </label>
        </section>
        <section className="side-section">
          <div className="section-title">Analysis options</div>
          <div className="model-row">
            <Icon kind="chip" />
            <div>
              <strong>
                {a.ai_enabled
                  ? "AI-assisted analysis"
                  : "Deterministic analysis"}
              </strong>
              <small>
                {a.ai_available
                  ? "Model provider configured"
                  : "No provider key configured"}
              </small>
            </div>
          </div>
          <label className="check-row">
            <input
              type="checkbox"
              checked={a.ai_enabled}
              disabled={!a.ai_available}
              onChange={(e) =>
                send("settings", {
                  ai_enabled: e.target.checked,
                  vectors_enabled: a.vectors_enabled,
                })
              }
            />
            Enable AI analysis
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={a.vectors_enabled}
              onChange={(e) =>
                send("settings", {
                  ai_enabled: a.ai_enabled,
                  vectors_enabled: e.target.checked,
                })
              }
            />
            Semantic retrieval
          </label>
          <p className="small-note">
            AI analysis sends selected evidence to the configured model
            provider.
          </p>
        </section>
        <section className="side-section history">
          <div className="section-title">
            Investigation history <span>{a.history?.length || 0}</span>
          </div>
          {a.history?.length ? (
            a.history.map((h, i) => (
              <button
                className="history-item"
                key={i}
                onClick={() => {
                  send("restore", { index: i });
                  setTab(1);
                }}
              >
                <small>
                  {h.ts} <span>{h.tenant}</span>
                </small>
                <strong>{h.q}</strong>
              </button>
            ))
          ) : (
            <p className="small-note">
              Completed investigations appear here for this session.
            </p>
          )}
        </section>
        <div className="sidebar-footer">
          <span className="tiny-dot" /> Evidence first. Human reviewed.
        </div>
      </aside>
      <div className="workspace">
        <header className="workspace-header">
          <div className="workspace-context">
            <button
              className="menu-button"
              onClick={() => setMobile(true)}
              aria-label="Open navigation"
            >
              ☰
            </button>
            <span className="context-tag">Agentic diagnostics</span>
            <small>
              {selected.length} sources selected{" "}
              <span className="green">· Session isolated</span>
            </small>
          </div>
          <div className="workspace-navigation">
            <div className="summary">
              Tenants: <strong>{tenants.length}</strong>
              <span>•</span>Indexed:{" "}
              <strong>{total.toLocaleString()} events</strong>
              <span>•</span>Source: <strong>Logs</strong>
            </div>
            <nav aria-label="Workspace views">
              {tabs.map((t, i) => (
                <button
                  key={t}
                  onClick={() => setTab(i)}
                  className={tab === i ? "active" : ""}
                  aria-current={tab === i ? "page" : undefined}
                >
                  <Icon kind={["bolt", "trace", "grid", "settings"][i]} />
                  {t}
                </button>
              ))}
            </nav>
          </div>
        </header>
        <main>
          {a.ingestion && a.ingestion.state !== "ready" && (
            <div
              className={`ingestion-banner ${a.ingestion.state}`}
              role={
                ["failed", "missing"].includes(a.ingestion.state)
                  ? "alert"
                  : "status"
              }
            >
              <div>
                <strong>
                  {a.ingestion.state === "failed"
                    ? "Ingestion failed"
                    : a.ingestion.state === "missing"
                      ? "The corpus index is unavailable"
                      : a.ingestion.state === "idle"
                        ? "Select a log corpus"
                        : "Indexing the selected corpus"}
                </strong>
                <p>
                  {a.ingestion.error ||
                    a.ingestion.message ||
                    (a.ingestion.state === "queued"
                      ? "Waiting for an ingestion worker. You can continue exploring the console."
                      : a.ingestion.state === "running"
                        ? "Logs are being parsed and stored in the background. Investigation becomes available when the corpus is ready."
                        : a.ingestion.state === "idle"
                          ? "Select a file in the sidebar, use the sample logs, or run a prepared scenario below."
                          : "Check the selected files and retry.")}
                </p>
              </div>
              {a.ingestion.state === "idle" && (
                <button onClick={() => { setLocalError(""); send("use_samples"); }}>Use sample logs</button>
              )}
              {["failed", "missing"].includes(a.ingestion.state) && (
                <button onClick={() => send("retry_ingestion")}>
                  Retry ingestion
                </button>
              )}
              {["queued", "running"].includes(a.ingestion.state) && (
                <span className="badge cyan">
                  {a.ingestion.state === "queued" ? "Queued" : "Running"}
                </span>
              )}
            </div>
          )}

          {(a.error || localError) && (
            <div className="error-alert" role="alert">
              {a.error || localError}
            </div>
          )}
          {tab === 0 && (
            <>
              <div className="intro">
                <h1>Root cause investigation for multi-tenant logs</h1>
                <p>
                  Separate rare events from repetitive traffic. Follow the
                  sequence, inspect the evidence, and test the hypothesis.
                </p>
              </div>
              <div className="workflow-strip">
                {[
                  ["01", "Ingest & isolate", "Parse logs and group by tenant"],
                  ["02", "Rank & order", "Find rare signals in time"],
                  [
                    "03",
                    "Review & investigate",
                    "Trace every observation to its source",
                  ],
                ].map(([n, t, d]) => (
                  <div key={n}>
                    <span>{n}</span>
                    <section>
                      <strong>{t}</strong>
                      <small>{d}</small>
                    </section>
                  </div>
                ))}
              </div>
              <div className="section-heading">
                <h2>Investigation console</h2>
                <span>Question → evidence → hypothesis</span>
              </div>
              <div className="panel investigation">
                <form
                  className="query-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    investigate();
                  }}
                >
                  <label htmlFor="query">What are you investigating?</label>
                  <div className="query-controls">
                    <input
                      id="query"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      placeholder="Describe the incident, tenant, and time…"
                    />
                    <button
                      className="primary"
                      disabled={isBusy || !ingestionReady}
                      type="submit"
                    >
                      <Icon kind="bolt" />
                      {isBusy ? "Investigating…" : "Investigate"}
                    </button>
                  </div>
                </form>
                <div className="console-preview">
                  <div>
                    <h3>
                      {r
                        ? "Latest investigation"
                        : "From logs to an evidence-backed hypothesis"}
                    </h3>
                    {r ? (
                      <>
                        <p className="result-answer">{r.answer}</p>
                        <button
                          className="link-button"
                          onClick={() => setTab(1)}
                        >
                          Open event trace <span>↗</span>
                        </button>
                      </>
                    ) : (
                      <div className="process-list">
                        <p>
                          <span className="process-dot" />
                          Choose the log sources you want to analyze
                        </p>
                        <p>
                          <span className="process-dot" />
                          Ask about a tenant, symptom, or incident window
                        </p>
                        <p>
                          <span className="process-dot" />
                          Review the selected events and their original source
                        </p>
                      </div>
                    )}
                  </div>
                  <div className="sequence-preview">
                    <h3>Evidence path</h3>
                    <div className="mini-flow">
                      <div>
                        Rare event
                        <br />
                        <small>Candidate</small>
                      </div>
                      <span>→</span>
                      <div>
                        State change
                        <br />
                        <small>Observed</small>
                      </div>
                      <span>→</span>
                      <div>
                        Later pattern
                        <br />
                        <small>To investigate</small>
                      </div>
                    </div>
                    <div className="truth-note">
                      Sequence describes time order. Causation requires
                      independent confirmation.
                    </div>
                  </div>
                </div>
              </div>
              <div className="section-heading">
                <h2>Prepared investigations</h2>
                <span>Uses bundled sample logs</span>
              </div>
              <div className="scenario-grid">
                {scenarios.map((s, i) => (
                  <article className={`scenario ${s.color}`} key={s.title}>
                    <span className="badge">{s.tag}</span>
                    <h3>{s.title}</h3>
                    <p>{s.text}</p>
                    <div className="scenario-bottom">
                      <span>Sample {String(i + 1).padStart(2, "0")}</span>
                      <button
                        onClick={() => {
                          setLocalError("");
                          setBusy(true);
                          setQuery(s.query);
                          send("run_scenario", { index: i });
                          setTab(1);
                        }}
                        disabled={isBusy}
                      >
                        Run scenario
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            </>
          )}
          {tab === 1 && (
            <>
              <div className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>{r ? `Event trace · ${r.tenant}` : "Event trace"}</h2>
                    <p>
                      {r?.query ||
                        "Run an investigation to inspect its selected event sequence."}
                    </p>
                  </div>
                  {r && (
                    <button onClick={exportResult}>
                      <Icon kind="download" />
                      Export trace
                    </button>
                  )}
                </div>
                {r ? (
                  <>
                    <div className="trace-meta">
                      <span>
                        Window{" "}
                        <strong>
                          {r.window?.join(" → ") || "Unspecified"}
                        </strong>
                      </span>
                      <span>
                        <strong>{r.evidence.length}</strong> sampled events
                      </span>
                      <span className="amber-text">
                        Hypothesis · requires review
                      </span>
                    </div>
                    <div className="trace-stage">
                      {[...r.evidence]
                        .sort(
                          (a, b) =>
                            a.ts.localeCompare(b.ts) || a.event_id - b.event_id,
                        )
                        .filter((e) => e.role && e.role !== "Context")
                        .slice(0, 5)
                        .map((e, i) => (
                          <React.Fragment key={e.event_id}>
                            {i > 0 && <div className="trace-arrow">→</div>}
                            <a
                              href={`#event-${e.event_id}`}
                              onClick={(event) => {
                                event.preventDefault();
                                inspectEvent(e.event_id);
                              }}
                              className={`trace-node ${e.event_id === r.trigger_id ? "candidate" : ""}`}
                            >
                              <span>{e.role}</span>
                              <strong>
                                {e.component.split(".").slice(-1)[0]}
                              </strong>
                              <p>{e.message}</p>
                              <small>
                                #{e.event_id} · {e.ts.split(" ")[1] || e.ts}
                              </small>
                            </a>
                          </React.Fragment>
                        ))}
                      {!r.evidence.length && (
                        <div className="empty-state">
                          <h3>No events retrieved</h3>
                          <p>
                            Review the analysis notes and check your tenant,
                            time window, and selected files.
                          </p>
                        </div>
                      )}
                    </div>
                    <div className="trace-disclaimer">
                      Arrows indicate chronological order, not proven causal
                      relationships. Timestamps are displayed as recorded.
                    </div>
                  </>
                ) : (
                  <div className="empty-state">
                    <Icon kind="trace" />
                    <h3>Your investigation starts with a question</h3>
                    <p>
                      Choose your sources, then open the playground to run an
                      investigation.
                    </p>
                    <button onClick={() => setTab(0)}>Open playground</button>
                  </div>
                )}
              </div>
              {r && (
                <div className="detail-grid">
                  <section className="panel">
                    <div className="panel-heading">
                      <h2>Source evidence</h2>
                      <label className="search">
                        <Icon kind="search" />
                        <input
                          aria-label="Search evidence"
                          placeholder="Search evidence…"
                          value={find}
                          onChange={(e) => setFind(e.target.value)}
                        />
                      </label>
                    </div>
                    <div className="evidence-list">
                      {evidence.map((e) => (
                        <details
                          id={`event-${e.event_id}`}
                          key={e.event_id}
                          open={e.event_id === r.trigger_id}
                        >
                          <summary>
                            <span className={`level ${e.level.toLowerCase()}`}>
                              {e.level}
                            </span>
                            <span className="event-title">{e.message}</span>
                            <span className="event-id">#{e.event_id}</span>
                          </summary>
                          <div className="evidence-detail">
                            <span className="evidence-role">
                              {e.role || "Context"}
                            </span>
                            <p>
                              {e.ts} · {e.component}
                            </p>
                            <code>
                              {e.source_file}:{e.raw_line_no}
                            </code>
                            {e.stack_trace && <pre>{e.stack_trace}</pre>}
                          </div>
                        </details>
                      ))}
                      {!evidence.length && (
                        <p className="empty-inline">No matching evidence.</p>
                      )}
                    </div>
                  </section>
                  <section className="panel">
                    <div className="panel-heading">
                      <h2>Interpretation & review</h2>
                    </div>
                    <div className="interpretation">
                      <span className="badge amber">Leading hypothesis</span>
                      <p className="result-answer">{r.answer}</p>
                      <h3>Analysis notes</h3>
                      {r.notes?.map((n, i) => (
                        <p className="analysis-note" key={i}>
                          {n}
                        </p>
                      ))}
                      {r.llm_used && r.narrative && (
                        <details className="narrative">
                          <summary>AI-generated interpretation</summary>
                          <p className="muted">
                            Generated text needs review against the source
                            evidence.
                          </p>
                          <div>{r.narrative}</div>
                        </details>
                      )}
                      <h3>What remains unknown</h3>
                      <p className="muted">
                        The logs alone do not establish why the candidate event
                        occurred or whether it caused the reported impact.
                        Compare metrics, traces, and recent changes before
                        acting.
                      </p>
                      {trigger && (
                        <p className="source-ref">
                          Start with event #{trigger.event_id} in{" "}
                          {trigger.source_file}:{trigger.raw_line_no}.
                        </p>
                      )}
                    </div>
                  </section>
                </div>
              )}
              {r && <EvidenceChart events={r.evidence} />}
              {r?.hypotheses && (
                <Hypotheses
                  items={r.hypotheses}
                  availableIds={r.evidence.map((e) => e.event_id)}
                  onInspect={inspectEvent}
                />
              )}
              {r && (
                <ReviewPanel
                  result={r}
                  value={review}
                  onChange={updateReview}
                />
              )}
            </>
          )}
          {tab === 2 && (
            <>
              <TenantChart tenants={tenants} />
              <div className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>Tenant signal overview</h2>
                    <p>
                      Observed event counts in the currently indexed corpus.
                      Counts do not establish service health.
                    </p>
                  </div>
                  <span className="badge cyan">{tenants.length} tenants</span>
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Tenant</th>
                        <th>Log volume</th>
                        <th>Errors / fatal</th>
                        <th>Warnings</th>
                        <th>Error share</th>
                        <th>Investigate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {tenants.map((t) => (
                        <tr key={t.tenant}>
                          <td>
                            <strong>{t.tenant}</strong>
                          </td>
                          <td>{t.events.toLocaleString()} events</td>
                          <td className={t.errors ? "red-text" : ""}>
                            {t.errors.toLocaleString()}
                          </td>
                          <td>{t.warnings.toLocaleString()}</td>
                          <td>
                            <div className="error-bar">
                              <i
                                style={{
                                  width: `${t.events ? (t.errors / t.events) * 100 : 0}%`,
                                }}
                              />
                            </div>
                            <span className="muted">
                              {t.events
                                ? ((100 * t.errors) / t.events).toFixed(1)
                                : "0.0"}
                              %
                            </span>
                          </td>
                          <td>
                            <button
                              onClick={() => {
                                setQuery(
                                  `What failures are observed for ${t.tenant}?`,
                                );
                                setTab(0);
                              }}
                            >
                              Inspect tenant
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {!tenants.length && (
                  <div className="empty-state">
                    <h3>No indexed tenants</h3>
                    <p>Select or upload logs to populate this overview.</p>
                  </div>
                )}
              </div>
              <div className="method-note">
                <Icon kind="grid" />
                <div>
                  <h3>Volume is a signal to inspect, not a verdict</h3>
                  <p>
                    A high error count may represent expected rejection traffic.
                    A single rare event can be worth investigating. Use the
                    event trace to evaluate the evidence within the tenant’s
                    scope.
                  </p>
                </div>
              </div>
            </>
          )}
          {tab === 3 && (
            <>
              <div className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>Engine settings & analysis boundaries</h2>
                    <p>
                      Configure available retrieval options for the current
                      session.
                    </p>
                  </div>
                  <span className="badge">Session settings</span>
                </div>
                <div className="settings-grid">
                  <section>
                    <h3>Analysis mode</h3>
                    <label className="setting-toggle">
                      <input
                        type="checkbox"
                        checked={a.ai_enabled}
                        disabled={!a.ai_available}
                        onChange={(e) =>
                          send("settings", {
                            ai_enabled: e.target.checked,
                            vectors_enabled: a.vectors_enabled,
                          })
                        }
                      />
                      <div>
                        <strong>AI-assisted interpretation</strong>
                        <p>
                          Send the question and selected evidence to the
                          configured provider.{" "}
                          {a.ai_available
                            ? "Provider is configured."
                            : "No model provider is configured."}
                        </p>
                      </div>
                    </label>
                    <label className="setting-toggle">
                      <input
                        type="checkbox"
                        checked={a.vectors_enabled}
                        onChange={(e) =>
                          send("settings", {
                            ai_enabled: a.ai_enabled,
                            vectors_enabled: e.target.checked,
                          })
                        }
                      />
                      <div>
                        <strong>Semantic retrieval</strong>
                        <p>
                          Use the optional local vector index alongside
                          structural retrieval.
                        </p>
                      </div>
                    </label>
                  </section>
                  <section>
                    <h3>Evidence safeguards</h3>
                    <div className="safeguard">
                      <span>✓</span>
                      <div>
                        <strong>Session-scoped uploads</strong>
                        <p>
                          Uploaded files and data-bearing engines are kept
                          within the session.
                        </p>
                      </div>
                    </div>
                    <div className="safeguard">
                      <span>✓</span>
                      <div>
                        <strong>Explicit time scope</strong>
                        <p>
                          Clock hints use a disclosed window. Ambiguous dates
                          stop the investigation.
                        </p>
                      </div>
                    </div>
                    <div className="safeguard">
                      <span>✓</span>
                      <div>
                        <strong>Limited reference checks</strong>
                        <p>
                          Referenced event IDs can be checked for existence.
                          This does not verify claim support or causation.
                        </p>
                      </div>
                    </div>
                  </section>
                </div>
              </div>
              <div className="panel pipeline">
                <h2>Investigation pipeline</h2>
                <div>
                  {[
                    "Log input",
                    "Template mining",
                    "Tenant partition",
                    "Rarity ranking",
                    "Time ordering",
                    "Evidence review",
                  ].map((n, i) => (
                    <React.Fragment key={n}>
                      {i > 0 && <span>→</span>}
                      <strong>{n}</strong>
                    </React.Fragment>
                  ))}
                </div>
                <p>
                  Deterministic retrieval runs without model calls when AI
                  analysis is disabled.
                </p>
              </div>
            </>
          )}
        </main>
        <footer>
          <span>Drain3 · Template mining</span>
          <span>DuckDB · Structural store</span>
          <span>Rarity index</span>
          <span>Optional semantic retrieval</span>
          <span>Python engine · React console</span>
        </footer>
      </div>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  React.createElement(withStreamlitConnection(App)),
);
