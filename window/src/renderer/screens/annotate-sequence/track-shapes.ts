/**
 * The pure rules of the boxes and tracks on the canvas: the frames of a sequence, the box that an
 * animal shows on each, the curve between her boxes and the stretches she marks (UC-02 V1, V7,
 * V9 and V14).
 */

import type { components } from '../../../shared/api/schema.ts';
import { durationMs, durationText } from './duration.ts';

type Schemas = components['schemas'];

export type Box = Schemas['Box'];
export type BoxView = Schemas['BoxView'];
export type FrameRef = Schemas['FrameRef'];
export type TrackView = Schemas['TrackView'];
export type MediaView = Schemas['MediaView'];

/**
 * The time between two frames of a clip on the timeline. The filling benchmark measured clip
 * frames a tenth of a second apart, so a box can stand on each of them (D-476).
 */
export const CLIP_STEP_MS = 100;

/** The length that «Salto» starts with, until she chooses another: a second (frame 51:2644). */
export const JUMP_MS = 1000;

/** One frame of the sequence: a photo, or one instant of a clip. */
export interface Frame {
  readonly medium: string;
  /** How far into the clip the frame lies, or null on a photo. */
  readonly instant: number | null;
  /** How long after the sequence's first medium the frame was taken, in milliseconds. */
  readonly offset: number;
}

/**
 * Lists the frames of the sequence in the order she steps through them.
 *
 * @param media - The media of the sequence, in the order of the canvas.
 * @param clipLengths - The length of each clip that the player has read, in milliseconds.
 * @param tracks - The animals, whose last box gives the length of a clip not yet read.
 * @returns One frame per photo, and one per step of each clip.
 */
export function framesOf(
  media: readonly MediaView[],
  clipLengths: Readonly<Record<string, number>>,
  tracks: readonly TrackView[],
): readonly Frame[] {
  const start = Math.min(...media.map((one) => Date.parse(one.taken_at)));
  return media.flatMap((one): readonly Frame[] => {
    const offset = Date.parse(one.taken_at) - start;
    if (one.kind === 'still') {
      return [{ medium: one.medium, instant: null, offset }];
    }
    const boxed = tracks
      .flatMap((track) => track.boxes)
      .filter((box) => box.medium === one.medium && box.instant !== null)
      .map((box) => durationMs(box.instant ?? ''));
    const length = clipLengths[one.medium] ?? Math.max(0, ...boxed);
    return Array.from({ length: Math.floor(length / CLIP_STEP_MS) + 1 }, (_, index) => ({
      medium: one.medium,
      instant: index * CLIP_STEP_MS,
      offset: offset + index * CLIP_STEP_MS,
    }));
  });
}

/** The frame as the local API names it. */
export function refOf(frame: Frame): FrameRef {
  return {
    medium: frame.medium,
    instant: frame.instant === null ? null : durationText(frame.instant),
  };
}

/**
 * Finds a frame's place in the list, taking the nearest instant of a clip, since a box may lie
 * between two steps of the timeline.
 *
 * @returns The place, or -1 when the sequence has no such medium.
 */
export function frameIndex(frames: readonly Frame[], ref: FrameRef): number {
  const wanted = ref.instant === null ? 0 : durationMs(ref.instant);
  let best = -1;
  let distance = Number.POSITIVE_INFINITY;
  frames.forEach((frame, index) => {
    const away = Math.abs((frame.instant ?? 0) - wanted);
    if (frame.medium === ref.medium && away < distance) {
      best = index;
      distance = away;
    }
  });
  return best;
}

/** A box of an animal with the place of its frame. */
export interface PlacedView {
  readonly at: number;
  readonly view: BoxView;
}

// The core keeps her earlier box beside a new one, and the detector's box beside hers, so one
// frame may list several. The latest that she placed shows, and otherwise the detector's.
const SHOWN_FIRST: Readonly<Record<BoxView['origin'], number>> = {
  PlacedByPerson: 2,
  ProposedByDetector: 1,
  FilledByPacha: 0,
};

