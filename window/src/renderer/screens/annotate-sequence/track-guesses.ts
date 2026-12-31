/**
 * What the window shows where the core holds no box, or an old one: the last box of a marked
 * animal as a suggestion (UC-02 V1.3), the curve while PACHA fills (V14.2) and the hole that
 * «Ya no se ve» leaves (V14.3). Nothing here is saved.
 *
 * The core lists neither a suggestion nor the progress of a fill, so the window works both out
 * from the boxes that it lists (D-432, D-469).
 */

import { type Box, curveBox, type Frame, type PlacedView, type Span } from './track-shapes.ts';

/**
 * How long the window reads the tracks again after a box that she places or a stretch that she
 * fills. The filling model needs about two minutes for a 15-second clip on the reference laptop
 * (D-469).
 */
export const FILL_WATCH_MS = 5 * 60 * 1000;

/** A stretch of one animal that PACHA may be filling. */
export interface Watch extends Span {
  readonly track: string;
  /** When the window stops waiting for its boxes, in milliseconds since 1970. */
  readonly until: number;
  /** The filled boxes that stood there before her act and still stand after it. */
  readonly old: ReadonlySet<string>;
}

/**
 * Tells the boxes that bound a fill: those that a person placed or the detector proposed, which
 * are also the ones that the jumps of the clip go to (V9.1, D-436).
 */
export function anchorsOf(boxes: readonly PlacedView[]): readonly PlacedView[] {
  return boxes.filter((one) => !one.view.suggestion && one.view.origin !== 'FilledByPacha');
}

// PACHA fills inside the photos or inside one clip, never from one to the other (V1.5).
function sameSeries(frames: readonly Frame[], one: number, other: number): boolean {
  const first = frames[one];
  const second = frames[other];
  return (
    first !== undefined &&
    second !== undefined &&
    (first.medium === second.medium || (first.instant === null && second.instant === null))
  );
}

/**
 * Finds the stretch that PACHA fills around a box that she placed: up to the nearest box on each
 * side that a person placed or the detector proposed (V14.2, D-436).
 *
 * @param frames - The frames of the sequence.
 * @param boxes - The animal's boxes along the frames.
 * @param at - The frame of her box.
 * @returns The stretch, which ends at her box on a side with no such box.
 */
export function fillAround(
  frames: readonly Frame[],
  boxes: readonly PlacedView[],
  at: number,
): Span {
  const anchors = anchorsOf(boxes).filter((one) => one.at !== at && sameSeries(frames, one.at, at));
  return {
    first: anchors.filter((one) => one.at < at).at(-1)?.at ?? at,
    last: anchors.find((one) => one.at > at)?.at ?? at,
  };
}

// A filled box by its frame and its sides, so a box that the model drew anew differs. The frame
// is the medium and the instant, since its place in the list moves when a clip's length arrives.
function filledIn(boxes: readonly PlacedView[], span: Span): readonly string[] {
  return boxes
    .filter(
      (one) => one.view.origin === 'FilledByPacha' && one.at >= span.first && one.at <= span.last,
    )
    .map(({ view: { medium, instant, box } }) =>
      [medium, instant, box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height].join(' '),
    );
}

/**
 * Starts to watch a stretch that PACHA may fill.
 *
 * @param stretch - The stretch of one animal.
 * @param before - The animal's boxes before her act.
 * @param after - Its boxes once the core took the act.
 * @param now - The time of the act, in milliseconds since 1970.
 * @returns The watch, which remembers the filled boxes that the act left as they were.
 */
export function watchOf(
  stretch: Span & { readonly track: string },
  before: readonly PlacedView[],
  after: readonly PlacedView[],
  now: number,
): Watch {
  const stood = new Set(filledIn(before, stretch));
  return {
    track: stretch.track,
    first: stretch.first,
    last: stretch.last,
    until: now + FILL_WATCH_MS,
    old: new Set(filledIn(after, stretch).filter((key) => stood.has(key))),
  };
}

/** Whether the model's new boxes are still to come: the stretch holds no filled box of its own. */
export function isPending(watch: Watch, boxes: readonly PlacedView[]): boolean {
  return filledIn(boxes, watch).every((key) => watch.old.has(key));
}

/**
 * Gives the box of the smooth curve through her boxes, which covers a frame of a watched stretch
 * until the model's boxes come (D-469).
 *
 * @param watch - The stretch that PACHA may be filling.
 * @param frames - The frames of the sequence.
 * @param boxes - The animal's boxes along the frames.
 * @param at - The frame that she looks at.
 * @returns The box, or undefined outside the stretch and on a box of a person or the detector.
 */
export function curveAt(
  watch: Watch,
  frames: readonly Frame[],
  boxes: readonly PlacedView[],
  at: number,
): Box | undefined {
  const own = boxes.find((one) => one.at === at && !one.view.suggestion);
  if (at < watch.first || at > watch.last || (own && own.view.origin !== 'FilledByPacha')) {
    return undefined;
  }
  // A stretch that she asked to fill may end on a box that PACHA filled, which the curve joins.
  const keys = boxes.filter(
    (one) =>
      !one.view.suggestion &&
      sameSeries(frames, one.at, at) &&
      (one.view.origin !== 'FilledByPacha' || one.at === watch.first || one.at === watch.last),
  );
  return curveBox(keys, at);
}

/**
 * Suggests the box of a marked animal on a frame where it has none: its last box before the
 * frame, or its first one after it when none comes before (V1.3, D-432).
 *
 * @param boxes - The animal's boxes along the frames.
 * @param gone - The frames from which she said that the animal is no longer seen.
 * @param at - The frame that she looks at.
 * @returns The suggestion, or undefined where the animal has a box or is no longer seen (D-437).
 */
export function suggestionAt(
  boxes: readonly PlacedView[],
  gone: readonly number[],
  at: number,
): PlacedView | undefined {
  if (boxes.some((one) => one.at === at)) {
    return undefined;
  }
  const saved = boxes.filter((one) => !one.view.suggestion);
  const last = saved.filter((one) => one.at < at).at(-1);
  const source = last ?? saved[0];
  if (source === undefined || gone.some((from) => from > (last?.at ?? -1) && from <= at)) {
    return undefined;
  }
  return { at, view: { ...source.view, suggestion: true } };
}

/**
 * Finds the hole between two parts of a track that starts where she said that the animal is no
 * longer seen. A track that only ends there has no hole and shows no mark (D-438).
 *
 * @param boxes - The animal's boxes along the frames.
 * @param from - The frame from which the animal was not seen.
 * @returns The frames of the hole, or undefined without a part before it and one after it.
 */
export function holeFrom(boxes: readonly PlacedView[], from: number): Span | undefined {
  const saved = boxes.filter((one) => !one.view.suggestion);
  const back = saved.find((one) => one.at >= from);
  if (back === undefined || back.at === from || !saved.some((one) => one.at < from)) {
    return undefined;
  }
  return { first: from, last: back.at - 1 };
}
