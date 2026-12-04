/**
 * The rules that turn what she marked into the answer that PACHA saves, and that read a saved
 * answer back for the confirmation (UC-02 steps 3 and 4).
 *
 * The answer has the shape of the contract of record_sequence_answers: one entry for each animal
 * track, with one field answer for each value she marked, one for each field she marked «No se
 * ve» and one for the count, which PACHA takes from the tracks. Each rule returns a new value
 * and reads no clock and no screen, so a test arranges it with plain data.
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
import type { MediaView, SequenceToAnswer } from './sequence-view.ts';
import { SAVE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** The answer to one sequence, as record_sequence_answers takes it and get_current_answer gives it. */
export type SequenceAnswer = Schemas['SequenceAnswer'];

/** The answer to the fields of one track. */
export type TrackAnswer = Schemas['TrackAnswer'];

/** The answer to one field of one track: one value, «No se ve» or a doubt. */
export type FieldAnswer = Schemas['FieldAnswer'];

/** A stretch of a track that she marked with a behaviour. */
export type BehaviourSpan = Schemas['BehaviourSpanView'];

/** The granularity of a field whose values hold along a stretch of the track (D-804). */
const TIME_RANGES = 'time ranges along the track';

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

const HAS_ZONE = /(?:Z|[+-]\d{2}:?\d{2})$/u;

function instantOf(takenAt: string): number {
  return Date.parse(HAS_ZONE.test(takenAt) ? takenAt : `${takenAt}Z`);
}

/**
 * Measures how long the sequence lasts, from the camera's first medium to its last.
 *
 * A camera's moment has no time zone, so the rule reads every moment alike and only the
 * difference counts. A clip's own length lies beyond what get_next_sequence gives, so the
 * length ends at the last medium's start.
 *
 * @param media - The media of the sequence.
 * @returns The length in milliseconds, 0 for a sequence of one medium or of none.
 */
export function sequenceLength(media: readonly MediaView[]): number {
  const instants = media.map((medium) => instantOf(medium.taken_at)).filter(Number.isFinite);
  return instants.length === 0 ? 0 : Math.max(...instants) - Math.min(...instants);
}

function valueAnswer(field: string, value: string): FieldAnswer {
  return {
    field,
    kind: 'value',
    value,
    doubt: null,
    origin: 'ChosenByAnnotator',
    model: null,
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

function answersOfEntry(field: FieldToAnswer, entry: FieldDraft): readonly FieldAnswer[] {
  switch (entry.kind) {
    case 'not visible':
      return [notVisibleAnswer(field.field)];
    case 'number':
      return [valueAnswer(field.field, String(entry.value))];
    case 'values':
      return entry.values.map((value) => valueAnswer(field.field, value));
  }
}

// PACHA counts the tracks that share a species answer and gives that number as the count of each
// of them (UC-02 step 3). Animals without a species answer have no count, unless the species is
// Done, which leaves every animal in one group.
function countOf(
  track: TrackView,
  animals: readonly TrackView[],
  fields: readonly FieldToAnswer[],
  sequence: SequenceToAnswer,
  draft: AnswerDraft,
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
  const answered = group.species !== undefined || group.notVisible;
  return answered || isDone(sequence.fields, species) ? group.tracks.length : undefined;
}

/**
 * Writes the answer that PACHA saves for the sequence from what she marked.
 *
 * Each animal track carries every field she marked, with one answer for each value of a field
 * that takes several, and the count that PACHA takes from the tracks. A value of a field that
 * holds along the track, such as a behaviour, also becomes a stretch over the whole sequence,
 * since the panel marks it for the whole track. A person or a vehicle takes no field, so no
 * entry stands for it (UC-02 V8).
 *
 * @param sequence - The sequence on the canvas.
 * @param fields - The fields that she answers.
 * @param draft - What she marked.
 * @param timeOnScreen - How long the sequence was on her screen, in milliseconds.
 * @returns The answer, or undefined when the sequence has no animal to answer for.
 */
export function answerOfDraft(
  sequence: SequenceToAnswer,
  fields: readonly FieldToAnswer[],
  draft: AnswerDraft,
  timeOnScreen: number,
): SequenceAnswer | undefined {
  const animals = sequence.tracks.filter(isAnimal);
  if (animals.length === 0) {
    return undefined;
  }
  const end = durationText(sequenceLength(sequence.media));
  const trackAnswers = animals.map((track): TrackAnswer => {
    const fieldAnswers: FieldAnswer[] = [];
    const spans: BehaviourSpan[] = [];
    for (const field of fields) {
      if (isCountField(field, fields)) {
        const count = countOf(track, animals, fields, sequence, draft);
        if (count !== undefined) {
          fieldAnswers.push(valueAnswer(field.field, String(count)));
        }
        continue;
      }
      const entry = draft[track.track]?.[field.field];
      if (entry === undefined) {
        continue;
      }
      fieldAnswers.push(...answersOfEntry(field, entry));
      if (field.answer_granularity === TIME_RANGES && entry.kind === 'values') {
        spans.push(...entry.values.map((behaviour) => ({ behaviour, start: 'PT0S', end })));
      }
    }
    return { track: track.track, field_answers: fieldAnswers, behaviour_spans: spans };
  });
  return {
    sequence: sequence.sequence,
    blank: false,
    comment: null,
    marked_camera_setup: false,
    raised_counts: [],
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
// share it: the value's identifier, «No se ve», or an empty text for a track with no species
// answer, which a Done species leaves.
function speciesKey(given: TrackAnswer, species: FieldToAnswer | undefined): string {
  const answer = given.field_answers.find((one) => one.field === species?.field);
  if (answer === undefined) {
    return '';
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
