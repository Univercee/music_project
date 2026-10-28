import { fileURLToPath, URL } from 'node:url';

import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

import { staticSite } from './site/plugin.ts';

const fromHere = (path: string) => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    // The static front page, a page per language: site/plugin.ts.
    staticSite({ dir: fromHere('./site'), appName: process.env.VITE_APP_NAME?.trim() || 'EasyMusic' }),
  ],
  resolve: {
    alias: { '@': fromHere('./src') },
  },
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    // The dev gateway forwards requests under these names.
    allowedHosts: ['localhost', 'frontend'],
    // File events do not cross a Windows bind mount into the container.
    watch: process.env.VITE_USE_POLLING === 'true' ? { usePolling: true, interval: 300 } : undefined,
    // Lets `pnpm dev` run on the host against a backend on localhost, without the gateway.
    proxy: {
      '/api': { target: process.env.VITE_API_PROXY ?? 'http://localhost:8000', changeOrigin: false },
    },
  },
  build: {
    target: 'es2022',
    sourcemap: true,
    rollupOptions: {
      // The application, and the templates of the static site (written out per language).
      input: {
        app: fromHere('./index.html'),
        site: fromHere('./site/index.html'),
        privacy: fromHere('./site/privacy.html'),
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}', 'site/**/*.test.ts'],
    css: false,
    restoreMocks: true,
  },
});
