import { useEffect, useRef, useState } from "react";

export default function ChatPanel({ messages, streamText, thinking, canSend, onSend }) {
  const [draft, setDraft] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamText, thinking]);

  const submit = () => {
    const text = draft.trim();
    if (!text || !canSend) return;
    if (onSend(text)) setDraft("");
  };

  const onKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="chat">
      <div className="chat-log">
        {messages.length === 0 && !thinking && !streamText && (
          <p className="muted">
            Say hello, ask a clarifying question, or explain your approach. The interviewer can
            see your code as you type.
          </p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            <span className="who">{m.role === "candidate" ? "You" : "Interviewer"}</span>
            {m.content}
            {m.interrupted && <em className="muted"> (interrupted)</em>}
          </div>
        ))}
        {thinking && <div className="bubble interviewer typing">Interviewer is thinking…</div>}
        {streamText && (
          <div className="bubble interviewer">
            <span className="who">Interviewer</span>
            {streamText}
          </div>
        )}
        <div ref={endRef} />
      </div>
      <div className="chat-input">
        <textarea
          value={draft}
          maxLength={2000}
          rows={2}
          placeholder={canSend ? "Type a message (Enter to send)" : "Please wait…"}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <button onClick={submit} disabled={!canSend || !draft.trim()}>
          Send
        </button>
      </div>
    </div>
  );
}
