/**
 * The dialogs that tell a person what became of the key of PACHA's files (D-880).
 *
 * The operating system's secure store keeps the key that opens PACHA's files on this computer. A
 * person who resets that store loses the key, and the core then begins the files again from the
 * organisation's record files. What had not left this computer is lost, so PACHA says so once. A
 * store that does not answer may still hold the key, so the core then ends and changes nothing.
 *
 * The main process shows each message in a dialog of the system. The core knows no person at that
 * moment, since the file that names her is one of those that do not open, so no page and no notice
 * of hers could carry it.
 */

import type { MessageBoxOptions } from 'electron';

import { SecureStoreSilentError } from './core-process.ts';
import { SHOWN_TEXTS } from './texts.ts';

/** The message after a lost key, which `texts.ts` words. */
export const KEY_LOSS_MESSAGE: Readonly<MessageBoxOptions> = {
  type: 'warning',
  title: 'PACHA',
  ...SHOWN_TEXTS.keyLost,
  buttons: [SHOWN_TEXTS.understood],
};

/**
 * The message while the secure store does not answer. A second launch would only show the window
 * of the PACHA that waits in the tray, so the person quits first (D-1060).
 */
export const STORE_SILENT_MESSAGE: Readonly<MessageBoxOptions> = {
  type: 'error',
  title: 'PACHA',
  ...SHOWN_TEXTS.storeSilent,
  buttons: [SHOWN_TEXTS.understood],
};

/**
 * Waits for the core's start, and tells the person when the key is lost or the store is silent.
 *
 * @param starting - The core's start.
 * @param show - Opens a dialog of the system, Electron's `dialog.showMessageBox`.
 * @returns The started core. A start that fails rejects with its own error, told or not.
 */
export async function tellingOfTheKey<Started extends { readonly keyLost: boolean }>(
  starting: Promise<Started>,
  show: (options: MessageBoxOptions) => unknown,
): Promise<Started> {
  try {
    const started = await starting;
    if (started.keyLost) {
      show(KEY_LOSS_MESSAGE);
    }
    return started;
  } catch (error) {
    if (error instanceof SecureStoreSilentError) {
      show(STORE_SILENT_MESSAGE);
    }
    throw error;
  }
}
