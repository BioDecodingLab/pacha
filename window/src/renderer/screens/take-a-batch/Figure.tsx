/**
 * One figure of a detail pane: a label over a value, with an optional line of 12 px under it.
 * The pane of an annotation batch and the pane of a review batch both draw their figures with it,
 * so the label, the value and the note keep one shape (C11 of D-1066).
 */

import type { ReactNode } from 'react';

import './take-a-batch.css';

/** What a figure shows. */
export interface FigureProps {
  /** What the figure measures, such as «Campos con duda». */
  readonly label: string;
  /** The value, or a list of lines when the figure is wide. */
  readonly children: ReactNode;
  /** A line under the value, such as the method that produced it. */
  readonly note?: string | undefined;
  /** Whether the figure spans both columns of the pane, as a list of lines needs. */
  readonly wide?: boolean;
}

/**
 * Draws one figure of a pane, as an entry of its description list.
 *
 * @param props - The label, the value, the optional note and whether the figure spans the pane.
 * @returns A block with a term and its description.
 */
export function Figure({ label, children, note, wide = false }: FigureProps): ReactNode {
  return (
    <div className={wide ? 'offer-figure offer-figure--wide' : 'offer-figure'}>
      <dt className="offer-figure__label">{label}</dt>
      <dd className="offer-figure__value">{children}</dd>
      {note === undefined ? null : <dd className="offer-figure__note">{note}</dd>}
    </div>
  );
}
