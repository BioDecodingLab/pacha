/**
 * The progress bar of the Figma frame «Sistema de diseño · Datos» [73:218]: an 8 px track with a
 * green or a red fill, as in «Cifras, avance y personas» and in the column «Avance» of a table
 * (D-1117).
 */

import type { ReactNode } from 'react';

import './progress-bar.css';

/** The two colourings of the fill. */
export const ProgressTone = {
  /** Green, for work that advances as it should. */
  Success: 'success',
  /** Red, for a share that warns, such as the doubts that wait outside a review batch. */
  Error: 'error',
} as const;

/** One of the two colourings of the fill. */
export type ProgressTone = (typeof ProgressTone)[keyof typeof ProgressTone];

/** What a progress bar shows. */
export interface ProgressBarProps {
  /** What the bar measures, such as «Avance del lote»; a screen reader announces it. */
  readonly label: string;
  /** How much is done, from 0 to `total`. */
  readonly done: number;
  /** The whole, which must be above zero. */
  readonly total: number;
  /** The colouring of the fill; green unless the share warns. */
  readonly tone?: ProgressTone | undefined;
}

/**
 * Gives the share of the whole that is done, kept between 0 and 1.
 *
 * A count can run past its total for a moment while records arrive, so the share is clamped and
 * the bar never draws outside its track.
 *
 * @param done - How much is done.
 * @param total - The whole; a total of zero or less gives a share of zero.
 * @returns The share, from 0 to 1.
 */
export function shareOf(done: number, total: number): number {
  if (!(total > 0) || !(done > 0)) {
    return 0;
  }
  // Compare before dividing: an infinite count over an infinite whole divides to NaN, which
  // Math.min passes on, and a screen reader would then hear «NaN %» (D-1106).
  if (done >= total) {
    return 1;
  }
  return done / total;
}

/**
 * Draws the bar; a screen reader hears its label and the share as a percentage.
 *
 * @param props - The label, the count, the whole and the colouring.
 * @returns A progress bar.
 */
export function ProgressBar({
  label,
  done,
  total,
  tone = ProgressTone.Success,
}: ProgressBarProps): ReactNode {
  const share = shareOf(done, total);
  // Rounding alone would fill the bar while part of the whole is left, such as 1.1 GB free of
  // 256 GB, so a share below one reads 99 % at most.
  const percent = share < 1 ? Math.min(99, Math.round(share * 100)) : 100;
  return (
    <div
      className={`progress progress--${tone}`}
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      aria-valuetext={`${String(percent)} %`}
    >
      <div className="progress__fill" style={{ width: `${String(percent)}%` }} />
    </div>
  );
}
