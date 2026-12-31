/**
 * What she marked on some animals, kept beside an act on their tracks, so that a join keeps a
 * label and undo brings it back (UC-02 V7.4, V13 and V14.3, D-442). The core saves her answer
 * only at «Listo, siguiente», so until then these marks live in the window alone.
 */

import type { AnswerDraft, FieldDraft, FieldToAnswer } from './answer-draft.ts';
import type { BehaviourSpans, BehaviourStretch } from './behaviour-spans.ts';

/** Her marks on one animal: the fields named here, and its stretches of behaviour. */
export interface TrackMarks {
  /** A field with no mark holds undefined, so that writing the marks clears it. */
  readonly values: Readonly<Record<string, FieldDraft | undefined>>;
  readonly spans: readonly BehaviourStretch[];
}

/** Her marks on some animals, by track. */
export type Marks = Readonly<Record<string, TrackMarks>>;

/** The marks that an act changes: the ones that it found, and the ones that it left. */
export interface MarksChange {
  readonly before: Marks;
  readonly after?: Marks | undefined;
}

/** The two states that an act, its undo or its redo takes her marks between. */
export interface MarksStep {
  readonly from: Marks;
  readonly to: Marks;
}

/** How the track editing reads and writes her marks, which the answer area holds. */
export interface MarksPort {
  readonly snapshot: (tracks: readonly string[]) => Marks;
  /** Writes what differs between the two states of the step, and nothing else. */
  readonly restore: (step: MarksStep) => void;
}

const NO_MARKS: TrackMarks = { values: {}, spans: [] };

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
  const kept = marks[first] ?? NO_MARKS;
  const other = marks[second] ?? NO_MARKS;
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

const listOf = (entry: FieldDraft | undefined): readonly string[] =>
  entry?.kind === 'values' ? entry.values : [];

// The stretches that the other list lacks.
const without = (
  spans: readonly BehaviourStretch[],
  others: readonly BehaviourStretch[],
): readonly BehaviourStretch[] =>
  spans.filter((span) =>
    others.every(
      (one) => one.behaviour !== span.behaviour || one.start !== span.start || one.end !== span.end,
    ),
  );

// What an animal holds, with each field of the found marks that it lacks, and their stretches.
function filled(held: TrackMarks, found: TrackMarks): TrackMarks {
  const marked = Object.entries(held.values).filter(([, entry]) => entry !== undefined);
  return {
    values: { ...found.values, ...Object.fromEntries(marked) },
    spans: [...held.spans, ...found.spans],
  };
}

/**
 * Gives the step that undoes a change. An animal that the act left with marks goes back from
 * those to the ones that the act found. An animal that the act left with none, such as a removed
 * one or the second of a join, takes only what it lacks when the undo begins, so that what she
 * marked on it since stays.
 *
 * @param change - The marks of the act.
 * @param start - Her marks as the undo begins.
 * @returns The step of the undo.
 */
export function undoneStep({ before, after = {} }: MarksChange, start: Marks): MarksStep {
  const left = Object.entries(before).filter(([track]) => after[track] === undefined);
  const held = (track: string): TrackMarks => start[track] ?? NO_MARKS;
  return {
    from: { ...after, ...Object.fromEntries(left.map(([track]) => [track, held(track)])) },
    to: {
      ...before,
      ...Object.fromEntries(left.map(([track, found]) => [track, filled(held(track), found)])),
    },
  };
}

/**
 * Gives the marks of an act that she redoes. A removal or a join takes her marks as the redo
 * begins, so that what she corrected since the undo stays, and a join gives its label from them
 * (UC-02 V7.4).
 *
 * @param change - The marks of the act.
 * @param start - Her marks as the redo begins.
 * @param joined - The first and the second animal, when the act is a join.
 * @returns The marks that the redo writes and that its undo reads.
 */
export function redoneChange(
  change: MarksChange,
  start: Marks,
  joined?: readonly [string, string],
): MarksChange {
  if (joined !== undefined) {
    return { before: start, after: joinedMarks(start, ...joined) };
  }
  return change.after === undefined ? { before: start } : change;
}

// Keeps the stretches whose behaviour is among the values, since her answer carries no other. A
// field of one value can still hold the stretch of the value that another replaced.
function inForce({ values, spans }: TrackMarks): TrackMarks {
  const marked = Object.values(values).flatMap(listOf);
  return { values, spans: spans.filter((span) => marked.includes(span.behaviour)) };
}

