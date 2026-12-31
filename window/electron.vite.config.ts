/**
 * The build of the window: Vite builds the main process, the preload script and the page
 * (D-1050).
 */

import react from '@vitejs/plugin-react';
import { defineConfig } from 'electron-vite';

import { textTwins } from './scripts/text-twins.ts';

export default defineConfig({
  main: {},
  preload: {
    build: {
      rolldownOptions: {
        // A sandboxed preload script runs as CommonJS, since Electron loads no module there.
        output: { format: 'cjs', entryFileNames: '[name].cjs' },
      },
    },
  },
  renderer: {
    plugins: [textTwins(), react()],
  },
});
