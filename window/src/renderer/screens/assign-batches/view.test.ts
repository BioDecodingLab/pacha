import { describe, expect, it } from 'vitest';

import { pairKey, namingsOf, needGroups, wholeDays } from './view.ts';

describe('the days of the notice (UC-07 E9)', () => {
  it.each([
    ['1', 1],
    ['14', 14],
  ])('reads %s as whole days', (text, days) => {
    expect(wholeDays(text)).toBe(days);
  });

  it.each(['0', '', '-1', '1.5', 'dos', ' 3'])('refuses «%s»', (text) => {
    expect(wholeDays(text)).toBeUndefined();
  });
});

describe('the namings of the act (UC-07 main.3)', () => {
  it('leaves out a batch with nobody named and sends no limit that she did not type', () => {
    const namings = namingsOf({ a: ['p', 'q'], b: [] }, { [pairKey('a', 'q')]: '2' });

    expect(namings).toEqual([
      {
        batch: 'a',
        people: [
          { person: 'p', time_limit: null },
          { person: 'q', time_limit: 'P2D' },
        ],
      },
    ]);
  });
});

describe('the needs of the doubtful fields (UC-07 V3.2)', () => {
  it('groups them from the fewest agreeing answers to the most and leaves out none needed', () => {
    const needs = [2, 0, 1, 2].map((answers, index) => ({
      sequence_field: String(index),
      agreeing_answers_needed: answers,
    }));

    expect(needGroups(needs)).toEqual([
      { answers: 1, fields: 1 },
      { answers: 2, fields: 2 },
    ]);
  });
});
