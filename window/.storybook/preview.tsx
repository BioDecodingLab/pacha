/**
 * The settings of every story: the window's style sheets, the limit of a wait, the mode toolbar
 * and the accessibility check.
 */

import type { Decorator, Preview } from '@storybook/react-vite';
import { type ReactNode, useEffect } from 'react';
import { configure } from 'storybook/test';

import { LaterPartsContext } from '../src/renderer/shell/later-parts.ts';
import '../src/renderer/styles/base.css';
import '../src/renderer/styles/shell.css';
import { COMPONENT_WAIT_LIMIT_MS } from '../src/renderer/testing/time-limits.ts';

// A story runs without vitest.setup.ts, so this file sets the limit of its waits (rule 10 of
// docs/testing.md, D-1119).
configure({ asyncUtilTimeout: COMPONENT_WAIT_LIMIT_MS });

// The page's root element carries the mode, as base.css reads it, so each story shows the
// tokens of the mode that the toolbar or the story names.
function ModeRoot({
  mode,
  children,
}: {
  readonly mode: string;
  readonly children: ReactNode;
}): ReactNode {
  useEffect(() => {
    document.documentElement.dataset['mode'] = mode;
  }, [mode]);
  return children;
}

const withMode: Decorator = (Story, context) => (
  <ModeRoot mode={context.globals['mode'] === 'oscuro' ? 'oscuro' : 'claro'}>
    <Story />
  </ModeRoot>
);

// A story draws every control of the Figma, so its table of later parts hides nothing.
const withEveryPart: Decorator = (Story) => (
  <LaterPartsContext.Provider value={[]}>
    <Story />
  </LaterPartsContext.Provider>
);

const preview: Preview = {
  decorators: [withMode, withEveryPart],
  globalTypes: {
    mode: {
      description: 'The colour mode of the design tokens',
      toolbar: {
        title: 'Modo',
        items: [
          { value: 'claro', title: 'Claro' },
          { value: 'oscuro', title: 'Oscuro' },
        ],
      },
    },
  },
  initialGlobals: { mode: 'claro' },
  parameters: {
    layout: 'fullscreen',
    // A story with an axe violation fails its test, so no component reaches a screen with one
    // (D-1106).
    a11y: {
      test: 'error',
      options: {
        runOnly: {
          type: 'tag',
          values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa'],
        },
      },
    },
  },
};

export default preview;
