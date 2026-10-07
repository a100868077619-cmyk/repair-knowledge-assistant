import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

// Dev proxy keeps the local loop CORS-free; in production the app is served
// same-origin behind nginx and calls the API at window.CLIENT_API_BASE ("").
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8080",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  build: {
    outDir: "dist",
  },
});
