/**
 * The empty state of the Figma frame «Sistema de diseño · Datos» [73:218]: what a list shows when
 * it has nothing, which says why and what to do (D-1117).
 */

import type { ReactNode } from 'react';

import './empty-state.css';

interface EmptyStateBase {
  /** What is missing, such as «Por ahora no hay lotes para ti». */
  readonly title: string;
  /** The level of the title in the screen's outline of headings. */
  readonly headingLevel: 1 | 2 | 3 | 4;
  /** Why the list is empty and what happens next. */
  readonly children: ReactNode;
  /** The way forward, such as the button «Volver al inicio». */
  readonly action?: ReactNode;
}

/**
 * What an empty state shows: the icon in the green circle, or a picture of the frame's own, such
 * as the three tiles of «Todavía no hay modelos» [136:13650], never both.
 */
export type EmptyStateProps =
  | (EmptyStateBase & {
      /** The icon in the green circle; the title carries the meaning. */
      readonly icon: ReactNode;
      readonly illustration?: never;
    })
  | (EmptyStateBase & {
      /** The picture that replaces the circle; it is decorative, and the title carries the meaning. */
      readonly illustration: ReactNode;
      readonly icon?: never;
    });

/**
 * Draws the empty state, centred in its card.
 *
 * @param props - The icon or the illustration, the title and its level, the explanation and the
 *     action. A title of level 1 serves a screen that holds nothing else, such as the frame's wait
 *     for the core.
 * @returns A centred column.
 */
export function EmptyState({
  icon,
  illustration,
  title,
  headingLevel,
  children,
  action,
}: EmptyStateProps): ReactNode {
  const Heading = `h${String(headingLevel)}` as 'h1' | 'h2' | 'h3' | 'h4';
  return (
    <div className="empty-state">
      {illustration === undefined ? (
        <span className="empty-state__icon" aria-hidden="true">
          {icon}
        </span>
      ) : (
        <span className="empty-state__illustration" aria-hidden="true">
          {illustration}
        </span>
      )}
      <Heading className="empty-state__title">{title}</Heading>
      <p className="empty-state__text">{children}</p>
      {action}
    </div>
  );
}
