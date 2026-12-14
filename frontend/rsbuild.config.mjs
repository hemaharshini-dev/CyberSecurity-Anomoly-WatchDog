import { defineConfig } from '@rsbuild/core';
import { pluginReact } from '@rsbuild/plugin-react';

export default defineConfig({
  plugins: [pluginReact()],
  html: { template: './public/index.html' },
  server: { host: '127.0.0.1', port: 3000, strictPort: true, publicDir: false },
  output: {
    distPath: { root: 'build' },
    copy: [{ from: 'public', to: '.', globOptions: { ignore: ['**/index.html'] } }],
  },
});
