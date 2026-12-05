import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The backend only accepts the origin http://localhost:5173 (see CORS_ORIGINS),
// so the port is fixed. If 5173 is busy Vite will stop instead of picking another.
export default defineConfig({
  plugins: [react()],
  server: { host: "localhost", port: 5173, strictPort: true },
});
