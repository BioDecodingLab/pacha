/** The bridge that the preload script hands every page of the window (S9 of D-1061). */

import type { PachaBridge } from '../shared/bridge.ts';

declare global {
  interface Window {
    /** The only way from a page to the local API: the main process adds the launch key. */
    readonly pacha: PachaBridge;
  }
}
