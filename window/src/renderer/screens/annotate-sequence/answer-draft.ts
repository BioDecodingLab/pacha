/**
 * The rules of the answer panel that need no screen: what she has marked on each animal, what
 * PACHA would save for the sequence and which fields she has answered or still owes (UC-02
 * step 3).
 *
 * The draft lives in the window until the task that saves it sends it to the core. Each rule
 * returns a new draft and never changes the one it receives, so a screen redraws from a value
 * that no other code edits.
 */

import type { components } from '../../../shared/api/schema.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import type { FieldLine } from './SequenceFooter.tsx';

type Schemas = components['schemas'];

/** One field that she answers, as list_fields_to_answer describes it. */
export type FieldToAnswer = Schemas['FieldToAnswer'];

/** One value that she may choose, as list_fields_to_answer describes it. */
export type ChoiceView = Schemas['ChoiceView'];

/** One field of the sequence with her progress, as get_next_sequence gives it. */
export type FieldStatus = Schemas['FieldStatus'];

/** One track of the sequence: one animal, person or vehicle across the media. */
export type TrackView = Schemas['TrackView'];

/** What a track follows: an animal, a person or a vehicle. */
export type TrackKind = Schemas['TrackKind'];

/** The taxonomic rank of a species value. */
export type TaxonRank = Schemas['TaxonRank'];

/** A text and the language it is written in. */
type LocalisedText = Schemas['LocalisedText'];

/**
 * What she marked on one animal for one field: values of the list, «No se ve», a number, or a
 * doubt.
 *
 * A single-valued field holds one value, and a field that takes several values holds each one
 * she marked. A value she leaves unmarked counts as not seen when PACHA saves the answer
 * (D-688). A doubt is the flag of UC-02 V4: PACHA records the field as unknown, which is not a
 * vote, and the core writes the ready text «No lo sé» as her doubt; the entry holds no words
 * until the task that lets her write her own gives it a place (UC-02 V2, V4).
 */
export type FieldDraft =
  | { readonly kind: 'values'; readonly values: readonly string[] }
  | { readonly kind: 'not visible' }
  | { readonly kind: 'number'; readonly value: number }
  | { readonly kind: 'doubt'; readonly words?: string };

/** What she marked on each animal: the draft of each field, by track and by field. */
export type AnswerDraft = Readonly<Record<string, Readonly<Record<string, FieldDraft>>>>;

/** The draft of a sequence on which she has marked nothing. */
export const EMPTY_DRAFT: AnswerDraft = {};

/** Whether a value is marked on every selected animal, on some of them or on none. */
export type Mark = 'on' | 'off' | 'mixed';

/** The space that keeps a number and its unit on one line. */
const NO_BREAK_SPACE = '\u00a0';

/** The kind of a field that holds the species. */
export const SPECIES_KIND = 'species';

/** The text that the core writes for a flag that comes with no words (UC-02 V2.1). */
const READY_DOUBT = 'No lo sé';

/**
 * Picks the text in Spanish: the translation when the author gave one, else the text as written.
 *
 * @param written - The text as its author wrote it.
 * @param translations - The translations that come beside it, at most one for each language.
 * @returns The text that the screen shows.
 */
export function spanishText(written: string, translations: readonly LocalisedText[]): string {
  return translations.find((entry) => entry.language === 'Spanish')?.text ?? written;
}

/**
 * Gives the name of a field as the screen writes it.
 *
 * @param field - The field.
 * @returns Its Spanish name.
 */
export function fieldName(field: FieldToAnswer): string {
  return spanishText(field.name, field.name_translations);
}

/**
 * Gives the name of a value as the screen writes it.
 *
 * @param choice - The value.
 * @returns Its Spanish name.
 */
export function choiceName(choice: ChoiceView): string {
  return spanishText(choice.name, choice.name_translations);
}

/**
 * Gives the one-line definition of a value, when it has one (D-808).
 *
 * @param choice - The value.
 * @returns Its Spanish definition, or undefined for a value without one.
 */
export function choiceDefinition(choice: ChoiceView): string | undefined {
  if (choice.definition === null) {
    return undefined;
  }
  return spanishText(choice.definition, choice.definition_translations);
}

