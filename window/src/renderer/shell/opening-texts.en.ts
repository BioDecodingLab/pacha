/**
 * The English twin of `opening-texts.ts`: an English page shows these texts in place of the
 * Spanish ones, and the two files stand side by side so that a change of one shows the other
 * (D-466, ADR-0046).
 */

import type { TwinOf } from '../text/text-twin.ts';
import { SIGN_UP_TEXTS } from '../screens/sign-up/texts.ts';
import type * as Spanish from './opening-texts.ts';

export const OPENING_TEXTS: TwinOf<typeof Spanish.OPENING_TEXTS> = {
  checking: {
    title: 'PACHA is checking this computer',
    text: 'PACHA is checking the disk lock and recovering the work that was in progress.',
  },
  unlocked: SIGN_UP_TEXTS.ready.unlocked,
  unreadDisk: SIGN_UP_TEXTS.ready.diskUnread,
  notRecovered:
    'PACHA could not recover the work that was in progress. Close the window and open PACHA again to retry.',
  understood: 'Got it',
};
