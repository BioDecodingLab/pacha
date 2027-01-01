/**
 * PACHA's icon in the system tray, which keeps PACHA working after its window closes (D-1060).
 *
 * The core and the models worker go on with their work while no window is open, so a long run
 * started before a weekend finishes unattended. The tray's menu opens the window again or quits
 * PACHA with «Salir de PACHA».
 */

import type { MenuItemConstructorOptions } from 'electron';

import { SHOWN_TEXTS } from './texts.ts';

/** What the tray's menu can do. */
export interface TrayActions {
  /** Opens PACHA's window, or brings the open one to the front. */
  readonly open: () => void;
  /** Quits PACHA: the window, the core and the worker. */
  readonly quit: () => void;
}

/** The tray icon's tooltip, the program's name. */
export const TRAY_TOOLTIP = 'PACHA';

/** The labels of the tray's menu, which `texts.ts` words. */
export const TrayLabel = {
  Open: SHOWN_TEXTS.openPacha,
  Quit: SHOWN_TEXTS.quitPacha,
} as const;

/**
 * Describes the tray's menu, which Electron's `Menu.buildFromTemplate` builds.
 *
 * @param actions - What each item does.
 * @returns The two items, with a separator that keeps «Salir de PACHA» apart from the other.
 */
export function trayMenu(actions: TrayActions): MenuItemConstructorOptions[] {
  return [
    { label: TrayLabel.Open, click: actions.open },
    { type: 'separator' },
    { label: TrayLabel.Quit, click: actions.quit },
  ];
}

/**
 * Gives the tray icon's side in pixels for a system.
 *
 * @param platform - The system.
 * @returns 16 on macOS, whose menu bar draws small icons, and 32 elsewhere, which Windows and
 *   Linux scale down to their trays.
 */
export function trayIconSide(platform: NodeJS.Platform): number {
  return platform === 'darwin' ? 16 : 32;
}
