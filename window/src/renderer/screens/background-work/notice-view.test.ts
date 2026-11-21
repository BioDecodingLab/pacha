import { describe, expect, it } from 'vitest';

import { aNotice, NOTICES, NOW } from './fixtures.ts';
import { dayLabel, groupByDay } from './notice-view.ts';

describe('the days of the notices', () => {
  it('names today, yesterday and an older day in words', () => {
    expect(dayLabel(new Date(2026, 10, 16, 0, 1), NOW)).toBe('Hoy');
    expect(dayLabel(new Date(2026, 10, 15, 23, 59), NOW)).toBe('Ayer');
    expect(dayLabel(new Date(2026, 10, 14, 12, 0), NOW)).toBe('14 de noviembre de 2026');
  });

  it('groups the notices under «Hoy» and «Ayer» in the core’s order', () => {
    const days = groupByDay(NOTICES, NOW);

    expect(days.map((day) => [day.label, day.notices.length])).toEqual([
      ['Hoy', 2],
      ['Ayer', 1],
    ]);
  });

  it('keeps a notice without its time under the day before it', () => {
    const undated = {
      ...aNotice('00000000-0000-4000-8000-000000000109', 'Sin hora', NOW),
      raised_at: null,
    };

    const first = groupByDay([undated], NOW);
    const after = groupByDay([...NOTICES, undated], NOW);

    expect(first.map((day) => day.label)).toEqual(['Hoy']);
    expect(after.at(-1)?.notices).toHaveLength(2);
  });
});
