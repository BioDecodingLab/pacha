/**
 * The options of the window: its sizes, its background and the isolation of its pages.
 *
 * The window never gets smaller than 640 by 560 px, the narrowest layout's limit (D-402,
 * D-403). Its pages run sandboxed, without Node, and apart from the preload script, as
 * Electron's security checklist asks.
 */

import type { BrowserWindowConstructorOptions } from 'electron';

import tokens from '../../design/tokens.json';
import { SHOWN_TEXTS } from './texts.ts';

/** A width and a height in CSS pixels. */
export interface Size {
  readonly width: number;
  readonly height: number;
}

/** The smallest window that every layout fits. */
export const MINIMUM_WINDOW_SIZE: Size = { width: 640, height: 560 };

/** The window's size at its first start: the Figma's desktop frame of 1440 px. */
export const PREFERRED_WINDOW_SIZE: Size = { width: 1440, height: 960 };

function backgroundColour(dark: boolean): string {
  // The window's frame takes the page's background, so no white flash shows before the page.
  const colour = tokens.colors['Neutros/fondo'][dark ? 1 : 0];
  if (colour === undefined) {
    throw new Error(SHOWN_TEXTS.missingBackground);
  }
  return colour;
}

/**
 * Gives the window's first size on a screen.
 *
 * @param workArea - The screen's area without the task bar or the menu bar.
 * @returns The preferred size, shrunk to the work area but never below the minimum.
 */
export function initialWindowSize(workArea: Size): Size {
  return {
    width: Math.max(
      MINIMUM_WINDOW_SIZE.width,
      Math.min(PREFERRED_WINDOW_SIZE.width, workArea.width),
    ),
    height: Math.max(
      MINIMUM_WINDOW_SIZE.height,
      Math.min(PREFERRED_WINDOW_SIZE.height, workArea.height),
    ),
  };
}

/**
 * Gives the options of the window.
 *
 * @param preload - The path of the built preload script.
 * @param size - The window's first size.
 * @param dark - Whether the system uses its dark mode, so the window opens in the right colour.
 * @returns The options for Electron's BrowserWindow.
 */
export function windowOptions(
  preload: string,
  size: Size,
  dark: boolean,
): BrowserWindowConstructorOptions {
  return {
    ...size,
    minWidth: MINIMUM_WINDOW_SIZE.width,
    minHeight: MINIMUM_WINDOW_SIZE.height,
    title: 'PACHA',
    // The window shows once its page has drawn, so the person never sees an empty frame.
    show: false,
    backgroundColor: backgroundColour(dark),
    webPreferences: {
      preload,
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      webSecurity: true,
      spellcheck: false,
    },
  };
}
