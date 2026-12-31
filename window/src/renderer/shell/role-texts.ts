/**
 * The Spanish words of the roles on the person's card, kept apart so that the code holds no
 * screen text (C1 of D-1063).
 */

import type { Role } from '../api/sign-in.tsx';

/**
 * Each role's Spanish word, in the order in which a card lists the roles, as «Coordinadora ·
 * experta» of frame 73:450 puts the coordinator first.
 *
 * The words are the glossary's, in the feminine forms that the Figma writes, because no result
 * of the core tells a person's gender.
 */
export const ROLE_WORDS: Readonly<Record<Role, string>> = {
  coordinator: 'coordinadora',
  expert: 'experta',
  specialist: 'especialista',
  annotator: 'anotadora',
  'ML practitioner': 'especialista en aprendizaje automático',
};

/** What the card says of a member whom no coordinator has given a role, as frame 961:187317. */
export const AWAITS_A_ROLE = 'Espera un rol';
