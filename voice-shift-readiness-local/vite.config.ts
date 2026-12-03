import react from "@vitejs/plugin-react";
import path from "path";
import { defineConfig } from "vite";

export default defineConfig(() => ({
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(__dirname, ".") },
  },
  server: {
    port: 3100,
    strictPort: true,
    // Vite is mounted inside Express, so HMR needs its own websocket. It is
    // opt-in: the default single-command start stays free of child sockets.
    hmr: process.env.ENABLE_HMR === "1" ? { port: Number(process.env.HMR_PORT) || 24789 } : false,
    watch: process.env.DISABLE_HMR === "true" ? null : {},
  },
}));
