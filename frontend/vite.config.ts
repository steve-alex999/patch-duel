import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, "..", "PATCH_DUEL_");
  const api =
    env.PATCH_DUEL_API_PORT || process.env.PATCH_DUEL_API_PORT || "8000";
  const port = Number(
    env.PATCH_DUEL_UI_PORT || process.env.PATCH_DUEL_UI_PORT || 5173,
  );
  return {
    plugins: [react()],
    server: {
      host: "127.0.0.1",
      port,
      strictPort: true,
      proxy: {
        "/api": { target: `http://127.0.0.1:${api}`, changeOrigin: true },
      },
    },
  };
});