/**
 * Names a track as the panel lists it: its kind and its place in the sequence.
 *
 * @param track - The track.
 * @param index - Its place in the sequence's list of tracks, from 0.
 * @returns Text such as «Animal 1» or «Persona 2».
 */
export function trackName(track: TrackView, index: number): string {
  return ANSWER_TEXTS.trackName(track.observation_type, index + 1);
}

/**
 * Finds the field that holds the species of an animal.
 *
 * @param fields - The fields that she answers.
 * @returns The first field of the kind species, or undefined when the batch asks none.
 */
export function speciesFieldOf(fields: readonly FieldToAnswer[]): FieldToAnswer | undefined {
  return fields.find((field) => field.kind === SPECIES_KIND);
}

/**
 * Says whether a field is «Cuántos», which PACHA counts from the tracks and she never types.
 *
 * The local API gives no mark for PACHA's two fixed fields, so the rule reads what the design
 * says of the count: a number that depends on the species (D-805, UC-02 step 3). A number field
 * that the organisation adds and that depends on no species takes a value that she types.
 *
 * @param field - A field of the batch.
 * @param fields - Every field of the batch.
 * @returns True for a number field that depends on a species field.
 */
export function isCountField(field: FieldToAnswer, fields: readonly FieldToAnswer[]): boolean {
  if (field.kind !== 'number') {
    return false;
  }
  return field.depends_on.some((id) =>
    fields.some((other) => other.field === id && other.kind === SPECIES_KIND),
  );
}

/**
 * Says whether a track follows an animal. A person or a vehicle takes no field: frame 490:948
 * says that it carries no species, sex, age or behaviour, and PACHA counts it from its track as
 * it counts a species (UC-02 step 3).
 *
 * @param track - A track of the sequence.
 * @returns True for a track of the kind animal.
 */
export function isAnimal(track: TrackView): boolean {
  return track.observation_type === 'animal';
}

/** The people or the vehicles of a sequence, which the card «Tu respuesta» counts from their tracks. */
export interface OtherKindGroup {
  /** What the tracks follow. */
  readonly kind: Exclude<TrackKind, 'animal'>;
  /** The tracks of that kind, in the order of the sequence. */
  readonly tracks: readonly TrackView[];
}

/**
 * Groups the tracks that are not animals by kind, in the order in which each kind first appears.
 *
 * @param tracks - The tracks of the sequence.
 * @returns One group for the people and one for the vehicles, each only when the sequence has one.
 */
export function groupsOfOtherKinds(tracks: readonly TrackView[]): readonly OtherKindGroup[] {
  const groups: { kind: Exclude<TrackKind, 'animal'>; tracks: TrackView[] }[] = [];
  for (const track of tracks) {
    if (track.observation_type === 'animal') {
      continue;
    }
    const group = groups.find((candidate) => candidate.kind === track.observation_type);
    if (group === undefined) {
      groups.push({ kind: track.observation_type, tracks: [track] });
    } else {
      group.tracks.push(track);
    }
  }
  return groups;
}

function entryOf(draft: AnswerDraft, track: string, field: string): FieldDraft | undefined {
  return draft[track]?.[field];
}

function withEntry(
  draft: AnswerDraft,
  tracks: readonly string[],
  field: string,
  entry: (previous: FieldDraft | undefined) => FieldDraft | undefined,
): AnswerDraft {
  const next: Record<string, Readonly<Record<string, FieldDraft>>> = { ...draft };
  for (const track of tracks) {
    const { [field]: previous, ...others } = draft[track] ?? {};
    const made = entry(previous);
    next[track] = made === undefined ? others : { ...others, [field]: made };
  }
  return next;
}

/**
 * Starts the draft from the answers that she saved earlier on the animals, so a sequence that
 * she opens again shows what she marked.
 *
 * A field that takes time ranges along the track, such as the behaviour, comes from the
 * behaviour spans of the track. An answer that she flagged as unknown holds no value and comes
 * back as a doubt. A person or a vehicle takes no field, so the draft holds nothing for it.
 *
 * @param tracks - The tracks of the sequence, with her saved answers.
 * @param fields - The fields that she answers.
 * @returns The draft that holds her saved answers.
 */
