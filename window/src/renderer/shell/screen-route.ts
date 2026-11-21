/**
 * The address of the screen on view, kept in the page's hash as `#/<screen id>`.
 *
 * The hash changes no file the window loads, so a change of screen never reloads the page and
 * never asks the main process to leave the window's own pages.
 */

import { useSyncExternalStore } from 'react';

import { type ScreenId, screenId } from './navigation.ts';

const PREFIX = '#/';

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
    return screenId(hash.slice(PREFIX.length));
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
