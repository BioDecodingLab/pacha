/**
 * The rules of the models' proposals on the annotation screen: which values each animal's field
 * holds, which of them an acceptance takes, and how an accepted value travels in her answer
 * (UC-02 V5 and E6).
 *
 * The core decides what an acceptance records, so the rules here repeat its choice for the
 * screen: two models that name different values on a field of one value leave that field out of
 * every acceptance of several values, and she picks one herself (UC-02 E6.1, D-688). Each rule
 * returns a new value and reads no clock and no screen, so a test arranges it with plain data.
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  type AnswerDraft,
  choiceName,
  type FieldDraft,
  type FieldStatus,
  type FieldToAnswer,
  isAnimal,
  isCountField,
  isDone,
  speciesFieldOf,
  trackName,
  type TrackView,
} from './answer-draft.ts';
import { PROPOSAL_TEXTS } from './proposal-texts.ts';

type Schemas = components['schemas'];

/** A value that one model or several propose for one field of one track. */
export type ProposalView = Schemas['TrackProposalView'];

/** What she accepts, as accept_proposals takes it. */
export type ProposalAcceptance = Schemas['ProposalAcceptance'];

/** One proposed value of a field of an animal. */
export interface ProposedValue {
  /** The value's identifier, or a number written as text. */
  readonly value: string;
  /** The probability of the model that is surest of it, from 0 to 1. */
  readonly probability: number;
  /** The models that propose it, the surest first. */
  readonly models: readonly string[];
}

/** The values that the models propose for one field of one animal. */
export interface ProposalCell {
  /** The animal's track. */
  readonly track: string;
  /** The field. */
  readonly field: string;
  /** The proposed values, the surest first. */
  readonly values: readonly ProposedValue[];
}

/** One value that an acceptance takes, with the model whose proposal it accepts. */
export interface TakenValue {
  /** The animal's track. */
  readonly track: string;
  /** The field. */
  readonly field: string;
  /** The value. */
  readonly value: string;
  /** The model that made the proposal she accepts. */
  readonly model: string;
}

/** The values of her draft that she took from a model, by track, field and value. */
export type AcceptedValues = Readonly<
  Record<string, Readonly<Record<string, Readonly<Record<string, string>>>>>
>;

/** Her draft together with the values in it that she accepted from a model. */
export interface AcceptedDraft {
  /** What she marked. */
  readonly draft: AnswerDraft;
  /** Which of those values came from a model, and from which one. */
  readonly accepted: AcceptedValues;
}

/**
 * Groups the proposals of a sequence by animal and field, with one entry for each value.
 *
 * Two models that propose the same value on a field give one value that names both, which is
 * what «one proposal naming both models» shows (UC-02 E6).
 *
 * @param proposals - The proposals of the sequence, as get_next_sequence gives them.
 * @returns One cell for each animal and field that has a proposal.
 */
export function proposalCells(proposals: readonly ProposalView[]): readonly ProposalCell[] {
  const cells = new Map<string, { track: string; field: string; values: ProposedValue[] }>();
  for (const proposal of [...proposals].sort((a, b) => b.probability - a.probability)) {
    const key = `${proposal.track}/${proposal.field}`;
    const cell = cells.get(key) ?? { track: proposal.track, field: proposal.field, values: [] };
    cells.set(key, cell);
    const at = cell.values.findIndex((one) => one.value === proposal.value);
    const earlier = cell.values[at];
    if (earlier === undefined) {
      cell.values.push({
        value: proposal.value,
        probability: proposal.probability,
        models: [...proposal.models],
      });
    } else {
      const models = [...new Set([...earlier.models, ...proposal.models])];
      cell.values[at] = { ...earlier, models };
    }
  }
  return [...cells.values()];
}

/**
 * Says whether the models agree on a field, so that an acceptance of several values may take it.
 *
 * A field of several values has no disagreement, since each value votes on its own (D-688).
 *
 * @param cell - The proposals of one field of one animal.
 * @param field - The field.
 * @returns False when the models name two values on a field of one value.
 */
export function isAgreed(cell: ProposalCell, field: FieldToAnswer): boolean {
  return field.several_values || cell.values.length === 1;
}

