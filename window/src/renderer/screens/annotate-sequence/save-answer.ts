/**
 * The rules that turn what she marked into the answer that PACHA saves, and that read a saved
 * answer back for the confirmation (UC-02 steps 3 and 4).
 *
 * The answer has the shape of the contract of record_sequence_answers: one entry for each animal
 * track, with one field answer for each value she marked, one for each field she marked «No se
 * ve», one for each field she flagged with a doubt and one for the count, which PACHA takes from
 * the tracks. Each rule returns a new value and reads no clock and no screen, so a test arranges
 * it with plain data.
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  type AnswerDraft,
  choiceName,
  type FieldDraft,
  type FieldToAnswer,
  fieldName,
  isAnimal,
  isCountField,
  isDone,
  speciesFieldOf,
  speciesGroups,
  trackName,
  type TrackView,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import type { AcceptedValues } from './proposals.ts';
import { countOfSpecies, NO_RAISED, raisedCountsOf, type RaisedCounts } from './raised-counts.ts';
import type { SequenceToAnswer } from './sequence-view.ts';
import { SAVE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** The answer to one sequence, as record_sequence_answers takes it and get_current_answer gives it. */
export type SequenceAnswer = Schemas['SequenceAnswer'];

/** The answer to the fields of one track. */
export type TrackAnswer = Schemas['TrackAnswer'];

/** The answer to one field of one track: one value, «No se ve» or a doubt. */
export type FieldAnswer = Schemas['FieldAnswer'];

const MILLISECONDS_IN_SECOND = 1000;
const SECONDS_IN_MINUTE = 60;
const SECONDS_IN_HOUR = 3600;

/**
 * Writes a length of time as the ISO 8601 duration that the local API reads.
 *
 * The text rounds to the millisecond and never goes below zero, so a clock that steps back adds
 * nothing to the time that her answer records.
 *
 * @param milliseconds - A length of time.
 * @returns Text such as «PT0S», «PT7.5S» or «PT1M15.25S».
 */
export function durationText(milliseconds: number): string {
  const total = Number.isFinite(milliseconds) ? Math.max(0, Math.round(milliseconds)) : 0;
  const wholeSeconds = Math.floor(total / MILLISECONDS_IN_SECOND);
  const hours = Math.floor(wholeSeconds / SECONDS_IN_HOUR);
  const minutes = Math.floor((wholeSeconds % SECONDS_IN_HOUR) / SECONDS_IN_MINUTE);
  const seconds = (wholeSeconds % SECONDS_IN_MINUTE) + (total % MILLISECONDS_IN_SECOND) / 1000;
  const parts = [
    hours === 0 ? '' : `${String(hours)}H`,
    minutes === 0 ? '' : `${String(minutes)}M`,
    seconds === 0 ? '' : `${String(seconds)}S`,
  ].join('');
  return parts === '' ? 'PT0S' : `PT${parts}`;
}

// A value that she accepted from a model travels as accepted, with that model; every other value
// is her own choice (UC-02 V5.4).
function valueAnswer(field: string, value: string, model?: string): FieldAnswer {
  return {
    field,
    kind: 'value',
    value,
    doubt: null,
    origin: model === undefined ? 'ChosenByAnnotator' : 'AcceptedProposal',
    model: model ?? null,
  };
}

function notVisibleAnswer(field: string): FieldAnswer {
  return {
    field,
    kind: 'not visible',
    value: null,
    doubt: null,
    origin: 'ChosenByAnnotator',
    model: null,
  };
}

// A flag carries no value. With no words of hers, the core writes the ready text «No lo sé» as
// her doubt (UC-02 V2.1, V4.1), so the text lives in one place.
function doubtAnswer(field: string, words: string | undefined): FieldAnswer {
  return {
    field,
    kind: 'unknown',
    value: null,
    doubt: words ?? null,
    origin: 'ChosenByAnnotator',
    model: null,
  };
}

function answersOfEntry(
  field: FieldToAnswer,
  entry: FieldDraft,
  models: Readonly<Record<string, string>> | undefined,
): readonly FieldAnswer[] {
  switch (entry.kind) {
    case 'not visible':
      return [notVisibleAnswer(field.field)];
    case 'doubt':
      return [doubtAnswer(field.field, entry.words)];
    case 'number':
      return [valueAnswer(field.field, String(entry.value), models?.[String(entry.value)])];
    case 'values':
      return entry.values.map((value) => valueAnswer(field.field, value, models?.[value]));
  }
}

