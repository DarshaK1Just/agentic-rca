import type { Args, Evidence, Hypothesis } from "./types";

export function TenantChart({ tenants }: { tenants: Args["tenants"] }) {
  const rows = [...tenants].sort((a, b) => b.events - a.events).slice(0, 12);
  const max = Math.max(1, ...rows.map((r) => r.events));
  return (
    <section className="panel analytics-panel">
      <div className="panel-heading">
        <div>
          <h2>Tenant volume & error composition</h2>
          <p>
            Indexed corpus counts. Top 12 tenants by volume; not an
            incident-impact estimate.
          </p>
        </div>
        <span className="chart-legend">
          <i />
          All events <i className="red" />
          Errors / fatal
        </span>
      </div>
      {!rows.length ? (
        <p className="empty-inline">Index log files to view tenant counts.</p>
      ) : (
        <svg
          viewBox={`0 0 1000 ${60 + rows.length * 38}`}
          role="img"
          aria-labelledby="tenant-chart-title"
        >
          <title id="tenant-chart-title">
            Observed log volume and errors per tenant
          </title>
          {rows.map((r, i) => (
            <g key={r.tenant} transform={`translate(0,${28 + i * 38})`}>
              <text x="18" y="13">
                {r.tenant}
              </text>
              <rect
                x="180"
                y="0"
                width={Math.max(1, (r.events / max) * 650)}
                height="18"
                rx="2"
                className="volume-bar"
              />
              <rect
                x="180"
                y="0"
                width={(r.errors / max) * 650}
                height="18"
                rx="2"
                className="error-count-bar"
              />
              <text x="855" y="13">
                {r.events.toLocaleString()} / {r.errors.toLocaleString()} errors
              </text>
              <title>
                {r.tenant}: {r.events} events, {r.errors} errors or fatal,{" "}
                {r.warnings} warnings
              </title>
            </g>
          ))}
        </svg>
      )}
    </section>
  );
}

export function EvidenceChart({ events }: { events: Evidence[] }) {
  const timed = events
    .map((e) => ({
      ...e,
      time: Date.parse(e.ts.replace(" ", "T").replace(/Z$/, "")),
    }))
    .filter((e) => Number.isFinite(e.time));
  const low = Math.min(...timed.map((e) => e.time)),
    high = Math.max(...timed.map((e) => e.time));
  const bins = Array.from({ length: 12 }, () => ({ all: 0, errors: 0 }));
  for (const e of timed) {
    const i = Math.min(
      11,
      Math.floor(((e.time - low) / Math.max(1, high - low)) * 12),
    );
    bins[i].all++;
    if (["ERROR", "FATAL"].includes(e.level)) bins[i].errors++;
  }
  const max = Math.max(1, ...bins.map((b) => b.all));
  const ordered = [...timed].sort((a, b) => a.time - b.time);
  return (
    <section className="panel analytics-panel">
      <div className="panel-heading">
        <div>
          <h2>Evidence timing</h2>
          <p>
            Distribution of {timed.length} retrieved events across 12 equal time
            bins. A bounded evidence sample, not the source traffic rate.
          </p>
        </div>
        <span className="chart-legend">
          <i />
          Sampled events <i className="red" />
          Errors / fatal
        </span>
      </div>
      {!timed.length ? (
        <p className="empty-inline">No timestamped evidence is available.</p>
      ) : (
        <svg
          viewBox="0 0 1000 155"
          role="img"
          aria-labelledby="evidence-chart-title"
        >
          <title id="evidence-chart-title">
            Timestamp distribution of sampled evidence
          </title>
          <line x1="25" x2="975" y1="110" y2="110" className="chart-axis" />
          {bins.map((b, i) => (
            <g key={i}>
              <rect
                x={35 + i * 78}
                y={110 - (b.all / max) * 80}
                width="48"
                height={(b.all / max) * 80}
                rx="2"
                className="volume-bar"
              />
              <rect
                x={35 + i * 78}
                y={110 - (b.errors / max) * 80}
                width="48"
                height={(b.errors / max) * 80}
                rx="2"
                className="error-count-bar"
              />
              <text
                x={59 + i * 78}
                y={Math.max(19, 103 - (b.all / max) * 80)}
                textAnchor="middle"
              >
                {b.all}
              </text>
              <title>
                Bin {i + 1}: {b.all} sampled events, {b.errors} errors or fatal
              </title>
            </g>
          ))}
          <text x="25" y="140">
            {ordered[0].ts}
          </text>
          <text x="975" y="140" textAnchor="end">
            {ordered[ordered.length - 1].ts}
          </text>
        </svg>
      )}
    </section>
  );
}

export function Hypotheses({
  items,
  onInspect,
  availableIds,
}: {
  items: Hypothesis[];
  availableIds: number[];
  onInspect: (id: number) => void;
}) {
  if (!items.length) return null;
  return (
    <section className="panel hypotheses-panel">
      <div className="panel-heading">
        <div>
          <h2>Competing explanations</h2>
          <p>
            Rule-based candidate rankings. Scores are not probabilities or
            independent proof.
          </p>
        </div>
        <span className="badge amber">{items.length} candidates</span>
      </div>
      <div className="hypothesis-grid">
        {items.map((h, i) => (
          <article
            key={h.event_id}
            className={i === 0 ? "leading-candidate" : ""}
          >
            <div className="hypothesis-top">
              <span className="badge">
                {i === 0 ? "Top ranked candidate" : "Alternative"}
              </span>
              <button
                disabled={!availableIds.includes(h.event_id)}
                onClick={() => onInspect(h.event_id)}
              >
                {availableIds.includes(h.event_id)
                  ? `Inspect #${h.event_id}`
                  : `#${h.event_id} not in sample`}
              </button>
            </div>
            <h3>
              {h.title ||
                h.mechanism ||
                h.component ||
                h.failure_class ||
                `Event #${h.event_id}`}
            </h3>
            {h.score !== undefined && (
              <p className="ranking-score">Heuristic rank score: {h.score}</p>
            )}
            <h4>Supporting observations</h4>
            <ul>
              {h.reasons?.map((reason, index) => (
                <li key={index}>{reason}</li>
              ))}
            </ul>
            <h4>Contradictions & gaps</h4>
            <ul>
              {[...(h.contradictions || []), ...(h.evidence_gaps || [])].length ? (
                [...(h.contradictions || []), ...(h.evidence_gaps || [])].map((reason, index) => (
                  <li key={index}>{reason}</li>
                ))
              ) : (
                <li>
                  No contradiction identified by these rules. Missing evidence
                  may still change the ranking.
                </li>
              )}
            </ul>
            {!!h.next_checks?.length && (
              <>
                <h4>Checks to discriminate</h4>
                <ul>
                  {h.next_checks.map((check, index) => (
                    <li key={index}>{check}</li>
                  ))}
                </ul>
              </>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}