/**
 * Lists the values that an acceptance takes from the proposals.
 *
 * One value takes what she clicked, whatever the other models say. The three wider scopes take
 * each field on which the models agree, and nothing of a field on which they disagree
 * (UC-02 V5.3, E6.1).
 *
 * @param acceptance - What she accepts.
 * @param cells - The proposals of the sequence.
 * @param fields - The fields that she answers; a proposal on another field is left out.
 * @returns The values that the acceptance takes.
 */
export function takenBy(
  acceptance: ProposalAcceptance,
  cells: readonly ProposalCell[],
  fields: readonly FieldToAnswer[],
): readonly TakenValue[] {
  const taken: TakenValue[] = [];
  for (const cell of cells) {
    const field = fields.find((candidate) => candidate.field === cell.field);
    if (field === undefined || !matches(acceptance, cell, field)) {
      continue;
    }
    for (const proposed of cell.values) {
      const model = acceptance.model ?? proposed.models[0];
      const named = acceptance.scope !== 'OneValue' || proposed.value === acceptance.value;
      if (named && model !== undefined && proposed.models.includes(model)) {
        taken.push({ track: cell.track, field: cell.field, value: proposed.value, model });
      }
    }
  }
  return taken;
}

function matches(
  acceptance: ProposalAcceptance,
  cell: ProposalCell,
  field: FieldToAnswer,
): boolean {
  switch (acceptance.scope) {
    case 'OneValue':
      return acceptance.track === cell.track && acceptance.field === cell.field;
    case 'AnimalValues':
      return acceptance.track === cell.track && isAgreed(cell, field);
    case 'FieldForAllAnimals':
      return acceptance.field === cell.field && isAgreed(cell, field);
    case 'AgreedValues':
      return isAgreed(cell, field);
  }
}

/**
 * Keeps of what a wide acceptance takes only the values that leave her own answers in place.
 *
 * On a field of one value, her answer stays and the acceptance takes nothing there (UC-02 V5.3
 * «She fixes the rest»). On a field of several values, each proposed value that she has not
 * marked joins hers, as accept_proposals records it (D-688). Her «No se ve» and her doubt stay.
 *
 * @param taken - The values that the acceptance takes.
 * @param draft - What she marked.
 * @param fields - The fields that she answers.
 * @returns The values that the acceptance adds to her draft.
 */
export function keepingHers(
  taken: readonly TakenValue[],
  draft: AnswerDraft,
  fields: readonly FieldToAnswer[],
): readonly TakenValue[] {
  return taken.filter((one) => {
    const entry = draft[one.track]?.[one.field];
    if (entry === undefined) {
      return true;
    }
    const several = fields.some((field) => field.field === one.field && field.several_values);
    return several && entry.kind === 'values' && !entry.values.includes(one.value);
  });
}

/** One call of accept_proposals, with the values that it records in her draft. */
export interface AcceptanceCall {
  /** What the call sends. */
  readonly acceptance: ProposalAcceptance;
  /** The values that it records. */
  readonly fills: readonly TakenValue[];
}

/**
 * Writes the calls that record what an acceptance takes.
 *
 * The core reads a wide acceptance its own way. It knows neither a choice that she has not saved,
 * nor the progress of a field, nor that a field depends on the species, nor which fields her
 * batch asks (UC-02 steps 2 and 3, V5.4, E6.1, E15.1). A wide acceptance therefore travels as
 * she made it only while the core would take exactly the values that the card fills, and no
 * proposal is on a field outside her batch. Otherwise, and while the core may hold proposals that
 * the screen has not read, it travels as one call for each of those values.
 *
 * @param acceptance - What she accepts.
 * @param cells - Every proposal that the screen has read.
 * @param fields - The fields that she answers.
 * @param fills - The values that the acceptance adds to her draft, at least one.
 * @param behind - Whether the core may hold proposals that the screen has not read.
 * @returns The calls, in the order to send them.
 */
