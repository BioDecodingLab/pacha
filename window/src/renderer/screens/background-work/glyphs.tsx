/**
 * The two glyphs of these screens that the design system's stand-in set lacks.
 *
 * The Figma draws Phosphor's «arrows-clockwise» on the dialog's tile and «bell» on the top
 * bar. The shared set of `components/icons.tsx` stays as its gallery baselines show it, so the
 * two glyphs live here, drawn with the same strokes that follow `currentColor` (D-1051, D-1106).
 */

import type { ReactNode } from 'react';

const PATHS = {
  'arrows-clockwise':
    'M20 8a8 8 0 0 0-14.3-2.3L4 7.5M4 3v4.5h4.5M4 16a8 8 0 0 0 14.3 2.3L20 16.5M20 21v-4.5h-4.5',
  bell: 'M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 20a2 2 0 0 0 4 0',
} as const;

/** The name of one of the two glyphs. */
export type WorkGlyphName = keyof typeof PATHS;

/**
 * Draws one glyph at the size of its box, hidden from assistive technology, since the control
 * that holds it carries the name (D-1106).
 *
 * @param props - The glyph's name.
 * @param props.name - The glyph to draw.
 * @returns An SVG element that fills its container.
 */
export function WorkGlyph({ name }: { readonly name: WorkGlyphName }): ReactNode {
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
