/**
 * The geometry of the chart «Secuencias según el intervalo», kept apart from React so that
 * property tests check it alone.
 *
 * The core counts the sequences that a card makes at each grouping interval (UC-14 main.2,
 * D-260). The chart draws that count as a falling staircase on a logarithmic axis of intervals,
 * and shades the widest flat stretch, where a longer interval joins no more photos.
 */

import type { components } from '../../../shared/api/schema.ts';
import { durationSeconds } from './format.ts';

/** One point of the chart: an interval in seconds and the sequences it makes. */
export interface ChartPoint {
  /** The grouping interval, in seconds, more than 0. */
  readonly seconds: number;
  /** The sequences that the interval makes on the card. */
  readonly sequences: number;
}

/** A run of intervals that all make the same number of sequences. */
export interface FlatStretch {
  /** The shortest interval of the run, in seconds. */
  readonly from: number;
  /** The longest interval of the run, in seconds. */
  readonly to: number;
  /** The sequences that every interval of the run makes. */
  readonly sequences: number;
}

/**
 * Reads the core's chart into points ordered by interval.
 *
 * @param chart - The interval chart of the card's preview.
 * @returns The points whose interval is a duration of more than 0 seconds, shortest first.
 */
export function chartPoints(
  chart: readonly components['schemas']['IntervalSequenceCount'][],
): readonly ChartPoint[] {
  return chart
    .map(({ grouping_interval, sequence_count }) => ({
      seconds: durationSeconds(grouping_interval) ?? 0,
      sequences: sequence_count,
    }))
    .filter(({ seconds }) => seconds > 0)
    .toSorted((first, second) => first.seconds - second.seconds);
}

/**
 * Finds the widest run of intervals with one same count, measured on the logarithmic axis.
 *
 * The axis is logarithmic, so a run from 45 s to 149 s is wider than one from 5 s to 10 s: its
 * ratio, 3.3, beats 2. Of two runs of the same ratio, the first wins.
 *
 * @param points - The chart's points, shortest interval first.
 * @returns The widest run, or undefined when the chart holds no point.
 */
export function widestFlatStretch(points: readonly ChartPoint[]): FlatStretch | undefined {
  let widest: FlatStretch | undefined;
  let start = 0;
  for (let index = 1; index <= points.length; index += 1) {
    const first = points[start];
    const point = points[index];
    if (first === undefined || point?.sequences === first.sequences) {
      continue;
    }
    const last = points[index - 1] ?? first;
    const run = { from: first.seconds, to: last.seconds, sequences: first.sequences };
    if (widest === undefined || run.to / run.from > widest.to / widest.from) {
      widest = run;
    }
    start = index;
  }
  return widest;
}

/**
 * Gives the sequences that an interval makes, from the last point at or below it.
 *
 * A longer interval joins more photos, so the count holds from one point to the next.
 *
 * @param points - The chart's points, shortest interval first.
 * @param seconds - The interval.
 * @returns The sequences, or undefined when the interval lies before the first point.
 */
export function sequencesAt(points: readonly ChartPoint[], seconds: number): number | undefined {
  return points.findLast((point) => point.seconds <= seconds)?.sequences;
}

/** The plotting box of the chart, in the units of the drawing. */
export interface PlotBox {
  /** The left edge, where the shortest interval sits. */
  readonly left: number;
  /** The right edge, where the longest interval sits. */
  readonly right: number;
  /** The top edge, where the largest count sits. */
  readonly top: number;
  /** The bottom edge, where the smallest count sits. */
  readonly bottom: number;
}

/** Places intervals and counts in a plotting box. */
export interface ChartScale {
  /** The horizontal place of an interval, on a logarithmic axis. */
  readonly x: (seconds: number) => number;
  /** The vertical place of a count, on a linear axis. */
  readonly y: (sequences: number) => number;
}

/**
 * Makes the scale of a chart's points in a box.
 *
 * @param points - The chart's points, shortest interval first; at least one.
 * @param box - The plotting box.
 * @returns The scale; a single interval or a single count sits at the box's start.
 */
export function chartScale(points: readonly ChartPoint[], box: PlotBox): ChartScale {
  const seconds = points.map((point) => Math.log(point.seconds));
  const counts = points.map((point) => point.sequences);
  const [low, high] = [Math.min(...seconds), Math.max(...seconds)];
  const [fewest, most] = [Math.min(...counts), Math.max(...counts)];
  return {
    x: (value) =>
      high === low
        ? box.left
        : box.left + ((Math.log(value) - low) / (high - low)) * (box.right - box.left),
    y: (value) =>
      most === fewest
        ? box.bottom
        : box.bottom - ((value - fewest) / (most - fewest)) * (box.bottom - box.top),
  };
}

/**
 * Draws the staircase of the counts as an SVG path.
 *
 * Each count holds until the next interval, then the line drops, because the count changes
 * only at the intervals that the core measured.
 *
 * @param points - The chart's points, shortest interval first.
 * @param scale - The chart's scale.
 * @returns The path's data, or an empty text for no point.
 */
export function stairPath(points: readonly ChartPoint[], scale: ChartScale): string {
  return points
    .map((point, index) => {
      const x = scale.x(point.seconds).toFixed(1);
      const y = scale.y(point.sequences).toFixed(1);
      return index === 0 ? `M${x} ${y}` : `H${x} V${y}`;
    })
    .join(' ');
}
