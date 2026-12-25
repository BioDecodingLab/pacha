/**
 * Keeps the computer awake while heavy work runs (S8 of D-1061).
 *
 * A training, an evaluation or an inference runs for hours, often unattended, and a computer
 * that sleeps would interrupt it (UC-50 V3). The window's pages tell the main process whether
 * such work runs, and while no window is open the main process asks the core itself. The main
 * process holds Electron's power-save blocker for as long as the work does. Only the window's own
 * pages may ask, as for every call of the bridge (S9 of D-1061).
 */

import type { AppPages } from './app-pages.ts';

/** The part of Electron's `powerSaveBlocker` that PACHA uses, so tests plug in a fake (C12 of D-1066). */
export interface PowerSaveBlocker {
  /**
   * Starts keeping the computer from sleeping.
   *
   * @param type - Electron's kind of blocker; PACHA lets the screen dim and keeps the system up.
   * @returns The blocker's identifier, which stops it later.
   */
  start(type: 'prevent-app-suspension'): number;
  /**
   * Stops one blocker.
   *
   * @param id - The identifier that start gave.
   * @returns Whether a blocker stopped; PACHA ignores it.
   */
  stop(id: number): boolean;
}

/** Holds one blocker while heavy work runs. */
export class KeepAwake {
  readonly #appPages: AppPages;
  readonly #blocker: PowerSaveBlocker;
  #held: number | undefined;

  /**
   * Prepares the keeper without holding anything.
   *
   * @param appPages - The window's own pages, the only senders the keeper hears.
   * @param blocker - Electron's power-save blocker, or a fake of it.
   */
  constructor(appPages: AppPages, blocker: PowerSaveBlocker) {
    this.#appPages = appPages;
    this.#blocker = blocker;
  }

  /** Whether the keeper holds the computer awake now. */
  get holding(): boolean {
    return this.#held !== undefined;
  }

  /**
   * Holds or releases the blocker as one page reports.
   *
   * A report from a foreign page, or one that is no boolean, changes nothing.
   *
   * @param senderUrl - The address of the page that reports.
   * @param on - Whether heavy work runs, as the page sent it.
   */
  report(senderUrl: string | undefined, on: unknown): void {
    if (senderUrl === undefined || !this.#appPages.contains(senderUrl) || typeof on !== 'boolean') {
      return;
    }
    this.set(on);
  }

  /**
   * Holds or releases the blocker as the main process itself decides.
   *
   * A second order of the same state starts no second blocker, so one release always lets the
   * computer sleep.
   *
   * @param on - Whether heavy work runs.
   */
  set(on: boolean): void {
    if (on && this.#held === undefined) {
      this.#held = this.#blocker.start('prevent-app-suspension');
    } else if (!on && this.#held !== undefined) {
      this.#blocker.stop(this.#held);
      this.#held = undefined;
    }
  }
}
