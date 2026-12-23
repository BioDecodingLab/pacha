/**
 * The figure card of the Figma frame «Sistema de diseño · Datos» [73:218], such as «Lotes
 * activos» and «Dudas sin lote de revisión»: an icon tile and a label, a large figure with an
 * optional note or detail, and an optional progress bar (D-1117).
 */

import type { ReactNode } from 'react';

import { IconTile, TileSize, type TileTone } from './IconTile.tsx';
import './stat-card.css';

/** What a figure card shows. */
export interface StatCardProps {
  /** What the figure counts, such as «Lotes activos». */
  readonly label: string;
  /** The icon in the tile; the label carries the meaning. */
  readonly icon: ReactNode;
  /** The colouring of the tile. */
  readonly tone: TileTone;
  /** The figure, written as the screen shows it, such as «62». */
  readonly value: string;
  /** A warning beside the figure, such as «la más antigua: 4 días». */
  readonly note?: string | undefined;
  /** A neutral fact under the figure, such as «2 categorías». */
  readonly detail?: string | undefined;
  /** A progress bar under the figure, such as the share of active batches answered. */
  readonly progress?: ReactNode;
}

/**
 * Draws the card.
 *
 * The Figma writes the note in «Estados/error», which reaches 3.3:1 on white, so it takes
 * «Estados/error tinta», which reaches 7.5:1 (D-1106, D-1117). The Figma writes a neutral fact
 * in «Neutros/tinta 3», which reaches 3.0:1, so the detail takes «Neutros/tinta 2» (D-1106).
 *
 * @param props - The label, the icon and its tone, the figure, the note, the detail and the bar.
 * @returns A card with the figure's parts.
 */
export function StatCard({
  label,
  icon,
  tone,
  value,
  note,
  detail,
  progress,
}: StatCardProps): ReactNode {
  return (
    <section className="stat-card" aria-label={label}>
      <div className="stat-card__head">
        <IconTile tone={tone} size={TileSize.Small}>
          {icon}
        </IconTile>
        <p className="stat-card__label">{label}</p>
      </div>
      <p className="stat-card__figure">
        <span className="stat-card__value">{value}</span>
        {note === undefined ? null : <span className="stat-card__note">{note}</span>}
      </p>
      {detail === undefined ? null : <p className="stat-card__detail">{detail}</p>}
      {progress}
    </section>
  );
}
