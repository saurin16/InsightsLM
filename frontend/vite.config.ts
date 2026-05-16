import path from "node:path";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const rootEnv = loadEnv(mode, path.resolve(__dirname, ".."), "");

  const envValue = (viteKey: string, fallbackKey?: string) =>
    rootEnv[viteKey] ?? (fallbackKey ? rootEnv[fallbackKey] : undefined) ?? "";

  return {
    envDir: "../",
    plugins: [react()],
    define: {
      "import.meta.env.VITE_FIREBASE_API_KEY": JSON.stringify(envValue("VITE_FIREBASE_API_KEY", "FIREBASE_API_KEY")),
      "import.meta.env.VITE_FIREBASE_AUTH_DOMAIN": JSON.stringify(
        envValue("VITE_FIREBASE_AUTH_DOMAIN", "FIREBASE_AUTH_DOMAIN")
      ),
      "import.meta.env.VITE_FIREBASE_PROJECT_ID": JSON.stringify(
        envValue("VITE_FIREBASE_PROJECT_ID", "FIREBASE_PROJECT_ID")
      ),
      "import.meta.env.VITE_FIREBASE_APP_ID": JSON.stringify(envValue("VITE_FIREBASE_APP_ID", "FIREBASE_APP_ID")),
      "import.meta.env.VITE_ALLOW_DEV_AUTH": JSON.stringify(envValue("VITE_ALLOW_DEV_AUTH", "ALLOW_DEV_AUTH")),
      "import.meta.env.VITE_API_BASE_URL": JSON.stringify(envValue("VITE_API_BASE_URL"))
    },
    server: {
      port: 5173,
      proxy: {
        "/api": "http://localhost:8080"
      }
    }
  };
});
