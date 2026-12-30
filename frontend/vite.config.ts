import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  // deck.gl is one large library, loaded separately from the form.
  build: { chunkSizeWarningLimit: 900 },
});