export function callsFor(
  acceptance: ProposalAcceptance,
  cells: readonly ProposalCell[],
  fields: readonly FieldToAnswer[],
  fills: readonly TakenValue[],
  behind: boolean,
): readonly AcceptanceCall[] {
  // The card shows no proposal on a field that the batch does not ask, so takenBy cannot count it.
  const allAsked = cells.every((cell) => fields.some((field) => field.field === cell.field));
  // One value names all that it takes, with the model that she picked.
  if (
    acceptance.scope === 'OneValue' ||
    (!behind && allAsked && takenBy(acceptance, cells, fields).length === fills.length)
  ) {
    return [{ acceptance, fills }];
  }
  return fills.map((one) => ({
    acceptance: {
      scope: 'OneValue',
      track: one.track,
      field: one.field,
      value: one.value,
      // A wide acceptance takes only agreed values, so her answer names every model of each.
      model: null,
    },
    fills: [one],
  }));
}

/**
 * Counts the fields of animals that a list of values fills, which the buttons write in brackets.
 *
 * @param taken - The values that an acceptance takes.
 * @returns The number of pairs of track and field.
 */
export function fieldsFilled(taken: readonly TakenValue[]): number {
  return new Set(taken.map((one) => `${one.track}/${one.field}`)).size;
}

/**
 * Writes what she accepts into her draft, with the model that each value came from.
 *
 * @param current - Her draft and the values she accepted so far.
 * @param taken - The values that the acceptance takes.
 * @param fields - The fields that she answers.
 * @returns The new draft and accepted values.
 */
export function acceptInDraft(
  current: AcceptedDraft,
  taken: readonly TakenValue[],
  fields: readonly FieldToAnswer[],
): AcceptedDraft {
  const draft: Record<string, Record<string, FieldDraft>> = {};
  const accepted: Record<string, Record<string, Record<string, string>>> = {};
  for (const [track, marked] of Object.entries(current.draft)) {
    draft[track] = { ...marked };
  }
  for (const [track, marked] of Object.entries(current.accepted)) {
    accepted[track] = { ...marked };
  }
  for (const { track, field: id, value, model } of taken) {
    const field = fields.find((candidate) => candidate.field === id);
    if (field === undefined) {
      continue;
    }
    const earlier = draft[track]?.[id];
    const several = field.several_values;
    draft[track] ??= {};
    draft[track][id] =
      field.kind === 'number'
        ? { kind: 'number', value: Number(value) }
        : {
            kind: 'values',
            values: several && earlier?.kind === 'values' ? union(earlier.values, value) : [value],
          };
    accepted[track] ??= {};
    accepted[track][id] = { ...(several ? accepted[track][id] : {}), [value]: model };
  }
  return { draft, accepted };
}

function union(values: readonly string[], value: string): readonly string[] {
  return values.includes(value) ? values : [...values, value];
}

/**
 * Forgets the accepted values that her draft no longer holds, so a value she removes and picks
 * again is her own choice.
 *
 * @param accepted - The values she accepted.
 * @param draft - What she marks now.
 * @returns The accepted values that the draft still holds.
 */
export function keepAccepted(accepted: AcceptedValues, draft: AnswerDraft): AcceptedValues {
  const kept: Record<string, Record<string, Record<string, string>>> = {};
  for (const [track, fields] of Object.entries(accepted)) {
    for (const [field, values] of Object.entries(fields)) {
      const entry = draft[track]?.[field];
      const still = Object.entries(values).filter(([value]) => holds(entry, value));
      if (still.length > 0) {
        kept[track] ??= {};
        kept[track][field] = Object.fromEntries(still);
      }
    }
  }
  return kept;
}

function holds(entry: FieldDraft | undefined, value: string): boolean {
  if (entry?.kind === 'number') {
    return String(entry.value) === value;
  }
  return entry?.kind === 'values' && entry.values.includes(value);
}

/**
 * Reads which of her saved answers came from a model, for a sequence that she opens again.
 *
 * @param tracks - The tracks of the sequence, with her saved answers.
 * @returns The accepted values.
 */
export function acceptedOfSaved(tracks: readonly TrackView[]): AcceptedValues {
  const accepted: Record<string, Record<string, Record<string, string>>> = {};
  for (const track of tracks.filter(isAnimal)) {
    for (const answer of track.field_answers) {
      if (answer.origin === 'AcceptedProposal' && answer.value !== null && answer.model !== null) {
        const marked = (accepted[track.track] ??= {});
        marked[answer.field] = { ...marked[answer.field], [answer.value]: answer.model };
      }
    }
  }
  return accepted;
}

