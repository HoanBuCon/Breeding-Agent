import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const API_TARGET = process.env.API_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: {
    // The content security policy allows fonts from our own files only, not from data: addresses.
    assetsInlineLimit: (path) => (path.endsWith(".woff2") ? false : undefined),
    rolldownOptions: {
      output: {
        // Libraries that change rarely get files of their own, so a new release of the app keeps
        // them cached. Only libraries the home page loads anyway belong here.
        codeSplitting: {
          groups: [
            { name: "react", test: /node_modules[\\/](react|react-dom|scheduler|react-router|react-router-dom)[\\/]/ },
            { name: "ui-libs", test: /node_modules[\\/](@radix-ui|@floating-ui|@tanstack|tailwind-merge)[\\/]/ },
          ],
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      // SSE needs no special option here: http-proxy streams the body as it arrives.
      "/api": { target: API_TARGET, changeOrigin: false },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    testTimeout: 15_000,
    // One worker per core starves the machine: tests time out at random and the run is no faster.
    maxWorkers: 4,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