export function draftOfSavedAnswers(
  tracks: readonly TrackView[],
  fields: readonly FieldToAnswer[],
): AnswerDraft {
  const draft: Record<string, Record<string, FieldDraft>> = {};
  for (const track of tracks.filter(isAnimal)) {
    const marked: Record<string, FieldDraft> = {};
    for (const answer of track.field_answers) {
      const field = fields.find((candidate) => candidate.field === answer.field);
      if (field === undefined) {
        continue;
      }
      if (answer.kind === 'not visible') {
        marked[field.field] = { kind: 'not visible' };
      } else if (answer.kind === 'unknown') {
        // The ready text is what the core writes for a flag with no words, so it is no words of
        // hers.
        marked[field.field] =
          answer.doubt === null || answer.doubt === READY_DOUBT
            ? { kind: 'doubt' }
            : { kind: 'doubt', words: answer.doubt };
      } else if (answer.value !== null) {
        const earlier = marked[field.field];
        if (field.kind === 'number') {
          marked[field.field] = { kind: 'number', value: Number(answer.value) };
        } else {
          const values = earlier?.kind === 'values' ? earlier.values : [];
          marked[field.field] = { kind: 'values', values: [...values, answer.value] };
        }
      }
    }
    for (const span of track.behaviour_spans) {
      const field = fields.find(
        (candidate) =>
          candidate.answer_granularity === 'time ranges along the track' &&
          candidate.choices.some((choice) => choice.value === span.behaviour),
      );
      if (field === undefined) {
        continue;
      }
      const earlier = marked[field.field];
      const values = earlier?.kind === 'values' ? earlier.values : [];
      if (!values.includes(span.behaviour)) {
        marked[field.field] = { kind: 'values', values: [...values, span.behaviour] };
      }
    }
    if (Object.keys(marked).length > 0) {
      draft[track.track] = marked;
    }
  }
  return draft;
}

/**
 * Says whether a value is marked on every selected animal, on some or on none.
 *
 * @param draft - What she marked.
 * @param selected - The animals that her next choice applies to.
 * @param field - The field.
 * @param value - The identifier of the value.
 * @returns on for every animal, mixed for some of them, off for none or for no selection.
 */
export function markOfValue(
  draft: AnswerDraft,
  selected: readonly string[],
  field: string,
  value: string,
): Mark {
  const marks = selected.map((track) => {
    const entry = entryOf(draft, track, field);
    return entry?.kind === 'values' && entry.values.includes(value);
  });
  return markOf(marks);
}

/**
 * Says whether «No se ve» is marked on every selected animal, on some or on none.
 *
 * @param draft - What she marked.
 * @param selected - The animals that her next choice applies to.
 * @param field - The field.
 * @returns on for every animal, mixed for some of them, off for none or for no selection.
 */
export function markOfNotVisible(
  draft: AnswerDraft,
  selected: readonly string[],
  field: string,
): Mark {
  return markOf(selected.map((track) => entryOf(draft, track, field)?.kind === 'not visible'));
}

function markOf(marks: readonly boolean[]): Mark {
  if (marks.length === 0 || marks.every((mark) => !mark)) {
    return 'off';
  }
  return marks.every((mark) => mark) ? 'on' : 'mixed';
}

/**
 * Marks a value on every selected animal.
 *
 * A single-valued field takes the value in place of its earlier answer. A field that takes
 * several values toggles the value: it unmarks the value when every selected animal has it,
 * and marks it on all of them otherwise, so a choice applies to the whole selection (UC-02
 * step 3).
 *
 * @param draft - What she marked.
 * @param selected - The animals that the choice applies to.
 * @param field - The field.
 * @param value - The identifier of the value.
 * @returns The new draft.
 */
export function chooseValue(
  draft: AnswerDraft,
  selected: readonly string[],
  field: FieldToAnswer,
  value: string,
): AnswerDraft {
  if (!field.several_values) {
    return withEntry(draft, selected, field.field, () => ({ kind: 'values', values: [value] }));
  }
  const unmark = markOfValue(draft, selected, field.field, value) === 'on';
  const order = field.choices.map((choice) => choice.value);
  return withEntry(draft, selected, field.field, (previous) => {
    const marked = previous?.kind === 'values' ? previous.values : [];
    const values = unmark
      ? marked.filter((one) => one !== value)
      : order.filter((one) => one === value || marked.includes(one));
    return values.length === 0 ? undefined : { kind: 'values', values };
  });
}

