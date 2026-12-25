/**
 * A fake core that keeps the boxes of one sequence, so a test or a story draws, moves, gives and
 * joins boxes and reads the tracks back as the core lists them (UC-02 V1, V7 and V14). The
 * animals, boxes and codes are invented.
 */

import type { components } from '../../../shared/api/schema.ts';
import { CallOutcome, type OperationInput, type OperationResult } from '../../api/local-api.ts';
import type { OperationPath } from '../../api/local-api.ts';
import { FIELDS, fileOf, MEDIA, required, SavingCore, SEQUENCE, TRACKS } from './fixtures.ts';
import { durationMs, durationText } from './duration.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

type Schemas = components['schemas'];
type TrackView = Schemas['TrackView'];
type BoxView = Schemas['BoxView'];
type FrameRef = Schemas['FrameRef'];
type Stretch = Schemas['TrackStretch'];

const [PHOTO_1, PHOTO_2, PHOTO_3, CLIP] = MEDIA.map((view) => view.medium);

/** A box of a tapir on one frame, as the detector proposed it unless the test says otherwise. */
export function boxView(
  medium: string,
  instant: number | null,
  origin: Schemas['BoxOrigin'] = 'ProposedByDetector',
  shift = 0,
): BoxView {
  return {
    medium,
    instant: instant === null ? null : durationText(instant),
    box: { bbox_x: 0.3 + shift, bbox_y: 0.2, bbox_width: 0.4, bbox_height: 0.5 },
    origin,
    suggestion: false,
  };
}

// The two animals of the stories: one on the three photos and the clip's first half second, and
// another on the clip from 0,6 s, so the two can be joined.
const FIRST = { ...required(TRACKS[0]), boxes: [] as BoxView[] };
const SECOND = { ...required(TRACKS[1]), boxes: [] as BoxView[] };

/** The tracks of the box stories, with boxes on the photos and on the clip. */
export const BOXED_TRACKS: readonly TrackView[] = [
  {
    ...FIRST,
    boxes: [
      boxView(required(PHOTO_1), null, 'PlacedByPerson'),
      boxView(required(PHOTO_2), null),
      boxView(required(PHOTO_3), null),
      ...[0, 100, 200, 300, 400, 500].map((at) => boxView(required(CLIP), at)),
    ],
  },
  {
    ...SECOND,
    boxes: [600, 700, 800].map((at) => boxView(required(CLIP), at, 'ProposedByDetector', 0.1)),
  },
];

// The boxes as hers, since the box commands change her own boxes alone.
const asHers = (track: TrackView): TrackView => ({
  ...track,
  boxes: track.boxes.map((box) => ({ ...box, origin: 'PlacedByPerson' })),
});

/** The same two animals once every box is hers, as after she drew them (UC-02 V17). */
export const HER_TRACKS: readonly TrackView[] = BOXED_TRACKS.map(asHers);

/** The sequence of the box stories. */
export const BOXED: SequenceToAnswer = { ...SEQUENCE, tracks: [...BOXED_TRACKS] };

const sameFrame = (box: BoxView, frame: FrameRef): boolean =>
  box.medium === frame.medium &&
  (box.instant === null ||
    frame.instant === null ||
    durationMs(box.instant) === durationMs(frame.instant));

// Where a frame stands in the sequence, to compare it with the ends of a stretch.
function place(frame: { medium: string; instant?: string | null | undefined }): number {
  const medium = MEDIA.findIndex((view) => view.medium === frame.medium);
  return medium * 1_000_000 + (frame.instant ? durationMs(frame.instant) : 0);
}

const inside =
  (stretch: Stretch) =>
  (box: BoxView): boolean =>
    place(box) >= place(stretch.first) && place(box) <= place(stretch.last);

const endOf = (stretch: Stretch, box: BoxView): boolean =>
  sameFrame(box, stretch.first) || sameFrame(box, stretch.last);

// A box that a person placed or the detector proposed, which bounds a fill.
const anchors = (box: BoxView): boolean => box.origin !== 'FilledByPacha';

// The box commands change her own boxes; the detector's stay (docs/design/annotation.md).
const hers = (box: BoxView): boolean => box.origin !== 'ProposedByDetector';

// The boxes that «from this frame on» ends: from the first of hers on or after the frame up to
// the next gap. A clip's step is the smallest time between two of her boxes on it, and a skipped
// medium is a gap too, as pacha.annotation.frames counts them.
function runFrom(start: FrameRef, held: readonly BoxView[]): ReadonlySet<BoxView> {
  const own = held.filter(hers).sort((one, other) => place(one) - place(other));
  const steps = new Map<string, number>();
  own.forEach((box, index) => {
    const next = own[index + 1];
    const gap = next === undefined ? 0 : place(next) - place(box);
    if (next?.medium === box.medium && gap > 0) {
      steps.set(box.medium, Math.min(gap, steps.get(box.medium) ?? gap));
    }
  });
  const run: BoxView[] = [];
  for (const box of own.filter((one) => place(one) >= place(start))) {
    const last = run.at(-1);
    const follows =
      last === undefined ||
      (last.medium === box.medium
        ? place(box) - place(last) <= (steps.get(box.medium) ?? 0)
        : Math.floor(place(box) / 1_000_000) - Math.floor(place(last) / 1_000_000) === 1);
    if (!follows) {
      break;
    }
    run.push(box);
  }
  return new Set(run);
}

