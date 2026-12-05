import { API_URL } from "./config.js";

async function request(path, options) {
  const res = await fetch(API_URL + path, options);
  if (!res.ok) throw new Error(`Server returned ${res.status}`);
  return res.json();
}

export const listProblems = () => request("/api/problems");

export const createSession = (problemId) =>
  request("/api/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ problem_id: problemId }),
  });

export async function fetchReport(sessionId, token) {
  const res = await fetch(`${API_URL}/api/sessions/${sessionId}/report`, {
    method: "POST",
    headers: { "X-Session-Token": token },
  });
  if (!res.ok) {
    let msg = `Server returned ${res.status}`;
    try {
      const body = await res.json();
      if (body.detail) msg = body.detail;
    } catch {
      /* keep the generic message */
    }
    throw new Error(msg);
  }
  return res.json();
}
