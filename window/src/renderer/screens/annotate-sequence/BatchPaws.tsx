/**
 * The progress of a batch drawn as paws, as Figma frame 368:43576 shows it in the top bar: twenty
 * paws, one for each twentieth of the batch. The annotation screen counts sequences with them and
 * the review screen counts doubtful fields, so the screen names what the paws count.
 */

import type { ReactNode } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { pawStates } from './sequence-view.ts';

/** What the paws need. */
export interface BatchPawsProps {
  /** The number of things in the batch. */
  readonly size: number;
  /** The number still to answer, the one on screen included. */
  readonly left: number;
  /** What a screen reader hears for the whole row, such as «Secuencia 15 de 120». */
  readonly label: string;
  /** A class that the screen adds to the row, to style it apart from the other screen's row. */
  readonly className?: string | undefined;
}

/**
 * Draws the paws of a batch.
 *
 * @param props - The batch's size, what is left, the row's accessible name and its extra class.
 * @returns The row of paws.
 */
export function BatchPaws({ size, left, label, className }: BatchPawsProps): ReactNode {
  return (
    <span
      className={
        className === undefined ? 'annotate-progress__paws' : `annotate-progress__paws ${className}`
      }
      role="img"
      aria-label={label}
    >
      {pawStates(size, left).map((paw) => (
        <span
          key={paw.number}
          className={`annotate-progress__paw annotate-progress__paw--${paw.state}`}
        >
          <Glyph name="paw" />
        </span>
      ))}
    </span>
  );
}
