/**
 * The English twin of `role-texts.ts`: an English page shows these words on the person's card in
 * place of the Spanish ones, and the two files stand side by side so that a change of one shows
 * the other (D-466, ADR-0046).
 */

import type { TwinOf } from '../text/text-twin.ts';
import type * as Spanish from './role-texts.ts';

export const ROLE_WORDS: TwinOf<typeof Spanish.ROLE_WORDS> = {
  coordinator: 'coordinator',
  expert: 'expert',
  specialist: 'specialist',
  annotator: 'annotator',
  'ML practitioner': 'ML practitioner',
};

export const AWAITS_A_ROLE: TwinOf<typeof Spanish.AWAITS_A_ROLE> = 'Waiting for a role';
