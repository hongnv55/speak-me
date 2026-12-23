import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const target = "http://127.0.0.1:8321";
export default defineConfig({
  plugins: [react()],
  build: { chunkSizeWarningLimit: 1000 },
  // changeOrigin tắt để máy chủ thấy đúng Host khi kiểm tra Origin.
  server: { proxy: { "/api": target, "/ws": { target, ws: true, changeOrigin: false } } },
});
