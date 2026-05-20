import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";

// The bundle is served by FastAPI at /admin/jobs/ui/ so `base` must match —
// otherwise the generated index.html will reference /assets/... and 404.
export default defineConfig({
  plugins: [react()],
  base: "/admin/jobs/ui/",
  build: {
    outDir: resolve(__dirname, "..", "static", "admin"),
    emptyOutDir: true,
    sourcemap: false,
  },
});
