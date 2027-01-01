/**
 * The Spanish words of the roles on the person's card, kept apart so that the code holds no
 * screen text (C1 of D-1063).
 */

import type { Role } from '../api/sign-in.tsx';

/**
 * Each role's Spanish word, in the order in which a card lists the roles, as frame 73:450 puts
 * the coordinator first.
 *
 * PACHA records no gender, so a role reads in one form, the one that the glossary writes,
 * whatever the frames draw (the arbiter's ruling of 31 December 2026 under D-1114).
 */
export const ROLE_WORDS: Readonly<Record<Role, string>> = {
  coordinator: 'coordinador',
  expert: 'experto',
  specialist: 'especialista',
  annotator: 'anotador',
  'ML practitioner': 'especialista en aprendizaje automático',
};

/** What the card says of a member whom no coordinator has given a role, as frame 961:187317. */
export const AWAITS_A_ROLE = 'Espera un rol';
