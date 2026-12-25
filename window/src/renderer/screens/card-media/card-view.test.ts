import { describe, expect, it } from 'vitest';

import { CARD_SEQUENCES, MEDIA, mediumOf, SEQUENCES } from './fixtures.ts';
import { dayGroups, datesOutsidePeriod, periodLabel } from './card-view.ts';
import { clipLength } from './MediaTile.tsx';

describe('dayGroups', () => {
  it('orders the days and the media by the camera time, the media without one last', () => {
    const groups = dayGroups([
      { sequence: SEQUENCES[1], media: [mediumOf('late', null), ...(MEDIA[SEQUENCES[1]] ?? [])] },
      { sequence: SEQUENCES[0], media: MEDIA[SEQUENCES[0]] ?? [] },
    ]);

    expect(groups.map((group) => group.day)).toEqual(['2025-09-20', '2025-09-23', '']);
    expect(groups.flatMap((group) => group.media.map((each) => each.medium.medium))).toEqual([
      'm-1',
      'm-2',
      'm-3',
      'm-4',
      'late',
    ]);
  });
});

describe('datesOutsidePeriod', () => {
  // The sequences run from 20 to 23 September.
  it.each([
    ['2025-09-20T23:00:00-05:00', '2025-09-23T01:00:00-05:00', false],
    ['2025-09-21T00:00:00-05:00', '2025-10-04T00:00:00-05:00', true],
    ['2025-05-13T00:00:00-05:00', '2025-09-22T23:00:00-05:00', true],
    ['2025-05-13T00:00:00-05:00', null, false],
  ])('judges by day a deployment from %s to %s', (start, end, outside) => {
    expect(datesOutsidePeriod(CARD_SEQUENCES, { start, end })).toBe(outside);
  });
});

describe('periodLabel', () => {
  it('says since when a deployment that has not ended runs', () => {
    expect(periodLabel({ start: '2025-05-13T10:00:00-05:00', end: null })).toBe(
      'desde el 13 may 2025',
    );
  });
});

describe('clipLength', () => {
  it.each([
    ['PT15S', '0:15'],
    ['PT2M5S', '2:05'],
    [null, ''],
  ])('writes %s as %s', (duration, written) => {
    expect(clipLength(duration)).toBe(written);
  });
});
