/**
 * The header of a card: an optional icon tile, a title, a line of detail and an optional button,
 * as the Figma component «Contenido/Encabezado de tarjeta» [395:701] draws it (D-1117).
 */

import type { ReactNode } from 'react';

import './card-header.css';
import { Glyph } from './icons.tsx';
import { IconTile, TileSize, TileTone } from './IconTile.tsx';

/** What a card header shows. */
export interface CardHeaderProps {
  /** The title of the card. */
  readonly title: string;
  /** One line under the title that says what the card holds. */
  readonly subtitle?: string;
  /** The icon in the tile before the title. */
  readonly icon?: ReactNode;
  /** The colouring of the tile; Neutral when the header gives none. */
  readonly iconTone?: TileTone;
  /** A button at the end, such as «Abrir la secuencia». */
  readonly action?: ReactNode;
  /** A read-only note under the title, such as why the person cannot write in this card. */
  readonly note?: string;
  /**
   * The level of the title, below the screen's own level 1: 2 for a card directly on a screen,
   * 3 for a card inside a section.
   */
  readonly headingLevel?: 2 | 3 | 4;
}

const HEADINGS = { 2: 'h2', 3: 'h3', 4: 'h4' } as const;

/**
 * Draws the header of a card.
 *
 * The Figma draws the subtitle in «Neutros/tinta 3», which reaches 3.0:1 on white, and the
 * design system keeps that colour away from text (D-1106), so the subtitle takes «Neutros/tinta
 * 2» (D-1117).
 *
 * @param props - The title and the optional parts of the header.
 * @returns A header block whose title is a heading.
 */
export function CardHeader({
  title,
  subtitle,
  icon,
  iconTone = TileTone.Neutral,
  action,
  note,
  headingLevel = 2,
}: CardHeaderProps): ReactNode {
  const Heading = HEADINGS[headingLevel];
  return (
    <div className="card-header">
      {icon === undefined ? null : (
        <IconTile tone={iconTone} size={TileSize.Small}>
          {icon}
        </IconTile>
      )}
      <div className="card-header__text">
        <Heading className="card-header__title">{title}</Heading>
        {note === undefined ? null : (
          <p className="card-header__note">
            <span className="card-header__note-icon" aria-hidden="true">
              <Glyph name="eye" />
            </span>
            {note}
          </p>
        )}
        {subtitle === undefined ? null : <p className="card-header__subtitle">{subtitle}</p>}
      </div>
      {action === undefined ? null : <div className="card-header__action">{action}</div>}
    </div>
  );
}
