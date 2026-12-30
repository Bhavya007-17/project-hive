// Vite and Vitest settings of the Hive app.
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const contracts = fileURLToPath(new URL("../../contracts", import.meta.url));
const root = fileURLToPath(new URL("../..", import.meta.url));
const front = process.env.HIVE_FRONT ?? "http://127.0.0.1:8780";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@contracts": contracts } },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    fs: { allow: [root] },
    proxy: { "/api": front, "/ws": { target: front, ws: true } },
  },
  worker: { format: "es" },
  build: { outDir: "dist" },
  test: {
    environment: "node",
    include: ["src/**/*.test.{js,jsx}", "dev/**/*.test.mjs"],
    setupFiles: ["src/testSetup.js"],
    testTimeout: 40000, // more than one full wait of src/testSetup.js, so that a failed wait says what was missing
  },
});
