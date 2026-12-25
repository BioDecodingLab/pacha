import { describe, expect, it } from 'vitest';

import { PEOPLE } from '../assign-batches/texts.ts';
import { HISTORY, ROW } from './texts.ts';
import { rowOf } from './fixtures.ts';
import {
  EVERY_ASSIGNMENT,
  historyLines,
  isFiltered,
  longestSilent,
  matchesSearch,
  monthChoices,
  noticeAfter,
  periodOf,
  progressWords,
  reportDay,
  reportLines,
  shortDay,
  silentSince,
  timeLeft,
} from './view.ts';

const TODAY = new Date(2025, 0, 15);
const same = (name: string): string => name;

describe('periodOf', () => {
  it.each([
    ['2024-02', '2024-02-29'],
    ['2025-02', '2025-02-28'],
    ['2025-04', '2025-04-30'],
    ['2025-12', '2025-12-31'],
  ])('ends %s on its last day', (month, end) => {
    expect(periodOf(month)).toEqual({ start: `${month}-01`, end });
  });
});

describe('isFiltered', () => {
  it.each([{ batch: 'b' }, { person: 'p' }, { state: 'Issued' as const }, { month: '2025-01' }])(
    'counts %o as a filter',
    (set) => {
      expect(isFiltered({ ...EVERY_ASSIGNMENT, ...set })).toBe(true);
    },
  );

  it('counts no filter for another reading', () => {
    expect(isFiltered({ ...EVERY_ASSIGNMENT, readBy: 'Person' })).toBe(false);
  });
});

describe('monthChoices', () => {
  it('lists every month back to the oldest issue, naming the year of another year', () => {
    const choices = monthChoices(TODAY, '2023-11-30');

    expect(choices).toHaveLength(15);
    expect(choices[0]).toEqual({ value: '2025-01', label: 'enero' });
    expect(choices[1]).toEqual({ value: '2024-12', label: 'diciembre de 2024' });
    expect(choices[14]?.value).toBe('2023-11');
  });

  it.each([undefined, '2025-03-01'])('offers the current month for an oldest issue %s', (since) => {
    expect(monthChoices(TODAY, since)).toEqual([{ value: '2025-01', label: 'enero' }]);
  });
});

describe('days', () => {
  it('say the year only when it is another one', () => {
    expect(shortDay('2025-01-03', TODAY)).toBe('3 ene');
    expect(shortDay('2024-10-03', TODAY)).toBe('3 oct 2024');
  });

  it('call today «hoy»', () => {
    expect(reportDay('2025-01-15', TODAY)).toBe('hoy');
    expect(reportDay('2025-01-14', TODAY)).toBe('14 ene');
  });
});

describe('timeLeft', () => {
  it.each([
    ['P4D', 'le quedan 4 días'],
    ['P3DT12H', 'le quedan 4 días'],
    ['PT30M', 'le queda 1 día'],
    ['P1D', 'le queda 1 día'],
    ['P1Y', 'le quedan 365 días'],
  ])('words %s with its second line', (duration, words) => {
    expect(timeLeft(duration)).toEqual({ words, note: ROW.timeLimit });
  });

  it('gives no second line once the limit ran out', () => {
    expect(timeLeft('PT0S')).toEqual({ words: 'se acabó su plazo', note: null });
  });
});

describe('progressWords', () => {
  it('names one thing in the singular', () => {
    expect(progressWords('review', { answered: 0, total: 1 })).toBe('0 de 1 duda');
  });
});

describe('the silence', () => {
  it('starts at the last answer, or at the issue without one', () => {
    expect(silentSince(rowOf(1, { last_answer_on: null }))).toBe('2025-10-03');
    expect(silentSince(rowOf(1))).toBe('2025-10-20');
  });

  it('picks the past-notice assignment that fell silent first', () => {
    const newer = rowOf(1, { past_notice: true, last_answer_on: '2025-10-10' });
    const older = rowOf(2, { past_notice: true, last_answer_on: null, issued_on: '2025-10-01' });
    const quiet = rowOf(3, { past_notice: false, last_answer_on: '2025-09-01' });

    expect(longestSilent([newer, older, quiet])).toBe(older);
    expect(longestSilent([quiet])).toBeUndefined();
  });
});

describe('matchesSearch', () => {
  it.each(['alba', ' 3C9E ', ''])('keeps the row for «%s»', (search) => {
    expect(matchesSearch(rowOf(1), search)).toBe(true);
  });

  it('drops a row whose person and batch lack the text', () => {
    expect(matchesSearch(rowOf(1), 'hugo')).toBe(false);
  });
});

const HISTORY_B = {
  batch: 'RIO26-0518-3c9e',
  hand_backs: [],
  people_replaced: ['Noa Vidal'],
  escalations: [
    {
      assigned_by: 'Irene Soto',
      holder: 'Sara Lim',
      escalated_on: '2025-10-27',
      progress: { answered: 1, total: 1 },
    },
  ],
};

describe('historyLines', () => {
  it('words the replaced people and the escalations', () => {
    expect(historyLines(HISTORY_B, same, TODAY).map((line) => line.text)).toEqual([
      HISTORY.replaced('Noa Vidal'),
      'Irene Soto escaló campos a Sara Lim el 27 oct · 1 de 1 campo',
    ]);
  });
});

describe('a hand-back that PACHA made', () => {
  it('says that her time ran out (D-511)', () => {
    const history = {
      ...HISTORY_B,
      people_replaced: [],
      escalations: [],
      hand_backs: [
        {
          person: 'Noa Vidal',
          handed_back_on: '2025-01-03',
          reason: 'her time ran out' as const,
          note: null,
        },
      ],
    };

    expect(historyLines(history, same, TODAY)[0]?.text).toBe(
      'Noa Vidal devolvió este lote el 3 ene · Motivo: se acabó su plazo',
    );
  });
});

describe('reportLines', () => {
  it('puts the history of a batch under its last row only', () => {
    const lines = reportLines([rowOf(1), rowOf(2)], [HISTORY_B], same, TODAY);

    expect(lines.map((line) => line.history.length)).toEqual([0, 2]);
  });

  it('lists a batch with history and no row after the rows, and none without history', () => {
    const other = { ...HISTORY_B, batch: 'RIO1' };
    const empty = { batch: 'RIO2', hand_backs: [], people_replaced: [], escalations: [] };

    const lines = reportLines([rowOf(1)], [other, empty], same, TODAY);

    expect(lines.map((line) => line.kind)).toEqual(['assignment', 'history']);
    expect(lines[1]?.history[0]?.text).toBe('En RIO1: Reemplazaron a Noa Vidal en este lote');
  });

  it('gives no line when no assignment matches', () => {
    expect(reportLines([], [HISTORY_B], same, TODAY)).toEqual([]);
  });
});

describe('noticeAfter', () => {
  it('says that a discard leaves the assignment Complete', () => {
    expect(noticeAfter('discard')).toBe(PEOPLE.discardRecorded);
    expect(noticeAfter('cancel')).toBe(PEOPLE.recorded);
    expect(noticeAfter('replace')).toBe(PEOPLE.recorded);
  });
});
