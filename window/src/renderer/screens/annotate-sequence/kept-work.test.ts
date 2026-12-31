import { describe, expect, it } from 'vitest';

import { required, SEQUENCE, SPECIES_CHOICES } from './fixtures.ts';
import { carriesUnsavedWork, withOpeningMarks } from './kept-work.ts';
import type { SequenceAnswer } from './save-answer.ts';
import type { SequenceToAnswer } from './sequence-view.ts';

const TAPIR = required(SPECIES_CHOICES[0]).value;
const FIRST = required(SEQUENCE.tracks[0]);

const VALUE = {
  field: 'species',
  kind: 'value',
  value: TAPIR,
  doubt: null,
  origin: 'ChosenByAnnotator',
  model: null,
} as const;

const SPAN = { behaviour: 'walks', start: 'PT0S', end: 'PT2S' };

const NOTHING_KEPT = {
  comment: null,
  marked_camera_setup: false,
  raised_counts: [],
  time_on_screen: 'PT3S',
};

const sequenceOf = (
  values: SequenceToAnswer['tracks'][number]['field_answers'],
  kept: SequenceToAnswer['kept'] = null,
  spans: SequenceToAnswer['tracks'][number]['behaviour_spans'] = [],
): SequenceToAnswer => ({
  ...SEQUENCE,
  tracks: [{ ...FIRST, field_answers: values, behaviour_spans: spans }],
  kept,
});

const savedOf = (over: Partial<SequenceAnswer> = {}): SequenceAnswer => ({
  sequence: SEQUENCE.sequence,
  blank: false,
  comment: null,
  marked_camera_setup: false,
  raised_counts: [],
  second_look_confirmed: false,
  time_on_screen: 'PT9S',
  track_answers: [{ track: FIRST.track, field_answers: [VALUE], behaviour_spans: [SPAN] }],
  ...over,
});

const boxedBy = (
  origin: 'PlacedByPerson' | 'ProposedByDetector',
  sequence: SequenceToAnswer,
): SequenceToAnswer => ({
  ...sequence,
  tracks: sequence.tracks.map((track) => ({
    ...track,
    boxes: [
      {
        medium: 'photo',
        instant: null,
        box: { bbox_x: 0.1, bbox_y: 0.1, bbox_width: 0.2, bbox_height: 0.2 },
        origin,
        suggestion: false,
      },
    ],
  })),
});

describe('carriesUnsavedWork says whether PACHA recovered work (UC-02 E2)', () => {
  it.each([
    ['an empty sequence', sequenceOf([]), null, false],
    ['a value without a saved answer', sequenceOf([VALUE]), null, true],
    ['the value that she saved', sequenceOf([VALUE], NOTHING_KEPT, [SPAN]), savedOf(), false],
    [
      'the saved value accepted from a model, since the value is the same',
      sequenceOf([{ ...VALUE, origin: 'AcceptedProposal', model: 'm' }]),
      savedOf(),
      false,
    ],
    ['another value', sequenceOf([{ ...VALUE, value: 'other' }]), savedOf(), true],
    ['another field', sequenceOf([{ ...VALUE, field: 'sex' }]), savedOf(), true],
    ['a new doubt', sequenceOf([{ ...VALUE, doubt: 'far' }]), savedOf(), true],
    [
      'another stretch of behaviour',
      sequenceOf([VALUE], NOTHING_KEPT, [{ ...SPAN, end: 'PT3S' }]),
      savedOf(),
      true,
    ],
    [
      'a comment that she did not save',
      sequenceOf([], { ...NOTHING_KEPT, comment: 'a' }),
      null,
      true,
    ],
    [
      'the comment that she saved',
      sequenceOf([], { ...NOTHING_KEPT, comment: 'a' }),
      savedOf({ comment: 'a' }),
      false,
    ],
    [
      'the camera setup mark, which no saved answer keeps',
      sequenceOf([], { ...NOTHING_KEPT, marked_camera_setup: true }),
      savedOf(),
      true,
    ],
    [
      'a raised count that she did not save',
      sequenceOf([], { ...NOTHING_KEPT, raised_counts: [{ species: TAPIR, count: 5 }] }),
      savedOf(),
      true,
    ],
    [
      'the raised count that she saved',
      sequenceOf([], { ...NOTHING_KEPT, raised_counts: [{ species: TAPIR, count: 5 }] }),
      savedOf({ raised_counts: [{ species: TAPIR, count: 5 }] }),
      false,
    ],
    ['kept work with nothing marked', sequenceOf([], NOTHING_KEPT), null, false],
    [
      '«No se ve» that became a doubt',
      sequenceOf([{ ...VALUE, kind: 'unknown', value: null }]),
      savedOf({
        track_answers: [
          {
            track: FIRST.track,
            field_answers: [{ ...VALUE, kind: 'not visible', value: null }],
            behaviour_spans: [],
          },
        ],
      }),
      true,
    ],
    [
      'a box of hers on a sequence that she never saved',
      boxedBy('PlacedByPerson', sequenceOf([], NOTHING_KEPT)),
      null,
      true,
    ],
    [
      'a box of the detector alone',
      boxedBy('ProposedByDetector', sequenceOf([], NOTHING_KEPT)),
      null,
      false,
    ],
    ['a box without kept work', boxedBy('PlacedByPerson', sequenceOf([])), null, false],
    [
      'the boxes of a sequence that she saved',
      boxedBy('PlacedByPerson', sequenceOf([VALUE], NOTHING_KEPT)),
      savedOf(),
      false,
    ],
  ])('for %s', (_, sequence, saved, expected) => {
    expect(carriesUnsavedWork(sequence, saved)).toBe(expected);
  });
});

describe('withOpeningMarks holds the marks that the sequence opened with (UC-02 V11.2)', () => {
  const later = sequenceOf([]).tracks;
  const added = { ...FIRST, track: 'added', field_answers: [VALUE] };

  it('puts her kept answers and stretches back, and leaves a later track as it came', () => {
    const opened = sequenceOf([VALUE], NOTHING_KEPT, [SPAN]);

    const tracks = withOpeningMarks([...later, added], opened);

    expect(tracks).toEqual([...opened.tracks, added]);
  });

  it('takes the later read where PACHA kept no work', () => {
    expect(withOpeningMarks(later, sequenceOf([VALUE]))).toEqual(later);
  });
});
