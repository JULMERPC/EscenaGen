import {defineConfig} from 'vite';
export default defineConfig({base: '/static/', server: {fs: {allow: ['..']}, proxy: {'/api': 'http://127.0.0.1:8100'}}, build: {outDir: 'dist'}});
