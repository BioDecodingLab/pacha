/**
 * The header of a page: its title, one sentence under it and the actions at the end, as the
 * Figma component «Contenido/Encabezado de página» [395:702] draws it (D-1117).
 */

import type { ReactNode } from 'react';

import './page-header.css';

/** What a page header shows. */
export interface PageHeaderProps {
  /** The title of the page, which names the screen. */
  readonly title: string;
  /** One sentence that says what the page shows or what the person can do. */
  readonly description?: string;
  /**
   * The buttons at the end, the one amber button last. They stay beside the title while the title
   * block keeps its minimum width of 17 rem; when the buttons and that minimum no longer fit on
   * one line, the buttons wrap under the title.
   */
  readonly actions?: ReactNode;
  /**
   * The level of the title. A screen's own title is level 1, and a header inside a dialog or a
   * panel takes level 2 so the page keeps one level-1 heading.
   */
  readonly headingLevel?: 1 | 2;
}

/**
 * Draws the header of a page.
 *
 * @param props - The title, the optional description and actions, and the heading level.
 * @returns A header block whose title is a heading.
 */
export function PageHeader({
  title,
  description,
  actions,
  headingLevel = 1,
}: PageHeaderProps): ReactNode {
  const Heading = headingLevel === 1 ? 'h1' : 'h2';
  return (
    <div className="page-header">
      <div className="page-header__text">
        <Heading className="page-header__title">{title}</Heading>
        {description === undefined ? null : (
          <p className="page-header__description">{description}</p>
        )}
      </div>
      {actions === undefined ? null : <div className="page-header__actions">{actions}</div>}
    </div>
  );
}
