import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite'; // 引入 tailwind 插件

// https://vite.dev/config/
export default defineConfig({
  base: '/planner/',
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:15005',
        changeOrigin: true,
      },
      '/ws': {
        target: 'ws://localhost:15005',
        ws: true,
      },
      '/load_model': {
        target: 'http://localhost:15005',
        changeOrigin: true,
      },
      '/load_thumbnail': {
        target: 'http://localhost:15005',
        changeOrigin: true,
      },
    },
  },
});
