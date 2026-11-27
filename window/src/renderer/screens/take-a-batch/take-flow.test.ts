import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { offerOf, OFFERS, RECOMMENDED } from './fixtures.ts';
import {
  chipCounts,
  difficultyClass,
  durationSeconds,
  durationWords,
  expectedWords,
  grouped,
  nightPercent,
  periodWords,
  reasonsFor,
  selectedOf,
  sizeWords,
} from './take-flow.ts';
import {
  counted,
  filterRule,
  listed,
  nightDetail,
  nightRow,
  origin,
  subtitle,
  takenLead,
} from './texts.ts';

describe('durationSeconds', () => {
  it.each([
    ['PT20M', 1200],
    ['PT1H5M', 3900],
    ['PT44S', 44],
    ['P1DT2H', 93_600],
    ['PT1H5M30.5S', 3930.5],
  ])('reads %s as %s seconds', (text, seconds) => {
    expect(durationSeconds(text)).toBe(seconds);
  });

  it.each(['', 'P', 'PT', '20 min', '1H5M', 'PT-5M'])('refuses «%s» as no duration', (text) => {
    expect(durationSeconds(text)).toBeUndefined();
  });
});

describe('durationWords', () => {
  it.each([
    [20 * 60, '20 min'],
    [3900, '1 h 5 min'],
    [3600, '1 h'],
    [90 * 60, '1 h 30 min'],
  ])('writes %s seconds as «%s»', (seconds, words) => {
    expect(durationWords(seconds)).toBe(words);
  });

  it('rounds to the minute and never shows less than one minute', () => {
    expect(durationWords(0)).toBe('1 min');
    expect(durationWords(29)).toBe('1 min');
    expect(durationWords(89)).toBe('1 min');
    expect(durationWords(90)).toBe('2 min');
  });

  it('writes the minutes of any duration under an hour as the rounded minutes', () => {
    fc.assert(
      fc.property(fc.integer({ min: 0, max: 3_569 }), (seconds) => {
        expect(durationWords(seconds)).toBe(`${String(Math.max(1, Math.round(seconds / 60)))} min`);
      }),
    );
  });

  it('keeps the whole minutes of any duration that it writes in hours', () => {
    fc.assert(
      fc.property(fc.integer({ min: 3_570, max: 400_000 }), (seconds) => {
        const words = durationWords(seconds);
        const [hours, minutes] = /^(\d+) h(?: (\d+) min)?$/u.exec(words)?.slice(1) ?? [];
        const total = Number(hours) * 60 + Number(minutes ?? 0);

        expect(total).toBe(Math.round(seconds / 60));
      }),
    );
  });
});

describe('expectedWords', () => {
  it('words the core duration of an offer', () => {
    expect(expectedWords('PT1H5M')).toBe('1 h 5 min');
  });

  it('gives nothing for a text that is no duration', () => {
    expect(expectedWords('soon')).toBeUndefined();
  });
});

describe('sizeWords', () => {
  const GIB = 1024 ** 3;

  it.each([
    [1.8 * GIB, '1,8 GB'],
    [0.6 * GIB, '0,6 GB'],
    [1.1 * GIB, '1,1 GB'],
    [2 * GIB, '2,0 GB'],
  ])('writes %s bytes as «%s»', (bytes, words) => {
    expect(sizeWords(Math.round(bytes))).toBe(words);
  });

  it('switches from megabytes to gigabytes at a tenth of a gigabyte', () => {
    expect(sizeWords(Math.ceil(1024 ** 3 / 10) - 1)).toMatch(/ MB$/u);
    expect(sizeWords(Math.ceil(1024 ** 3 / 10))).toBe('0,1 GB');
  });

  it('writes a size under a tenth of a gigabyte in megabytes', () => {
    expect(sizeWords(30 * 1024 ** 2)).toBe('30 MB');
    expect(sizeWords(0)).toBe('0 MB');
  });

  it('writes every size with a decimal comma and its unit', () => {
    fc.assert(
      fc.property(fc.integer({ min: 0, max: 10 ** 13 }), (bytes) => {
        expect(sizeWords(bytes)).toMatch(/^(\d+ MB|\d+,\d GB)$/u);
      }),
    );
  });
});

describe('nightPercent', () => {
  it('turns a share into a whole percentage', () => {
    expect(nightPercent(0.04)).toBe(4);
    expect(nightPercent(0.665)).toBe(67);
  });

  it('keeps any share between 0 and 100', () => {
    fc.assert(
      fc.property(fc.double({ min: -5, max: 5, noNaN: true }), (share) => {
        const percent = nightPercent(share);

        expect(percent).toBeGreaterThanOrEqual(0);
        expect(percent).toBeLessThanOrEqual(100);
        expect(Number.isInteger(percent)).toBe(true);
      }),
    );
  });
});

