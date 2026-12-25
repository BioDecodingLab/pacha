/**
 * What she marked on some animals, kept beside an act on their tracks, so that a join keeps a
 * label and undo brings it back (UC-02 V7.4, V13 and V14.3, D-442). The core saves her answer
 * only at «Listo, siguiente», so until then these marks live in the window alone.
 */

import type { AnswerDraft, FieldDraft } from './answer-draft.ts';
import type { BehaviourSpans, BehaviourStretch } from './behaviour-spans.ts';

/** Her marks on one animal: the fields named here, and its stretches of behaviour. */
export interface TrackMarks {
  /** A field with no mark holds undefined, so that restoring the marks clears it. */
  readonly values: Readonly<Record<string, FieldDraft | undefined>>;
  readonly spans: readonly BehaviourStretch[];
}

/** Her marks on some animals, by track. */
export type Marks = Readonly<Record<string, TrackMarks>>;

/** The marks that an act changes: the ones that its undo restores, and those of its redo. */
export interface MarksChange {
  readonly before: Marks;
  readonly after?: Marks | undefined;
}

/** How the track editing reads and writes her marks, which the answer area holds. */
export interface MarksPort {
  readonly snapshot: (tracks: readonly string[]) => Marks;
  readonly restore: (marks: Marks) => void;
}

/** Takes her marks on the tracks, each with every field that one of them has marked. */
export function marksOf(
  draft: AnswerDraft,
  spans: BehaviourSpans,
  tracks: readonly string[],
): Marks {
  const fields = [...new Set(tracks.flatMap((track) => Object.keys(draft[track] ?? {})))];
  return Object.fromEntries(
    tracks.map((track) => [
      track,
      {
        values: Object.fromEntries(fields.map((field) => [field, draft[track]?.[field]])),
        spans: spans[track] ?? [],
      },
    ]),
  );
}

/** Writes the marked fields into the draft and leaves the other fields as they are. */
export function draftWith(draft: AnswerDraft, marks: Marks): AnswerDraft {
  const written = Object.entries(marks).map(([track, { values }]) => {
    const entries = Object.entries({ ...draft[track], ...values }).flatMap(([field, value]) =>
      value === undefined ? [] : [[field, value] as const],
    );
    return [track, Object.fromEntries(entries)] as const;
  });
  return { ...draft, ...Object.fromEntries(written) };
}

/** Gives each marked animal the stretches of its marks. */
export function spansWith(spans: BehaviourSpans, marks: Marks): BehaviourSpans {
  const written = Object.entries(marks).map(([track, one]) => [track, one.spans] as const);
  return { ...spans, ...Object.fromEntries(written) };
}

/**
 * Drops the stretches whose behaviour the animal no longer has marked. A kept stretch would come
 * back with the value, although she then means the whole track (UC-02 V13.1).
 */
export function keptSpans(spans: BehaviourSpans, draft: AnswerDraft): BehaviourSpans {
  return Object.fromEntries(
    Object.entries(spans).map(([track, held]) => {
      const values = Object.values(draft[track] ?? {}).flatMap((entry) =>
        entry.kind === 'values' ? entry.values : [],
      );
      return [track, held.filter((span) => values.includes(span.behaviour))];
    }),
  );
}

/**
 * The marks of the first animal once the second joins it: it keeps its own, and takes the
 * second's values and stretches on each field where it has none (UC-02 V7.4, D-442).
 */
export function joinedMarks(marks: Marks, first: string, second: string): Marks {
  const kept = marks[first] ?? { values: {}, spans: [] };
  const other = marks[second] ?? { values: {}, spans: [] };
  const taken = Object.entries(other.values).filter(
    ([field, value]) => value !== undefined && kept.values[field] === undefined,
  );
  const behaviours = taken.flatMap(([, value]) => (value?.kind === 'values' ? value.values : []));
  return {
    [first]: {
      values: { ...kept.values, ...Object.fromEntries(taken) },
      spans: [...kept.spans, ...other.spans.filter((span) => behaviours.includes(span.behaviour))],
    },
  };
}

/** The same marks under the identifiers that now stand for their tracks. */
export function renamedMarks(marks: Marks, named: (track: string) => string): Marks {
  return Object.fromEntries(Object.entries(marks).map(([track, one]) => [named(track), one]));
}
