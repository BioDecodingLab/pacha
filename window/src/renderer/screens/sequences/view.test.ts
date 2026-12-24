import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it, vi, afterEach } from 'vitest';

import { NOT_COUNTED } from './texts.ts';

import { NO_FILTERS } from '../batches/partition-view.ts';
import {
  bandOf,
  differingFirst,
  EMPTY_QUERY,
  fieldStateLines,
  filtersOf,
  cameraDay,
  cameraTime,
  dayOf,
  mediumFace,
  notCountedWords,
  periodWords,
  millisecondsOf,
  ofSurvey,
  openingAct,
  partitionDraft,
  reasonInSentence,
  scopeOf,
  withDeployments,
  withoutFilter,
  withStations,
} from './view.ts';

// A test that sets this computer's zone leaves the next one the zone it found.
afterEach(() => {
  vi.unstubAllEnvs();
});

describe('the rules of the list', () => {
  it.each([
    [0.8, 'Sure'],
    [0.79, 'Unsure'],
    [0.5, 'Unsure'],
    [0.49, 'VeryUnsure'],
  ])('puts a confidence of %d in the band %s (D-500)', (confidence, band) => {
    expect(bandOf(confidence)).toBe(band);
  });

  it('gathers the fields without answers after the answered ones', () => {
    const states = [
      { field: 'a', state: 'Open' },
      { field: 'b', state: 'Unannotated' },
    ] as const;

    expect(fieldStateLines(states, () => 'Especie')).toEqual([
      'Especie: Abierto',
      'Los demás: Sin respuestas',
    ]);
    expect(fieldStateLines(states.slice(1), () => 'Sexo')).toEqual(['Todos: Sin respuestas']);
  });

  it('asks for the scope and the filters as she set them', () => {
    const query = { ...EMPTY_QUERY, survey: 's', from: '2026-01-01', code: ' 0415 ' };

    expect(scopeOf(query)).toMatchObject({
      surveys: ['s'],
      period_start: '2026-01-01',
      period_end: null,
    });
    expect(filtersOf(query)).toMatchObject({ code: '0415', card: null, answered_by: null });
    expect(filtersOf({ ...query, code: '  ' }).code).toBeNull();
  });

  it.each(['card', 'batch', 'code', 'where', 'answered_by', 'difficulty'])(
    'takes off the filter %s alone (UC-52 E1.1)',
    (name) => {
      const full = {
        ...EMPTY_QUERY,
        card: 'c',
        batch: 'b',
        code: 'x',
        where: 'InNoBatch',
        answeredBy: 'p',
        narrow: { ...NO_FILTERS, difficulty: 0.5 },
      } as const;

      const less = filtersOf(withoutFilter(full, name));

      const set = Object.entries({ ...less, ...less.partition_filters }).filter(
        ([key, value]) => key !== 'partition_filters' && value !== null,
      );
      expect(set.map(([key]) => key)).not.toContain(name);
      expect(set).toHaveLength(5);
    },
  );

  it('hands the scope and the partition filters to an annotation partition (UC-52 V3)', () => {
    const narrow = { ...NO_FILTERS, confidence_band: 'VeryUnsure' } as const;

    const draft = partitionDraft({ ...EMPTY_QUERY, survey: 's', stations: ['e'], narrow });

    expect(draft).toMatchObject({
      survey: 's',
      choice: 'Stations',
      stations: ['e'],
      kind: 'Annotation',
      filters: narrow,
    });
  });

  it('hands the reason and field of the doubt to a review partition (UC-06 V5)', () => {
    const narrow = { ...NO_FILTERS, confidence_band: 'VeryUnsure' } as const;

    const draft = partitionDraft(
      { ...EMPTY_QUERY, survey: 's', narrow },
      { reason: 'flag', field: 'f' },
    );

    expect(draft).toMatchObject({
      choice: 'Survey',
      kind: 'Review',
      reasons: ['flag'],
      fields: ['f'],
      filters: NO_FILTERS,
    });
  });

  it('puts first the sequences where her answer differs (D-549)', () => {
    const comparison = (row: string, differs: boolean) => ({
      answer: row,
      answer_value: 'x',
      differs,
      final_value: null,
      leading_answer: null,
      sequence_field: row,
    });
    const places = new Map([
      ['r1', 's1'],
      ['r2', 's2'],
      ['r3', 's3'],
    ]);

    const read = differingFirst(
      [comparison('r2', false), comparison('r3', true)],
      (row) => places.get(row),
      ['s1', 's2', 's3'],
    );

    expect(read).toEqual({ order: ['s3', 's1', 's2'], differing: 1 });
  });

  it.each([
    [true, false, 'field'],
    [true, true, 'sequence'],
    [false, true, 'sequence'],
    [false, false, 'sequence'],
  ])('opens for an expert %s holding the batch %s by the %s act (D-744, D-1018)', (e, h, act) => {
    expect(openingAct(e, h)).toBe(act);
  });

  it('tells what a medium can show (UC-52 E2 and E3)', () => {
    const record = {
      media: 'm',
      file_state: 'available',
      boxes: [] as string[],
      tracks: [] as string[],
      erase_reason: null,
    } as const;
    const file = { medium: 'm', kind: 'still', content: 'AA', opens: true } as const;

    expect(mediumFace(record, file, false)).toBe('shown');
    expect(mediumFace({ ...record, file_state: 'erased' }, file, false)).toBe('erased');
    expect(mediumFace(record, { ...file, opens: false }, false)).toBe('unreadable');
    expect(mediumFace(record, { ...file, content: null }, true)).toBe('away');
    expect(mediumFace(record, undefined, false)).toBe('unreadable');
    const closed = { ...file, content: null, opens: false };
    expect(mediumFace({ ...record, file_state: 'lost' }, closed, true)).toBe('lost');
    expect(mediumFace({ ...record, file_state: 'in the recycle bin' }, closed, false)).toBe(
      'binned',
    );
    expect(mediumFace({ ...record, file_state: 'in the recycle bin' }, file, false)).toBe('shown');
  });

  it('keeps the clock of a camera’s time, whatever this computer’s zone', () => {
    vi.stubEnv('TZ', 'Europe/Madrid');

    expect(cameraDay('2026-02-19T23:16:00-05:00')).toBe('19 feb 2026');
    expect(cameraTime('2026-02-19T23:16:00-05:00')).toBe('23:16');
    expect(cameraDay('2026-02-19')).toBe('19 feb 2026');
  });

  it('writes the day of an act in this computer’s time', () => {
    vi.stubEnv('TZ', 'America/Guayaquil');

    expect(dayOf('2026-02-20T04:16:00Z')).toBe('19 feb 2026');
  });

  it('words why an answer does not count, for each reason of the core', () => {
    const source = readFileSync(
      resolve(process.cwd(), '../src/pacha/shared_kernel/enumerations.py'),
      'utf8',
    );
    const block = /class NotCountedReason\(StrEnum\):(.*?)\nclass /su.exec(source)?.[1] ?? '';
    const values = [...block.matchAll(/^ {4}\w+ = "(.+)"$/gmu)].map((found) => found[1] ?? '');

    expect(Object.keys(NOT_COUNTED).sort()).toEqual(values.sort());
    expect(notCountedWords('assignment closed')).toBe('No cuenta: la asignación estaba cerrada.');
    expect(notCountedWords(null)).toBe('No cuenta.');
    expect(notCountedWords('a reason of a later version')).toBe('No cuenta.');
  });

  it('words a period that has one end or both', () => {
    expect(periodWords('', '')).toBe('');
    expect(periodWords('2026-02-01', '')).toBe('desde el 1 feb 2026');
    expect(periodWords('', '2026-02-10')).toBe('hasta el 10 feb 2026');
    expect(periodWords('2026-02-01', '2026-02-10')).toBe('del 1 feb 2026 al 10 feb 2026');
  });

  it('reads a waiting time of the core', () => {
    expect(millisecondsOf('P3DT2H')).toBe((3 * 24 + 2) * 3_600_000);
    expect(millisecondsOf('P1Y35D')).toBe(400 * 86_400_000);
    expect(millisecondsOf('PT1M30S')).toBe(90_000);
    expect(millisecondsOf('soon')).toBe(0);
  });
});

