import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";

// Single-file build: app/index.html opens by double-click, no server needed.
export default defineConfig({
  base: "./",
  define: { __BUILD__: JSON.stringify(new Date().toISOString().slice(0, 16).replace("T", " ")) },
  plugins: [viteSingleFile()],
  build: { outDir: "app", emptyOutDir: true, assetsInlineLimit: 100_000_000 },
});