describe('difficultyClass', () => {
  it.each([
    [0, 'Easy'],
    [1 / 6, 'Easy'],
    [0.33, 'Easy'],
    [1 / 3, 'Medium'],
    [0.5, 'Medium'],
    [2 / 3, 'Hard'],
    [5 / 6, 'Hard'],
    [1, 'Hard'],
  ] as const)('puts a share of %s in the class %s', (share, difficulty) => {
    expect(difficultyClass(share)).toBe(difficulty);
  });

  it('gives each middle of a third back to its class, as the core stores it', () => {
    expect(difficultyClass(1 / 6)).toBe('Easy');
    expect(difficultyClass(1 / 2)).toBe('Medium');
    expect(difficultyClass(5 / 6)).toBe('Hard');
  });
});

describe('chipCounts', () => {
  it('counts «Todos» as the day and the night batches together', () => {
    expect(chipCounts({ day: 7, night: 5, with_proposals: 9, without_proposals: 3 })).toStrictEqual(
      { All: 12, Day: 7, Night: 5, WithProposals: 9, WithoutProposals: 3 },
    );
  });
});

describe('grouped', () => {
  it('puts the batch with the criterion first and keeps the order of the others', () => {
    const shuffled = [OFFERS[2], RECOMMENDED, OFFERS[1]].filter((o) => o !== undefined);

    const { recommended, others } = grouped(shuffled);

    expect(recommended?.code).toBe(RECOMMENDED.code);
    expect(others.map((offer) => offer.code)).toStrictEqual([OFFERS[2]?.code, OFFERS[1]?.code]);
  });

  it('has no recommended batch when no offer carries a criterion', () => {
    const plain = OFFERS.map((offer) => ({ ...offer, recommended_by: null }));

    expect(grouped(plain).recommended).toBeUndefined();
    expect(grouped(plain).others).toHaveLength(plain.length);
  });

  it('never loses or repeats an offer', () => {
    fc.assert(
      fc.property(fc.subarray([...OFFERS]), (offers) => {
        const { recommended, others } = grouped(offers);

        expect(others.length + (recommended === undefined ? 0 : 1)).toBe(offers.length);
      }),
    );
  });
});

describe('selectedOf', () => {
  it('keeps the chosen batch while the list holds it', () => {
    expect(selectedOf(OFFERS, OFFERS[2]?.batch)?.code).toBe(OFFERS[2]?.code);
  });

  it('falls back to the recommended batch when the chosen one left the list', () => {
    expect(selectedOf(OFFERS, 'gone')?.code).toBe(RECOMMENDED.code);
    expect(selectedOf(OFFERS, undefined)?.code).toBe(RECOMMENDED.code);
  });

  it('falls back to the first batch when none is recommended, and to none for an empty list', () => {
    const plain = OFFERS.map((offer) => ({ ...offer, recommended_by: null }));

    expect(selectedOf(plain, undefined)?.code).toBe(plain[0]?.code);
    expect(selectedOf([], undefined)).toBeUndefined();
  });
});

describe('reasonsFor', () => {
  it('shows one deciding line when the priority decides', () => {
    const reasons = reasonsFor('HighestPriority', 0.04);

    expect(reasons).toHaveLength(1);
    expect(reasons[0]?.decides).toBe(true);
    expect(reasons[0]?.label).toBe('1 · Decide:');
  });

  it('calls a batch of exactly half night media a day batch, as the core does', () => {
    expect(reasonsFor('BestKind', 0.5).at(-1)?.rest).toContain('es de día');
    expect(reasonsFor('BestKind', 0.51).at(-1)?.rest).toContain('es de noche');
  });

  it('names the day or the night kind when the kind decides', () => {
    expect(reasonsFor('BestKind', 0.04).at(-1)?.rest).toContain('es de día');
    expect(reasonsFor('BestKind', 0.66).at(-1)?.rest).toContain('es de noche');
  });

  it('says of each earlier criterion only that it did not decide, since the core reports no cause', () => {
    const reasons = reasonsFor('ShortestTime', 0.04);

    expect(reasons.map((reason) => reason.decides)).toStrictEqual([false, false, true]);
    expect(reasons.map((reason) => reason.label)).toStrictEqual([
      '1 · Prioridad:',
      '2 · Tipo:',
      '3 · Decide:',
    ]);
    expect(reasons.slice(0, 2).map((reason) => reason.rest.split(';')[0])).toStrictEqual([
      'no decidió',
      'no decidió',
    ]);
    expect(reasons.at(-1)?.rest).toContain('de los lotes que quedaban');
  });

  it('gives the priority the same line when the kind decides as when the time decides', () => {
    expect(reasonsFor('BestKind', 0.04)[0]).toStrictEqual(reasonsFor('ShortestTime', 0.04)[0]);
  });

  it('ends every list with the one criterion that decided', () => {
    fc.assert(
      fc.property(
        fc.constantFrom('HighestPriority', 'BestKind', 'ShortestTime'),
        fc.double({ min: 0, max: 1, noNaN: true }),
        (criterion, share) => {
          const reasons = reasonsFor(criterion, share);

          expect(reasons.filter((reason) => reason.decides)).toHaveLength(1);
          expect(reasons.at(-1)?.decides).toBe(true);
        },
      ),
    );
  });
});

