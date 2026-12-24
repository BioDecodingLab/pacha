/** The pure rules of the partition screen (UC-06). */

import { describe, expect, it } from 'vitest';

import { BATCHES, DRAFT, must, PROPOSAL, STATION_3, STATION_4 } from './fixtures.ts';
import {
  difficultyOf,
  difficultyWords,
  EMPTY_DRAFT,
  hasLapsed,
  leftOutLines,
  minutesOf,
  proposalChange,
  sentencePeriod,
  lockTimeLeft,
  mayExchange,
  mayMerge,
  moveCrosses,
  NO_FILTERS,
  periodLabel,
  type ProposedBatch,
  requestOf,
  sameBatches,
  ScopeChoice,
  scopeOf,
  sequencesInScope,
  sizeProblem,
  targetsFor,
  toggled,
} from './partition-view.ts';
import { TABLE } from './texts.ts';

const WHOLE = { ...EMPTY_DRAFT, survey: 's', size: '40', fields: ['b', 'a'] };

const batch = (index: number): ProposedBatch => must(BATCHES[index]);

describe('the request of the sentence', () => {
  it('takes the whole survey with its fields in order and no filters', () => {
    const request = requestOf(WHOLE);

    expect(request?.scope).toMatchObject({ level: 'Survey', survey: 's', kind: 'Annotation' });
    expect(request).toMatchObject({ fields: ['a', 'b'], batch_size: 40, filters: null });
  });

  it.each([
    ['no survey', { survey: undefined }],
    ['no field', { fields: [] }],
    ['no size', { size: '' }],
    ['one day of the period', { from: '2025-05-01' }],
    ['stations not named', { choice: 'Stations' as const }],
    ['a set not named', { choice: 'PrioritisedSet' as const }],
  ])('is not whole with %s', (_, change) => {
    expect(requestOf({ ...WHOLE, ...change })).toBeUndefined();
  });

  it('keeps the stations of a station level, sorted, and the period and filters', () => {
    const request = requestOf({
      ...WHOLE,
      choice: 'Stations',
      stations: ['z', 'y'],
      from: '2025-05-01',
      to: '2025-06-30',
      filters: { ...NO_FILTERS, day_or_night: 'Night' },
    });

    expect(request?.scope.stations).toEqual(['y', 'z']);
    expect(request?.period).toEqual({ start: '2025-05-01', end: '2025-06-30' });
    expect(request?.filters?.day_or_night).toBe('Night');
  });

  it('names the set, no survey and no criterion of hers for a prioritised set', () => {
    const draft = { ...WHOLE, choice: 'PrioritisedSet', set: 'x', criterion: 'ByStation' } as const;

    const request = requestOf(draft);

    expect(request).toMatchObject({ scope: { prioritised_set: 'x', survey: null } });
    expect(request?.criterion).toBe('ByCard');
  });
});

describe('the batch size of E4', () => {
  it.each([
    ['1', 214],
    ['214', 214],
    ['500', undefined],
  ])('takes %s of %s', (size, scope) => {
    expect(sizeProblem(size, scope)).toBeUndefined();
  });

  it.each(['0', '215', '2.5', '-3', 'diez', ''])('refuses «%s» of 214 sequences', (size) => {
    expect(sizeProblem(size, 214)).toContain('entre 1 y 214');
  });
});

