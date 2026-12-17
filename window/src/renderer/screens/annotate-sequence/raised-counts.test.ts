import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { type AnswerDraft, type SpeciesGroup } from './answer-draft.ts';
import { FIELD_IDS, FIELDS, SPECIES_CHOICES, TRACKS, required } from './fixtures.ts';
import {
  countOfSpecies,
  keepRaised,
  NO_RAISED,
  raisedCountsOf,
  raisedOfSavedAnswers,
  raiseCount,
} from './raised-counts.ts';

const TAPIR = 'species-tapir';
const BEAR = 'species-bear';

function group(species: string, tracks: number): SpeciesGroup {
  return {
    species,
    notVisible: false,
    doubt: false,
    tracks: TRACKS.slice(0, tracks).map((one) => required(one)),
  };
}

describe('the count that she raises above the tracks of a species (UC-02 E5)', () => {
  it('keeps a count above the tracks and leaves the others untouched', () => {
    const raised = raiseCount({ [BEAR]: 9 }, TAPIR, 3, 7);

    expect(raised).toEqual({ [BEAR]: 9, [TAPIR]: 7 });
  });

  it.each([3, 2, 0, -4, Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY])(
    'takes the raise away for the count %d, which does not pass 3 tracks',
    (count) => {
      expect(raiseCount({ [TAPIR]: 7 }, TAPIR, 3, count)).toEqual({});
    },
  );

  it('cuts a fraction to its whole part before it compares with the tracks', () => {
    expect(raiseCount(NO_RAISED, TAPIR, 3, 3.9)).toEqual({});
    expect(raiseCount(NO_RAISED, TAPIR, 3, 4.9)).toEqual({ [TAPIR]: 4 });
  });

  it('never changes the counts it receives', () => {
    const raised = Object.freeze({ [TAPIR]: 5 });

    raiseCount(raised, TAPIR, 3, 8);

    expect(raised).toEqual({ [TAPIR]: 5 });
  });

  it('gives the raised count while it passes the tracks and the tracks otherwise', () => {
    expect(countOfSpecies({ [TAPIR]: 7 }, TAPIR, 3)).toBe(7);
    expect(countOfSpecies({ [TAPIR]: 3 }, TAPIR, 3)).toBe(3);
    expect(countOfSpecies({ [TAPIR]: 7 }, BEAR, 2)).toBe(2);
    // A count below the tracks, such as one that the tracks overtook, never shows.
    expect(countOfSpecies({ [TAPIR]: 2 }, TAPIR, 3)).toBe(3);
  });

  it('keeps only the counts that still pass the tracks of a species that an animal holds', () => {
    const raised = { [TAPIR]: 7, [BEAR]: 2, gone: 9 };

    expect(keepRaised(raised, [group(TAPIR, 3), group(BEAR, 2)])).toEqual({ [TAPIR]: 7 });
  });

  it('lists the raised counts by species', () => {
    const raised = { [TAPIR]: 7, [BEAR]: 4 };

    expect(raisedCountsOf(raised, [group(TAPIR, 3), group(BEAR, 1)])).toEqual([
      { species: BEAR, count: 4 },
      { species: TAPIR, count: 7 },
    ]);
  });

  it('never gives a count below the tracks, whatever she raises', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 50 }),
        fc.integer({ min: -20, max: 200 }),
        (tracks, count) => {
          const raised = raiseCount(NO_RAISED, TAPIR, tracks, count);

          expect(countOfSpecies(raised, TAPIR, tracks)).toBeGreaterThanOrEqual(tracks);
        },
      ),
    );
  });
});

describe('the counts that her saved answer holds (UC-02 E5)', () => {
  const [FIRST, SECOND, THIRD] = TRACKS.map((track) => track.track);
  const TAPIR_VALUE = required(SPECIES_CHOICES[0]).value;

  function saved(counts: readonly [number, number, number]): AnswerDraft {
    return Object.fromEntries(
      [FIRST, SECOND, THIRD].map((track, index) => [
        track,
        {
          [FIELD_IDS.species]: { kind: 'values', values: [TAPIR_VALUE] },
          [FIELD_IDS.count]: { kind: 'number', value: counts[index] ?? 0 },
        },
      ]),
    ) as AnswerDraft;
  }

  // The highest count sits on each animal in turn, so a rule that skips one animal, reads one
  // alone or adds the counts reads another number in at least one case.
  it.each<readonly [string, readonly [number, number, number]]>([
    ['first', [7, 5, 6]],
    ['middle', [5, 7, 6]],
    ['last', [5, 6, 7]],
  ])(
    'reads a count above the tracks as a raise, the highest of the animals, held by the %s',
    (_position, counts) => {
      expect(raisedOfSavedAnswers(saved(counts), TRACKS, FIELDS)).toEqual({ [TAPIR_VALUE]: 7 });
    },
  );

  it('reads a count that does not pass the tracks as no raise', () => {
    expect(raisedOfSavedAnswers(saved([3, 3, 3]), TRACKS, FIELDS)).toEqual({});
  });

  it('reads no raise from an answer without a count or without a species', () => {
    const withoutCount = FIELDS.filter((field) => field.field !== FIELD_IDS.count);

    expect(raisedOfSavedAnswers({}, TRACKS, FIELDS)).toEqual({});
    expect(raisedOfSavedAnswers(saved([9, 9, 9]), TRACKS, withoutCount)).toEqual({});
    expect(raisedOfSavedAnswers(saved([9, 9, 9]), TRACKS, FIELDS.slice(2))).toEqual({});
  });

  it('reads no raise for animals that hold a count but no species', () => {
    const noSpecies: AnswerDraft = Object.fromEntries(
      TRACKS.map((track) => [track.track, { [FIELD_IDS.count]: { kind: 'number', value: 9 } }]),
    );

    expect(raisedOfSavedAnswers(noSpecies, TRACKS, FIELDS)).toEqual({});
  });
});