describe('periodWords', () => {
  it.each([
    [{ start: '2025-06-20', end: '2025-06-25' }, '20–25 jun'],
    [{ start: '2025-06-20', end: '2025-06-20' }, '20 jun'],
    [{ start: '2025-05-28', end: '2025-06-03' }, '28 may – 3 jun'],
    [{ start: '2025-12-28', end: '2026-01-03' }, '28 dic 2025 – 3 ene 2026'],
  ])('writes %j as «%s»', (period, words) => {
    expect(periodWords(period)).toBe(words);
  });

  it('gives nothing for dates that do not read', () => {
    expect(periodWords({ start: 'soon', end: '2025-06-25' })).toBeUndefined();
    expect(periodWords({ start: '2025-13-01', end: '2025-06-25' })).toBeUndefined();
  });
});

describe('the texts that carry a count', () => {
  it('writes the singular for one and the plural for the rest', () => {
    expect(counted(1, 'lote', 'lotes')).toBe('1 lote');
    expect(counted(0, 'lote', 'lotes')).toBe('0 lotes');
    expect(counted(12, 'lote', 'lotes')).toBe('12 lotes');
  });

  it('writes the line under the title for one batch and for several', () => {
    expect(subtitle(1)).toBe(
      'Hay 1 lote con secuencias que aún no respondiste. Puedes tener uno a la vez.',
    );
    expect(subtitle(12)).toContain('Hay 12 lotes');
  });

  it('writes how many batches match and what a night batch is', () => {
    expect(filterRule(7, 12)).toContain('7 de 12 lotes');
    expect(filterRule(7, 12)).toContain('más de la mitad de sus fotos son de noche');
  });

  it('writes «Lote tomado» without a size when the core gave none', () => {
    expect(takenLead(24, '0,6 GB')).toContain('Sus fotos y videos, 0,6 GB, ya están llegando');
    expect(takenLead(24, undefined)).toContain('Sus fotos y videos ya están llegando');
    expect(takenLead(1, undefined)).toMatch(/^1 secuencia te espera\./u);
  });

  it('keeps a no-break space before the percent sign, so a line never ends on it', () => {
    expect(nightRow(4)).toBe('Noche 4\u00a0%');
    expect(nightDetail(4)).toBe('4\u00a0% de las fotos y videos');
  });

  it.each([
    [[], ''],
    [['RIV03'], 'RIV03'],
    [['RIV03', 'RIV04'], 'RIV03 y RIV04'],
    [['RIV03', 'RIV04', 'RIV05'], 'RIV03, RIV04 y RIV05'],
  ])('lists the cameras %j as «%s»', (cameras, words) => {
    expect(listed(cameras)).toBe(words);
  });

  it('writes the origin of a batch from the names that are known', () => {
    expect(origin('Monitoreo 2025', ['RIV03'], '20–25 jun')).toBe(
      'Monitoreo 2025 · RIV03 · 20–25 jun',
    );
    expect(origin('Monitoreo 2025', ['RIV03', 'RIV04'], '20–25 jun')).toBe(
      'Monitoreo 2025 · RIV03 y RIV04 · 20–25 jun',
    );
    expect(origin(undefined, [], '20 jun')).toBe('20 jun');
    expect(origin(undefined, [], undefined)).toBe('');
  });
});

describe('an offer of the fixtures', () => {
  it('keeps its code and gives each offer an identifier of its own', () => {
    const ids = new Set(OFFERS.map((offer) => offer.batch));

    expect(ids.size).toBe(OFFERS.length);
    expect(offerOf('RIV25-0000-1234').code).toBe('RIV25-0000-1234');
  });
});