// Whether the animal has the behaviour for the whole track: marked, and on no stretch.
const isWhole = ({ values, spans }: TrackMarks, field: string, behaviour: string): boolean =>
  listOf(values[field]).includes(behaviour) && spans.every((span) => span.behaviour !== behaviour);

// The entry of one field after a step. A field of several values merges value by value, and a
// field of one value keeps her entry when she changed it since (D-688). `madeWhole` says that she
// has since given one of its behaviours to the whole track, which is such a change. `needed` holds
// the behaviours that the field must keep, so that a stretch never stands without its value.
function steppedEntry(
  field: FieldToAnswer | undefined,
  { now, was, becomes }: Readonly<Record<'now' | 'was' | 'becomes', FieldDraft | undefined>>,
  needed: readonly string[],
  madeWhole: boolean,
): FieldDraft | undefined {
  const changed = madeWhole || JSON.stringify(now) !== JSON.stringify(was);
  if (field?.several_values !== true) {
    const entry = changed ? now : becomes;
    return entry === undefined && needed.length > 0 ? { kind: 'values', values: needed } : entry;
  }
  // A doubt or «No se ve» that she marked since stays whole.
  if (changed && now !== undefined && now.kind !== 'values') {
    return now;
  }
  const taken = listOf(was).filter((value) => !listOf(becomes).includes(value));
  const given = listOf(becomes).filter((value) => !listOf(was).includes(value));
  const held = changed
    ? [...listOf(now).filter((value) => !taken.includes(value)), ...given, ...needed]
    : [...listOf(becomes), ...needed];
  if (held.length === 0) {
    return changed ? undefined : becomes;
  }
  const values = field.choices.map((one) => one.value).filter((value) => held.includes(value));
  return { kind: 'values', values };
}

// One animal after a step: what the step changes goes onto the marks that it has now.
function steppedTrack(
  { held, from, to }: Readonly<Record<'held' | 'from' | 'to', TrackMarks>>,
  fields: readonly FieldToAnswer[],
): TrackMarks {
  const [was, becomes] = [inForce(from), inForce(to)];
  const taken = without(was.spans, becomes.spans);
  const given = without(becomes.spans, was.spans);
  const kept = without(held.spans, taken);
  // No stretch comes back onto a behaviour that she has since given to the whole track.
  const wholeSince = Object.entries(held.values).flatMap(([field, entry]) =>
    listOf(entry).filter(
      (behaviour) => isWhole(held, field, behaviour) && !isWhole(was, field, behaviour),
    ),
  );
  const returning = without(given, kept).filter((span) => !wholeSince.includes(span.behaviour));
  const spans = [...kept, ...returning];
  const behaviours = [...spans.map((span) => span.behaviour), ...wholeSince];
  const values = Object.fromEntries(
    Object.keys(becomes.values).map((id) => {
      const field = fields.find((one) => one.field === id);
      const own = (field?.choices ?? []).map((one) => one.value);
      const entry = steppedEntry(
        field,
        { now: held.values[id], was: was.values[id], becomes: becomes.values[id] },
        [...new Set(behaviours.filter((one) => own.includes(one)))],
        wholeSince.some((one) => own.includes(one)),
      );
      return [id, entry] as const;
    }),
  );
  // A stretch whose field cannot take its behaviour back, as under a doubt, stays away.
  return { values, spans: inForce({ values: { ...held.values, ...values }, spans }).spans };
}

/**
 * Gives her marks once a step goes onto them. Only what differs between the two states of the
 * step is written, one behaviour and one stretch at a time, so that every mark that she made
 * since the act stays. A value that she leaves unmarked counts as not seen (UC-02 step 3,
 * D-688), so a lost mark would state something that she did not say.
 *
 * @param present - Her marks now.
 * @param step - The states that the step takes her marks between.
 * @param fields - The fields that she answers.
 * @returns The marks of the animals of the step, to write over the present ones.
 */
export function steppedMarks(
  present: Marks,
  { from, to }: MarksStep,
  fields: readonly FieldToAnswer[],
): Marks {
  return Object.fromEntries(
    Object.entries(to).map(([track, becomes]) => [
      track,
      steppedTrack(
        { held: present[track] ?? NO_MARKS, from: from[track] ?? NO_MARKS, to: becomes },
        fields,
      ),
    ]),
  );
}
