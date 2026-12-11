import type { Result } from "./types";
export type Review = { status: string; note: string; checked: string[] };
export function ReviewPanel({
  result,
  onChange,
  value,
}: {
  result: Result;
  value: Review | null;
  onChange: (review: Review) => void;
}) {
  const review = value || { status: "Unreviewed", note: "", checked: [] };
  const setReview = onChange;
  const trigger = result.evidence.find((e) => e.event_id === result.trigger_id);
  const database =
    trigger &&
    /database|datasource|connection.*pool/i.test(
      `${trigger.component} ${trigger.message}`,
    );
  const checks = [
    {
      id: "scope",
      label: "Confirm tenant, time window, and source coverage",
      detail:
        "Check that the selected logs describe the incident being investigated.",
    },
    {
      id: "corroborate",
      label: database
        ? "Compare pool usage with database capacity and active connections"
        : "Inspect the component’s metrics and dependency health",
      detail:
        "Find independent evidence that supports or contradicts this candidate.",
    },
    {
      id: "changes",
      label: "Compare recent deployments and configuration changes",
      detail: "Inspect change history without modifying production.",
    },
  ];
  return (
    <section className="panel review-panel">
      <div className="panel-heading">
        <div>
          <h2>Human review & next checks</h2>
          <p>
            Your annotations apply to this investigation in this browser view.
            They are not engine verdicts.
          </p>
        </div>
        <span className="review-status">{review.status}</span>
      </div>
      <div className="review-layout">
        <section>
          <label className="review-label" htmlFor="review-status">
            Flag this investigation
          </label>
          <select
            id="review-status"
            value={review.status}
            onChange={(e) => setReview({ ...review, status: e.target.value })}
          >
            {[
              "Unreviewed",
              "Needs more evidence",
              "Candidate rejected",
              "Ready for team review",
            ].map((status) => (
              <option key={status}>{status}</option>
            ))}
          </select>
          <label className="review-label" htmlFor="review-note">
            Reviewer note
          </label>
          <textarea
            id="review-note"
            maxLength={2000}
            placeholder="What needs confirmation? Which evidence conflicts with the candidate?"
            value={review.note}
            onChange={(e) => setReview({ ...review, note: e.target.value })}
          />
          <p className="review-boundary">
            Local annotations only. Export the trace to keep a copy; refreshing
            may clear them.
          </p>
        </section>
        <section>
          <h3>Read-only verification checklist</h3>
          <p className="muted">
            Checking an item records your review. It does not verify a fix or
            execute an action.
          </p>
          {checks.map((check) => (
            <label className="verification-check" key={check.id}>
              <input
                type="checkbox"
                checked={review.checked.includes(check.id)}
                onChange={(e) =>
                  setReview({
                    ...review,
                    checked: e.target.checked
                      ? [...review.checked, check.id]
                      : review.checked.filter((id) => id !== check.id),
                  })
                }
              />
              <span>
                <strong>{check.label}</strong>
                <small>{check.detail}</small>
              </span>
            </label>
          ))}
          <div className="mitigation-boundary">
            <strong>Before mitigation</strong>
            <p>
              Have the owning engineer review the candidate, choose a reversible
              change, and define rollback and verification steps. This console
              does not execute production changes.
            </p>
          </div>
        </section>
      </div>
    </section>
  );
}