/**
 * Says whether a field of an animal waits for her species (UC-02 E6.1).
 *
 * A field that depends on the species waits while she has not answered the species and the
 * species models do not agree on one value, either because they name two or because none has
 * proposed yet. A species that is Done is answered already.
 *
 * @param field - The field.
 * @param fields - The fields that she answers.
 * @param statuses - The progress of each field on the sequence.
 * @param draft - What she marked.
 * @param cells - The proposals of the sequence.
 * @param track - The animal's track.
 * @returns True while the field is closed for that reason.
 */
export function waitsForSpecies(
  field: FieldToAnswer,
  fields: readonly FieldToAnswer[],
  statuses: readonly FieldStatus[],
  draft: AnswerDraft,
  cells: readonly ProposalCell[],
  track: string,
): boolean {
  const species = speciesFieldOf(fields);
  if (species === undefined || !field.depends_on.includes(species.field)) {
    return false;
  }
  if (isDone(statuses, species) || draft[track]?.[species.field] !== undefined) {
    return false;
  }
  const proposed = cells.find((cell) => cell.track === track && cell.field === species.field);
  return proposed?.values.length !== 1;
}

/**
 * Keeps the proposals that she may take now: none on a field that is Done, which PACHA asks of
 * nobody (UC-02 step 2), and none on a field that waits for her species (E6.1).
 *
 * @param cells - The proposals of the sequence.
 * @param fields - The fields that she answers.
 * @param statuses - The progress of each field on the sequence.
 * @param draft - What she marked.
 * @returns The proposals that an acceptance may take.
 */
export function openCells(
  cells: readonly ProposalCell[],
  fields: readonly FieldToAnswer[],
  statuses: readonly FieldStatus[],
  draft: AnswerDraft,
): readonly ProposalCell[] {
  return cells.filter((cell) => {
    const field = fields.find((candidate) => candidate.field === cell.field);
    return (
      field !== undefined &&
      !isDone(statuses, field) &&
      !waitsForSpecies(field, fields, statuses, draft, cells, cell.track)
    );
  });
}

/**
 * Lists the fields that the proposals card shows: every field she answers except «Cuántos»,
 * which PACHA counts from the tracks (UC-02 step 3).
 *
 * @param fields - The fields that she answers.
 * @returns The fields of the card's rows.
 */
export function proposalFields(fields: readonly FieldToAnswer[]): readonly FieldToAnswer[] {
  return fields.filter((field) => !isCountField(field, fields));
}

/**
 * Numbers the models that proposed something in the sequence, from 1, in the order of their
 * identifiers, which keeps the numbers the same while she works on it.
 *
 * No query gives an annotator a model's name, so the card tells two models apart by number.
 *
 * @param proposals - The proposals of the sequence.
 * @returns Each model's number.
 */
export function modelNumbers(proposals: readonly ProposalView[]): ReadonlyMap<string, number> {
  const models = [...new Set(proposals.flatMap((proposal) => proposal.models))].sort();
  return new Map(models.map((model, at) => [model, at + 1]));
}

/**
 * Says whether the models disagree on any field that she may still answer, which changes the
 * card's title and words. A Done field shows no proposal, so it counts as no disagreement
 * (UC-02 step 2).
 *
 * @param cells - The proposals of the sequence.
 * @param fields - The fields that she answers.
 * @param statuses - The progress of each field on the sequence.
 * @returns True when an open field of one value holds two proposed values.
 */
export function hasDisagreement(
  cells: readonly ProposalCell[],
  fields: readonly FieldToAnswer[],
  statuses: readonly FieldStatus[],
): boolean {
  return disagreeing(cells, fields, statuses).length > 0;
}

/**
 * Says whether a disagreement lies between two models. A recompute can bring a second value from
 * the model that made the first one, which the card must not call two opinions (UC-02 E6, V16).
 *
 * @param cells - The proposals of the sequence.
 * @param fields - The fields that she answers.
 * @param statuses - The progress of each field on the sequence.
 * @returns True when two values of an open field of one value name no model in common.
 */
