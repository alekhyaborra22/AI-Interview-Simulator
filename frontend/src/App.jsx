import { useState } from "react";
import ProblemPicker from "./components/ProblemPicker.jsx";
import Interview from "./Interview.jsx";
import { createSession } from "./api.js";

const KEY = "interview_session";

function loadSaved() {
  try {
    return JSON.parse(sessionStorage.getItem(KEY));
  } catch {
    return null;
  }
}

export default function App() {
  // Saved in sessionStorage so a page refresh RESUMES the interview (reconnect + replay).
  const [session, setSession] = useState(loadSaved);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  const start = async (problemId) => {
    setStarting(true);
    setError("");
    try {
      const s = await createSession(problemId);
      sessionStorage.setItem(KEY, JSON.stringify(s));
      setSession(s);
    } catch {
      setError("Could not start the interview. Is the backend running?");
    } finally {
      setStarting(false);
    }
  };

  const exit = () => {
    sessionStorage.removeItem(KEY);
    setSession(null);
  };

  if (session) return <Interview key={session.session_id} session={session} onExit={exit} />;
  return <ProblemPicker onStart={start} starting={starting} error={error} />;
}
