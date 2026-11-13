/** A React hook that follows the window's layout as the person resizes the window. */

import { useSyncExternalStore } from 'react';

import { layoutForWidth, type WindowLayout } from './layout.ts';

// The rule of D-402 and D-403 lives once, in layoutForWidth, so the hook only reads the width.
function currentLayout(): WindowLayout {
  return layoutForWidth(window.innerWidth);
}

function subscribe(onChange: () => void): () => void {
  // React compares the layout before and after each resize and renders again only when it
  // changed, so a resize inside one layout costs one comparison.
  window.addEventListener('resize', onChange);
  return () => {
    window.removeEventListener('resize', onChange);
  };
}

/**
 * Gives the layout of the window's current width, and renders again when it changes.
 *
 * @returns The layout in force.
 */
export function useWindowLayout(): WindowLayout {
  return useSyncExternalStore(subscribe, currentLayout);
}
