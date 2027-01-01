/**
 * The invented answers that the stories, the tests and the journey of the view of an earlier
 * answer give the core (D-1082).
 */

import { CallOutcome } from '../../api/local-api.ts';
import type { TrackView } from './answer-draft.ts';
import type { FieldNeed, MediaSummary } from './earlier-sequence.ts';
import {
  type AnnotationCore,
  BEHAVIOUR_CHOICES,
  FIELD_IDS,
  FIELDS,
  MEDIA,
  SEQUENCE,
  SPECIES_CHOICES,
} from './fixtures.ts';
import type { SequenceAnswer } from './save-answer.ts';

/** The sequence that she answered last, and the one that she answered before it. */
export const EARLIER = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600901';
export const OLDER = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f600902';

/** The species that her earlier answer names, «Zorro andino». */
export const FOX = SPECIES_CHOICES[5]?.value ?? '';

/** Her one animal of the earlier sequence. */
export const EARLIER_TRACK = SEQUENCE.tracks[0]?.track ?? '';

type FieldAnswer = SequenceAnswer['track_answers'][number]['field_answers'][number];

function value(field: string, chosen: string): FieldAnswer {
  return {
    field,
    kind: 'value',
    value: chosen,
    doubt: null,
    origin: 'ChosenByAnnotator',
    model: null,
  };
}

/** Her answers on the fields that the batch asks. */
export const EARLIER_ANSWERS: readonly FieldAnswer[] = [
  value(FIELD_IDS.species, FOX),
  value(FIELD_IDS.count, '1'),
  value(FIELD_IDS.behaviour, BEHAVIOUR_CHOICES[0]?.value ?? ''),
  value(FIELD_IDS.sex, FIELDS.find((one) => one.field === FIELD_IDS.sex)?.choices[0]?.value ?? ''),
];

/** Writes her current answer on the earlier sequence with the field answers given. */
export function answerWith(fieldAnswers: readonly FieldAnswer[]): SequenceAnswer {
  return {
    sequence: EARLIER,
    blank: false,
    comment: null,
    marked_camera_setup: false,
    raised_counts: [],
    second_look_confirmed: false,
    time_on_screen: 'PT8S',
    track_answers: [
      { track: EARLIER_TRACK, field_answers: [...fieldAnswers], behaviour_spans: [] },
    ],
  };
}

/** The media of the earlier sequence, the three photos of the sequence on the canvas. */
export const EARLIER_MEDIA: readonly MediaSummary[] = MEDIA.filter(
  (medium) => medium.kind === 'still',
).map((medium) => ({
  medium: medium.medium,
  kind: medium.kind,
  taken_at: medium.taken_at,
  duration: null,
  status: null,
}));

/** What each field of the earlier sequence still needs after her new answer. */
export const EARLIER_NEEDS: readonly FieldNeed[] = [
  { field: FIELD_IDS.species, state: 'Open', answers_still_needed: 2 },
  { field: FIELD_IDS.count, state: 'Final', answers_still_needed: 0 },
  { field: FIELD_IDS.behaviour, state: 'Unannotated', answers_still_needed: 0 },
  { field: FIELD_IDS.sex, state: 'Open', answers_still_needed: 1 },
];

// Her one animal, with its box on the first medium of the sequence.
function trackOf(fieldAnswers: readonly FieldAnswer[], boxed: string): TrackView[] {
  return SEQUENCE.tracks.slice(0, 1).map((track) => ({
    ...track,
    field_answers: [...fieldAnswers],
    boxes: [
      {
        box: { bbox_x: 0.2, bbox_y: 0.3, bbox_width: 0.3, bbox_height: 0.4 },
        instant: null,
        medium: boxed,
        origin: 'PlacedByPerson',
        suggestion: false,
      },
    ],
  }));
}

/** What the earlier answers of the fake core hold. */
export interface Earlier {
  readonly answered?: readonly string[];
  readonly answers?: readonly FieldAnswer[];
  readonly media?: readonly MediaSummary[];
}

/**
 * Gives a fake core the answers of the view of an earlier answer.
 *
 * @param core - The fake of the screen.
 * @param earlier - The sequences she answered, the latest first, and her answers and media on the
 *     latest.
 * @returns The same fake.
 */
export function withEarlierAnswers<Core extends AnnotationCore>(
  core: Core,
  { answered = [EARLIER, OLDER], answers = EARLIER_ANSWERS, media = EARLIER_MEDIA }: Earlier = {},
): Core {
  core
    .answer('/annotation/list_sequences_answered_in_assignment', {
      outcome: CallOutcome.Done,
      answer: [...answered],
    })
    .answer('/annotation/list_tracks', {
      outcome: CallOutcome.Done,
      answer: trackOf(answers, media[0]?.medium ?? ''),
    })
    .answer('/media/list_sequence_media', {
      outcome: CallOutcome.Done,
      answer: [...media],
    })
    .answer('/annotation/get_current_answer', {
      outcome: CallOutcome.Done,
      answer: answerWith(answers),
    })
    .answer('/annotation/list_field_needs', {
      outcome: CallOutcome.Done,
      answer: [...EARLIER_NEEDS],
    });
  return core;
}

/** The species that she changes her answer to, «Tapir de montaña». */
export const TAPIR_VALUE = SPECIES_CHOICES[0]?.value ?? '';
