import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    strictPort: true, // 後端的 --dev-origin 只允許固定的 port
    proxy: {
      // 不要改寫 Origin: 後端用它擋掉其他網站的呼叫
      "/api": { target: process.env.BACKEND ?? "http://127.0.0.1:8765", changeOrigin: true },
    },
  },
});
