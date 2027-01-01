/**
 * What one act in the answer panel changes, and how undo and redo write it back (UC-02 V5 step 4,
 * D-296). The acts stand in one history with the acts on boxes until she saves her answer. Her
 * answer reaches the core only when she saves it or sets the sequence aside, so undo and redo of
 * an act in the panel call nothing.
 *
 * Each rule returns a new value and reads no clock and no screen, so a test arranges it with
 * plain data.
 */

import {
  type AnswerDraft,
  type FieldToAnswer,
  isAnimal,
  speciesFieldOf,
  speciesGroups,
  type TrackView,
} from './answer-draft.ts';
import type { BehaviourSpans } from './behaviour-spans.ts';
import { type AcceptedValues, keepAccepted } from './proposals.ts';
import { heldCounts, type RaisedCounts } from './raised-counts.ts';
import {
  acceptedWith,
  draftWith,
  keptSpans,
  type Marks,
  marksOf,
  type MarksPort,
  renamedMarks,
  spansWith,
  steppedMarks,
  type TrackMarks,
} from './track-marks.ts';

/** How the history reads and writes her marks, which the answer area holds. */
export interface HistoryPort extends MarksPort {
  /** Writes what differs between the two states of the step, and nothing else. */
  readonly restorePanel: (step: PanelStep) => void;
}

/** Everything on one sequence that her acts in the panel change. */
export interface PanelState {
  /** What she marked on each animal. */
  readonly draft: AnswerDraft;
  /** Which of those values came from a model, and from which one. */
  readonly accepted: AcceptedValues;
  /** The stretches of behaviour of each animal. */
  readonly spans: BehaviourSpans;
  /** The counts that she raised above the tracks of a species. */
  readonly raised: RaisedCounts;
  /** The comment that she kept, or null. */
  readonly comment: string | null;
  /** Her mark of the camera's setup. */
  readonly cameraSetup: boolean;
}

/** The part of the panel that one act changed, as it stood on one side of the act. */
export interface PanelPart {
  /** The fields that the act changed, by animal. */
  readonly tracks: Marks;
  /** The raised counts that the act changed, by species; undefined stands for no raise. */
  readonly raised: Readonly<Record<string, number | undefined>>;
  /** Her comment, the same on both sides of an act that left it alone. */
  readonly comment: string | null;
  /** Her camera setup mark, the same on both sides of an act that left it alone. */
  readonly cameraSetup: boolean;
}

/** One act in the panel: what it found and what it left, of the parts that it changed. */
export interface PanelChange {
  readonly before: PanelPart;
  readonly after: PanelPart;
}

/** The two states that an undo or a redo takes the panel between. */
export interface PanelStep {
  readonly from: PanelPart;
  readonly to: PanelPart;
}

/**
 * Drops what her marks no longer carry: a stretch of behaviour whose value is gone, the model of
 * a value that she no longer has, and a raised count that her marks ended (`heldCounts`).
 *
 * @param state - Her marks as an act or a step wrote them.
 * @param tracks - The tracks of the sequence.
 * @param fields - The fields that she answers.
 * @param found - Her draft as her own act found it, so that taking a species off its last animal
 *   ends the raise. A step leaves it out, since its change already says which raise it writes.
 * @returns The marks to hold.
 */
export function settledState(
  state: PanelState,
  tracks: readonly TrackView[],
  fields: readonly FieldToAnswer[],
  found: AnswerDraft = state.draft,
): PanelState {
  const species = speciesFieldOf(fields);
  const groupsOf = (draft: AnswerDraft) =>
    species === undefined ? [] : speciesGroups(draft, tracks.filter(isAnimal), species);
  return {
    ...state,
    accepted: keepAccepted(state.accepted, state.draft),
    spans: keptSpans(state.spans, state.draft),
    raised: heldCounts(state.raised, groupsOf(found), groupsOf(state.draft)),
  };
}

const same = (one: unknown, other: unknown): boolean =>
  JSON.stringify(one) === JSON.stringify(other);

const keysOf = (...records: readonly object[]): readonly string[] => [
  ...new Set(records.flatMap((record) => Object.keys(record))),
];