describe('the count of the sequences', () => {
  it('adds those that stay out to those that enter', () => {
    expect(sequencesInScope(PROPOSAL)).toBe(214);
  });

  it.each([
    ['ScopeHoldsNone', 'Sin secuencias en el alcance'],
    ['FiltersLeaveOut', 'Fuera por tus filtros'],
    ['MediumUnverifiedOrUnreadable', 'Sin verificar o ilegible'],
    ['EveryMediumInPapeleraOrErased', 'Con todos sus medios en la Papelera o borrados'],
    ['Withdrawn', 'Retiradas de la anotación'],
    ['HeldByOpenBatch', 'Ya en un lote abierto'],
    ['EveryFieldFinalOrWaitingForExperts', 'Todo lo que pides ya es Final o espera a las expertas'],
    ['RestrictedFieldKeptToCoordinators', 'Con un campo restringido solo para la coordinación'],
    ['OnCoordinatorsList', 'En la lista de la coordinación'],
  ] as const)('words the cause %s', (reason, label) => {
    const lines = leftOutLines({ ...PROPOSAL, left_out: [{ reason, count: 1 }] });

    expect(lines).toContainEqual({ label, count: 1 });
  });

  it('lists the causes in order, hiding the restricted ones while they count none', () => {
    const lines = leftOutLines(PROPOSAL);
    const restricted = leftOutLines({
      ...PROPOSAL,
      left_out: [{ reason: 'OnCoordinatorsList', count: 2 }],
    });

    expect(lines).toHaveLength(6);
    expect(lines.map((line) => line.count)).toEqual([56, 3, 0, 0, 0, 3]);
    expect(restricted.at(-1)).toEqual({ label: 'En la lista de la coordinación', count: 2 });
  });
});

describe('the words of a batch', () => {
  it.each([
    ['2025-05-01', '2025-05-28', 'may 2025'],
    ['2025-05-01', '2025-06-28', 'may – jun 2025'],
    ['2024-12-01', '2025-01-28', 'dic 2024 – ene 2025'],
  ])('words %s to %s', (start, end, words) => {
    expect(periodLabel({ start, end })).toBe(words);
  });

  it.each([
    [0, 'Fácil'],
    [0.333, 'Fácil'],
    [0.334, 'Media'],
    [0.667, 'Difícil'],
    [1, 'Difícil'],
  ])('classes a difficulty of %s as %s', (share, name) => {
    expect(difficultyOf(share).name).toBe(name);
  });

  it('says what makes a batch hard, the day or night first', () => {
    expect(difficultyWords(batch(0))).toBe('88 % de día');
    expect(difficultyWords(batch(1))).toBe('18 % de noche');
    expect(difficultyWords(batch(2))).toBe('91 % de noche · modelos inseguros');
  });
});

describe('what may move or merge (D-513)', () => {
  const sighted = batch(0);
  const blind = batch(2);
  const otherFields = { ...batch(1), fields: ['another'] };

  it('exchanges only batches with the same fields and the same blindness', () => {
    expect(mayExchange(sighted, batch(1))).toBe(true);
    expect(mayExchange(sighted, blind)).toBe(false);
    expect(mayExchange(sighted, otherFields)).toBe(false);
    expect(targetsFor(BATCHES, sighted).map((target) => target.key)).toEqual(['b2', 'b4']);
  });

  it('merges two or more that ask the same work, never one', () => {
    expect(mayMerge([sighted, batch(1)])).toBe(true);
    expect(mayMerge([sighted])).toBe(false);
    expect(mayMerge([sighted, blind])).toBe(false);
  });
});

describe('a move that crosses days', () => {
  const source = {
    ...batch(0),
    sequences: ['a', 'b'],
    period: { start: '2025-05-01', end: '2025-05-10' },
  };
  const target = {
    ...batch(1),
    sequences: ['c'],
    period: { start: '2025-05-10', end: '2025-05-20' },
  };
  const days = new Map([
    ['a', '2025-05-01'],
    ['b', '2025-05-10'],
    ['c', '2025-05-20'],
  ]);

  it('crosses when the receiving batch reaches into the days that stay', () => {
    // Moving the last day of the first batch leaves two blocks of consecutive days.
    expect(moveCrosses(source, target, new Set(['b']), days)).toBe(false);
    expect(moveCrosses(source, target, new Set(['a']), days)).toBe(true);
  });

  it('asks nothing when a day is unknown or the batches cross already', () => {
    const crossed = { ...target, period: { start: '2025-05-05', end: '2025-05-20' } };

    expect(moveCrosses(source, target, new Set(['a']), new Map())).toBe(false);
    expect(moveCrosses(source, crossed, new Set(['a']), days)).toBe(false);
  });
});

