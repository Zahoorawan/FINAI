import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath, URL } from 'node:url';
import { defineConfig } from 'vite';

// The API's port. start.ps1 sets FINAI_API_PORT when 8000 is taken by another program.
const api = `http://localhost:${process.env.FINAI_API_PORT || '8000'}`;

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { port: 5173, proxy: { '/api': api } },
  preview: { port: 5173, proxy: { '/api': api } },
});