describe('the rules of the scope (UC-52 main.1)', () => {
  const chosen = { ...EMPTY_QUERY, survey: 'm', stations: ['e'], card: 'c', batch: 'b' };

  it('sends the period to the list and to the partition, and none while no day is set', () => {
    const days = { ...chosen, from: '2026-02-01', to: '2026-02-10' };

    expect(scopeOf(EMPTY_QUERY)).toMatchObject({ period_start: null, period_end: null });
    expect(scopeOf(days)).toMatchObject({ period_start: '2026-02-01', period_end: '2026-02-10' });
    expect(partitionDraft(days)).toMatchObject({ from: '2026-02-01', to: '2026-02-10' });
  });

  it('takes stations or deployments, never both', () => {
    const deployed = withDeployments(chosen, ['d']);

    expect(scopeOf(deployed)).toMatchObject({ stations: [], deployments: ['d'] });
    expect(scopeOf(withStations(deployed, ['f']))).toMatchObject({
      stations: ['f'],
      deployments: [],
    });
    expect(partitionDraft(deployed)).toMatchObject({ choice: 'Deployments', deployments: ['d'] });
  });

  it('lets go of the other survey’s card, batch and deployments', () => {
    const moved = ofSurvey({ ...chosen, deployments: ['d'] }, 'n');

    expect(moved).toMatchObject({ survey: 'n', deployments: [] });
    expect(moved.card).toBeUndefined();
    expect(moved.batch).toBeUndefined();
  });

  it('adds no sentence for the others when every field has answers', () => {
    const states = [{ field: 'a', state: 'Final' }] as const;

    expect(fieldStateLines(states, () => 'Especie')).toEqual(['Especie: Final']);
  });

  it('writes a reason in lower case inside a sentence', () => {
    expect(reasonInSentence('answers disagree')).toBe('respuestas en desacuerdo');
  });
});