describe('marking sequences', () => {
  const order = ['a', 'b', 'c', 'd'];

  it('marks a run from the last click with the shift key, and unmarks it again', () => {
    const run = toggled(new Set(['a']), order, 'c', 'a');

    expect([...run]).toEqual(['a', 'b', 'c']);
    expect([...toggled(run, order, 'a', 'c')]).toEqual([]);
  });

  it('marks one without the shift key, or when the anchor is gone', () => {
    expect([...toggled(new Set(), order, 'b', undefined)]).toEqual(['b']);
    expect([...toggled(new Set(), order, 'b', 'gone')]).toEqual(['b']);
  });
});

describe('the time her lock still holds (D-904)', () => {
  it.each([
    [0, '10:00'],
    [48_000, '9:12'],
    [600_000, '0:00'],
    [700_000, '0:00'],
  ])('reads %s ms after the mark as %s', (elapsed, words) => {
    expect(lockTimeLeft(1000, 1000 + elapsed)).toBe(words);
  });
});

describe('the level of a sentence', () => {
  it('names no station or deployment once she goes back to the whole survey', () => {
    const scope = scopeOf({
      ...DRAFT,
      choice: ScopeChoice.Survey,
      stations: [STATION_3],
      deployments: [STATION_4],
    });

    expect(scope).toMatchObject({ level: 'Survey', stations: [], deployments: [] });
  });
});

describe('the words of a lock', () => {
  it.each([
    [[], false, 'Toda la campaña queda reservada'],
    [[], true, 'El conjunto priorizado queda reservado'],
    [['RIV03'], false, 'RIV03 queda reservada'],
    [['RIV03', 'RIV04'], false, 'RIV03 y RIV04 quedan reservadas'],
  ])('agrees with her own levels %j, set %s', (levels, set, words) => {
    expect(Object.values(TABLE.reservedFor(levels, set, '9:12')).join(' ')).toContain(words);
  });
});

describe('the words of the sentence and of the batches', () => {
  it.each([
    ['2025-05-01', '2025-05-31', 'mayo'],
    ['2025-05-01', '2025-06-30', 'mayo y junio'],
    ['2025-05-01', '2025-05-20', '1 de mayo a 20 de mayo'],
    ['2025-05-01', '2025-08-31', 'mayo a agosto'],
    ['2025-05-01', '2026-06-30', 'mayo 2025 a junio 2026'],
    ['2025-05-03', '2025-06-12', '3 de mayo a 12 de junio'],
    ['2024-12-01', '2025-01-31', 'diciembre 2024 a enero 2025'],
  ])('words %s to %s as «%s»', (start, end, words) => {
    expect(sentencePeriod({ start, end })).toBe(words);
  });

  it.each([
    ['PT20M', 20],
    ['PT1H5M', 65],
    ['P1DT2H', 1560],
    ['PT90S', 2],
  ])('reads %s as %i minutes', (duration, minutes) => {
    expect(minutesOf(duration)).toBe(minutes);
  });

  it('counts a lock as lapsed at 10 minutes without a mark (D-904)', () => {
    expect([hasLapsed(0, 599_999), hasLapsed(0, 600_000)]).toEqual([false, true]);
  });
});

describe('two replies with the same batches', () => {
  it('are the same whatever the order of the cameras and reasons of a batch', () => {
    const batch = BATCHES[0];
    const reply = { ...must(batch), cameras: ['a', 'b'], difficulty_reasons: ['x', 'y'] };
    const turned = { ...reply, cameras: ['b', 'a'], difficulty_reasons: ['y', 'x'] };

    expect(sameBatches([reply], [turned] as ProposedBatch[])).toBe(true);
  });
});

describe('what changed between a proposal and the one made again (UC-06 E6)', () => {
  const asking = (fields: readonly string[]) => ({
    ...PROPOSAL,
    batches: PROPOSAL.batches.map((batch) => ({ ...batch, fields: [...fields] })),
  });

  it.each([
    ['other fields', false, ['a']],
    ['the same fields in another order', true, ['b', 'a']],
  ])('counts %s as the same proposal: %s', (_, same, fields) => {
    expect(proposalChange(asking(['a', 'b']), asking(fields)).same).toBe(same);
  });
});
