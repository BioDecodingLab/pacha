/**
 * The addresses of the screen «Secuencias»: `#/secuencias` for the list and
 * `#/secuencias/<sequence>` for one sequence.
 */

import { screenId } from '../../shell/navigation.ts';
import { hashOf } from '../../shell/screen-route.ts';

/** The screen's identifier, which its address carries. */
export const SEQUENCES_SCREEN = screenId('secuencias');

/** Gives the address of one sequence. */
export function sequenceHash(sequence: string): string {
  return `${hashOf(SEQUENCES_SCREEN)}/${sequence}`;
}

/** Goes back to the list. */
export function openList(): void {
  window.location.hash = hashOf(SEQUENCES_SCREEN);
}

/** Opens one sequence. */
export function openSequence(sequence: string): void {
  window.location.hash = sequenceHash(sequence);
}
