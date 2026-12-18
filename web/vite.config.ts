import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: "src/teste/setup.ts",
    // Fuso fixo: datas com deslocamento (dataCurta) dão o mesmo resultado em qualquer máquina.
    env: { TZ: "America/Sao_Paulo" },
  },
});
