/**
 * Which addresses the window may open in the system's browser: the pages of the storage
 * consoles that the founding guide names (UC-46 main.1, D-772).
 *
 * PACHA's window opens no other window and leaves for no other address, so no foreign page runs
 * with the bridge. The guide still opens each console page in the founder's browser, so the main
 * process hands the browser exactly these pages and nothing else.
 */

/**
 * The hosts of the two storage consoles: Google Cloud Console and Microsoft's Azure portal.
 * Google's help opens its page of clients on a second host, `console.developers.google.com`.
 */
export const CONSOLE_HOSTS: ReadonlySet<string> = new Set([
  'console.cloud.google.com',
  'console.developers.google.com',
  'portal.azure.com',
]);

/**
 * Says whether an address is a page of a storage console, which the system's browser may open.
 *
 * @param address - The address that a page of the window asked to open.
 * @returns True only for an HTTPS address on a console's host, without a user name or password.
 */
export function isConsolePage(address: string): boolean {
  let url: URL;
  try {
    url = new URL(address);
  } catch {
    return false;
  }
  return (
    url.protocol === 'https:' &&
    url.username === '' &&
    url.password === '' &&
    url.port === '' &&
    CONSOLE_HOSTS.has(url.hostname)
  );
}
