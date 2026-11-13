/**
 * The pages that the window itself loaded, which alone may navigate and call the bridge.
 *
 * Electron's security checklist asks the main process to refuse navigation to any other page and
 * to check the sender of every message, because a page that some link or script opened could
 * otherwise reach the local API through the bridge.
 */

/** The window's own pages, known by the address of the entry page. */
export class AppPages {
  readonly #entry: URL;

  /**
   * Remembers the entry page.
   *
   * @param entry - The address that the window loads: a `file:` address in a built PACHA, the
   *   development server's address during development.
   */
  constructor(entry: string) {
    this.#entry = new URL(entry);
  }

  /**
   * Tells whether an address belongs to the window's own pages.
   *
   * A built PACHA has one page, so a `file:` address must name the entry file itself; the
   * development server serves only the window, so its whole origin counts.
   *
   * @param address - The address of a page or a navigation.
   * @returns Whether the address is one of the window's pages.
   */
  contains(address: string): boolean {
    let url: URL;
    try {
      url = new URL(address);
    } catch {
      return false;
    }
    if (this.#entry.protocol === 'file:') {
      return url.protocol === 'file:' && url.pathname === this.#entry.pathname;
    }
    return url.origin === this.#entry.origin;
  }
}
