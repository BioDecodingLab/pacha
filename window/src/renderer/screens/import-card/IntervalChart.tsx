/**
 * The chart «Secuencias según el intervalo» of Figma frame 791:107161.
 *
 * The chart shows how PACHA groups the card's media: each step of the line is the number of
 * sequences that one grouping interval makes, so a coordinator sees what a longer interval
 * would join before she chooses (D-260). Its caption states the method in plain words, as every
 * figure of PACHA does (coding rules, section 3).
 */

import { type ReactNode, useId } from 'react';

import { countLabel, secondsLabel } from './format.ts';
import {
  type ChartPoint,
  chartScale,
  type FlatStretch,
  type PlotBox,
  sequencesAt,
  stairPath,
} from './interval-chart.ts';
import { INTERVAL } from './texts.ts';

// The Figma's drawing measures 560 by 230 px; the box leaves room for the labels of both axes.
const WIDTH = 560;
const HEIGHT = 230;
const BOX: PlotBox = { left: 48, right: 548, top: 24, bottom: 178 };
// The Figma labels the axis at these intervals, whichever fall inside the card's chart.
const TICKS = [5, 10, 30, 60, 120, 300, 600, 1800, 3600];

/** What the chart draws. */
export interface IntervalChartProps {
  /** The chart's points, shortest interval first; the chart draws nothing for fewer than two. */
  readonly points: readonly ChartPoint[];
  /** The interval she chose, in seconds. */
  readonly chosen: number;
  /** The interval PACHA suggests, in seconds, if any. */
  readonly suggested: number | undefined;
  /** The widest flat stretch, if any. */
  readonly stretch: FlatStretch | undefined;
}

/**
 * Draws the staircase of sequences by interval, with the chosen and the suggested intervals.
 *
 * @param props - The points and the two intervals.
 * @returns The figure with its caption, or nothing when the chart has too few points.
 */
export function IntervalChart({
  points,
  chosen,
  suggested,
  stretch,
}: IntervalChartProps): ReactNode {
  const captionId = useId();
  const first = points[0];
  const last = points.at(-1);
  if (first === undefined || last === undefined || points.length < 2) {
    return null;
  }
  const scale = chartScale(points, BOX);
  const counts = points.map((point) => point.sequences);
  const [fewest, most] = [Math.min(...counts), Math.max(...counts)];
  const middle = Math.round((fewest + most) / 2);
  const chosenSequences = sequencesAt(points, chosen);
  const suggestedSequences = suggested === undefined ? undefined : sequencesAt(points, suggested);
  const inRange = (seconds: number): boolean => seconds >= first.seconds && seconds <= last.seconds;
  return (
    <figure className="interval-chart" aria-labelledby={captionId}>
      <svg
        className="interval-chart__drawing"
        viewBox={`0 0 ${String(WIDTH)} ${String(HEIGHT)}`}
        role="img"
        aria-label={INTERVAL.chartName(chosen, chosenSequences ?? first.sequences)}
      >
        {stretch === undefined || stretch.to === stretch.from ? null : (
          <g className="interval-chart__stretch">
            <rect
              x={scale.x(stretch.from)}
              y={BOX.top - 16}
              width={scale.x(stretch.to) - scale.x(stretch.from)}
              height={BOX.bottom - BOX.top + 16}
            />
            <text x={(scale.x(stretch.from) + scale.x(stretch.to)) / 2} y={BOX.top - 2}>
              {INTERVAL.flat}
            </text>
          </g>
        )}
        <line
          className="interval-chart__axis"
          x1={BOX.left}
          x2={BOX.right}
          y1={BOX.bottom}
          y2={BOX.bottom}
        />
        {[most, middle, fewest].map((count) => (
          <text
            key={count}
            className="interval-chart__tick interval-chart__tick--y"
            x={BOX.left - 8}
            y={scale.y(count) + 4}
          >
            {countLabel(count)}
          </text>
        ))}
        {TICKS.filter(inRange).map((seconds) => (
          <text
            key={seconds}
            className="interval-chart__tick"
            x={scale.x(seconds)}
            y={BOX.bottom + 20}
          >
            {secondsLabel(seconds)}
          </text>
        ))}
        <text className="interval-chart__tick" x={(BOX.left + BOX.right) / 2} y={HEIGHT - 6}>
          {INTERVAL.axis}
        </text>
        <path className="interval-chart__line" d={stairPath(points, scale)} />
        {chosenSequences === undefined || !inRange(chosen) ? null : (
          <g className="interval-chart__chosen">
            <line x1={scale.x(chosen)} x2={scale.x(chosen)} y1={BOX.top - 16} y2={BOX.bottom} />
            <circle cx={scale.x(chosen)} cy={scale.y(chosenSequences)} r={5} />
            <text x={scale.x(chosen) - 8} y={scale.y(chosenSequences) + 20}>
              {INTERVAL.chosenPoint(chosen, chosenSequences)}
            </text>
          </g>
        )}
        {suggested === undefined ||
        suggestedSequences === undefined ||
        !inRange(suggested) ? null : (
          <g className="interval-chart__suggested">
            <circle cx={scale.x(suggested)} cy={scale.y(suggestedSequences)} r={6} />
            <text x={scale.x(suggested)} y={scale.y(suggestedSequences) - 12}>
              {INTERVAL.suggested(suggested)}
            </text>
          </g>
        )}
      </svg>
      <figcaption id={captionId} className="visually-hidden">
        {INTERVAL.method}
      </figcaption>
    </figure>
  );
}
