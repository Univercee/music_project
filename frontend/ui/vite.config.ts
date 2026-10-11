import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// The page served here is the showcase (src/showcase): the kit itself is consumed
// from source by the application, through the `exports` of package.json.
export default defineConfig({
  plugins: [react()],
  server: { host: true, port: 5174, strictPort: true },
  build: { target: 'es2022', sourcemap: true },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
    restoreMocks: true,
  },
});
