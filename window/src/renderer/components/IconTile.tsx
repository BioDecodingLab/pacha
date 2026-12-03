/**
 * The tinted square that holds an icon at the head of a card and of a notification, as the
 * Figma frames «Contenido/Encabezado de tarjeta» [395:701] and «Contenido/Aviso» [395:703] draw
 * it (D-1117).
 */

import type { ReactNode } from 'react';

import './icon-tile.css';

/** The colouring of a tile. */
export const TileTone = {
  /** Pale amber, for something that waits for the person. */
  Warning: 'warning',
  /** Pale green, for something that is in order. */
  Success: 'success',
  /** Pale blue, for information. */
  Info: 'info',
  /** Pale violet, for what the person answers or what a model proposes. */
  Violet: 'violet',
  /** Pale grey, for a plain topic. */
  Neutral: 'neutral',
} as const;

/** One of the colourings of a tile. */
export type TileTone = (typeof TileTone)[keyof typeof TileTone];

/** The two sizes of the Figma: 34 px at a card's head and 40 px in a notification. */
export const TileSize = {
  Small: 'small',
  Large: 'large',
} as const;

/** One of the two sizes of a tile. */
export type TileSize = (typeof TileSize)[keyof typeof TileSize];

/** What a tile shows. */
export interface IconTileProps {
  /** The colouring of the tile. */
  readonly tone: TileTone;
  /** The size of the tile. */
  readonly size: TileSize;
  /** The icon, which the text beside the tile names. */
  readonly children: ReactNode;
}

/**
 * Draws a tile around an icon.
 *
 * @param props - The tile's tone, its size and its icon.
 * @returns A decorative square that a screen reader skips.
 */
export function IconTile({ tone, size, children }: IconTileProps): ReactNode {
  return (
    <span className={`icon-tile icon-tile--${tone} icon-tile--${size}`} aria-hidden="true">
      {children}
    </span>
  );
}
