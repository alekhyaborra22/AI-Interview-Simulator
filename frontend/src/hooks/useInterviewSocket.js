import { useCallback, useEffect, useRef, useState } from "react";
import { WS_URL } from "../config.js";

// Close codes after which we must NOT reconnect:
// 1000 = interview ended, 1008 = bad token, 4000 = replaced by another tab.
const NO_RECONNECT = new Set([1000, 1008, 4000]);

export function useInterviewSocket({ sessionId, token, onEvent }) {
  const [status, setStatus] = useState("connecting"); // connecting | open | reconnecting | closed
  const wsRef = useRef(null);
  const seqRef = useRef(0);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    let stopped = false;
    let attempt = 0;
    let pingTimer = null;
    let retryTimer = null;

    const connect = () => {
      const url = `${WS_URL}/ws/${sessionId}?token=${encodeURIComponent(token)}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        attempt = 0;
        seqRef.current = 0; // the server resets its counter on every new connection
        setStatus("open");
        pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: "ping", payload: { t: Date.now() } }));
          }
        }, 15000); // server closes idle sockets after 45 s
      };

      ws.onmessage = (e) => {
        try {
          onEventRef.current(JSON.parse(e.data));
        } catch {
          /* ignore malformed frames */
        }
      };

      ws.onclose = (e) => {
        clearInterval(pingTimer);
        if (stopped) return;
        if (NO_RECONNECT.has(e.code)) {
          setStatus("closed");
          return;
        }
        setStatus("reconnecting");
        const delay = Math.min(1000 * 2 ** attempt, 10000); // 1s, 2s, 4s ... max 10s
        attempt += 1;
        retryTimer = setTimeout(connect, delay);
      };

      ws.onerror = () => {}; // onclose handles retries
    };

    connect();
    return () => {
      stopped = true;
      clearInterval(pingTimer);
      clearTimeout(retryTimer);
      wsRef.current?.close();
    };
  }, [sessionId, token]);

  // Returns true if the frame was sent, false if the socket is not open.
  const send = useCallback((type, payload) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return false;
    const msg = { type, payload };
    if (type !== "ping") msg.client_seq = ++seqRef.current;
    ws.send(JSON.stringify(msg));
    return true;
  }, []);

  return { status, send };
}
