import { describe, expect, it } from 'vitest';

import { changeOf } from './ChangeDialog.tsx';
import { assignmentOf, batchOf, figuresOf, FOLLOWED } from './follow-fixtures.ts';
import {
  actsOf,
  dayRange,
  daysOf,
  filterRows,
  halves,
  NO_ROW_FILTERS,
  pageOf,
  partnersOf,
  type BatchRow,
  exceedsDays,
  lateAnswerOf,
} from './follow-view.ts';
import { EMPTY_DRAFT } from './partition-view.ts';
import { draftOfKind, groupLine } from './review-view.ts';

const rowOf = (summary: ReturnType<typeof batchOf>): BatchRow => ({
  summary,
  figures: figuresOf(summary),
  assignments: [],
});

const rows: readonly BatchRow[] = FOLLOWED.map(rowOf);

describe('the words of a period', () => {
  it.each([
    ['2025-05-01', '2025-05-31', '1–31 may 2025'],
    ['2025-05-03', '2025-05-03', '3 may 2025'],
    ['2025-05-28', '2025-06-02', '28 may – 2 jun 2025'],
    ['2025-12-30', '2026-01-02', '30 dic 2025 – 2 ene 2026'],
  ])('words %s to %s as «%s»', (start, end, words) => {
    expect(dayRange({ start, end })).toBe(words);
  });

  it('counts the whole days of a wait, none below a day', () => {
    expect([daysOf('P4DT3H'), daysOf('PT20H')]).toEqual([4, 0]);
  });

  it('counts the years of a wait as the core writes them', () => {
    expect([daysOf('P1Y35DT2H'), daysOf('P2Y')]).toEqual([400, 730]);
  });
});

describe('the pages and filters of the list', () => {
  it('keeps the page asked for inside the pages that exist', () => {
    const items = Array.from({ length: 23 }, (_, index) => index);

    expect(pageOf(items, 9)).toMatchObject({ page: 3, pages: 3, rows: [20, 21, 22] });
    expect(pageOf(items, 0).page).toBe(1);
    expect(pageOf([], 1)).toMatchObject({ page: 1, pages: 1, rows: [] });
  });

  it('keeps the rows that pass every filter at once', () => {
    const holder = FOLLOWED[0]?.holders[1] ?? '';
    const found = filterRows(
      rows,
      { ...NO_ROW_FILTERS, holders: [holder], difficulties: ['Fácil'] },
      new Map(),
    );

    expect(found.map((row) => row.summary.code)).toEqual(['MON25-1002-0001']);
  });

  it.each([
    ['survey', { surveys: ['another survey'] }],
    ['difficulty', { difficulties: ['Difícil' as const] }],
  ])('leaves out the rows of another %s', (_, chosen) => {
    expect(filterRows(rows, { ...NO_ROW_FILTERS, ...chosen }, new Map())).toEqual([]);
  });

  it('describes no split of a single sequence', () => {
    const lines = [{ sequence: 'only' }] as never;

    expect(changeOf('Split', batchOf(3), undefined, lines, new Set(), '')).toBeUndefined();
  });

  it('searches the cameras too', () => {
    const cameras = new Map([[FOLLOWED[0]?.cameras[0] ?? '', 'RIV03']]);

    expect(filterRows(rows, { ...NO_ROW_FILTERS, search: 'riv03' }, cameras)).toHaveLength(
      rows.length,
    );
  });
});

describe('the rules of the acts', () => {
  it('offers only the discard on a complete batch, and no delete once a field is Final', () => {
    const answered = batchOf(1, { progress: [{ field: 'f', asked: 4, final: 1 }] });

    const complete = rowOf(FOLLOWED[5] ?? answered);
    expect(actsOf(complete, new Map()).map((choice) => choice.act)).toEqual(['discard']);
    expect(actsOf(rowOf(answered), new Map()).find((c) => c.act === 'delete')?.blocked).toBe(
      'Tiene respuestas: para quitarlo, cancélalo',
    );
  });

  it('merges only with an open batch of the same kind, fields and blindness that is free', () => {
    const source = batchOf(3);
    const others = [
      batchOf(4),
      batchOf(5, { kind: 'Review' }),
      batchOf(6, { holders: ['h'] }),
      batchOf(7, { fields: ['other'] }),
      batchOf(8, { carries_proposals: false }),
      batchOf(9, { share_complete: 0.5 }),
      batchOf(10, { state: 'Complete' }),
    ];
    const answeredOne = {
      ...rowOf(batchOf(11)),
      assignments: [assignmentOf(batchOf(11), { progress: { answered: 1, total: 4 } })],
    };
    const listed = [...[source, ...others].map(rowOf), answeredOne];

    expect(partnersOf(listed, source).map((other) => other.code)).toEqual([batchOf(4).code]);
  });

  it('cuts the camera order in two, the first part larger when the count is odd', () => {
    expect(halves(['a', 'b', 'c'])).toEqual([['a', 'b'], ['c']]);
  });
});

describe('the sentence of a review partition', () => {
  it('keeps only the survey when she turns to the other kind', () => {
    const before = {
      ...EMPTY_DRAFT,
      survey: 'a',
      choice: 'Stations' as const,
      stations: ['s'],
      fields: ['f'],
      size: '40',
      // The core refuses these filters on a review request, and the reason on an annotation one.
      filters: { ...EMPTY_DRAFT.filters, difficulty: 0.5 },
      reasons: ['flag' as const],
    };

    expect(draftOfKind(before, 'Review', 30)).toEqual({
      ...EMPTY_DRAFT,
      survey: 'a',
      kind: 'Review',
      criterion: 'BySpeciesGroup',
      size: '30',
    });
  });

  it('sums the doubts of each group and skips the batches without one', () => {
    const doubts = [{ sequence: 's', field: 'f', reason: 'flag' as const }];
    const batch = (species_group: string | null) => ({
      ...batchOf(1),
      key: 'k',
      blind: false,
      sequences: [],
      doubtful_fields: doubts,
      species_group,
    });

    expect(groupLine([batch('Aves'), batch('Aves'), batch(null)])).toBe('Aves 2');
  });
});

describe('the age that the reminder of doubtful fields tells (UC-06 V5.1)', () => {
  it.each([
    ['P3D', false],
    ['P3DT0H0M0S', false],
    ['P3DT1H', true],
    ['P3DT0.5S', true],
    ['P4D', true],
    ['P2DT23H', false],
    ['P1Y', true],
  ])('says whether %s passes 3 days', (duration, passes) => {
    expect(exceedsDays(duration, 3)).toBe(passes);
  });
});

describe('what the assignments say about a late answer (UC-06 V8.1)', () => {
  const answered = (over: Parameters<typeof assignmentOf>[1]) =>
    assignmentOf(batchOf(1), { last_answer_on: '2025-06-01', ...over });

  it.each([
    ['an answer within the notice', [answered({})], 'recent'],
    ['an answer older than the notice', [answered({ past_notice: true })], 'none'],
    ['no answer yet', [assignmentOf(batchOf(1))], 'none'],
    ['an answer of an assignment that is over', [answered({ state: 'Handed back' })], 'unsure'],
  ] as const)('reads %s', (_case, assignments, late) => {
    expect(lateAnswerOf(assignments)).toBe(late);
  });
});