/** The box that each frame shows of the animal, in the order of the frames. */
export function boxesAlong(frames: readonly Frame[], track: TrackView): readonly PlacedView[] {
  const shown = new Map<number, BoxView>();
  for (const view of track.boxes) {
    const at = frameIndex(frames, view);
    const held = shown.get(at);
    if (at >= 0 && (held === undefined || SHOWN_FIRST[view.origin] >= SHOWN_FIRST[held.origin])) {
      shown.set(at, view);
    }
  }
  return [...shown].map(([at, view]) => ({ at, view })).sort((one, other) => one.at - other.at);
}

// Wider than any clip in milliseconds, so the frames of one medium never reach the next one.
const MEDIUM_KEYS = 1_000_000_000;

/**
 * Orders a frame by its medium and then by its instant. The order does not depend on the list of
 * frames, which grows when the player reads the length of a clip.
 *
 * @param media - The media of the sequence, in the order of the canvas.
 * @param ref - The frame.
 * @returns A number that is smaller for an earlier frame.
 */
export function frameKey(media: readonly MediaView[], ref: FrameRef): number {
  const medium = media.findIndex((one) => one.medium === ref.medium);
  return medium * MEDIUM_KEYS + (ref.instant ? durationMs(ref.instant) : 0);
}

/**
 * Gives the last frame of the run of boxes that starts on or after a frame, by the core's rule
 * of a gap (UC-02 V14.4). On a clip, a time longer than the smallest step between two of the
 * boxes is a gap. Across media, a medium with no box is one.
 *
 * @param media - The media of the sequence, which order the frames.
 * @param boxes - The frames of the boxes.
 * @param from - The key of the frame where the run starts.
 * @returns The key of the run's last frame, or the start when no box follows it.
 */
export function lastOfRun(
  media: readonly MediaView[],
  boxes: readonly FrameRef[],
  from: number,
): number {
  const keys = [...new Set(boxes.map((box) => frameKey(media, box)))].sort(
    (one, other) => one - other,
  );
  const mediumOf = (key: number): number => Math.floor(key / MEDIUM_KEYS);
  const steps = new Map<number, number>();
  for (const [index, later] of keys.slice(1).entries()) {
    const earlier = keys[index] ?? later;
    if (mediumOf(earlier) === mediumOf(later)) {
      const medium = mediumOf(later);
      steps.set(medium, Math.min(steps.get(medium) ?? later - earlier, later - earlier));
    }
  }
  let last: number | undefined;
  for (const key of keys.filter((one) => one >= from)) {
    const gap =
      last !== undefined &&
      (mediumOf(key) === mediumOf(last)
        ? key - last > (steps.get(mediumOf(key)) ?? key - last)
        : mediumOf(key) !== mediumOf(last) + 1);
    if (gap) {
      break;
    }
    last = key;
  }
  return last ?? from;
}

// The slope of the curve at a box, from the slopes of the two straight lines that meet there.
// It is zero where the value turns, and otherwise a weighted harmonic mean, which keeps the
// curve between the values of two neighbouring boxes (Fritsch and Carlson's condition).
function slopeAt(
  before: number | undefined,
  after: number | undefined,
  lengthBefore: number,
  lengthAfter: number,
): number {
  if (before === undefined || after === undefined) {
    return before ?? after ?? 0;
  }
  if (before * after <= 0) {
    return 0;
  }
  const first = 2 * lengthAfter + lengthBefore;
  const second = lengthAfter + 2 * lengthBefore;
  return (first + second) / (first / before + second / after);
}

