import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5173,
    proxy: {
      // AI Service direct proxy for streaming chat
      '/api/aiservice': {
        target: 'http://localhost:6895',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/aiservice/, ''),
      },
      // Backend API proxy
      '/api': {
        target: 'http://localhost:6896',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
        configure: (proxy, _options) => {
          proxy.on('error', (err, _req, _res) => {
            console.log('proxy error', err);
          });
          proxy.on('proxyReq', (proxyReq, req, _res) => {
            console.log('Sending Request to target:', req.method, req.url);
            console.log('Request headers:', req.headers);
          });
          proxy.on('proxyRes', (proxyRes, req, _res) => {
            console.log('Received Response from target:', proxyRes.statusCode, req.url);
          });
        },
        // Important: Don't selfHandleResponse for file uploads
        selfHandleResponse: false,
      },
    },
  },
});
