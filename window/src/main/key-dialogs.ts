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

/** The message after a lost key, in the Spanish of the screens. */
export const KEY_LOSS_MESSAGE: Readonly<MessageBoxOptions> = {
  type: 'warning',
  title: 'PACHA',
  message: 'Se perdió lo que esta computadora no había enviado',
  detail:
    'El almacén seguro del sistema ya no tiene la clave que abre los archivos de PACHA en esta ' +
    'computadora. PACHA los guardó aparte y empezó archivos nuevos. Entra otra vez en tu ' +
    'organización, como en una computadora nueva, y PACHA llenará los archivos nuevos con los ' +
    'registros que todos comparten. Tus respuestas y cambios que seguían por enviar no se pueden ' +
    'recuperar.',
  buttons: ['Entendido'],
};

/**
 * The message while the secure store does not answer, in the Spanish of the screens. A second
 * launch would only show the window of the PACHA that waits in the tray, so the person quits first
 * (D-1060).
 */
export const STORE_SILENT_MESSAGE: Readonly<MessageBoxOptions> = {
  type: 'error',
  title: 'PACHA',
  message: 'El almacén seguro del sistema no responde',
  detail:
    'Ese almacén guarda la clave que abre los archivos de PACHA en esta computadora, y sin ella ' +
    'PACHA no puede empezar. PACHA no cambió nada. Activa o desbloquea el almacén, elige «Salir de ' +
    'PACHA» en el icono de PACHA junto al reloj y abre PACHA otra vez.',
  buttons: ['Entendido'],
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
