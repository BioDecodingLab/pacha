/**
 * The texts of the main process, in Spanish and English side by side.
 *
 * The main process has no page, so the plugin that shows the English twin of a text file never
 * runs here, and one file holds both languages (ADR-0046). The type asks for each text in each
 * language, so tsc refuses a missing one.
 */

import type { components } from '../shared/api/schema.ts';

type Language = components['schemas']['InterfaceLanguage'];

/** What a dialog of the system says: what happened and what to do next. */
export interface DialogTexts {
  readonly message: string;
  readonly detail: string;
}

/** The texts of the tray, of the dialogs about the key and of the window's options. */
export interface MainTexts {
  /** The tray's item that opens the window. */
  readonly openPacha: string;
  /** The tray's item that quits PACHA, which a dialog also names. */
  readonly quitPacha: string;
  /** The one button of a dialog. */
  readonly understood: string;
  /** The dialog after the secure store lost the key (D-880). */
  readonly keyLost: DialogTexts;
  /** The dialog while the secure store does not answer (D-880). */
  readonly storeSilent: DialogTexts;
  /** The fault of a token file without the window's background, which only a developer reads. */
  readonly missingBackground: string;
}

// The dialog of the silent store names the tray's item, so both read the same words.
const QUIT_SPANISH = 'Salir de PACHA';
const QUIT_ENGLISH = 'Quit PACHA';

/** The texts of the main process in each language. */
export const MAIN_TEXTS: Readonly<Record<Language, MainTexts>> = {
  Spanish: {
    openPacha: 'Abrir PACHA',
    quitPacha: QUIT_SPANISH,
    understood: 'Entendido',
    keyLost: {
      message: 'Se perdió lo que esta computadora no había enviado',
      detail:
        'El almacén seguro del sistema ya no tiene la clave que abre los archivos de PACHA en ' +
        'esta computadora. PACHA los guardó aparte y empezó archivos nuevos. Entra otra vez en ' +
        'tu organización, como en una computadora nueva, y PACHA llenará los archivos nuevos ' +
        'con los registros que todos comparten. Tus respuestas y cambios que seguían por enviar ' +
        'no se pueden recuperar.',
    },
    storeSilent: {
      message: 'El almacén seguro del sistema no responde',
      detail:
        'Ese almacén guarda la clave que abre los archivos de PACHA en esta computadora, y sin ' +
        'ella PACHA no puede empezar. PACHA no cambió nada. Activa o desbloquea el almacén, ' +
        `elige «${QUIT_SPANISH}» en el icono de PACHA junto al reloj y abre PACHA otra vez.`,
    },
    missingBackground: 'design/tokens.json lacks a mode of the colour «Neutros/fondo».',
  },
  English: {
    openPacha: 'Open PACHA',
    quitPacha: QUIT_ENGLISH,
    understood: 'Got it',
    keyLost: {
      message: 'What this computer had not sent is lost',
      detail:
        'The system’s secure store no longer has the key that opens PACHA’s files on this ' +
        'computer. PACHA set those files aside and started new ones. Sign in to your ' +
        'organisation again, as on a new computer, and PACHA will fill the new files with the ' +
        'records that everyone shares. Your answers and changes that were still waiting to be sent cannot be ' +
        'recovered.',
    },
    storeSilent: {
      message: 'The system’s secure store is not responding',
      detail:
        'That store keeps the key that opens PACHA’s files on this computer, and PACHA cannot ' +
        'start without it. PACHA changed nothing. Turn on or unlock the store, choose ' +
        `“${QUIT_ENGLISH}” on the PACHA icon next to the clock and open PACHA again.`,
    },
    missingBackground: 'design/tokens.json lacks a mode of the colour “Neutros/fondo”.',
  },
};

/** The texts that the main process shows, in Spanish until PACHA switches languages (UC-44). */
export const SHOWN_TEXTS: MainTexts = MAIN_TEXTS.Spanish;
