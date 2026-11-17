/**
 * The bar that ends a screen or a dialog with its actions, as the Figma component
 * «Acciones/Barra de acciones» [395:695] draws it (D-1117).
 */

import type { ReactNode } from 'react';

import './action-bar.css';

/** Where the bar sits, which sets the line and the space above its buttons. */
export const ActionBarPlacement = {
  /** At the foot of a screen: a line, then 18 px above the buttons. */
  Screen: 'screen',
  /** At the foot of a dialog: a line, then 14 px above the buttons. */
  Dialog: 'dialog',
  /**
   * Under a block that already draws its own line, as the Figma's «Solo cerrar»: no line and
   * no space above the buttons.
   */
  Bare: 'bare',
} as const;

/** One of the three places of an action bar. */
export type ActionBarPlacement = (typeof ActionBarPlacement)[keyof typeof ActionBarPlacement];

/** What the action bar holds. */
export interface ActionBarProps {
  /** Where the bar sits. */
  readonly placement: ActionBarPlacement;
  /**
   * The name of the group of actions, for a screen reader; leave it out when the dialog or the
   * screen around the bar already names the actions.
   */
  readonly label?: string;
  /**
   * The group at the start of the line, apart from the buttons at the end. The Figma's «Guardar ·
   * corregir · quitar» keeps the amber «Guardar el comentario» here and puts the two soft buttons
   * at the end. Leave it out when every button belongs at the end.
   */
  readonly leading?: ReactNode;
  /**
   * The buttons at the end of the line, in the order of the Figma: the action that cancels or
   * goes back on the left, the action that advances on the right, and red only for what destroys.
   */
  readonly children: ReactNode;
}

/**
 * Draws the bar with its buttons at the end of the line, and a group at the start when the
 * screen gives one.
 *
 * The bar keeps its buttons in reading order, so the keyboard reaches the group at the start
 * first and then the group at the end, from left to right. The one amber button of the screen
 * comes last in the group at the end, or leads the group at the start (D-1106).
 *
 * @param props - The bar's place, its optional name, the group at the start and the buttons.
 * @returns A group of actions, under a thin line unless the place is bare.
 */
export function ActionBar({ placement, label, leading, children }: ActionBarProps): ReactNode {
  return (
    <div
      className={`action-bar action-bar--${placement}`}
      role={label === undefined ? undefined : 'group'}
      aria-label={label}
    >
      {leading === undefined ? null : <div className="action-bar__start">{leading}</div>}
      <div className="action-bar__end">{children}</div>
    </div>
  );
}
