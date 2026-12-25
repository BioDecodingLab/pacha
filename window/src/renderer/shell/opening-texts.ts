/**
 * The Spanish texts of the checks of the opening (UC-50 V3.1), kept apart so that no text of a
 * person's screen hides in the code (C1 of D-1063, CODING_RULES section 3).
 *
 * The warning of an unlocked disk reuses the sign-up's words (UC-44 V7), so the two screens say
 * the same about the same disk.
 */

import { SIGN_UP_TEXTS } from '../screens/sign-up/texts.ts';

/** The texts of the hold and of the warnings of the opening. */
export const OPENING_TEXTS = {
  checking: {
    title: 'PACHA revisa esta computadora',
    text: 'PACHA revisa el bloqueo del disco y recupera el trabajo que quedó en curso.',
  },
  unlocked: SIGN_UP_TEXTS.ready.unlocked,
  unreadDisk: SIGN_UP_TEXTS.ready.diskUnread,
  notRecovered:
    'PACHA no pudo recuperar el trabajo que quedó en curso. Cierra la ventana y abre PACHA otra vez para intentarlo.',
  understood: 'Entendido',
} as const;
