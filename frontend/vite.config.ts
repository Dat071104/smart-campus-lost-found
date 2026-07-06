import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const proxyTarget = env.VITE_PROXY_TARGET || "http://localhost:8000";
  const hmrProtocol = env.VITE_HMR_PROTOCOL || undefined;
  const hmrHost = env.VITE_HMR_HOST || undefined;
  const hmrClientPort = env.VITE_HMR_CLIENT_PORT
    ? Number(env.VITE_HMR_CLIENT_PORT)
    : undefined;
  const hmr =
    hmrProtocol || hmrHost || hmrClientPort
      ? {
          protocol: hmrProtocol,
          host: hmrHost,
          clientPort: hmrClientPort
        }
      : undefined;

  return {
    plugins: [react()],
    server: {
      hmr,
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
