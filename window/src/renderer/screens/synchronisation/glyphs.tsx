/**
 * The three cloud glyphs of the synchronisation pill and dialog that the design system's
 * stand-in set lacks.
 *
 * The Figma draws Phosphor's «cloud-check», «cloud-arrow-up» and «cloud-slash» in the pill
 * [395:691] and on the dialog's tile. The shared set of `components/icons.tsx` stays as its
 * gallery baselines show it, so the glyphs live here, drawn with the same strokes that follow
 * `currentColor` (D-1051, D-1106).
 */

import type { ReactNode } from 'react';

const CLOUD = 'M7 18a4.5 4.5 0 0 1-.6-8.96A6 6 0 0 1 17.9 8.6 4.8 4.8 0 0 1 17 18z';

const PATHS = {
  'cloud-check': `${CLOUD}M9.5 13l2 2 3.5-4`,
  'cloud-arrow-up': `${CLOUD}M12 16v-5M9.8 12.7L12 10.5l2.2 2.2`,
  'cloud-slash':
    'M4 4l16 16M6.4 9.04A4.5 4.5 0 0 0 7 18h10M9.3 6.4A6 6 0 0 1 17.9 8.6 4.8 4.8 0 0 1 20 16',
} as const;

/** The name of one of the three glyphs. */
export type SyncGlyphName = keyof typeof PATHS;

/**
 * Draws one glyph at the size of its box, hidden from assistive technology, since the control
 * or the text beside it carries the meaning (D-1106).
 *
 * @param props - The glyph's name.
 * @param props.name - The glyph to draw.
 * @returns An SVG element that fills its container.
 */
export function SyncGlyph({ name }: { readonly name: SyncGlyphName }): ReactNode {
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