/**
 * Marks «No se ve» on every selected animal, which replaces the values they had.
 *
 * @param draft - What she marked.
 * @param selected - The animals that the choice applies to.
 * @param field - The field.
 * @returns The new draft.
 */
export function chooseNotVisible(
  draft: AnswerDraft,
  selected: readonly string[],
  field: FieldToAnswer,
): AnswerDraft {
  return withEntry(draft, selected, field.field, () => ({ kind: 'not visible' }));
}

/**
 * Takes the answer of a field away from every selected animal.
 *
 * @param draft - What she marked.
 * @param selected - The animals that the change applies to.
 * @param field - The field.
 * @returns The new draft.
 */
export function clearField(
  draft: AnswerDraft,
  selected: readonly string[],
  field: FieldToAnswer,
): AnswerDraft {
  return withEntry(draft, selected, field.field, () => undefined);
}

/**
 * Marks «No se ve» on every selected animal, or takes it away when every one of them has it.
 *
 * @param draft - What she marked.
 * @param selected - The animals that the choice applies to.
 * @param field - The field.
 * @returns The new draft.
 */
export function toggleNotVisible(
  draft: AnswerDraft,
  selected: readonly string[],
  field: FieldToAnswer,
): AnswerDraft {
  return markOfNotVisible(draft, selected, field.field) === 'on'
    ? clearField(draft, selected, field)
    : chooseNotVisible(draft, selected, field);
}

/**
 * Lists the fields that she may flag with a doubt now: every field that the batch asks and that
 * is not Done. The count comes from the tracks and an individual has no screen yet, so neither
 * carries a flag (UC-02 V4).
 *
 * @param fields - The fields of the batch.
 * @param statuses - The fields of the sequence with her progress.
 * @returns The fields that carry a flag, in the order of the batch.
 */
export function fieldsToFlag(
  fields: readonly FieldToAnswer[],
  statuses: readonly FieldStatus[],
): readonly FieldToAnswer[] {
  return fields.filter(
    (field) =>
      field.kind !== 'individual' && !isCountField(field, fields) && !isDone(statuses, field),
  );
}

/**
 * Says whether a doubt is marked on every selected animal, on some or on none.
 *
 * @param draft - What she marked.
 * @param selected - The animals that her next choice applies to.
 * @param field - The field.
 * @returns on for every animal, mixed for some of them, off for none or for no selection.
 */
export function markOfDoubt(draft: AnswerDraft, selected: readonly string[], field: string): Mark {
  return markOf(selected.map((track) => entryOf(draft, track, field)?.kind === 'doubt'));
}

/**
 * Marks a doubt on every selected animal, which replaces the answer they had.
 *
 * @param draft - What she marked.
 * @param selected - The animals that the flag applies to.
 * @param field - The field.
 * @returns The new draft.
 */
export function chooseDoubt(
  draft: AnswerDraft,
  selected: readonly string[],
  field: FieldToAnswer,
): AnswerDraft {
  return withEntry(draft, selected, field.field, () => ({ kind: 'doubt' }));
}

/**
 * Marks her doubt on the fields she chose in the dialog, which replaces their answers, and, when
 * she chose every field that she has not answered, on those too (UC-02 V4 step 1).
 *
 * @param draft - What she marked.
 * @param selected - The animals that the doubt applies to.
 * @param chosen - The fields that she ticked.
 * @param rest - The fields that may carry a flag, when she ticked every unanswered one.
 * @param words - Her words, or empty for the ready text of the core.
 * @returns The new draft.
 */
export function markDoubts(
  draft: AnswerDraft,
  selected: readonly string[],
  chosen: readonly FieldToAnswer[],
  rest: readonly FieldToAnswer[],
  words: string,
): AnswerDraft {
  const doubt: FieldDraft = words === '' ? { kind: 'doubt' } : { kind: 'doubt', words };
  let marked = draft;
  for (const field of chosen) {
    marked = withEntry(marked, selected, field.field, () => doubt);
  }
  for (const field of rest) {
    const without = selected.filter((track) => entryOf(marked, track, field.field) === undefined);
    marked = withEntry(marked, without, field.field, () => doubt);
  }
  return marked;
}

