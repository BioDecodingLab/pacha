/**
 * The rules that turn what the core says of an earlier sequence into the sequence that the
 * canvas and the answer panel draw (UC-02 V10).
 *
 * `get_next_sequence` gives the whole sequence only for the next one, so an earlier one is put
 * together from `list_tracks`, `list_sequence_media`, `get_current_answer`, `list_field_needs`
 * and `list_fields_to_answer` (D-1114).
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  type FieldStatus,
  type FieldToAnswer,
  isCountField,
  type TrackView,
} from './answer-draft.ts';
import type { SequenceAnswer } from './save-answer.ts';
import type { FileState, SequenceToAnswer } from './sequence-view.ts';

type Schemas = components['schemas'];

/** What `list_sequence_media` says of one medium. */
export type MediaSummary = Schemas['MediaSummary'];

/** What `list_field_needs` says of one field of a sequence. */
export type FieldNeed = Schemas['FieldNeed'];

/** What the core says of one sequence that she answered. */
export interface EarlierParts {
  readonly sequence: string;
  readonly tracks: readonly TrackView[];
  readonly media: readonly MediaSummary[];
  /**
   * Her current answer, or null when she has none on the sequence. A blank is an answer with
   * `blank` set and no track.
   */
  readonly answer: SequenceAnswer | null;
  readonly needs: readonly FieldNeed[];
  /** The fields that the batch of her assignment asks. */
  readonly fields: readonly FieldToAnswer[];
}

/** An earlier sequence as the canvas and the panel draw it. */
export interface EarlierSequence {
  readonly view: SequenceToAnswer;
  readonly answer: SequenceAnswer | null;
  readonly fields: readonly FieldToAnswer[];
  /** The fields with an answer of hers that this batch does not ask (UC-02 V10 step 5). */
  readonly answeredElsewhere: number;
  /** Whether a medium of it does not open, so that nobody answers from it (UC-02 E1, D-301). */
  readonly inRepair: boolean;
}

// The two states that hide a file; every other one is asked of Media, which says itself why a
// file does not open (UC-02 E14, D-956, D-968).
const HIDING: Partial<Record<Schemas['MediaFileStatus'], FileState>> = {
  InRecycleBin: 'in the recycle bin',
  Erased: 'erased',
};

// The work that the panel opens with: her comment, her camera setup mark and her raised counts.
// A batch that asks no count gets no raised count, since she cannot change one there (UC-02 V10
// step 5). The time on screen starts again, since her new answer counts the time that it took her.
function marksOf(
  answer: SequenceAnswer | null,
  fields: readonly FieldToAnswer[],
): NonNullable<SequenceToAnswer['kept']> | null {
  if (answer === null) {
    return null;
  }
  const asksCount = fields.some((field) => isCountField(field, fields));
  return {
    comment: answer.comment,
    marked_camera_setup: answer.marked_camera_setup,
    raised_counts: asksCount ? answer.raised_counts : [],
    time_on_screen: 'PT0S',
  };
}

// A medium without a time of the camera shows no time in the line above it.
function mediaOf(summary: MediaSummary): SequenceToAnswer['media'][number] {
  return {
    medium: summary.medium,
    kind: summary.kind,
    taken_at: summary.taken_at ?? '',
    state: summary.status === null ? null : (HIDING[summary.status] ?? null),
  };
}

function answeredFields(answer: SequenceAnswer | null): ReadonlySet<string> {
  return new Set(
    (answer?.track_answers ?? []).flatMap((track) => track.field_answers.map((one) => one.field)),
  );
}

/**
 * Writes the progress of each asked field on a sequence that she answered.
 *
 * A field with an answer of hers stays open to her even when it is Final, since her correction
 * may open it again (D-943). A Final field without one asks nothing of her (D-805).
 *
 * @param fields - The fields that the batch asks.
 * @param answer - Her current answer on the sequence.
 * @param needs - The state of each field of the sequence.
 * @returns One status for each asked field, with its choices.
 */
export function statusesOfEarlier(
  fields: readonly FieldToAnswer[],
  answer: SequenceAnswer | null,
  needs: readonly FieldNeed[],
): FieldStatus[] {
  const answered = answeredFields(answer);
  const final = new Set(needs.filter((one) => one.state === 'Final').map((one) => one.field));
  return fields.map((field) => {
    let progress: FieldStatus['progress'] = 'Missing';
    if (answered.has(field.field)) {
      progress = 'Answered';
    } else if (final.has(field.field)) {
      progress = 'Done';
    }
    return {
      field: field.field,
      progress,
      choices: field.choices.map(({ value, definition }) => ({ value, definition })),
    };
  });
}

/**
 * Counts the fields of her answer that the batch of this assignment does not ask.
 *
 * She gave them through another batch, or the batch stopped asking them. Either way the core
 * refuses them under this assignment, so the panel shows them as done and cannot change them
 * (UC-02 V10 step 5 and E15). No operation tells which assignment gave an answer to a field that
 * both batches ask, which the docs page records (D-1114).
 *
 * @param fields - The fields that the batch asks.
 * @param answer - Her current answer on the sequence.
 * @returns The number of such fields.
 */
export function answeredElsewhere(
  fields: readonly FieldToAnswer[],
  answer: SequenceAnswer | null,
): number {
  const asked = new Set(fields.map((field) => field.field));
  return [...answeredFields(answer)].filter((field) => !asked.has(field)).length;
}

/**
 * Puts an earlier sequence together for the canvas and the panel.
 *
 * No operation gives the station of an earlier sequence, so the line above its media names none.
 * It shows no proposal, since no operation gives those of an earlier sequence either.
 *
 * @param parts - What the core says of the sequence.
 * @returns The sequence as drawn, with her current answer and the fields of her batch. Her
 *     comment and camera setup mark go with it, and her raised counts where the batch asks the
 *     count, so a new answer keeps them until she changes them (UC-02 V20 step 4).
 */
export function earlierSequence(parts: EarlierParts): EarlierSequence {
  const { sequence, tracks, media, answer, needs, fields } = parts;
  return {
    view: {
      sequence,
      media: media.map(mediaOf),
      tracks: [...tracks],
      proposals: [],
      fields: statusesOfEarlier(fields, answer, needs),
      deployment: { station_code: '', date: '', time: '', height_band: null },
      blind: false,
      sequences_left: 0,
      kept: marksOf(answer, fields),
    },
    answer,
    fields,
    answeredElsewhere: answeredElsewhere(fields, answer),
    inRepair: media.some((one) => one.status === 'Damaged'),
  };
}
