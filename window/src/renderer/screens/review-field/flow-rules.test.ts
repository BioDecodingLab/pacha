import { describe, expect, it } from 'vitest';

import { outcomeOf, UNKNOWN_STANDING } from './fixtures.ts';
import { reopenedLines, savedNotes } from './flow-rules.ts';
import { FLOW_TEXTS } from './flow-texts.ts';
import type { FieldOutcome, Names } from './review-view.ts';
import { boxShown, editsOf, type HerBox, mayChange } from './use-review-boxes.ts';

const NAMES: Names = { field: 'Etapa de vida', labelOf: () => 'adulto' };

const answer = outcomeOf('x').answer;

function outcome(extra: Partial<FieldOutcome>): FieldOutcome {
  return outcomeOf('x', extra);
}

describe('savedNotes', () => {
  it('says that a field is Final as unknown only when the unknown leads', () => {
    const unknown = { ...answer, kind: 'unknown' as const, rank: null };

    const led = savedNotes(
      outcome({ answer: unknown, state: 'Final', standing: UNKNOWN_STANDING }),
    );
    // A field drawn for the random check stays Final with its species, the unknown behind it.
    const behind = { ...UNKNOWN_STANDING, options: UNKNOWN_STANDING.options.toReversed() };
    const kept = savedNotes(outcome({ answer: unknown, state: 'Final', standing: behind }));

    expect(led).toEqual([FLOW_TEXTS.unknownCounts, FLOW_TEXTS.unknownFinal]);
    expect(kept).toEqual([FLOW_TEXTS.unknownCounts]);
  });

  it.each([
    ['unknown', null, [FLOW_TEXTS.unknownCounts]],
    ['value', 'order', [FLOW_TEXTS.coarserCounts('orden')]],
  ] as const)(
    'leaves what follows an answer of the kind %s to the note of a reopened field',
    (kind, rank, lines) => {
      const reopened = outcome({
        answer: { ...answer, kind, rank },
        was_final_when_answered: true,
        waits_for_another_expert: true,
      });

      expect(savedNotes(reopened)).toEqual(lines);
    },
  );

  it.each([
    ['unknown', null, 'Open', true, FLOW_TEXTS.onlyExpert],
    ['unknown', null, 'Open', false, FLOW_TEXTS.unknownOpen],
    ['value', 'family', 'Open', false, FLOW_TEXTS.coarserOpen],
    ['value', 'family', 'Open', true, FLOW_TEXTS.onlyExpert],
  ] as const)('says what follows a %s at rank %s', (kind, rank, state, waits, last) => {
    const notes = savedNotes(
      outcome({
        answer: { ...answer, kind, rank },
        state,
        waits_for_another_expert: waits,
      }),
    );

    expect(notes.at(-1)).toBe(last);
  });

  it('says only the rank of a coarser answer that made the field Final', () => {
    const notes = savedNotes(outcome({ answer: { ...answer, rank: 'order' }, state: 'Final' }));

    expect(notes).toEqual([FLOW_TEXTS.coarserCounts('orden')]);
  });

  it.each(['species', null] as const)('adds nothing to an answer of rank %s', (rank) => {
    expect(savedNotes(outcome({ answer: { ...answer, rank } }))).toEqual([]);
  });
});

describe('reopenedLines', () => {
  it('writes the lead of the value ahead and who hears of it when she is alone', () => {
    const lines = reopenedLines(
      outcome({
        was_final_when_answered: true,
        waits_for_another_expert: true,
        standing: {
          agreeing_people: 3,
          retirement_threshold: 2_940_000,
          options: [
            { value: 'a', points: 4_160_000, agreeing_people: 3 },
            { value: 'b', points: 3_480_000, agreeing_people: 1 },
          ],
        },
      }),
      'Etapa de vida',
      NAMES,
    );

    expect(lines).toEqual([
      FLOW_TEXTS.reopened('Etapa de vida'),
      FLOW_TEXTS.reopenedLead('adulto', '0,68', '4,16 contra 3,48', '2,94'),
      FLOW_TEXTS.reopenedAlone,
    ]);
  });

  it('names no lead when the value still leads by as much as the rule asks', () => {
    const lines = reopenedLines(
      outcome({
        was_final_when_answered: true,
        standing: {
          agreeing_people: 3,
          retirement_threshold: 2_940_000,
          options: [{ value: 'a', points: 2_940_000, agreeing_people: 3 }],
        },
      }),
      'Especie',
      NAMES,
    );

    expect(lines).toEqual([
      FLOW_TEXTS.reopened('Especie'),
      FLOW_TEXTS.reopenedPlain,
      FLOW_TEXTS.reopenedTold,
    ]);
  });

  it.each([
    [false, 'Open'],
    [true, 'Final'],
  ] as const)('says nothing when the field was Final %s and is %s', (was, state) => {
    expect(
      reopenedLines(outcome({ was_final_when_answered: was, state }), 'Especie', NAMES),
    ).toBeUndefined();
  });
});

describe('her boxes', () => {
  const box = { bbox_x: 0.1, bbox_y: 0.1, bbox_width: 0.2, bbox_height: 0.2 };
  const her: HerBox = { key: 'new:1', medium: 'm', box, kind: 'vehicle' };

  it.each([
    ['animal', 'animal', true],
    ['new:1', null, true],
    ['another', 'animal', false],
    ['another', null, false],
  ] as const)('may change the box of %s when her animal is %s: %s', (key, animal, may) => {
    expect(mayChange(key, animal)).toBe(may);
  });

  it('shows the box that a person placed over the detector’s and the filled one', () => {
    const saved = (x: number, origin: 'PlacedByPerson' | 'ProposedByDetector' | 'FilledByPacha') =>
      ({ media: 'm', ...box, bbox_x: x, origin }) as const;
    const tracks = [
      {
        track: 't',
        number: 1,
        kind: 'animal' as const,
        boxes: [
          saved(0.5, 'PlacedByPerson'),
          saved(0.6, 'FilledByPacha'),
          saved(0.7, 'ProposedByDetector'),
        ],
      },
    ];

    expect(boxShown(tracks, [], 't', 'm', false)?.bbox_x).toBe(0.5);
    expect(boxShown(tracks, [], 't', 'm', true)?.bbox_x).toBe(0.7);
    expect(boxShown(tracks, [{ ...her, key: 't' }], 't', 'm', true)).toEqual(box);
    expect(boxShown(tracks, [], 't', 'other', false)).toBeUndefined();
  });

  it('writes one edit for each track and kind', () => {
    const edits = editsOf([
      { ...her, key: 't', kind: 'animal' },
      { ...her, key: 't', kind: 'animal', medium: 'n' },
      her,
      { ...her, key: 'new:2', kind: 'person' },
    ]);

    expect(edits.map((edit) => [edit.track, edit.kind, edit.boxes.length])).toEqual([
      ['t', 'animal', 2],
      [null, 'vehicle', 1],
      [null, 'person', 1],
    ]);
  });
});