// The animals that an act names, which the core must list.
function namedTracks<P extends OperationPath>(
  path: P,
  input: OperationInput<P>,
): readonly string[] {
  switch (path) {
    case '/annotation/place_box': {
      const { track } = (input as OperationInput<'/annotation/place_box'>).placement;
      return track === null ? [] : [track];
    }
    case '/annotation/delete_boxes':
      return [(input as OperationInput<'/annotation/delete_boxes'>).deletion.track];
    case '/annotation/fill_stretch':
      return [(input as OperationInput<'/annotation/fill_stretch'>).stretch.track];
    case '/annotation/give_stretch': {
      const given = input as OperationInput<'/annotation/give_stretch'>;
      return [given.stretch.track, given.receiving_track].filter((one) => one != null);
    }
    case '/annotation/join_tracks': {
      const joined = input as OperationInput<'/annotation/join_tracks'>;
      return [joined.first_track, joined.second_track];
    }
    default:
      return [];
  }
}

/**
 * The fake core of the box acts; every act changes the tracks that list_tracks then gives. As the
 * real core, it refuses an act on an animal that it no longer lists, keeps her earlier box of a
 * frame beside a new one and lists the earlier first, and changes her own boxes alone. It lists
 * neither a progress nor a suggestion, and the boxes of a fill come later, once the filling model
 * is done.
 */
export class BoxCore extends SavingCore {
  #tracks: readonly TrackView[];
  #started = 0;
  #orders: Stretch[] = [];

  constructor(tracks: readonly TrackView[]) {
    super();
    this.#tracks = tracks;
  }

  /** The tracks as the core holds them now. */
  get tracks(): readonly TrackView[] {
    return this.#tracks;
  }

  /** Changes the tracks, as the detector or the filling model does in the background. */
  replace(tracks: readonly TrackView[]): void {
    this.#tracks = tracks;
  }