/**
 * Marks a doubt on every selected animal, or takes it away when every one of them has it.
 *
 * @param draft - What she marked.
 * @param selected - The animals that the flag applies to.
 * @param field - The field.
 * @returns The new draft.
 */
export function toggleDoubt(
  draft: AnswerDraft,
  selected: readonly string[],
  field: FieldToAnswer,
): AnswerDraft {
  return markOfDoubt(draft, selected, field.field) === 'on'
    ? clearField(draft, selected, field)
    : chooseDoubt(draft, selected, field);
}

/**
 * Flags the fields that still have no answer on the selected animals, which is what the act
 * «Duda» does: an answer she already gave stays, since only the field she cannot answer carries
 * a flag (UC-02 V4 step 1).
 *
 * @param draft - What she marked.
 * @param selected - The animals that the flag applies to.
 * @param fields - The fields that carry a flag now.
 * @returns The new draft, or the same draft when every selected animal has an answer in each of
 *   the fields, so the caller can tell that the act changes nothing.
 */
export function flagUnanswered(
  draft: AnswerDraft,
  selected: readonly string[],
  fields: readonly FieldToAnswer[],
): AnswerDraft {
  let flagged = draft;
  for (const field of fields) {
    const without = selected.filter((track) => entryOf(draft, track, field.field) === undefined);
    if (without.length > 0) {
      flagged = chooseDoubt(flagged, without, field);
    }
  }
  return flagged;
}

/**
 * Sets a number on every selected animal, or takes the number away.
 *
 * @param draft - What she marked.
 * @param selected - The animals that the entry applies to.
 * @param field - The number field.
 * @param value - The number she typed, or undefined once she emptied the box.
 * @returns The new draft.
 */
export function enterNumber(
  draft: AnswerDraft,
  selected: readonly string[],
  field: FieldToAnswer,
  value: number | undefined,
): AnswerDraft {
  return withEntry(draft, selected, field.field, () =>
    value === undefined ? undefined : { kind: 'number', value },
  );
}

/** What the number boxes of the selected animals hold: nothing, one number or several. */
export type NumberOfSelection =
  | { readonly kind: 'none' }
  | { readonly kind: 'same'; readonly value: number }
  | { readonly kind: 'mixed' };

/**
 * Reads the number that the selected animals share.
 *
 * @param draft - What she marked.
 * @param selected - The animals that the box shows.
 * @param field - The number field.
 * @returns none when no selected animal has a number, same when all have the same one, else mixed.
 */
export function numberOfSelection(
  draft: AnswerDraft,
  selected: readonly string[],
  field: FieldToAnswer,
): NumberOfSelection {
  const numbers = selected.map((track) => {
    const entry = entryOf(draft, track, field.field);
    return entry?.kind === 'number' ? entry.value : undefined;
  });
  const first = numbers[0];
  if (first === undefined) {
    return numbers.every((one) => one === undefined) ? { kind: 'none' } : { kind: 'mixed' };
  }
  return numbers.every((one) => one === first) ? { kind: 'same', value: first } : { kind: 'mixed' };
}

/** The animals that share one answer of the species field, with how many they are. */
export interface SpeciesGroup {
  /** The species value, or undefined for animals that have no species answer yet. */
  readonly species: string | undefined;
  /** Whether the group holds the animals marked «No se ve». */
  readonly notVisible: boolean;
  /** Whether the group holds the animals whose species she flagged with a doubt. */
  readonly doubt: boolean;
  /** The tracks of the group, in the order of the sequence. */
  readonly tracks: readonly TrackView[];
}

/**
 * Groups the animals by their species answer, in the order in which each answer first appears.
 * The count of a species is the size of its group: PACHA counts the tracks and she never types
 * it (UC-02 step 3).
 *
 * @param draft - What she marked.
 * @param tracks - The tracks of the sequence.
 * @param species - The field that holds the species.
 * @returns One group for each species answer, one for the animals marked «No se ve», one for
 *   those flagged with a doubt, and one for the animals without an answer.
 */
