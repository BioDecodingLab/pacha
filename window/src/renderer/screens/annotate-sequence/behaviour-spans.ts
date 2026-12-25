/**
 * The stretches of behaviour along a track: how she marks them, how the timeline shows them and
 * how they travel with her answer (UC-02 V13).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { AnswerDraft, FieldToAnswer } from './answer-draft.ts';
import { durationMs, durationText } from './duration.ts';
import type { Frame, PlacedView, TrackView } from './track-shapes.ts';

/** How the catalogue of fields marks a field that she answers along the track (D-804). */
export const TIME_RANGES = 'time ranges along the track';

/** A stretch of one behaviour, in milliseconds from the sequence's first medium. */
export interface BehaviourStretch {
  readonly behaviour: string;
  readonly start: number;
  readonly end: number;
}

/** The stretches of behaviour of each track. */
export type BehaviourSpans = Readonly<Record<string, readonly BehaviourStretch[]>>;

/**
 * The fields that she answers with time ranges: the behaviour, and any field that the
 * organisation created so (UC-02 V13, D-804).
 */
export function rangedFieldsOf(fields: readonly FieldToAnswer[]): readonly FieldToAnswer[] {
  return fields.filter((field) => field.answer_granularity === TIME_RANGES);
}

/** The time between a track's first and last box, in milliseconds as a stretch counts them. */
export interface TimeRange {
  readonly start: number;
  readonly end: number;
}

/**
 * Finds the time that a track covers, a suggestion left out.
 *
 * @param frames - The frames of the sequence.
 * @param boxes - The animal's boxes along the frames.
 * @returns The time between its first and last box, or undefined without a box.
 */
export function rangeOf(
  frames: readonly Frame[],
  boxes: readonly PlacedView[],
): TimeRange | undefined {
  const offsets = boxes
    .filter((one) => !one.view.suggestion)
    .flatMap((one) => frames[one.at]?.offset ?? []);
  return offsets.length === 0
    ? undefined
    : { start: Math.min(...offsets), end: Math.max(...offsets) };
}

/**
 * Cuts a stretch of behaviour to the track's first and last box, since an animal does nothing
 * where its track does not show it (UC-02 V13.2).
 *
 * @returns The stretch inside the track, or undefined when none of it lies there.
 */
export function boundedSpan(
  span: BehaviourStretch,
  range: TimeRange | undefined,
): BehaviourStretch | undefined {
  if (range === undefined) {
    return span;
  }
  const start = Math.max(span.start, range.start);
  const end = Math.min(span.end, range.end);
  return start > end ? undefined : { ...span, start, end };
}

/** The values that the draft holds for one track on the field. */
export function valuesOn(draft: AnswerDraft, track: string, field: string): readonly string[] {
  const entry = draft[track]?.[field];
  return entry?.kind === 'values' ? entry.values : [];
}

/** The stretches that her saved answers already hold. */
export function spansOfSaved(tracks: readonly TrackView[]): BehaviourSpans {
  return Object.fromEntries(
    tracks.map((track) => [
      track.track,
      track.behaviour_spans.map((span) => ({
        behaviour: span.behaviour,
        start: durationMs(span.start),
        end: durationMs(span.end),
      })),
    ]),
  );
}

/**
 * Writes the stretches of a track as the answer carries them, each cut to the track. A stretch
 * whose behaviour she unmarked is left out, since the core refuses a span that no answer of the
 * track names.
 *
 * @param spans - The stretches of the track.
 * @param values - The behaviours that her answer names.
 * @param range - The time between the track's first and last box.
 * @returns The stretches of the answer.
 */
export function spanViews(
  spans: readonly BehaviourStretch[],
  values: readonly string[],
  range: TimeRange | undefined,
): components['schemas']['BehaviourSpanView'][] {
  return spans
    .filter((span) => values.includes(span.behaviour))
    .flatMap((span) => boundedSpan(span, range) ?? [])
    .map((span) => ({
      behaviour: span.behaviour,
      start: durationText(span.start),
      end: durationText(span.end),
    }));
}

/** A run of frames that show the same behaviours. */
export interface Segment {
  readonly first: number;
  readonly last: number;
  readonly values: readonly string[];
}

/**
 * Cuts the track into runs by the behaviour that each frame shows: the values of the stretches
 * that cover the frame, and otherwise the values that she gave to the whole track (UC-02 V13).
 * No run goes past the track's first or last box, which `range` gives.
 *
 * @returns The runs that show some behaviour, in the order of the frames.
 */
export function segmentsOf(
  frames: readonly Frame[],
  values: readonly string[],
  spans: readonly BehaviourStretch[],
  range?: TimeRange,
): readonly Segment[] {
  const kept = spans.filter((span) => values.includes(span.behaviour));
  const whole = values.filter((value) => kept.every((span) => span.behaviour !== value));
  const segments: Segment[] = [];
  frames.forEach((frame, at) => {
    const covering = kept
      .filter((span) => span.start <= frame.offset && frame.offset <= span.end)
      .map((span) => span.behaviour);
    const outside = range !== undefined && (frame.offset < range.start || frame.offset > range.end);
    const shown = covering.length > 0 ? covering : whole;
    if (outside || shown.length === 0) {
      return;
    }
    const last = segments.at(-1);
    if (last?.last === at - 1 && last.values.join() === shown.join()) {
      segments[segments.length - 1] = { ...last, last: at };
    } else {
      segments.push({ first: at, last: at, values: shown });
    }
  });
  return segments;
}
