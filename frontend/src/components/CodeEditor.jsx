import Editor from "@monaco-editor/react";
import { useEffect, useRef } from "react";

// Sends the FULL code 500 ms after the candidate stops typing (debounce).
export default function CodeEditor({ initialCode, onLiveChange, onCodeChange, readOnly }) {
  const timer = useRef(null);
  const cbRef = useRef(onCodeChange);
  cbRef.current = onCodeChange;
  const liveRef = useRef(onLiveChange);
  liveRef.current = onLiveChange;

  useEffect(() => () => clearTimeout(timer.current), []);

  const handleChange = (value) => {
    const code = value ?? "";
    liveRef.current?.(code); // instant: so a chat message always carries the newest code
    clearTimeout(timer.current);
    timer.current = setTimeout(() => cbRef.current(code), 500);
  };

  return (
    <Editor
      height="100%"
      defaultLanguage="python"
      defaultValue={initialCode}
      theme="vs-dark"
      onChange={handleChange}
      options={{
        minimap: { enabled: false },
        fontSize: 14,
        readOnly,
        scrollBeyondLastLine: false,
        automaticLayout: true,
      }}
    />
  );
}
