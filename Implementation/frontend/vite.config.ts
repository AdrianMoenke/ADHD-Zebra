import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      // ermöglicht Imports wie '@/components/...' statt '../../components/...'
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    // sobald wir CD über die bw-cloud betreiben, darf nur noch localhost verwendet werden mit ssh-tunnel 
    host: true, 
    port: 5173,
    
    // Hot-Reloading in Docker
    watch: {
      usePolling: true,
    },
    
    // Proxy leitet Anfragen von /api an das Backend weiter
    proxy: {
      '/api': {
        // im Docker-Container heißt der Host 'backend', lokal 'localhost'
        target: process.env.API_TARGET || 'http://localhost:8000',
        changeOrigin: true,
        secure: false,
      },
    },
  },
});