export function opposesModels(
  cells: readonly ProposalCell[],
  fields: readonly FieldToAnswer[],
  statuses: readonly FieldStatus[],
): boolean {
  return disagreeing(cells, fields, statuses).some(({ values }) =>
    values.some((one) =>
      values.some((other) => !one.models.some((model) => other.models.includes(model))),
    ),
  );
}

// The cells of the fields that she may still answer and on which two values stand.
function disagreeing(
  cells: readonly ProposalCell[],
  fields: readonly FieldToAnswer[],
  statuses: readonly FieldStatus[],
): readonly ProposalCell[] {
  return cells.filter((cell) => {
    const field = fields.find((candidate) => candidate.field === cell.field);
    return field !== undefined && !isDone(statuses, field) && !isAgreed(cell, field);
  });
}

/**
 * Lists the fields that wait for her species on at least one animal (UC-02 E6.1).
 *
 * @param fields - The fields that she answers.
 * @param statuses - The progress of each field on the sequence.
 * @param draft - What she marked.
 * @param cells - The proposals of the sequence.
 * @param animals - The tracks of the animals.
 * @returns The waiting fields, in the order of the card's rows.
 */
export function waitingFields(
  fields: readonly FieldToAnswer[],
  statuses: readonly FieldStatus[],
  draft: AnswerDraft,
  cells: readonly ProposalCell[],
  animals: readonly string[],
): readonly FieldToAnswer[] {
  return proposalFields(fields).filter(
    (field) =>
      !isDone(statuses, field) &&
      animals.some((track) => waitsForSpecies(field, fields, statuses, draft, cells, track)),
  );
}

/** A box that the stage draws on one medium, with the label over it. */
export interface LabelledBox {
  /** The medium that the box is on. */
  readonly medium: string;
  /** The track's name, with its species once one stands out. */
  readonly label: string;
  /** The box, as fractions of the medium's width and height. */
  readonly box: Schemas['Box'];
}

/**
 * Labels the boxes of each track, such as «Animal 1 · tapir de montaña 92 %» (Figma frames
 * 182:16785 and 142:14182).
 *
 * The species she marked stands first; before that, the only species that the models propose,
 * with its probability. Two proposed species give no name, so neither reads as the default
 * (UC-02 E6). A species that is Done is Final already, so no proposal names it (UC-02 step 2).
 * A box that PACHA only suggests is left out, since she has not confirmed it.
 *
 * @param tracks - The tracks of the sequence.
 * @param fields - The fields that she answers.
 * @param draft - What she marked.
 * @param proposals - The proposals of the sequence.
 * @param statuses - The progress of each field on the sequence.
 * @returns One entry for each box.
 */
export function labelledBoxes(
  tracks: readonly TrackView[],
  fields: readonly FieldToAnswer[],
  draft: AnswerDraft,
  proposals: readonly ProposalView[],
  statuses: readonly FieldStatus[],
): readonly LabelledBox[] {
  const species = speciesFieldOf(fields);
  const cells = proposalCells(proposals);
  const nameOf = (value: string): string => {
    const choice = species?.choices.find((one) => one.value === value);
    return (choice === undefined ? value : choiceName(choice)).toLocaleLowerCase('es');
  };
  const speciesOf = (track: string): string => {
    if (species === undefined) {
      return '';
    }
    const entry = draft[track]?.[species.field];
    if (entry !== undefined) {
      return entry.kind === 'values' ? ` · ${entry.values.map(nameOf).join(', ')}` : '';
    }
    const cell = cells.find((one) => one.track === track && one.field === species.field);
    const only = cell?.values.length === 1 ? cell.values[0] : undefined;
    return only === undefined || isDone(statuses, species)
      ? ''
      : ` · ${nameOf(only.value)} ${PROPOSAL_TEXTS.percent(only.probability)}`;
  };
  return tracks.flatMap((track, at) => {
    const label = `${trackName(track, at)}${isAnimal(track) ? speciesOf(track.track) : ''}`;
    return track.boxes
      .filter((view) => !view.suggestion)
      .map((view) => ({ medium: view.medium, label, box: view.box }));
  });
}
