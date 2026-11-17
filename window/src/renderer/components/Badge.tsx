/**
 * The badge: a short label on a pale pill, as the Figma component «Contenido/Insignia» [395:699]
 * draws it (D-1117).
 */

import type { ReactNode } from 'react';

import './badge.css';

/** The colouring of a badge, named by what it tells. */
export const BadgeTone = {
  /** Something is hard or wrong: «Difícil». */
  Error: 'error',
  /** Something needs care: «Tu lote · fácil». */
  Warning: 'warning',
  /** Something is fine or active: «Activo». */
  Success: 'success',
  /** A neutral fact about the thing beside it. */
  Info: 'info',
  /** A fact about a model or an expert's path. */
  Violet: 'violet',
  /** A plain tag that carries no judgement. */
  Neutral: 'neutral',
} as const;

/** One of the colourings of a badge. */
export type BadgeTone = (typeof BadgeTone)[keyof typeof BadgeTone];

interface BadgeBase {
  /** The colouring of the badge. */
  readonly tone: BadgeTone;
  /** The text of the badge, which carries the meaning on its own. */
  readonly children: ReactNode;
}

/** A badge with a text, and with an icon or a dot, never both. */
export type BadgeProps =
  | (BadgeBase & { readonly icon?: ReactNode; readonly dot?: never })
  | (BadgeBase & { readonly dot?: boolean; readonly icon?: never });

/**
 * Draws a badge.
 *
 * The icon and the dot only decorate: the text says what the badge means, so colour never
 * carries the meaning alone (D-1106).
 *
 * @param props - The badge's tone, its text and its optional icon or dot.
 * @returns An inline pill.
 */
export function Badge({ tone, icon, dot = false, children }: BadgeProps): ReactNode {
  return (
    <span className={`badge badge--${tone}`}>
      {icon === undefined ? null : (
        <span className="badge__icon" aria-hidden="true">
          {icon}
        </span>
      )}
      {dot ? <span className="badge__dot" aria-hidden="true" /> : null}
      <span>{children}</span>
    </span>
  );
}
