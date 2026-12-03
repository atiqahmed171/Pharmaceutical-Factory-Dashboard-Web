import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// One-file build: everything in a single JS chunk, inlined by scripts/make_single_html.py
export default defineConfig({
  base: './',
  plugins: [react()],
  build: { outDir: 'dist-single', chunkSizeWarningLimit: 5000, assetsInlineLimit: 100000000, rollupOptions: { output: { inlineDynamicImports: true } } },
});