export function speciesGroups(
  draft: AnswerDraft,
  tracks: readonly TrackView[],
  species: FieldToAnswer,
): readonly SpeciesGroup[] {
  const groups: {
    species: string | undefined;
    notVisible: boolean;
    doubt: boolean;
    tracks: TrackView[];
  }[] = [];
  for (const track of tracks) {
    const entry = entryOf(draft, track.track, species.field);
    const value = entry?.kind === 'values' ? entry.values[0] : undefined;
    const notVisible = entry?.kind === 'not visible';
    const doubt = entry?.kind === 'doubt';
    const group = groups.find(
      (candidate) =>
        candidate.species === value &&
        candidate.notVisible === notVisible &&
        candidate.doubt === doubt,
    );
    if (group === undefined) {
      groups.push({ species: value, notVisible, doubt, tracks: [track] });
    } else {
      group.tracks.push(track);
    }
  }
  return groups;
}

/** A value of a coarser rank than the species, with the rank that makes it coarser. */
export interface CoarserAnswer {
  /** The value of the species list. */
  readonly choice: ChoiceView;
  /** Its rank: a genus, a family, an order or a class. */
  readonly rank: Exclude<TaxonRank, 'species'>;
}

/**
 * Lists the values of a coarser rank than the species that the selected animals hold. Her answer
 * counts at that rank and at every rank above it (UC-02 V3, D-293).
 *
 * @param draft - What she marked.
 * @param selected - The animals whose answers the card shows.
 * @param species - The field that holds the species.
 * @returns Each such value once, in the order of the selected animals.
 */
export function coarserAnswers(
  draft: AnswerDraft,
  selected: readonly string[],
  species: FieldToAnswer,
): readonly CoarserAnswer[] {
  const found: CoarserAnswer[] = [];
  for (const track of selected) {
    const entry = entryOf(draft, track, species.field);
    const value = entry?.kind === 'values' ? entry.values[0] : undefined;
    const choice = species.choices.find((candidate) => candidate.value === value);
    if (
      choice?.rank !== null &&
      choice?.rank !== undefined &&
      choice.rank !== 'species' &&
      !found.some((one) => one.choice === choice)
    ) {
      found.push({ choice, rank: choice.rank });
    }
  }
  return found;
}

/** One answer of an animal in a field other than the species and the count. */
export interface AnswerLine {
  /** The field's name. */
  readonly field: string;
  /** What she marked, such as «Camina, Come» or «No se ve». */
  readonly text: string;
}

/**
 * Writes what she marked on one animal in the fields other than the species and the count.
 *
 * @param draft - What she marked.
 * @param track - The animal's track identifier.
 * @param fields - The fields that she answers.
 * @returns One line for each field that she answered on the animal.
 */
export function answerLines(
  draft: AnswerDraft,
  track: string,
  fields: readonly FieldToAnswer[],
): readonly AnswerLine[] {
  const lines: AnswerLine[] = [];
  for (const field of fields) {
    const entry = entryOf(draft, track, field.field);
    if (entry === undefined || field.kind === SPECIES_KIND || isCountField(field, fields)) {
      continue;
    }
    lines.push({ field: fieldName(field), text: textOfEntry(entry, field) });
  }
  return lines;
}

function textOfEntry(entry: FieldDraft, field: FieldToAnswer): string {
  if (entry.kind === 'not visible') {
    return ANSWER_TEXTS.notVisible;
  }
  if (entry.kind === 'doubt') {
    return ANSWER_TEXTS.doubt;
  }
  if (entry.kind === 'number') {
    return field.unit === null || field.unit === ''
      ? String(entry.value)
      : `${String(entry.value)}${NO_BREAK_SPACE}${field.unit}`;
  }
  return entry.values
    .map((value) => {
      const choice = field.choices.find((candidate) => candidate.value === value);
      return choice === undefined ? value : choiceName(choice);
    })
    .join(', ');
}

/** Animals that hold the same answers, which the card «Tu respuesta» writes once. */
export interface AnswerRow {
  /** The animals' tracks, in the order of the sequence. */
  readonly tracks: readonly TrackView[];
  /** What she marked on each of them. */
  readonly lines: readonly AnswerLine[];
}

/**
 * Joins the animals that hold the same answers in the other fields, so three tapirs with one
 * answer take one row and not three.
 *
 * @param draft - What she marked.
 * @param tracks - The animals to write, in the order of the sequence.
 * @param fields - The fields that she answers.
 * @returns One row for each distinct set of answers, in the order in which each first appears.
 */
