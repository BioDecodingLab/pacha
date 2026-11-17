/**
 * Two layout helpers for the stories of the design system: a stage that sets the surface a
 * component sits on, and a row with an optional label, as the Figma's component frames show
 * their variants.
 */

import type { ReactNode } from 'react';

import './stage.css';

/** The surface under the components: the white panel of the Figma frames or the page. */
export type StageSurface = 'card' | 'page';

/** What a stage holds. */
export interface StageProps {
  /** The surface; the white panel unless the story shows the page's own background. */
  readonly surface?: StageSurface;
  /** The components to arrange. */
  readonly children: ReactNode;
}

/**
 * Draws a padded surface that fills the story.
 *
 * @param props - The surface and the components on it.
 * @returns A block with the surface's colour behind its children.
 */
export function Stage({ surface = 'card', children }: StageProps): ReactNode {
  return <div className={`stage stage--${surface}`}>{children}</div>;
}

/** What a row holds. */
export interface StageRowProps {
  /** The label before the components, such as «Grande»; leave it out when the row needs none. */
  readonly label?: string;
  /** Whether the components align at their tops, for components of different heights. */
  readonly top?: boolean;
  /** The components of the row. */
  readonly children: ReactNode;
}

/**
 * Draws a wrapping row of components with an optional label.
 *
 * @param props - The label, the alignment and the components.
 * @returns A flex row.
 */
export function StageRow({ label, top = false, children }: StageRowProps): ReactNode {
  return (
    <div className={top ? 'stage__row stage__row--top' : 'stage__row'}>
      {label === undefined ? null : <span className="stage__label">{label}</span>}
      {children}
    </div>
  );
}
