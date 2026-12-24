/**
 * The three glyphs of the home that the design system's stand-in set lacks.
 *
 * Frame 48:1489 draws a speech bubble on the answers to doubts, frame 191:16815 a flask on the
 * run and frame 961:187504 a loudspeaker on the recordings. They live here, as the background
 * work keeps its own bell, so the shared set stays as its gallery baselines show it (D-1051).
 */

import type { ReactNode } from 'react';

const PATHS = {
  chat: 'M4 5h16v11H9l-5 4zM8 10.5h.01M12 10.5h.01M16 10.5h.01',
  flask: 'M9 3h6M10 3v6l-5 9.5A1.7 1.7 0 0 0 6.5 21h11a1.7 1.7 0 0 0 1.5-2.5L14 9V3M7.5 15h9',
  speaker: 'M4 9h4l5-4v14l-5-4H4zM16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11',
} as const;

/** The name of one of the three glyphs. */
export type HomeGlyphName = keyof typeof PATHS;

/**
 * Draws one glyph at the size of its box, hidden from assistive technology, since the text
 * beside it carries the meaning (D-1106).
 *
 * @param props - The glyph's name.
 * @param props.name - The glyph to draw.
 * @returns An SVG element that fills its container.
 */
export function HomeGlyph({ name }: { readonly name: HomeGlyphName }): ReactNode {
  return (
    <svg
      viewBox="0 0 24 24"
      width="100%"
      height="100%"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      focusable="false"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