  #start(): string {
    this.#started += 1;
    const id = `0190f2a4-7c3e-7d1a-9b2c-3d4e5f6009${String(this.#started).padStart(2, '0')}`;
    this.#tracks = [...this.#tracks, { ...required(TRACKS[0]), track: id, boxes: [] }];
    return id;
  }

  // An animal stays listed with no box, as the core lists it.
  #change(track: string, boxes: (held: readonly BoxView[]) => readonly BoxView[]): void {
    this.#tracks = this.#tracks.map((one) =>
      one.track === track ? { ...one, boxes: [...boxes(one.boxes)] } : one,
    );
  }

  // The core ends an animal that a move or a join leaves with no box (D-440).
  #endIfEmpty(track: string): void {
    this.#tracks = this.#tracks.filter((one) => one.track !== track || one.boxes.length > 0);
  }

  #move(stretch: Stretch, to: string): void {
    const source = this.#tracks.find((one) => one.track === stretch.track);
    const moving = (box: BoxView): boolean => hers(box) && inside(stretch)(box);
    const moved = source?.boxes.filter(moving) ?? [];
    this.#change(to, (held) => [...held, ...moved]);
    this.#change(stretch.track, (held) => held.filter((box) => !moving(box)));
    this.#endIfEmpty(stretch.track);
  }

  #remove(deletion: Schemas['BoxDeletion']): void {
    const { track, reach, from_frame: from, stretch } = deletion;
    this.#change(track, (held) => {
      const run = reach === 'FromFrameOn' && from ? runFrom(from, held) : new Set<BoxView>();
      const ends = (box: BoxView): boolean => {
        if (reach === 'OneFrame') {
          return from !== null && sameFrame(box, from);
        }
        if (reach === 'Stretch') {
          return stretch !== null && inside(stretch)(box);
        }
        return reach === 'WholeAnimal' || run.has(box);
      };
      return held.filter((box) => !(hers(box) && ends(box)));
    });
  }

  // A box that she places has the model fill up to the nearest known box of its clip on each
  // side (UC-02 V14.2).
  #order(track: string, placed: FrameRef): void {
    const here = place(placed);
    const known = (this.#tracks.find((one) => one.track === track)?.boxes ?? [])
      .filter((box) => box.medium === placed.medium && anchors(box) && place(box) !== here)
      .sort((one, other) => place(one) - place(other));
    const before = known.filter((box) => place(box) < here).at(-1);
    const after = known.find((box) => place(box) > here);
    for (const [first, last] of [
      [before, placed],
      [placed, after],
    ]) {
      if (first !== undefined && last !== undefined) {
        this.#orders.push({ track, first, last });
      }
    }
  }

  #act<P extends OperationPath>(path: P, input: OperationInput<P>): void {
    if (path === '/annotation/place_box') {
      const { placement } = input as OperationInput<'/annotation/place_box'>;
      const track = placement.track ?? this.#start();
      this.#change(track, (held) => [
        ...held,
        { ...placement.frame, box: placement.box, origin: 'PlacedByPerson', suggestion: false },
      ]);
      this.#order(track, placement.frame);
    }
    if (path === '/annotation/delete_boxes') {
      this.#remove((input as OperationInput<'/annotation/delete_boxes'>).deletion);
    }
    if (path === '/annotation/give_stretch') {
      const given = input as OperationInput<'/annotation/give_stretch'>;
      this.#move(given.stretch, given.receiving_track ?? this.#start());
    }
    if (path === '/annotation/join_tracks') {
      const joined = input as OperationInput<'/annotation/join_tracks'>;
      const second = this.#tracks.find((one) => one.track === joined.second_track);
      this.#change(joined.first_track, (held) => [...held, ...(second?.boxes.filter(hers) ?? [])]);
      this.#change(joined.second_track, (held) => held.filter((box) => !hers(box)));
      this.#endIfEmpty(joined.second_track);
    }
    if (path === '/annotation/fill_stretch') {
      // The boxes inside go at once, and the new ones come with the model's job (V14.4).
      const { stretch } = input as OperationInput<'/annotation/fill_stretch'>;
      this.#change(stretch.track, (held) =>
        held.filter((box) => !hers(box) || !inside(stretch)(box) || endOf(stretch, box)),
      );
      this.#orders.push(stretch);
    }
  }

  /**
   * Ends the filling model's jobs: each ordered stretch of a clip gets new boxes a tenth of a
   * second apart, which replace the filled ones inside it.
   */
  finishFilling(): void {
    for (const stretch of this.#orders) {
      const { medium, instant } = stretch.first;
      if (medium !== stretch.last.medium || !instant) {
        continue;
      }
      const start = durationMs(instant);
      const steps = (durationMs(stretch.last.instant ?? instant) - start) / 100 - 1;
      const filled = Array.from({ length: Math.max(0, steps) }, (_, index) =>
        boxView(medium, start + (index + 1) * 100, 'FilledByPacha', 0.05),
      );
      this.#change(stretch.track, (held) => [
        ...held.filter(
          (box) => box.origin !== 'FilledByPacha' || !filled.some((made) => sameFrame(box, made)),
        ),
        ...filled,
      ]);
    }
    this.#orders = [];
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const result = await super.call(path, input);
    if (namedTracks(path, input).some((id) => this.#tracks.every((one) => one.track !== id))) {
      // The generic result type cannot name the refusal of one operation.
      const refused: unknown = { outcome: CallOutcome.Refused, refusal: { status: 404, body: {} } };
      return refused as OperationResult<P>;
    }
    if (path === '/annotation/list_tracks') {
      // The generic result type cannot name the answer of one operation.
      const listed: unknown = { outcome: CallOutcome.Done, answer: this.#tracks };
      return listed as OperationResult<P>;
    }
    if (result.outcome === CallOutcome.Done) {
      this.#act(path, input);
    }
    return result;
  }
}

/**
 * Makes the fake core of a sequence with boxes, whose box acts succeed.
 *
 * @param contents - The file of each medium, in URL-safe base64.
 * @param sequence - The sequence that get_next_sequence returns.
 * @returns The fake core.
 */
export function boxCore(
  contents: Readonly<Record<string, string>>,
  sequence: SequenceToAnswer = BOXED,
): BoxCore {
  const done = { outcome: CallOutcome.Done, answer: undefined } as const;
  const core = new BoxCore(sequence.tracks)
    .answer('/annotation/get_next_sequence', { outcome: CallOutcome.Done, answer: sequence })
    .answer('/annotation/list_fields_to_answer', { outcome: CallOutcome.Done, answer: [...FIELDS] })
    .answer('/annotation/count_sequences_left', { outcome: CallOutcome.Done, answer: 106 })
    .answer('/annotation/list_rule_violations', { outcome: CallOutcome.Done, answer: [] })
    .answer('/annotation/record_sequence_answers', done)
    .answer('/annotation/get_current_answer', { outcome: CallOutcome.Done, answer: null })
    .answer('/desktop_shell/list_background_tasks', { outcome: CallOutcome.Done, answer: [] })
    .answer('/models/list_recomputed_proposals', { outcome: CallOutcome.Done, answer: [] })
    .answer('/media/get_preparation_progress', {
      outcome: CallOutcome.Done,
      answer: { stages: [], stages_left: 0 },
    })
    .answer('/annotation/place_box', done)
    .answer('/annotation/delete_boxes', done)
    .answer('/annotation/fill_stretch', done)
    .answer('/annotation/give_stretch', done)
    .answer('/annotation/join_tracks', done);
  for (const view of sequence.media) {
    const content = contents[view.medium];
    if (content !== undefined) {
      core.file(view.medium, { outcome: CallOutcome.Done, answer: fileOf(view, content) });
    }
  }
  return core;
}
