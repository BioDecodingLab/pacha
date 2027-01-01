/**
 * The address of the screen on view, kept in the page's hash as `#/<screen id>`.
 *
 * The hash changes no file the window loads, so a change of screen never reloads the page and
 * never asks the main process to leave the window's own pages.
 */

import { useSyncExternalStore } from 'react';

import { type ScreenId, screenId } from './navigation.ts';

const PREFIX = '#/';

/** A record's identifier, a canonical lower-case UUID. */
export const RECORD_IDENTIFIER = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/u;

/**
 * Reads the screen that a hash names.
 *
 * @param hash - The page's hash, such as `#/lotes`.
 * @returns The screen's identifier, or undefined when the hash names no screen.
 */
export function screenIdOfHash(hash: string): ScreenId | undefined {
  if (!hash.startsWith(PREFIX)) {
    return undefined;
  }
  try {
    // An address may name one record after its screen, as `#/conversaciones/<sequence>` does.
    // Anything else after the screen makes it no address of PACHA's.
    const [first = '', record, ...rest] = hash.slice(PREFIX.length).split('/');
    const named = record === undefined || RECORD_IDENTIFIER.test(record);
    return named && rest.length === 0 ? screenId(first) : undefined;
  } catch {
    // An address typed by hand may hold any text. The window then opens its first screen, as it
    // does for an empty hash.
    return undefined;
  }
}

/**
 * Gives the hash that opens a screen.
 *
 * @param id - The screen's identifier.
 * @returns The hash, such as `#/lotes`.
 */
export function hashOf(id: ScreenId): string {
  return `${PREFIX}${id}`;
}

function currentHash(): string {
  return window.location.hash;
}

/**
 * Follows the record that the page's address names after its screen.
 *
 * @returns The record's identifier, such as the sequence of `#/seguir/<sequence>`, or undefined
 *     when the address names none.
 */
export function useAddressedRecord(): string | undefined {
  const hash = useSyncExternalStore(subscribe, currentHash);
  return screenIdOfHash(hash) === undefined ? undefined : hash.slice(PREFIX.length).split('/')[1];
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener('hashchange', onChange);
  return () => {
    window.removeEventListener('hashchange', onChange);
  };
}

function openScreen(id: ScreenId): void {
  window.location.hash = hashOf(id);
}

/**
 * Follows the screen that the page's address names.
 *
 * @returns The identifier that the address names, if any, and the function that opens a screen.
 */
export function useScreenAddress(): readonly [ScreenId | undefined, (id: ScreenId) => void] {
  const hash = useSyncExternalStore(subscribe, currentHash);
  return [screenIdOfHash(hash), openScreen];
}
