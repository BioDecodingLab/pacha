/**
 * The frame of the window in English: each story titled `Shell/` shows its English whole at
 * 1024 px (D-466, ADR-0046). `english.ts` says what fails a story.
 */

import { testStoriesInEnglish } from './english.ts';

testStoriesInEnglish({
  titlePrefix: 'Shell/',
  playsMayStop: {
    'src/renderer/shell/AppShell.stories.tsx':
      'Two of its plays assert the window of their viewport, 640 by 560 px and 680 by 720 px, ' +
      'which the 1024 px of this spec does not give.',
  },
});