// The fields of each animal whose entry an act changed. A number that she retypes as it was
// changes its model alone, which the screen does not show as an act, so it enters no history.
function changedFields(
  before: PanelState,
  after: PanelState,
): readonly (readonly [string, readonly string[]])[] {
  return keysOf(before.draft, after.draft).flatMap((track) => {
    const fields = keysOf(before.draft[track] ?? {}, after.draft[track] ?? {}).filter(
      (field) => !same(before.draft[track]?.[field], after.draft[track]?.[field]),
    );
    return fields.length === 0 ? [] : [[track, fields] as const];
  });
}

// The marks of the changed fields on one side of an act.
function marksOfFields(
  state: PanelState,
  changed: readonly (readonly [string, readonly string[]])[],
): Marks {
  return Object.fromEntries(
    changed.map(([track, fields]): [string, TrackMarks] => [
      track,
      {
        values: Object.fromEntries(fields.map((field) => [field, state.draft[track]?.[field]])),
        spans: state.spans[track] ?? [],
        accepted: Object.fromEntries(
          fields.flatMap((field) => {
            const models = state.accepted[track]?.[field];
            return models === undefined ? [] : [[field, models] as const];
          }),
        ),
      },
    ]),
  );
}

// The parts of the panel outside the animals that an act changed, on one side of it.
function sequenceParts(side: PanelState, species: readonly string[]): Omit<PanelPart, 'tracks'> {
  return {
    raised: Object.fromEntries(species.map((one) => [one, side.raised[one]])),
    comment: side.comment,
    cameraSetup: side.cameraSetup,
  };
}

/**
 * Says what one act changed.
 *
 * @param before - The panel as the act found it.
 * @param after - The panel as the act left it.
 * @returns The changed parts on both sides, or undefined when the act changed nothing.
 */
export function panelChange(before: PanelState, after: PanelState): PanelChange | undefined {
  const fields = changedFields(before, after);
  const species = keysOf(before.raised, after.raised).filter(
    (one) => before.raised[one] !== after.raised[one],
  );
  if (
    fields.length === 0 &&
    species.length === 0 &&
    before.comment === after.comment &&
    before.cameraSetup === after.cameraSetup
  ) {
    return undefined;
  }
  return {
    before: { tracks: marksOfFields(before, fields), ...sequenceParts(before, species) },
    after: { tracks: marksOfFields(after, fields), ...sequenceParts(after, species) },
  };
}

/** The same change under the identifiers that now stand for its tracks. */
export function renamedChange(change: PanelChange, named: (track: string) => string): PanelChange {
  return {
    before: { ...change.before, tracks: renamedMarks(change.before.tracks, named) },
    after: { ...change.after, tracks: renamedMarks(change.after.tracks, named) },
  };
}

// Writes the step's raised counts over hers, where she has not changed a count since the act.
function steppedCounts(held: RaisedCounts, { from, to }: PanelStep): RaisedCounts {
  const counts = new Map(Object.entries(held));
  for (const [species, count] of Object.entries(to.raised)) {
    if (held[species] !== from.raised[species]) {
      continue;
    }
    if (count === undefined) {
      counts.delete(species);
    } else {
      counts.set(species, count);
    }
  }
  return Object.fromEntries(counts);
}

// The value that the step writes, unless she changed hers since the act.
function steppedValue<Value>(held: Value, from: Value, to: Value): Value {
  return held === from ? to : held;
}

/**
 * Gives the panel once a step goes onto it. Only what differs between the two states of the step
 * is written, so every mark that she made since the act stays.
 *
 * @param held - The panel now.
 * @param step - The states that the step takes it between.
 * @param tracks - The tracks of the sequence.
 * @param fields - The fields that she answers.
 * @returns The panel to show.
 */
export function steppedPanel(
  held: PanelState,
  step: PanelStep,
  tracks: readonly TrackView[],
  fields: readonly FieldToAnswer[],
): PanelState {
  const present = marksOf(held.draft, held.spans, Object.keys(step.to.tracks), held.accepted);
  const written = steppedMarks(present, { from: step.from.tracks, to: step.to.tracks }, fields);
  return settledState(
    {
      draft: draftWith(held.draft, written),
      accepted: acceptedWith(held.accepted, written),
      spans: spansWith(held.spans, written),
      raised: steppedCounts(held.raised, step),
      comment: steppedValue(held.comment, step.from.comment, step.to.comment),
      cameraSetup: steppedValue(held.cameraSetup, step.from.cameraSetup, step.to.cameraSetup),
    },
    tracks,
    fields,
  );
}
