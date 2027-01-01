/**
 * The pure rules of the boxes and behaviour spans that no test of the screen reaches (UC-02 V7,
 * V9 and V13).
 */

import { act, renderHook } from '@testing-library/react';
import fc from 'fast-check';
import { createElement, type ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';

import { rangeOf, segmentsOf, spanViews } from './behaviour-spans.ts';
import { barPlacement } from './BoxBar.tsx';
import { type Handle, movedBox, resizedBox } from './BoxLayer.tsx';
import { durationMs } from './duration.ts';
import type { FieldDraft } from './answer-draft.ts';
import { ANNOTATOR, ASSIGNMENT, FIELD_IDS, FIELDS, MEDIA, required } from './fixtures.ts';
import {
  anchorsOf,
  curveAt,
  FILL_WATCH_MS,
  fillAround,
  holeFrom,
  isPending,
  suggestionAt,
  watchOf,
} from './track-guesses.ts';
import type { FrameRef } from './track-shapes.ts';
import { BOXED, BOXED_TRACKS, boxCore, boxView, HER_TRACKS } from './track-fixtures.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import { herBoxes, resolved, reverseOf, runCommands, watchedAfter } from './track-history.ts';
import { joinedMarks, type Marks, steppedMarks, undoneStep } from './track-marks.ts';
import {
  boxesAlong,
  curveBox,
  frameKey,
  framesOf,
  lastOfRun,
  type PlacedView,
  runsOf,
  splitSpan,
} from './track-shapes.ts';
import { useShownSequence } from './use-shown-sequence.ts';
import { useTrackEditing } from './use-track-editing.ts';

const CLIP = required(MEDIA[3]).medium;

describe('the pure rules of boxes and spans', () => {
  it('cuts moved frames where the receiving animal has its own box between them', () => {
    expect(runsOf([1, 2, 5, 6], [4])).toEqual([
      { first: 1, last: 2 },
      { first: 5, last: 6 },
    ]);
    expect(runsOf([1, 2, 5], [8])).toEqual([{ first: 1, last: 5 }]);
  });

  it('splits no track at its first box, which would move every box', () => {
    const track = required(BOXED_TRACKS[1]);
    const along = boxesAlong(framesOf(MEDIA, {}, [track]), track);

    expect(splitSpan(along, required(along[0]).at)).toBeUndefined();
    expect(splitSpan(along, required(along[1]).at)).toEqual({
      first: required(along[1]).at,
      last: required(along[2]).at,
    });
  });

  it('keeps the curve between her boxes and draws none outside them', () => {
    const keys = [
      { at: 2, view: boxView(CLIP, 0) },
      { at: 4, view: boxView(CLIP, 200, 'PlacedByPerson', 0.2) },
    ];

    expect(curveBox(keys, 1)).toBeUndefined();
    expect(curveBox(keys, 5)).toBeUndefined();
    expect(curveBox(keys, 3)?.bbox_x).toBeCloseTo(0.4);
  });

  it('gives a clip the length that the player read, not only up to its last box', () => {
    const clipFrames = (length: Record<string, number>) =>
      framesOf(MEDIA, length, BOXED_TRACKS).filter((frame) => frame.medium === CLIP);

    expect(clipFrames({})).toHaveLength(9);
    expect(clipFrames({ [CLIP]: 1500 })).toHaveLength(16);
  });

  it('leaves out the span of a behaviour that her answer no longer names', () => {
    const spans = [
      { behaviour: 'walks', start: 0, end: 1000 },
      { behaviour: 'eats', start: 1000, end: 61_500 },
    ];

    expect(spanViews(spans, ['eats'], undefined)).toEqual([
      { behaviour: 'eats', start: 'PT1S', end: 'PT1M1.5S' },
    ]);
  });

  it('cuts a behaviour to the first and last box of its track, in the answer and on the bar', () => {
    const frames = framesOf(MEDIA, { [CLIP]: 900 }, []);
    const clip = frames.findIndex((frame) => frame.medium === CLIP);
    const range = rangeOf(frames, [
      { at: clip + 2, view: boxView(CLIP, 200) },
      { at: clip + 5, view: boxView(CLIP, 500) },
      { at: clip + 9, view: { ...boxView(CLIP, 900), suggestion: true } },
    ]);
    const start = required(frames[clip]).offset;
    const past = [{ behaviour: 'eats', start, end: start + 900 }];
    const outside = [{ behaviour: 'eats', start: start + 700, end: start + 900 }];

    const [cut] = spanViews(past, ['eats'], range);

    expect(durationMs(cut?.start ?? '')).toBe(start + 200);
    expect(durationMs(cut?.end ?? '')).toBe(start + 500);
    expect(spanViews(outside, ['eats'], range)).toEqual([]);
    expect(segmentsOf(frames, ['walks'], [], range)).toEqual([
      { first: clip + 2, last: clip + 5, values: ['walks'] },
    ]);
  });

  it.each<[Handle, readonly number[]]>([
    ['nw', [0.1, 0.1, 0.5, 0.5]],
    ['n', [0.2, 0.1, 0.4, 0.5]],
    // The east side, dragged past the west one, swaps with it.
    ['e', [0.1, 0.2, 0.1, 0.4]],
    ['sw', [0.1, 0.1, 0.5, 0.1]],
  ])('moves only the sides that the handle %s names to the point', (handle, sides) => {
    const box = { bbox_x: 0.2, bbox_y: 0.2, bbox_width: 0.4, bbox_height: 0.4 };

    const resized = resizedBox(box, handle, { x: 0.1, y: 0.1 });

    const [x, y, width, height] = sides;
    expect(resized.bbox_x).toBeCloseTo(x ?? Number.NaN);
    expect(resized.bbox_y).toBeCloseTo(y ?? Number.NaN);
    expect(resized.bbox_width).toBeCloseTo(width ?? Number.NaN);
    expect(resized.bbox_height).toBeCloseTo(height ?? Number.NaN);
  });

  it.each([
    ['above a box in the middle', 0.4, 0.3, { bottom: 'calc(60% + 32px)' }],
    ['below a box near the top', 0.1, 0.3, { top: 'calc(40% + 16px)' }],
    ['inside a box that fills the height', 0.1, 0.85, { top: 'calc(10% + 16px)' }],
  ])('stands the bar %s', (_case, top, height, placed) => {
    const box = { bbox_x: 0.2, bbox_y: top, bbox_width: 0.4, bbox_height: height };

    expect(barPlacement(box)).toEqual(placed);
  });

  it('stops watching only the frames of a fill whose boxes an act takes', () => {
    const fills = [
      { track: 'one', first: 2, last: 9 },
      { track: 'two', first: 2, last: 9 },
    ];
    // Each frame of this rule is named after its place.
    const frame = (place: number) => ({ medium: String(place), instant: null });
    const span = { first: frame(5), last: frame(5) };
    const place = (ref: { readonly medium: string }): number => Number(ref.medium);

    expect(watchedAfter(fills, [{ kind: 'give', track: 'one', span, to: 'two' }], place)).toEqual([
      { track: 'one', first: 2, last: 4 },
      { track: 'one', first: 6, last: 9 },
      fills[1],
    ]);
    expect(
      watchedAfter(fills, [{ kind: 'remove', track: 'two', reach: 'FromFrameOn', span }], place),
    ).toEqual([fills[0], { track: 'two', first: 2, last: 4 }]);
    expect(watchedAfter(fills, [{ kind: 'join', first: 'one', second: 'two' }], place)).toEqual([
      fills[0],
    ]);
  });

  // Three photos, then the clip's frames from place 3 on, a tenth of a second apart.
  const FRAMES = framesOf(MEDIA, { [CLIP]: 900 }, []);
  const PHOTO = required(MEDIA[0]).medium;
  const placed = (at: number, shift = 0): PlacedView => ({
    at,
    view: boxView(CLIP, (at - 3) * 100, 'PlacedByPerson', shift),
  });
  const filled = (at: number, shift = 0): PlacedView => ({
    at,
    view: boxView(CLIP, (at - 3) * 100, 'FilledByPacha', shift),
  });
  const photo = (at: number): PlacedView => ({ at, view: boxView(PHOTO, null) });

  it('bounds a fill by the nearest box of a person or the detector in the same series', () => {
    const boxes = [photo(0), placed(4), filled(6), placed(8), placed(11)];

    expect(fillAround(FRAMES, boxes, 8)).toEqual({ first: 4, last: 11 });
    // Nothing is filled from a photo to the clip, and a side without a box ends at hers.
    expect(fillAround(FRAMES, boxes, 4)).toEqual({ first: 4, last: 8 });
    expect(fillAround(FRAMES, [photo(0), photo(2), placed(4)], 2)).toEqual({ first: 0, last: 2 });
  });

  it('waits for new filled boxes, also when a quick job drew them before the first read', () => {
    const stretch = { track: 'one', first: 4, last: 8 };
    const before = [placed(4), filled(6), placed(8)];
    const waiting = watchOf(stretch, before, before, 0);
    const quick = watchOf(stretch, before, [placed(4), filled(6, 0.1), placed(8)], 0);

    expect(waiting.until).toBe(FILL_WATCH_MS);
    expect(isPending(waiting, before)).toBe(true);
    // Losing an old box is no new box.
    expect(isPending(waiting, [placed(4), placed(8)])).toBe(true);
    // An old box stays old when a clip's length moves its place, and a box at another instant
    // with the same sides is new.
    const moved = { ...waiting, first: 6, last: 10 };
    expect(isPending(moved, [{ ...filled(6), at: 8 }])).toBe(true);
    expect(isPending(moved, [{ at: 8, view: { ...filled(6).view, instant: 'PT0.9S' } }])).toBe(
      false,
    );
    expect(isPending(waiting, [placed(4), filled(6, 0.1), placed(8)])).toBe(false);
    expect(isPending(quick, [placed(4), filled(6, 0.1), placed(8)])).toBe(false);
  });

  it('draws the curve only inside the stretch, over filled boxes and in one series', () => {
    const watch = watchOf({ track: 'one', first: 4, last: 8 }, [], [], 0);
    const boxes = [photo(0), placed(4), filled(6, 0.3), placed(8, 0.2)];

    expect(curveAt(watch, FRAMES, boxes, 6)?.bbox_x).toBeCloseTo(0.4);
    expect(curveAt(watch, FRAMES, boxes, 3)).toBeUndefined();
    expect(curveAt(watch, FRAMES, boxes, 9)).toBeUndefined();
    expect(curveAt(watch, FRAMES, boxes, 8)).toBeUndefined();
    // A stretch that she asked to fill may end on boxes that PACHA filled.
    expect(curveAt(watch, FRAMES, [filled(4), filled(8, 0.2)], 6)?.bbox_x).toBeCloseTo(0.4);
    const across = watchOf({ track: 'one', first: 0, last: 8 }, [], [], 0);
    expect(curveAt(across, FRAMES, [photo(0), placed(8, 0.2)], 2)).toBeUndefined();
  });

  it('suggests the box before a frame, or else the first after it, until the animal left', () => {
    const boxes = [placed(5), placed(8, 0.2)];
    const shift = (at: number, gone: readonly number[]): number | undefined =>
      suggestionAt(boxes, gone, at)?.view.box.bbox_x;

    expect(shift(3, [])).toBeCloseTo(0.3);
    expect(shift(10, [])).toBeCloseTo(0.5);
    expect(shift(5, [])).toBeUndefined();
    expect(shift(10, [9])).toBeUndefined();
    // The animal came back after it left, so its later box is suggested again.
    expect(shift(10, [6])).toBeCloseTo(0.5);
    expect(shift(7, [6])).toBeUndefined();
    expect(suggestionAt(boxes, [], 3)?.view.suggestion).toBe(true);
    expect(suggestionAt([], [], 3)).toBeUndefined();
  });

  it('marks a hole only between two parts of a track', () => {
    const boxes = [placed(4), placed(8)];

    expect(holeFrom(boxes, 5)).toEqual({ first: 5, last: 7 });
    expect(holeFrom(boxes, 9)).toBeUndefined();
    expect(holeFrom(boxes, 3)).toBeUndefined();
    expect(holeFrom(boxes, 8)).toBeUndefined();
  });

  it('reads the durations that the local API writes, hours and days included', () => {
    expect(durationMs('P1DT1H1M1.5S')).toBe(90_061_500);
    expect(durationMs('nothing')).toBe(0);
  });
});

describe('the curve keeps the shape of her boxes (D-469)', () => {
  const keys = (widths: readonly number[]): readonly PlacedView[] =>
    widths.map((width, index) => {
      const view = boxView(CLIP, index * 400);
      return {
        at: index * 4,
        view: { ...view, box: { ...view.box, bbox_x: 0, bbox_width: width } },
      };
    });

  it('never leaves the range of the two boxes around a frame', () => {
    fc.assert(
      fc.property(
        fc.array(fc.double({ min: 0.05, max: 1, noNaN: true }), { minLength: 2, maxLength: 6 }),
        fc.nat(),
        (widths, pick) => {
          const at = pick % ((widths.length - 1) * 4);
          const before = Math.floor(at / 4);
          const low = Math.min(required(widths[before]), required(widths[before + 1]));
          const high = Math.max(required(widths[before]), required(widths[before + 1]));
          const width = required(curveBox(keys(widths), at)).bbox_width;

          expect(width).toBeGreaterThanOrEqual(low - 1e-9);
          expect(width).toBeLessThanOrEqual(high + 1e-9);
        },
      ),
    );
  });

  it('bends toward the neighbouring box, so it is no straight line', () => {
    const width = required(curveBox(keys([0.1, 0.2, 0.6]), 2)).bbox_width;

    expect(width).toBeLessThan(0.149);
    expect(width).toBeGreaterThan(0.1);
  });
});

describe('what a frame shows and what bounds a jump', () => {
  it('shows the latest box that she placed, then the detector’s, then a filled one', () => {
    const track = required(BOXED_TRACKS[0]);
    const shownAmong = (...boxes: (typeof track)['boxes']) =>
      required(boxesAlong(framesOf(MEDIA, { [CLIP]: 0 }, []), { ...track, boxes })[0]).view;
    const detector = boxView(CLIP, 0);
    const [earlier, later] = [0.1, 0.2].map((shift) => boxView(CLIP, 0, 'PlacedByPerson', shift));
    const filled = boxView(CLIP, 0, 'FilledByPacha');

    expect(shownAmong(required(earlier), required(later), detector, filled)).toBe(later);
    expect(shownAmong(detector, filled)).toBe(detector);
    expect(shownAmong(filled)).toBe(filled);
  });

  it('bounds no fill and suggests nothing from a box that is only suggested', () => {
    const suggestion = { at: 2, view: { ...boxView(CLIP, 200), suggestion: true } };
    const saved = { at: 0, view: boxView(CLIP, 0) };

    expect(anchorsOf([saved, suggestion])).toEqual([saved]);
    expect(suggestionAt([saved, suggestion], [], 3)?.view.box).toBe(saved.view.box);
  });

  it('keeps a dragged box inside the photo', () => {
    const box = { bbox_x: 0.5, bbox_y: 0.5, bbox_width: 0.4, bbox_height: 0.3 };

    expect(movedBox(box, 0.5, -0.9)).toMatchObject({ bbox_x: 0.6, bbox_y: 0 });
  });

  it('counts one box of hers in the singular', () => {
    expect(TRACK_TEXTS.boxCount(9, 1)).toBe('9 cajas · 1 tuya');
    expect(TRACK_TEXTS.boxCount(1, 2)).toBe('1 caja · 2 tuyas');
  });
});

describe('the tracks of a sequence that she left', () => {
  it('never replace those of the sequence on the canvas', () => {
    const api = boxCore({});
    const { result, rerender } = renderHook(
      (sequence: typeof BOXED) => useShownSequence(ANNOTATOR, ASSIGNMENT, sequence),
      {
        initialProps: BOXED,
        wrapper: ({ children }: { readonly children: ReactNode }) =>
          createElement(LocalApiProvider, { api, children }),
      },
    );
    const keepTheOld = result.current.keepTracks;
    rerender({ ...BOXED, sequence: 'the next sequence' });
    act(() => {
      result.current.keepTracks([]);
    });

    act(() => {
      keepTheOld(BOXED.tracks);
    });

    expect(result.current.shown?.tracks).toEqual([]);
  });

  it('take no removal into the sequence on the canvas', async () => {
    const api = boxCore({});
    const { result, rerender } = renderHook(
      (sequence: typeof BOXED) => useShownSequence(ANNOTATOR, ASSIGNMENT, sequence),
      {
        initialProps: BOXED,
        wrapper: ({ children }: { readonly children: ReactNode }) =>
          createElement(LocalApiProvider, { api, children }),
      },
    );
    const removeFromTheOld = result.current.removeAnimal;
    const next = { ...BOXED, sequence: 'the next sequence' };
    rerender(next);
    act(() => {
      result.current.keepTracks([]);
    });

    await act(() => removeFromTheOld(required(BOXED.tracks[0]).track));

    expect(result.current.shown?.tracks).toEqual([]);
  });
});

describe('what an act keeps of her work (UC-02 V7.4 and V14.3)', () => {
  it('leaves a suggestion and the detector’s box out of her boxes', () => {
    const track = required(BOXED_TRACKS[0]);
    const clip = required(MEDIA[3]).medium;
    const boxes = [
      boxView(clip, 0, 'PlacedByPerson'),
      boxView(clip, 100, 'ProposedByDetector'),
      { ...boxView(clip, 200, 'PlacedByPerson'), suggestion: true },
    ];

    const hers = herBoxes(MEDIA, [{ ...track, boxes }], track.track);

    expect([...hers.values()]).toEqual([boxes[0]]);
  });

  it('takes no span of a field that the first animal already holds', () => {
    const behaviour = (value: string) => ({ kind: 'values' as const, values: [value] });
    const span = (value: string) => ({ behaviour: value, start: 0, end: 1000 });
    const marks = {
      one: { values: { behaviour: behaviour('walks') }, spans: [span('walks')] },
      two: { values: { behaviour: behaviour('eats') }, spans: [span('eats')] },
    };

    expect(joinedMarks(marks, 'one', 'two')).toEqual({ one: marks.one });
  });
});

describe('an act that ends after she moved on (UC-02 V1)', () => {
  it('writes no band, no mark and no track into the next sequence', async () => {
    const api = boxCore({}, { ...BOXED, tracks: [...HER_TRACKS] });
    const call = api.call.bind(api);
    let release = (): void => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    let held = false;
    api.call = async (path, input) => {
      if (held && path === '/annotation/place_box') {
        held = false;
        await gate;
      }
      return call(path, input);
    };
    const restore = vi.fn();
    const next = {
      ...BOXED,
      sequence: 'the next sequence',
      tracks: HER_TRACKS.map((track) => ({ ...track, track: `next ${track.track}` })),
    };
    const { result, rerender } = renderHook(
      (sequence: typeof BOXED) =>
        useTrackEditing({
          annotator: ANNOTATOR,
          sequence,
          onTracks: () => undefined,
          held: false,
          marks: { snapshot: () => ({}), restore, restorePanel: () => undefined },
          onRemoveAnimal: () => Promise.resolve(undefined),
          onRestoreAnimal: () => undefined,
        }),
      {
        initialProps: { ...BOXED, tracks: [...HER_TRACKS] },
        wrapper: ({ children }: { readonly children: ReactNode }) =>
          createElement(LocalApiProvider, { api, children }),
      },
    );
    await act(() => result.current.removeAnimal());
    held = true;
    let undone = Promise.resolve();
    act(() => {
      undone = result.current.undo();
    });
    rerender(next);
    // The act of the sequence that she left holds no button of this one.
    expect(result.current.busy).toBe(false);
    act(() => {
      result.current.seek(4);
    });

    await act(async () => {
      release();
      await undone;
    });

    expect(result.current.at).toBe(4);
    expect(result.current.notice).toBeUndefined();
    expect(restore).not.toHaveBeenCalled();
    api.replace(next.tracks);
    const own = required(next.tracks[0]);
    await act(() => result.current.move(own.track, required(own.boxes[0]).box));
    const sent = api.calls.filter((one) => one.path === '/annotation/place_box').at(-1);
    expect(sent?.input).toMatchObject({ placement: { track: own.track } });
  });
});

describe('a refusal that comes after she moved on (UC-02 V5)', () => {
  it('writes no band into the next sequence', async () => {
    const api = boxCore({}, { ...BOXED, tracks: [...HER_TRACKS] });
    let refuse = (): void => undefined;
    const refusal = new Promise<string>((resolve) => {
      refuse = () => {
        resolve('refused');
      };
    });
    const { result, rerender } = renderHook(
      (sequence: typeof BOXED) =>
        useTrackEditing({
          annotator: ANNOTATOR,
          sequence,
          onTracks: () => undefined,
          held: false,
          marks: { snapshot: () => ({}), restore: () => undefined, restorePanel: () => undefined },
          onRemoveAnimal: () => refusal,
          onRestoreAnimal: () => undefined,
        }),
      {
        initialProps: { ...BOXED, tracks: [...HER_TRACKS] },
        wrapper: ({ children }: { readonly children: ReactNode }) =>
          createElement(LocalApiProvider, { api, children }),
      },
    );
    let removed = Promise.resolve();
    act(() => {
      removed = result.current.removeAnimal();
    });
    rerender({ ...BOXED, sequence: 'the next sequence', tracks: [] });
    act(() => {
      result.current.setTool('pan');
    });

    await act(async () => {
      refuse();
      await removed;
    });

    expect(result.current.notice).toBeUndefined();
    // Nor does it start the next sequence afresh, which would lose what she did there.
    expect(result.current.tool).toBe('pan');
  });
});

describe('a join that ends after she moved on (UC-02 V7.4)', () => {
  it('writes its labels into no sequence but its own', async () => {
    const api = boxCore({}, { ...BOXED, tracks: [...HER_TRACKS] });
    const call = api.call.bind(api);
    let release = (): void => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    api.call = async (path, input) => {
      if (path === '/annotation/join_tracks') {
        await gate;
      }
      return call(path, input);
    };
    const restore = vi.fn();
    const { result, rerender } = renderHook(
      (sequence: typeof BOXED) =>
        useTrackEditing({
          annotator: ANNOTATOR,
          sequence,
          onTracks: () => undefined,
          held: false,
          marks: { snapshot: () => ({}), restore, restorePanel: () => undefined },
          onRemoveAnimal: () => Promise.resolve(undefined),
          onRestoreAnimal: () => undefined,
        }),
      {
        initialProps: { ...BOXED, tracks: [...HER_TRACKS] },
        wrapper: ({ children }: { readonly children: ReactNode }) =>
          createElement(LocalApiProvider, { api, children }),
      },
    );
    act(() => {
      result.current.select(HER_TRACKS.map((track) => track.track));
    });
    let joined = Promise.resolve();
    act(() => {
      joined = result.current.join();
    });
    rerender({ ...BOXED, sequence: 'the next sequence', tracks: [] });

    await act(async () => {
      release();
      await joined;
    });

    expect(restore).not.toHaveBeenCalled();
  });
});

describe('what an undo takes and restores (UC-02 V14.3)', () => {
  const track = required(BOXED_TRACKS[0]).track;
  const clip = (instant: number, shift: number) => boxView(CLIP, instant, 'PlacedByPerson', shift);
  const tracksOf = (...boxes: ReturnType<typeof clip>[]) => [
    { ...required(BOXED_TRACKS[0]), boxes },
  ];

  it('takes her latest box of a frame where the core keeps several', () => {
    const tracks = tracksOf(clip(0, 0), clip(0, 0.1), clip(0, 0.2));

    expect([...herBoxes(MEDIA, tracks, track).values()]).toEqual([clip(0, 0.2)]);
  });

  it('follows a name that was started again twice to its latest identifier', async () => {
    const api = boxCore({}, { ...BOXED, tracks: [] });
    // The name stands for an identifier that no longer exists, as after a second join.
    const aliases = new Map([['first name', 'second name']]);
    const frame = { medium: CLIP, instant: 'PT0S' };

    await runCommands(api, [{ kind: 'place', track: 'first name', frame, box: clip(0, 0).box }], {
      annotator: ANNOTATOR,
      sequence: BOXED.sequence,
      media: MEDIA,
      tracks: [],
      aliases,
      listed: new Set(['second name']),
    });

    expect(resolved(aliases, 'second name')).toBe(required(api.tracks[0]).track);
  });

  it('removes the whole stretch of a fill, so no box that the model drew stays', () => {
    const before = tracksOf(clip(0, 0), clip(400, 0));
    const span = {
      first: { medium: CLIP, instant: 'PT0S' },
      last: { medium: CLIP, instant: 'PT0.4S' },
    };

    const reverse = reverseOf(
      { kind: 'fill', track, span },
      { media: MEDIA, before, after: before, named: (name) => name },
    );

    expect(reverse.map((one) => one.kind)).toEqual(['remove', 'place', 'place']);
  });

  it('cuts the sides of the curve where they would pass the edges of the photo', () => {
    // A square box whose corner stands on the diagonal of the photo.
    const at = (place: number, corner: number, side: number): PlacedView => {
      const view = clip(place * 100, 0);
      const box = { bbox_x: corner, bbox_y: corner, bbox_width: side, bbox_height: side };
      return { at: place, view: { ...view, box } };
    };

    // Without the cut, the right side and the foot at place 3 would reach 1.07 of the photo.
    const boxes = [at(0, 0, 0.8), at(2, 0.2, 0.8), at(4, 0.6, 0.4), at(6, 0.6, 0.2)];

    const box = required(curveBox(boxes, 3));

    expect(box.bbox_x + box.bbox_width).toBeLessThanOrEqual(1);
    expect(box.bbox_y + box.bbox_height).toBeLessThanOrEqual(1);
  });
});

describe('a run of boxes ends at its first gap (UC-02 V14.4)', () => {
  const [first, second, third] = MEDIA.map((view) => view.medium);
  const photo = (medium: string | undefined) => ({ medium: required(medium), instant: null });
  const clip = (seconds: string) => ({ medium: CLIP, instant: `PT${seconds}S` });
  const lastAt = (boxes: readonly FrameRef[], from: FrameRef): number =>
    lastOfRun(MEDIA, boxes, frameKey(MEDIA, from));

  it('goes on to the next medium and stops at a medium with no box', () => {
    const boxes = [photo(first), photo(second), clip('0')];

    expect(third).toBeDefined();
    expect(lastAt(boxes, photo(first))).toBe(frameKey(MEDIA, photo(second)));
  });

  it('counts a clip’s step as the smallest time between two of its boxes', () => {
    const boxes = [clip('0'), clip('0.1'), clip('0.3')];

    expect(lastAt(boxes, clip('0'))).toBe(frameKey(MEDIA, clip('0.1')));
  });
});

describe('what an undo or a redo writes of her marks (UC-02 step 3, D-688)', () => {
  const field = required(FIELDS.find((one) => one.field === FIELD_IDS.behaviour));
  const [walk, eat] = [0, 2].map((index) => required(field.choices[index]).value) as [
    string,
    string,
  ];
  const single = [{ ...field, several_values: false }];
  const doubt = { kind: 'doubt' } as const;
  const list = (...values: string[]) => ({ kind: 'values', values }) as const;
  const span = (behaviour: string, start = 100, end = 200) => ({ behaviour, start, end });
  const marks = (
    entry: FieldDraft | undefined,
    ...spans: readonly ReturnType<typeof span>[]
  ): Marks => ({ one: { values: { [field.field]: entry }, spans } });
  const stepped = (present: Marks, from: Marks, to: Marks, fields = [field]) =>
    steppedMarks(present, { from, to }, fields);

  it('keeps a behaviour that she has since given to the whole track', () => {
    const whole = marks(list(eat));

    const marked = stepped(whole, marks(list(eat), span(eat)), marks(undefined));
    const moved = stepped(
      whole,
      marks(list(eat), span(eat, 100, 300)),
      marks(list(eat), span(eat)),
    );
    const replaced = stepped(whole, marks(list(eat), span(eat)), marks(list(walk)), single);
    const restored = stepped(whole, whole, marks(list(eat), span(eat)));

    expect([marked, moved, replaced]).toEqual([whole, whole, whole]);
    expect(restored).toEqual(marks(list(eat), span(eat)));
  });

  it('moves a stretch back in a field of one value, unless she chose another value since', () => {
    const left = marks(list(eat), span(eat, 150));
    const found = marks(list(eat), span(eat));

    expect(stepped(left, left, found, single)).toEqual(found);
    expect(stepped(marks(list(walk)), left, found, single)).toEqual(marks(list(walk)));
    expect(stepped(marks(undefined), left, found, single)).toEqual(found);
  });

  it('keeps her later doubt or removal of a value, and gives back the doubt that an act replaced', () => {
    const left = marks(list(eat), span(eat, 100, 300));
    const found = marks(list(eat), span(eat));
    const answered = marks(list(eat));

    expect(stepped(marks(doubt), left, found)).toEqual(marks(doubt));
    expect(stepped(answered, answered, marks(doubt))).toEqual(marks(doubt));
    expect(stepped(marks(undefined), answered, marks(doubt))).toEqual(marks(undefined));
  });

  it('writes one behaviour at a time, beside what she chose since', () => {
    const shared = marks(list(walk, eat), span(eat), span(walk));

    expect(stepped(marks(list(eat)), marks(undefined), marks(list(walk)))).toEqual(
      marks(list(walk, eat)),
    );
    expect(stepped(shared, shared, marks(list(eat), span(eat)))).toEqual(
      marks(list(eat), span(eat)),
    );
    // Her later stretch keeps the behaviour that the undone act gave.
    const later = span(eat, 300, 400);
    expect(
      stepped(marks(list(eat), span(eat), later), marks(list(eat), span(eat)), marks(undefined)),
    ).toEqual(marks(list(eat), later));
  });

  it('brings back no stretch that she already holds', () => {
    const held = marks(list(eat), span(eat));

    expect(stepped(held, marks(undefined), held)).toEqual(held);
  });

  it('brings back no stretch that stood before and after the act, once she took its value off', () => {
    const found = marks(list(eat), span(eat));
    const left = marks(list(walk, eat), span(eat), span(walk, 300, 400));
    const present = marks(list(walk), span(walk, 300, 400));

    expect(stepped(present, left, found)).toEqual(marks(undefined));
  });

  it('writes a behaviour again over a doubt that she has not changed since, as a redo does', () => {
    expect(stepped(marks(doubt), marks(doubt), marks(list(eat)))).toEqual(marks(list(eat)));
  });

  it('writes nothing into a field of one value for a behaviour of another field', () => {
    const species = required(FIELDS.find((one) => one.field === FIELD_IDS.species));
    const tapir = required(species.choices[0]).value;
    const animal = (given: FieldDraft | undefined, behaviour: FieldDraft): Marks => ({
      one: { values: { [species.field]: given, [field.field]: behaviour }, spans: [span(eat)] },
    });

    // She has since chosen «Camina» for the whole track, beside the stretch of «Come».
    const after = stepped(
      animal(list(tapir), list(walk, eat)),
      animal(list(tapir), list(eat)),
      animal(undefined, list(eat)),
      [species, field],
    );

    expect(after).toEqual(animal(undefined, list(walk, eat)));
  });

  it('brings back the stretch of a value that another replaced in a field of one value', () => {
    // The state after the second mark still holds the stretch of the first value.
    const left = marks(list(walk), span(eat), span(walk, 300, 400));
    const present = marks(list(walk), span(walk, 300, 400));

    expect(stepped(present, left, marks(list(eat), span(eat)), single)).toEqual(
      marks(list(eat), span(eat)),
    );
  });

  it('leaves the stretches of another field as she has them', () => {
    // A state of one field carries the stretches of every field of the animal.
    const present: Marks = {
      one: {
        values: { [field.field]: list(eat), posture: list('alert') },
        spans: [span(eat, 100, 300), span('alert', 500, 600)],
      },
    };

    const after = stepped(
      present,
      marks(list(eat), span(eat, 100, 300), span('alert')),
      marks(list(eat), span(eat), span('alert')),
    );

    expect(after['one']?.spans).toEqual([span('alert', 500, 600), span(eat)]);
  });

  it('gives a removed animal each mark that it lacks, and none over one that it holds', () => {
    const before: Marks = {
      one: { values: { species: list('puma'), sex: list('male') }, spans: [span(eat)] },
    };
    const start: Marks = {
      one: { values: { species: undefined, sex: list('female') }, spans: [span(walk)] },
    };

    expect(undoneStep({ before }, start).to).toEqual({
      one: {
        values: { species: list('puma'), sex: list('female') },
        spans: [span(walk), span(eat)],
      },
    });
  });
});
