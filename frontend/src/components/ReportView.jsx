import { useCallback, useEffect, useState } from "react";
import { fetchReport } from "../api.js";

const band = (score) => (score >= 8 ? "great" : score >= 6 ? "good" : score >= 4 ? "mid" : "low");

function Section({ s }) {
  return (
    <div className="rcard">
      <div className="rhead">
        <strong>{s.label}</strong>
        <span className={`rscore ${band(s.score)}`}>{s.score}/10</span>
      </div>
      <div className="bar"><div className={`fill ${band(s.score)}`} style={{ width: `${s.score * 10}%` }} /></div>
      <p>{s.summary}</p>
      {s.key === "complexity" && (
        <p className="muted">
          Your code: time {s.time}, space {s.space}. Optimal: time {s.optimal_time}, space {s.optimal_space}.
        </p>
      )}
      {s.cap_note && <p className="capnote">{s.cap_note}</p>}
      {s.evidence?.length > 0 && (
        <ul>{s.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
      )}
      <div className="weight muted">Weight in overall score: {Math.round(s.weight * 100)}%</div>
    </div>
  );
}

export default function ReportView({ session, onExit }) {
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setReport(await fetchReport(session.session_id, session.token));
    } catch (e) {
      setError(e.message || "Could not load the report.");
    } finally {
      setLoading(false);
    }
  }, [session]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return (
      <div className="picker">
        <h1>Interview ended</h1>
        <p className="muted">Generating your feedback report… this can take up to a minute.</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="picker">
        <h1>Interview ended</h1>
        <div className="error static">{error}</div>
        <button onClick={load}>Try again</button> <button className="danger" onClick={onExit}>New interview</button>
      </div>
    );
  }

  const r = report;
  return (
    <div className="picker report">
      <div className="noprint topbar">
        <button onClick={() => window.print()}>Print or save as PDF</button>
        <button className="danger" onClick={onExit}>Start a new interview</button>
      </div>
      <h1>Feedback report: {r.problem.title}</h1>

      {r.llm_assessed ? (
        <div className="overall">
          <div className={`big ${band(r.overall)}`}>{r.overall}<span>/10</span></div>
          <div><strong>{r.verdict}</strong><div className="muted">Weighted from the five areas below</div></div>
        </div>
      ) : (
        <div className="error static">
          The AI assessment is unavailable right now: {r.notice} Only the hint-usage score is shown.{" "}
          <button className="noprint" onClick={load}>Try again</button>
        </div>
      )}
      {r.llm_assessed && r.notice && <div className="error static">{r.notice}</div>}

      <div className="stats muted">
        {r.stats.duration_min} of {r.stats.allowed_min} min · {r.stats.candidate_messages} messages from you ·{" "}
        {r.stats.code_edits} code saves{r.stats.first_edit_min != null && ` · first edit at minute ${r.stats.first_edit_min}`}
        {r.stats.blocked_drafts > 0 && ` · ${r.stats.blocked_drafts} interviewer draft(s) blocked by guardrails`}
      </div>

      <div className="rgrid">{r.sections.map((s) => <Section key={s.key} s={s} />)}</div>

      {(r.strengths.length > 0 || r.improvements.length > 0) && (
        <div className="rgrid two">
          <div className="rcard"><strong>Strengths</strong><ul>{r.strengths.map((t, i) => <li key={i}>{t}</li>)}</ul></div>
          <div className="rcard"><strong>Next steps</strong><ul>{r.improvements.map((t, i) => <li key={i}>{t}</li>)}</ul></div>
        </div>
      )}

      {r.reference_approach && (
        <details className="rcard">
          <summary>Reference approach (revealed now that the interview is over)</summary>
          <p>{r.reference_approach}</p>
        </details>
      )}
      <p className="muted small">{r.disclaimer}</p>
    </div>
  );
}
