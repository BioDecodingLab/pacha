/**
 * The rules that put an earlier sequence together from what the core says of it (UC-02 V10).
 */

import { describe, expect, it } from 'vitest';

import {
  answeredElsewhere,
  earlierSequence,
  type FieldNeed,
  type MediaSummary,
  statusesOfEarlier,
} from './earlier-sequence.ts';
import { FIELD_IDS, FIELDS } from './fixtures.ts';
import { answerWith, EARLIER, EARLIER_ANSWERS, FOX } from './revise-fixtures.ts';
import type { SequenceAnswer } from './save-answer.ts';
import { headerLine } from './sequence-view.ts';

// The first photo of the earlier sequence, which each test of a medium changes.
const FIRST: MediaSummary = {
  medium: 'medium-1',
  kind: 'still',
  taken_at: '2025-05-16T14:11:12',
  duration: null,
  status: null,
};

const final = (field: string): FieldNeed => ({ field, state: 'Final', answers_still_needed: 0 });

const speciesOnly = answerWith(EARLIER_ANSWERS.filter((one) => one.field === FIELD_IDS.species));

describe('statusesOfEarlier', () => {
  it('keeps her answered field open, closes a Final one she left and asks the rest', () => {
    const statuses = statusesOfEarlier(FIELDS, speciesOnly, [
      final(FIELD_IDS.species),
      final(FIELD_IDS.count),
    ]);

    const progress = Object.fromEntries(statuses.map((one) => [one.field, one.progress]));
    expect(progress).toEqual({
      [FIELD_IDS.species]: 'Answered',
      [FIELD_IDS.count]: 'Done',
      [FIELD_IDS.behaviour]: 'Missing',
      [FIELD_IDS.sex]: 'Missing',
    });
  });
});

describe('answeredElsewhere', () => {
  it('counts each field she answered that this batch does not ask, once', () => {
    const other = { ...speciesOnly.track_answers[0]?.field_answers[0], field: FIELD_IDS.lifeStage };
    const extra = other as SequenceAnswer['track_answers'][number]['field_answers'][number];
    const answer = answerWith([...EARLIER_ANSWERS, extra, extra]);

    expect(answeredElsewhere(FIELDS, answer)).toBe(1);
    expect(answeredElsewhere(FIELDS, null)).toBe(0);
  });
});

describe('earlierSequence', () => {
  const parts = {
    sequence: EARLIER,
    tracks: [],
    answer: null,
    needs: [],
    fields: FIELDS,
  };

  it('hides the files in the recycle bin or erased, and no other', () => {
    const media = (['InRecycleBin', 'Erased', 'NotOnThisComputer', null] as const).map(
      (status, number) => ({ ...FIRST, medium: `medium-${String(number)}`, status }),
    );

    const { view, inRepair } = earlierSequence({ ...parts, media });

    expect(view.media.map((one) => one.state)).toEqual([
      'in the recycle bin',
      'erased',
      null,
      null,
    ]);
    // Only a damaged medium puts the sequence in repair, so she answers from the media that
    // remain (UC-02 E14).
    expect(inRepair).toBe(false);
  });

  it('keeps a clip a clip', () => {
    const { view } = earlierSequence({ ...parts, media: [{ ...FIRST, kind: 'clip' }] });

    expect(view.media[0]?.kind).toBe('clip');
  });

  const raise = [{ species: FOX, count: 7 }];

  it('opens with her comment, mark and raised count, and times her new answer from zero', () => {
    const answer = {
      ...speciesOnly,
      comment: 'Cojea',
      marked_camera_setup: true,
      raised_counts: raise,
    };

    const { view } = earlierSequence({ ...parts, answer, media: [FIRST] });

    expect(view.kept).toEqual({
      comment: 'Cojea',
      marked_camera_setup: true,
      raised_counts: raise,
      time_on_screen: 'PT0S',
    });
    expect(earlierSequence({ ...parts, media: [FIRST] }).view.kept).toBeNull();
  });

  it('drops her raised count where the batch asks no count', () => {
    const answer = { ...speciesOnly, raised_counts: raise };
    const fields = FIELDS.filter((field) => field.field !== FIELD_IDS.count);

    const { view } = earlierSequence({ ...parts, fields, answer, media: [FIRST] });

    expect(view.kept?.raised_counts).toEqual([]);
  });

  it('names no station or time that no operation gives, in the line above the media', () => {
    const media = [{ ...FIRST, taken_at: null }];

    const { view } = earlierSequence({ ...parts, media });

    expect(headerLine(view, 0)).toBe('Foto 1 de 1');
    expect(view.proposals).toEqual([]);
  });
});
