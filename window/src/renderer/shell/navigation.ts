/**
 * The shapes of the sidebar's entries and the identifier of a screen.
 *
 * The route table of `routes.tsx` makes the entries, one per screen that exists, so the shell
 * itself builds no screen.
 */

import type { ReactNode } from 'react';

import { FAULT_TEXTS } from './shell-texts.ts';

declare const screenIdBrand: unique symbol;

/** The identifier of one screen of the window, such as `inicio`. */
export type ScreenId = string & { readonly [screenIdBrand]: true };

/**
 * Makes a screen identifier from its text.
 *
 * @param text - Lower-case letters, digits and hyphens, such as `inicio`.
 * @returns The identifier.
 * @throws Error when the text holds any other character or is empty.
 */
export function screenId(text: string): ScreenId {
  if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/u.test(text)) {
    throw new Error(FAULT_TEXTS.notAScreenId(text));
  }
  return text as ScreenId;
}

/** One entry of the sidebar, which opens one screen. */
export interface NavigationEntry {
  /** The screen that the entry opens. */
  readonly id: ScreenId;
  /** The entry's label in the page's language, which the icon rail gives as the button's name. */
  readonly label: string;
  /** A decorative icon of 20 by 20 px; the label carries the meaning. */
  readonly icon: ReactNode;
}

/** A labelled group of entries, such as «Mi trabajo». */
export interface NavigationGroup {
  /** The group's label in the page's language, shown above its entries in the full sidebar. */
  readonly label: string;
  /** The entries of the group, in the order the sidebar shows them. */
  readonly entries: readonly NavigationEntry[];
}
