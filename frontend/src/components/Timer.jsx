import { useEffect, useState } from "react";

function fmt(total) {
  const m = String(Math.floor(total / 60)).padStart(2, "0");
  const s = String(total % 60).padStart(2, "0");
  return `${m}:${s}`;
}

// anchor = { remaining: seconds left when the server said so, at: Date.now() then }
export default function Timer({ anchor }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, []);

  if (!anchor) return <span className="timer">--:--</span>;
  const passed = Math.floor((Date.now() - anchor.at) / 1000);
  const left = Math.max(0, anchor.remaining - passed);
  return <span className={`timer ${left < 300 ? "low" : ""}`}>{fmt(left)}</span>;
}