export function answerRows(
  draft: AnswerDraft,
  tracks: readonly TrackView[],
  fields: readonly FieldToAnswer[],
): readonly AnswerRow[] {
  const rows: { tracks: TrackView[]; lines: readonly AnswerLine[]; key: string }[] = [];
  for (const track of tracks) {
    const lines = answerLines(draft, track.track, fields);
    const key = JSON.stringify(lines);
    const row = rows.find((candidate) => candidate.key === key);
    if (row === undefined) {
      rows.push({ tracks: [track], lines, key });
    } else {
      row.tracks.push(track);
    }
  }
  return rows.map(({ tracks: joined, lines }) => ({ tracks: joined, lines }));
}

/**
 * Names the fields that she answered and those still missing, for the line above the buttons.
 *
 * A field is answered when every animal has an answer in it, and a field that is Done is
 * answered too, since nothing is left to ask. «Cuántos» is answered when the species is, as
 * PACHA counts it. A field of the kind individual has no answer here yet, so the line leaves it
 * out. A person or a vehicle takes no field, so its track never makes a field missing, and a
 * sequence without an animal has no line: «No hay animal» answers a sequence without tracks.
 *
 * @param fields - The fields that she answers.
 * @param statuses - The progress of each field on the sequence.
 * @param draft - What she marked.
 * @param tracks - The tracks of the sequence.
 * @returns The two lists, or undefined when the sequence has no animal track.
 */
export function fieldLine(
  fields: readonly FieldToAnswer[],
  statuses: readonly FieldStatus[],
  draft: AnswerDraft,
  tracks: readonly TrackView[],
): FieldLine | undefined {
  const animals = tracks.filter(isAnimal);
  if (animals.length === 0) {
    return undefined;
  }
  const done = (field: FieldToAnswer): boolean => isDone(statuses, field);
  const marked = (field: FieldToAnswer): boolean =>
    animals.every((track) => entryOf(draft, track.track, field.field) !== undefined);
  const species = speciesFieldOf(fields);
  const answered: string[] = [];
  const missing: string[] = [];
  for (const field of fields) {
    if (field.kind === 'individual') {
      continue;
    }
    const counted = isCountField(field, fields) && species !== undefined;
    const isAnswered = done(field) || (counted ? done(species) || marked(species) : marked(field));
    (isAnswered ? answered : missing).push(fieldName(field));
  }
  return { answered, missing };
}

/**
 * Says whether get_next_sequence names a field or a value that the last read of
 * list_fields_to_answer lacked, so the panel reads the list again (UC-02 step 3).
 *
 * @param statuses - The fields of the sequence, with the values each one offers.
 * @param fields - The last list that list_fields_to_answer gave.
 * @returns True when a field or a value of the sequence is missing from the list.
 */
export function lacksFieldsOrValues(
  statuses: readonly FieldStatus[],
  fields: readonly FieldToAnswer[],
): boolean {
  return statuses.some((status) => {
    const known = fields.find((field) => field.field === status.field);
    if (known === undefined) {
      return true;
    }
    return status.choices.some(
      (choice) => !known.choices.some((candidate) => candidate.value === choice.value),
    );
  });
}

/** What a field card needs to show her marks and to change them. */
export interface FieldEditing {
  /** What she marked on each animal. */
  readonly draft: AnswerDraft;
  /** The animals that her next choice applies to. */
  readonly selected: readonly string[];
  /** The progress of each field on the sequence. */
  readonly statuses: readonly FieldStatus[];
  /**
   * Called with the new draft after each choice. The keys of one typed number share a gesture, so
   * undo takes the whole number back (D-296).
   */
  readonly onDraftChange: (draft: AnswerDraft, gesture?: symbol) => void;
}

/**
 * Says whether a field is Done on the sequence, so the panel asks nothing of it (D-805).
 *
 * @param statuses - The progress of each field on the sequence.
 * @param field - The field.
 * @returns True when the field's progress is Done.
 */
export function isDone(statuses: readonly FieldStatus[], field: FieldToAnswer): boolean {
  return statuses.some((status) => status.field === field.field && status.progress === 'Done');
}
