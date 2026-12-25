/**
 * The three dots of a button that opens the menu of a row (frames 52:2737 and 52:3857). The icon
 * set of the design system does not hold them, so the window draws them itself.
 */

import type { ReactNode } from 'react';

/**
 * Draws the three dots, which the button's own name words for a screen reader.
 *
 * @returns The icon.
 */
export function Dots(): ReactNode {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true">
      <circle cx="5" cy="12" r="2" />
      <circle cx="12" cy="12" r="2" />
      <circle cx="19" cy="12" r="2" />
    </svg>
  );
}
