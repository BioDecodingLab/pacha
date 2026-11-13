/**
 * The three layouts of the window, chosen by its width (D-402, D-403).
 *
 * A wide window shows the full sidebar, a medium one shows the icon rail, and a narrow one shows
 * one column with a menu button. The window never gets narrower than 640 px, which the main
 * process enforces.
 */

/** The layouts of the window, from the widest to the narrowest. */
export const WindowLayout = {
  /** 1440 px and wider: the full sidebar beside the content. */
  Wide: 'wide',
  /** From 1024 to 1439 px: the icon rail beside the content. */
  Medium: 'medium',
  /** Below 1024 px: one column, with the sidebar behind a menu button. */
  Narrow: 'narrow',
} as const;

/** One of the three layouts. */
export type WindowLayout = (typeof WindowLayout)[keyof typeof WindowLayout];

/** The narrowest width, in CSS pixels, that shows the wide layout. */
export const WIDE_FROM = 1440;

/** The narrowest width, in CSS pixels, that shows the medium layout. */
export const MEDIUM_FROM = 1024;

/**
 * Chooses the layout for a window width.
 *
 * @param width - The width of the window's page, in CSS pixels.
 * @returns The layout that D-402 and D-403 give that width.
 */
export function layoutForWidth(width: number): WindowLayout {
  if (width >= WIDE_FROM) {
    return WindowLayout.Wide;
  }
  if (width >= MEDIUM_FROM) {
    return WindowLayout.Medium;
  }
  return WindowLayout.Narrow;
}