// PACHA counts the tracks that share a species answer and gives that number as the count of each
// of them, or the count that she raised above them (UC-02 step 3, E5). Animals without a species
// answer have no count, unless the species is Done, which leaves every animal in one group. A
// species that she flagged or marked «No se ve» still has its count, which comes from the tracks
// (UC-02 V2.1).
function countOf(
  track: TrackView,
  animals: readonly TrackView[],
  fields: readonly FieldToAnswer[],
  sequence: SequenceToAnswer,
  draft: AnswerDraft,
  raised: RaisedCounts,
): number | undefined {
  const species = speciesFieldOf(fields);
  if (species === undefined) {
    return undefined;
  }
  const group = speciesGroups(draft, animals, species).find((candidate) =>
    candidate.tracks.includes(track),
  );
  if (group === undefined) {
    return undefined;
  }
  if (group.species !== undefined) {
    return countOfSpecies(raised, group.species, group.tracks.length);
  }
  return group.notVisible || group.doubt || isDone(sequence.fields, species)
    ? group.tracks.length
    : undefined;
}

/**
 * Writes the answer that PACHA saves for the sequence from what she marked.
 *
 * Each animal track carries every field she marked, with one answer for each value of a field
 * that takes several, and the count that PACHA takes from the tracks. A behaviour that she marked
 * for the whole track travels as its value answer alone, with no span, since a span stands for a
 * stretch that she marked (UC-02 V13.1, D-804). The panel offers no stretch yet, so every track
 * sends an empty list of spans. A person or a vehicle track sends no entry, since no value of
 * `list_fields_to_answer` names a person or a vehicle. Her answer therefore holds no count of
 * people and sets no not-public mark (UC-02 V8.3, D-966), a point that the docs page leaves open
 * for the planner (D-1114).
 *
 * @param sequence - The sequence on the canvas.
 * @param fields - The fields that she answers.
 * @param draft - What she marked.
 * @param timeOnScreen - How long the sequence was on her screen, in milliseconds.
 * @param raised - The counts she raised above the tracks of a species (UC-02 step 3, E5).
 * @param accepted - The values that she accepted from a model, which travel with that model.
 * @returns The answer, or undefined when the sequence has no animal to answer for. A count that
 *   she raised travels as the count of each animal of its species and as an entry of
 *   `raised_counts`, and the answer asks for no second look until she confirms it.
 */
export function answerOfDraft(
  sequence: SequenceToAnswer,
  fields: readonly FieldToAnswer[],
  draft: AnswerDraft,
  timeOnScreen: number,
  raised: RaisedCounts = NO_RAISED,
  accepted: AcceptedValues = {},
): SequenceAnswer | undefined {
  const animals = sequence.tracks.filter(isAnimal);
  if (animals.length === 0) {
    return undefined;
  }
  const speciesField = speciesFieldOf(fields);
  const trackAnswers = animals.map((track): TrackAnswer => {
    const fieldAnswers: FieldAnswer[] = [];
    for (const field of fields) {
      if (isCountField(field, fields)) {
        const count = countOf(track, animals, fields, sequence, draft, raised);
        if (count !== undefined) {
          fieldAnswers.push(valueAnswer(field.field, String(count)));
        }
        continue;
      }
      const entry = draft[track.track]?.[field.field];
      if (entry === undefined) {
        continue;
      }
      fieldAnswers.push(...answersOfEntry(field, entry, accepted[track.track]?.[field.field]));
    }
    // A span records a stretch of the track that she marked, and the core keeps each one for good
    // (UC-02 V13.1, record_sequence_answers Q18 to Q21). A behaviour for the whole track already
    // travels as its value answer, so a span over the whole sequence would also cover the stretch
    // where another behaviour holds (UC-02 V13.2).
    return { track: track.track, field_answers: fieldAnswers, behaviour_spans: [] };
  });
  return {
    sequence: sequence.sequence,
    blank: false,
    comment: null,
    marked_camera_setup: false,
    raised_counts:
      speciesField === undefined
        ? []
        : [...raisedCountsOf(raised, speciesGroups(draft, animals, speciesField))],
    second_look_confirmed: false,
    time_on_screen: durationText(timeOnScreen),
    track_answers: trackAnswers,
  };
}

