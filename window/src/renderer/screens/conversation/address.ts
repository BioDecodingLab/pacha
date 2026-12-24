/**
 * The address of a sequence's conversation, `#/conversaciones/<sequence>` (UC-45).
 *
 * The first segment names the screen, as every address does, and the second names the sequence,
 * so another screen opens a conversation with a plain link.
 */

import { useSyncExternalStore } from 'react';

import { screenId } from '../../shell/navigation.ts';
import { hashOf, RECORD_IDENTIFIER } from '../../shell/screen-route.ts';

/** The screen of the conversations. */
export const CONVERSATIONS_SCREEN = screenId('conversaciones');

/**
 * Gives the address that opens a sequence's conversation.
 *
 * @param sequence - The sequence's identifier.
 * @returns The hash, ready for a link.
 */
export function conversationHash(sequence: string): string {
  return `${hashOf(CONVERSATIONS_SCREEN)}/${sequence}`;
}

/**
 * Reads the sequence that an address names.
 *
 * @param hash - The window's hash.
 * @returns The sequence, or undefined when the address names none or holds no identifier.
 */
export function sequenceOfHash(hash: string): string | undefined {
  const sequence = hash.split('/')[2];
  return sequence !== undefined && RECORD_IDENTIFIER.test(sequence) ? sequence : undefined;
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener('hashchange', onChange);
  return () => {
    window.removeEventListener('hashchange', onChange);
  };
}

/**
 * Follows the sequence that the window's address names.
 *
 * @returns The sequence on view, or undefined.
 */
export function useAddressedSequence(): string | undefined {
  return useSyncExternalStore(subscribe, () => sequenceOfHash(window.location.hash));
}
