/**
 * Storybook, the catalogue where every component shows each of its states before a screen uses
 * it (D-1106).
 */

import type { StorybookConfig } from '@storybook/react-vite';
import { mergeConfig } from 'vite';

import { textTwins } from '../scripts/text-twins.ts';

const config: StorybookConfig = {
  stories: ['../src/renderer/**/*.stories.tsx'],
  addons: ['@storybook/addon-a11y', '@storybook/addon-vitest'],
  framework: '@storybook/react-vite',
  core: { disableTelemetry: true },
  viteFinal: (settings) => mergeConfig(settings, { plugins: [textTwins()] }),
};

export default config;
