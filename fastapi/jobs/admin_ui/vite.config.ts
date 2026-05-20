import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));

// Output to ../static/admin so FastAPI can serve it directly. The base path
// must match the mount in fastapi/jobs/admin.py — if these drift, asset URLs
// in the bundled index.html will 404.
export default defineConfig({
  plugins: [react()],
  base: "/admin/jobs/ui/",
  build: {
    outDir: resolve(__dirname, "..", "static", "admin"),
    emptyOutDir: true,
    sourcemap: false,
  },
});