/**
 * Writes the answer «No hay animal»: the sequence holds nothing to label, so the answer names
 * no track (UC-02 step 3, V6).
 *
 * @param sequence - The sequence on the canvas.
 * @param timeOnScreen - How long the sequence was on her screen, in milliseconds.
 * @returns The blank answer.
 */
export function blankAnswer(sequence: SequenceToAnswer, timeOnScreen: number): SequenceAnswer {
  return {
    sequence: sequence.sequence,
    blank: true,
    comment: null,
    marked_camera_setup: false,
    raised_counts: [],
    second_look_confirmed: false,
    time_on_screen: durationText(timeOnScreen),
    track_answers: [],
  };
}

/** One field of the saved answer, with what she answered in it. */
export interface SavedLine {
  /** The field's name. */
  readonly field: string;
  /** What she answered, one text for each value of the field. */
  readonly values: readonly string[];
}

/** Animals that hold the same saved answers, which the confirmation writes once. */
export interface SavedGroup {
  /** The animals' names, such as «Animal 1». */
  readonly tracks: readonly string[];
  /** The fields she answered on them, in the order of the batch. */
  readonly lines: readonly SavedLine[];
}

// The answer of the species field that a track holds, as the key that groups the tracks that
// share it: the value's identifier, «No se ve», «Duda» for a flag, or an empty text for a track
// with no species answer, which a Done species leaves. A flag has its own key, so the animals
// that she flagged never count together with those that have no species answer.
function speciesKey(given: TrackAnswer, species: FieldToAnswer | undefined): string {
  const answer = given.field_answers.find((one) => one.field === species?.field);
  if (answer === undefined) {
    return '';
  }
  if (answer.kind === 'unknown') {
    return SAVE_TEXTS.doubt;
  }
  return answer.kind === 'not visible' ? ANSWER_TEXTS.notVisible : (answer.value ?? '');
}

function textOfSaved(field: FieldToAnswer, answer: FieldAnswer, tracksSharing: number): string {
  if (answer.kind === 'not visible') {
    return ANSWER_TEXTS.notVisible;
  }
  if (answer.kind === 'unknown') {
    return SAVE_TEXTS.doubt;
  }
  const value = answer.value ?? '';
  if (field.kind === 'number') {
    return String(tracksSharing) === value ? SAVE_TEXTS.countOfTracks(value) : value;
  }
  const choice = field.choices.find((candidate) => candidate.value === value);
  return choice === undefined ? value : choiceName(choice);
}

/**
 * Reads a saved answer back as the lines that the confirmation shows.
 *
 * The count reads «1, de las pistas» when it equals the number of tracks that share the species,
 * and shows the bare number when she raised it above them. Animals with the same lines share one
 * group, so three tapirs with one answer take one group and not three.
 *
 * @param answer - Her answer, as get_current_answer gives it.
 * @param fields - The fields that she answers.
 * @param tracks - The tracks of the sequence, which name each animal by its place.
 * @returns One group for each distinct set of lines, in the order of the tracks she answered.
 */
export function savedGroups(
  answer: SequenceAnswer,
  fields: readonly FieldToAnswer[],
  tracks: readonly TrackView[],
): readonly SavedGroup[] {
  const species = speciesFieldOf(fields);
  const keys = answer.track_answers.map((given) => speciesKey(given, species));
  const groups: { names: string[]; lines: readonly SavedLine[]; key: string }[] = [];
  answer.track_answers.forEach((given, position) => {
    const sharing = keys.filter((key) => key === keys[position]).length;
    const lines: SavedLine[] = [];
    for (const field of fields) {
      const answers = given.field_answers.filter((one) => one.field === field.field);
      if (answers.length > 0) {
        lines.push({
          field: fieldName(field),
          values: answers.map((one) => textOfSaved(field, one, sharing)),
        });
      }
    }
    const index = tracks.findIndex((track) => track.track === given.track);
    const found = tracks[index];
    const names = found === undefined ? [] : [trackName(found, index)];
    const key = JSON.stringify(lines);
    const group = groups.find((candidate) => candidate.key === key);
    if (group === undefined) {
      groups.push({ names, lines, key });
    } else {
      group.names.push(...names);
    }
  });
  return groups.map(({ names, lines }) => ({ tracks: names, lines }));
}
