import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发时把 /api 代理到 FastAPI(8000)
export default defineConfig({
  plugins: [vue()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ['vue', 'vue-router', 'axios'],   // 框架层单独分包（长效缓存）
          echarts: ['echarts'],                     // 图表库大依赖独立分包
        },
      },
    },
    chunkSizeWarningLimit: 900,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000'  // 显式IPv4：Node18+的localhost可能解析成::1而uvicorn只绑IPv4,
    },
  },
})
