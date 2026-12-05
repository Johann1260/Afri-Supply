import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import fs from 'fs';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// PWA : écrit dist/sw.js à partir de pwa/sw.js avec l'identifiant du build et la liste des fichiers
// indispensables (point d'entrée, bibliothèques, styles) à garder pour fonctionner hors ligne.
function serviceWorker() {
  return {
    name: 'afs-service-worker',
    apply: 'build',
    generateBundle(_, bundle) {
      const files = Object.values(bundle);
      const keep = files
        .filter((f) => f.fileName.endsWith('.css')
          || (f.type === 'chunk' && (f.isEntry || /^assets\/(vendor|ui|icons)-/.test(f.fileName))))
        .map((f) => '/' + f.fileName);
      const build = Date.now().toString(36);
      const src = fs.readFileSync(path.resolve(__dirname, 'pwa/sw.js'), 'utf8')
        .replace('__BUILD_ID__', build)
        .replace('__PRECACHE__', JSON.stringify(keep));
      this.emitFile({ type: 'asset', fileName: 'sw.js', source: src });
    },
  };
}

export default defineConfig({
  plugins: [
    react({
      include: ['**/*.jsx', '**/*.js'],
    }),
    serviceWorker(),
  ],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 3000,
    open: true,
  },
  // aperçu local du build (npm run preview) : l'API tourne sur le port 8000
  preview: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  build: {
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        manualChunks: {
          vendor:  ['react', 'react-dom', 'react-router-dom'],
          ui:      ['@radix-ui/react-dialog', '@radix-ui/react-dropdown-menu', 'lucide-react'],
          icons:   ['@phosphor-icons/react'],  // ~500KB — isolated for caching
          charts:  ['recharts'],
        },
      },
    },
  },
  optimizeDeps: {
    include: ['@sentry/react', '@sentry/browser'],
    esbuildOptions: {
      loader: {
        '.js': 'jsx',
      },
    },
  },
});