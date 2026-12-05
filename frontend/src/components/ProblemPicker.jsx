import { useEffect, useState } from "react";
import { listProblems } from "../api.js";

export default function ProblemPicker({ onStart, starting, error }) {
  const [problems, setProblems] = useState([]);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    listProblems()
      .then(setProblems)
      .catch(() => setLoadError("Cannot reach the backend. Is the server running on port 8000?"));
  }, []);

  return (
    <div className="picker">
      <h1>AI Technical Interview Simulator</h1>
      <p className="muted">Pick a problem. The AI interviewer will watch your code and chat, and give hints, never the answer.</p>
      {(loadError || error) && <div className="error static">{loadError || error}</div>}
      <div className="cards">
        {problems.map((p) => (
          <div className="card" key={p.id}>
            <div className="card-head">
              <strong>{p.title}</strong>
              <span className={`badge ${p.difficulty.toLowerCase()}`}>{p.difficulty}</span>
            </div>
            <p>{p.statement}</p>
            <button disabled={starting} onClick={() => onStart(p.id)}>
              {starting ? "Starting…" : "Start interview"}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
