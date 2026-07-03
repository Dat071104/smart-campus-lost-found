import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const proxyTarget = env.VITE_PROXY_TARGET || "http://localhost:8000";

  return {
    plugins: [react()],
    server: {
      proxy: {
        "/health": {
          target: proxyTarget,
          changeOrigin: true
        },
        "/api": {
          target: proxyTarget,
          changeOrigin: true
        }
      }
    }
  };
});
