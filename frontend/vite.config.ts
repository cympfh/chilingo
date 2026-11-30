import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// base を相対にして, / でも /chilingo/ のようなサブパスでも同じビルドで動かす.
// API も相対パス (api/...) で呼ぶので, ページの URL を基準に解決される.
export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8094" },
  },
});