// One side of the box on the monotone cubic through four boxes, of which the outer two may be
// missing: it bends toward the neighbours and never leaves the range of the two inner boxes, so
// the curve keeps the shape of her boxes (D-469).
function cubicAt(
  places: readonly (number | undefined)[],
  values: readonly (number | undefined)[],
  at: number,
): number {
  const [, from = 0, to = 0] = places;
  const [, low = 0, high = 0] = values;
  const length = (index: number): number => (places[index + 1] ?? 0) - (places[index] ?? 0);
  const line = (index: number): number | undefined => {
    const one = values[index];
    const next = values[index + 1];
    return one === undefined || next === undefined ? undefined : (next - one) / length(index);
  };
  const start = slopeAt(line(0), line(1), length(0), length(1));
  const end = slopeAt(line(1), line(2), length(1), length(2));
  const span = to - from;
  const t = (at - from) / span;
  return (
    (2 * t ** 3 - 3 * t ** 2 + 1) * low +
    (t ** 3 - 2 * t ** 2 + t) * span * start +
    (-2 * t ** 3 + 3 * t ** 2) * high +
    (t ** 3 - t ** 2) * span * end
  );
}

/**
 * Gives the box of the smooth curve through her boxes at one frame. The screen shows it at once,
 * until the filling model's boxes arrive (D-469).
 *
 * @param keys - The boxes that the curve passes through, in the order of the frames.
 * @param at - The place of the frame.
 * @returns The box, or undefined outside the first and the last of the keys.
 */
export function curveBox(keys: readonly PlacedView[], at: number): Box | undefined {
  const next = keys.findIndex((key) => key.at >= at);
  const to = keys[next];
  if (to === undefined) {
    return undefined;
  }
  if (to.at === at) {
    return to.view.box;
  }
  if (keys[next - 1] === undefined) {
    return undefined;
  }
  const four = [keys[next - 2], keys[next - 1], to, keys[next + 1]];
  const part = (name: keyof Box): number =>
    cubicAt(
      four.map((key) => key?.at),
      four.map((key) => key?.view.box[name]),
      at,
    );
  const x = part('bbox_x');
  const y = part('bbox_y');
  // The sides bend apart from the corner, so a side is cut where it would pass the photo's edge.
  return {
    bbox_x: x,
    bbox_y: y,
    bbox_width: Math.min(part('bbox_width'), 1 - x),
    bbox_height: Math.min(part('bbox_height'), 1 - y),
  };
}

/** A stretch of one animal between two frames, both included, by their places. */
export interface Span {
  readonly first: number;
  readonly last: number;
}

/** The stretch between two frames, whichever she marked first. */
export function spanOf(one: number, other: number): Span {
  return { first: Math.min(one, other), last: Math.max(one, other) };
}

/**
 * Finds the stretch that a split from one frame moves to the new animal (UC-02 V7.3).
 *
 * @param boxes - The animal's boxes along the frames.
 * @param at - The frame from which on it is another animal.
 * @returns The stretch, or undefined when the split would move every box or none.
 */
export function splitSpan(boxes: readonly PlacedView[], at: number): Span | undefined {
  const moved = boxes.filter((one) => one.at >= at);
  const first = moved[0];
  const last = moved.at(-1);
  if (first === undefined || last === undefined || moved.length === boxes.length) {
    return undefined;
  }
  return { first: first.at, last: last.at };
}

/**
 * Cuts the moved frames into runs that hold no frame of the animal that keeps them now, so each
 * run can go back by itself without taking that animal's own boxes (D-440).
 *
 * @param moved - The places that moved.
 * @param others - The places of the boxes that the receiving animal held before.
 * @returns The runs in the order of the frames.
 */
export function runsOf(moved: readonly number[], others: readonly number[]): readonly Span[] {
  const runs: Span[] = [];
  for (const at of [...moved].sort((one, other) => one - other)) {
    const run = runs.at(-1);
    if (run !== undefined && !others.some((other) => other > run.last && other < at)) {
      runs[runs.length - 1] = { first: run.first, last: at };
    } else {
      runs.push({ first: at, last: at });
    }
  }
  return runs;
}
