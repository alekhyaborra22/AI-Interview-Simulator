import { useCallback, useRef, useState } from "react";
import CodeEditor from "./components/CodeEditor.jsx";
import ChatPanel from "./components/ChatPanel.jsx";
import Timer from "./components/Timer.jsx";
import ReportView from "./components/ReportView.jsx";
import { useInterviewSocket } from "./hooks/useInterviewSocket.js";

const STATUS_LABEL = {
  connecting: "Connecting…",
  open: "Connected",
  reconnecting: "Reconnecting…",
  closed: "Disconnected",
};

export default function Interview({ session, onExit }) {
  const [problem, setProblem] = useState(session.problem);
  const [messages, setMessages] = useState([]);
  const [streamText, setStreamText] = useState("");
  const [thinking, setThinking] = useState(false);
  const [error, setError] = useState("");
  const [ended, setEnded] = useState(false);
  const [timerAnchor, setTimerAnchor] = useState(null);
  const [initialCode, setInitialCode] = useState(null);
  const [hintLevel, setHintLevel] = useState(1);

  const codeRef = useRef("");
  const readyOnce = useRef(false);
  const streamRef = useRef("");
  const sendRef = useRef(null);

  const onEvent = useCallback((ev) => {
    const p = ev.payload || {};
    switch (ev.type) {
      case "session_ready":
        setProblem(p.problem);
        setHintLevel(p.hint_level || 1);
        setMessages(p.transcript.map((m) => ({ role: m.role, content: m.content, interrupted: m.interrupted })));
        setTimerAnchor({ remaining: p.duration_s - p.elapsed_s, at: Date.now() });
        streamRef.current = "";
        setStreamText("");
        setThinking(false);
        if (!readyOnce.current) {
          readyOnce.current = true;
          codeRef.current = p.code;
          setInitialCode(p.code);
        } else {
          // Reconnected: push whatever the candidate typed while we were offline.
          sendRef.current?.("code_update", { code: codeRef.current });
        }
        break;
      case "ai_thinking":
        setThinking(true);
        streamRef.current = "";
        setStreamText("");
        break;
      case "ai_token":
        setThinking(false);
        streamRef.current += p.delta;
        setStreamText(streamRef.current);
        break;
      case "ai_done": {
        if (p.hint_level) setHintLevel(p.hint_level);
        const text = streamRef.current;
        streamRef.current = "";
        setStreamText("");
        setThinking(false);
        if (text) setMessages((m) => [...m, { role: "interviewer", content: text }]);
        break;
      }
      case "error":
        setError(p.message || "Something went wrong.");
        if (p.code !== "turn_in_progress") setThinking(false);
        if (p.code === "session_ended") setEnded(true);
        break;
      case "interview_ended":
        setEnded(true);
        break;
      default:
        break; // pong etc.
    }
  }, []);

  const { status, send } = useInterviewSocket({
    sessionId: session.session_id,
    token: session.token,
    onEvent,
  });
  sendRef.current = send;

  const handleCode = (code) => send("code_update", { code });

  const handleChat = (text) => {
    // Flush the latest code first so the interviewer sees exactly what is on screen.
    send("code_update", { code: codeRef.current });
    if (!send("chat_message", { text })) return false;
    setMessages((m) => [...m, { role: "candidate", content: text }]);
    setThinking(true);
    return true;
  };

  const endInterview = () => {
    if (!window.confirm("End the interview now?")) return;
    if (!send("end_interview", {})) setEnded(true);
  };

  if (ended) return <ReportView session={session} onExit={onExit} />;

  const canSend = status === "open" && !thinking && !streamText;

  return (
    <div className="interview">
      <header>
        <div className="title">
          <strong>{problem.title}</strong>
          <span className={`badge ${problem.difficulty.toLowerCase()}`}>{problem.difficulty}</span>
        </div>
        <Timer anchor={timerAnchor} />
        <span className="level" title="The server raises the hint level only when you are stuck">Hint level {hintLevel}/4</span>
        <span className={`status ${status}`}>{STATUS_LABEL[status]}</span>
        <button className="danger" onClick={endInterview}>End interview</button>
      </header>
      <div className="main">
        <section className="left">
          <div className="statement">{problem.statement}</div>
          <div className="editor">
            {initialCode !== null ? (
              <CodeEditor initialCode={initialCode} onLiveChange={(c) => { codeRef.current = c; }} onCodeChange={handleCode} readOnly={status === "closed"} />
            ) : (
              <p className="muted pad">Connecting to the interview…</p>
            )}
          </div>
        </section>
        <aside className="right">
          <ChatPanel messages={messages} streamText={streamText} thinking={thinking} canSend={canSend} onSend={handleChat} />
        </aside>
      </div>
      {error && <div className="error" onClick={() => setError("")}>{error} (click to dismiss)</div>}
    </div>
  );
}
