import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  offerOf,
  OFFERS,
  RECOMMENDED,
  REVIEW_HELD,
  REVIEW_NOBODY,
  REVIEW_TWO,
  reviewOfferOf,
} from './fixtures.ts';
import type { components } from '../../../shared/api/schema.ts';
import { shareOf } from '../../components/ProgressBar.tsx';
import {
  arrivalOf,
  arrivalWords,
  chipCounts,
  difficultyClass,
  diskWords,
  durationSeconds,
  durationWords,
  estimateOf,
  expectedWords,
  grouped,
  needGroups,
  nightPercent,
  periodWords,
  reasonsFor,
  reviewOrder,
  roomWords,
  selectedOf,
  selectedReview,
  shortageOf,
  sizeWords,
  targetOfAnnotation,
  targetOfReview,
  termsOf,
} from './take-flow.ts';
import {
  arrivedDetail,
  askedWords,
  diskLine,
  arrivedText,
  arrivingDetail,
  counted,
  downloadingText,
  filterRule,
  listed,
  needLine,
  nightDetail,
  nightRow,
  origin,
  reviewSubtitle,
  subtitle,
  takenLead,
  timeLine,
} from './texts.ts';

type Schemas = components['schemas'];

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

describe('roomWords', () => {
  const GIB = 1024 ** 3;

  it.each([
    [Math.round(1.06 * GIB), '1,0 GB'],
    [2 * GIB, '2,0 GB'],
    [30 * 1024 ** 2 - 1, '29 MB'],
  ])('cuts %s bytes down to «%s»', (bytes, words) => {
    expect(roomWords(bytes)).toBe(words);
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

  it('writes the line under the title of the review list for one batch and for several', () => {
    expect(reviewSubtitle(1)).toBe(
      'Hay 1 lote de revisión con campos con duda que aún no respondiste. Puedes tener uno a la vez.',
    );
    expect(reviewSubtitle(2)).toContain('Hay 2 lotes de revisión');
    expect(reviewSubtitle(12)).toContain('Hay 12 lotes de revisión');
  });

  it.each([
    [1, '1 campo no pide más respuestas'],
    [2, '2 campos no piden más respuestas'],
    [3, '3 campos no piden más respuestas'],
  ])('writes %i fields that need no more answers as «%s»', (fields, line) => {
    expect(needLine(fields, 0)).toBe(line);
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

  it('says the media are already on this computer once every medium has arrived', () => {
    expect(takenLead(24, '0,6 GB', true)).toContain('Sus fotos y videos, 0,6 GB, ya están en esta');
    expect(takenLead(24, undefined, true)).toContain('Sus fotos y videos ya están en esta');
  });

  it('writes the step of the media with the figures, the size alone or neither', () => {
    expect(arrivingDetail('0,4 de 0,6 GB')).toBe(
      '0,4 de 0,6 GB. Puedes empezar con las secuencias que ya llegaron.',
    );
    expect(arrivingDetail('0,6 GB')).toBe(
      '0,6 GB. Puedes empezar con las secuencias que ya llegaron.',
    );
    expect(arrivingDetail(undefined)).toBe('Puedes empezar con las secuencias que ya llegaron.');
  });

  it('writes the line above the bar for media on their way and for media that arrived', () => {
    expect(downloadingText('0,4 de 0,6 GB')).toBe('Descargando 0,4 de 0,6 GB');
    expect(arrivedText('0,6 GB')).toBe('Llegaron los 0,6 GB de fotos y videos');
    expect(arrivedDetail('0,6 GB')).toBe('0,6 GB. Ya puedes anotar todo el lote.');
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

const GB = 1024 ** 3;

function wait(roomNeeded: number, sequencesWaiting: number): Schemas['MediaWait'] {
  return { room_needed: roomNeeded, sequences_waiting: sequencesWaiting, free_above_floor: 0 };
}

describe('arrivalOf', () => {
  it('takes the room that the missing media need from the size of the batch', () => {
    const arrival = arrivalOf(Math.round(0.6 * GB), wait(Math.round(0.2 * GB), 8));

    expect(arrival.toCome).toBe(Math.round(0.2 * GB));
    expect(arrival.arrived).toBe(Math.round(0.6 * GB) - Math.round(0.2 * GB));
    expect(arrival.total).toBe(Math.round(0.6 * GB));
    expect(arrival.complete).toBe(false);
  });

  it('shows nothing arrived while every medium waits', () => {
    const arrival = arrivalOf(GB, wait(GB, 24));

    expect(arrival.arrived).toBe(0);
    expect(arrival.complete).toBe(false);
  });

  it('shows every medium arrived only when no sequence and no byte waits', () => {
    expect(arrivalOf(GB, wait(0, 0))).toMatchObject({ arrived: GB, toCome: 0, complete: true });
    expect(arrivalOf(GB, wait(0, 3)).complete).toBe(false);
    expect(arrivalOf(GB, wait(1, 0)).complete).toBe(false);
  });

  it('never lets the room needed pass the size, so the bar keeps to its track', () => {
    const arrival = arrivalOf(GB, wait(3 * GB, 24));

    expect(arrival).toMatchObject({ arrived: 0, toCome: GB, total: GB });
  });

  it('counts a negative room as none that waits', () => {
    expect(arrivalOf(GB, wait(-5, 0))).toMatchObject({ arrived: GB, toCome: 0 });
  });

  it('adds the two figures up to the size and keeps the bar inside its end', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 10 ** 13 }),
        fc.double({ min: 0, max: 1, noNaN: true }),
        fc.integer({ min: 0, max: 5_000 }),
        (size, share, waiting) => {
          const roomNeeded = Math.floor(size * share);

          const arrival = arrivalOf(size, wait(roomNeeded, waiting));

          expect(arrival.toCome).toBe(roomNeeded);
          expect(arrival.arrived + arrival.toCome).toBe(size);
          expect(shareOf(arrival.arrived, arrival.total)).toBeLessThanOrEqual(1);
          expect(shareOf(arrival.arrived, arrival.total)).toBeGreaterThanOrEqual(0);
        },
      ),
    );
  });

  it('keeps both figures inside the size even for a room that passes it', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 10 ** 13 }),
        fc.integer({ min: -(10 ** 13), max: 10 ** 14 }),
        (size, roomNeeded) => {
          const arrival = arrivalOf(size, wait(roomNeeded, 1));

          expect(arrival.arrived).toBeGreaterThanOrEqual(0);
          expect(arrival.toCome).toBeGreaterThanOrEqual(0);
          expect(arrival.arrived + arrival.toCome).toBe(size);
        },
      ),
    );
  });
});

describe('arrivalWords', () => {
  it('writes the two figures under one unit, as the frame does', () => {
    expect(arrivalWords({ arrived: Math.round(0.4 * GB), total: Math.round(0.6 * GB) })).toBe(
      '0,4 de 0,6 GB',
    );
  });

  it('keeps each unit when the two figures differ', () => {
    expect(arrivalWords({ arrived: 30 * 1024 ** 2, total: Math.round(0.6 * GB) })).toBe(
      '30 MB de 0,6 GB',
    );
  });

  it('writes megabytes once when both are small', () => {
    expect(arrivalWords({ arrived: 10 * 1024 ** 2, total: 30 * 1024 ** 2 })).toBe('10 de 30 MB');
  });

  it('keeps megabytes for nothing arrived of a batch in gigabytes', () => {
    expect(arrivalWords({ arrived: 0, total: 2 * GB })).toBe('0 MB de 2,0 GB');
  });
});

describe('reviewOrder', () => {
  it('puts the batches that nobody holds first and keeps the order inside each group (D-503)', () => {
    const late = reviewOfferOf('RIV25-2009-0001', 9, [1]);
    const ordered = reviewOrder([REVIEW_HELD, late, REVIEW_TWO, REVIEW_NOBODY]);

    expect(ordered.map((offer) => offer.code)).toStrictEqual([
      'RIV25-2009-0001',
      REVIEW_NOBODY.code,
      REVIEW_HELD.code,
      REVIEW_TWO.code,
    ]);
  });

  it('keeps every batch exactly once, whatever the holders', () => {
    fc.assert(
      fc.property(fc.array(fc.nat({ max: 3 }), { maxLength: 12 }), (holders) => {
        const offers = holders.map((count, index) =>
          reviewOfferOf(
            `C${String(index)}`,
            index + 1,
            [1],
            Array.from({ length: count }, (_, i) => String(i)),
          ),
        );

        const ordered = reviewOrder(offers);
        const firstHeld = ordered.findIndex((offer) => offer.holders.length > 0);

        expect(ordered).toHaveLength(offers.length);
        expect(new Set(ordered)).toStrictEqual(new Set(offers));
        // No batch that nobody holds comes after one that somebody holds.
        expect(
          firstHeld === -1 || ordered.slice(firstHeld).every((o) => o.holders.length > 0),
        ).toBe(true);
      }),
    );
  });
});

describe('selectedReview', () => {
  it('gives the batch she chose while it is listed, otherwise the first', () => {
    const offers = [REVIEW_NOBODY, REVIEW_HELD];

    expect(selectedReview(offers, REVIEW_HELD.batch)).toBe(REVIEW_HELD);
    expect(selectedReview(offers, 'gone')).toBe(REVIEW_NOBODY);
    expect(selectedReview(offers, undefined)).toBe(REVIEW_NOBODY);
    expect(selectedReview([], undefined)).toBeUndefined();
  });
});

describe('needGroups', () => {
  it('counts the fields that still need the same number of answers, the fewest answers first', () => {
    expect(needGroups(REVIEW_NOBODY.doubtful_fields)).toStrictEqual([
      { answers: 1, fields: 40 },
      { answers: 2, fields: 22 },
    ]);
    expect(needGroups(REVIEW_TWO.doubtful_fields)).toStrictEqual([{ answers: 0, fields: 1 }]);
    expect(needGroups([])).toStrictEqual([]);
  });

  it('accounts for every field exactly once', () => {
    fc.assert(
      fc.property(fc.array(fc.nat({ max: 5 }), { maxLength: 30 }), (needs) => {
        const groups = needGroups(reviewOfferOf('C', 1, needs).doubtful_fields);

        expect(groups.reduce((sum, group) => sum + group.fields, 0)).toBe(needs.length);
        expect(groups.map((group) => group.answers)).toStrictEqual(
          [...new Set(needs)].toSorted((a, b) => a - b),
        );
      }),
    );
  });
});

describe('the batch that a take names', () => {
  it('reads the identifier and the code of an annotation batch', () => {
    expect(targetOfAnnotation(RECOMMENDED)).toStrictEqual({
      batch: RECOMMENDED.batch,
      code: RECOMMENDED.code,
    });
  });

  it('reads the code of a review batch, or the start of its identifier when the core gave none', () => {
    expect(targetOfReview(REVIEW_HELD)).toStrictEqual({
      batch: REVIEW_HELD.batch,
      code: 'RIV25-2002-9e0a',
    });
    expect(targetOfReview({ ...REVIEW_HELD, code: null })).toStrictEqual({
      batch: REVIEW_HELD.batch,
      code: REVIEW_HELD.batch.slice(0, 8),
    });
  });
});

const GIB = 1024 ** 3;

function term(
  sequences: number,
  medianTime: string | null = 'PT44S',
  own = true,
): components['schemas']['DurationTerm'] {
  return { sequences, median_time: medianTime, own_median: own };
}

// The line under the time, as the detail pane writes it from the core's terms.
function lineOf(
  withProposals: components['schemas']['DurationTerm'],
  withoutProposals: components['schemas']['DurationTerm'] = term(0, null),
): string | undefined {
  return timeLine(termsOf({ with_proposals: withProposals, without_proposals: withoutProposals }));
}

describe('the line that says how PACHA estimated the time', () => {
  it('writes the sequences and her median, as frame 48:1817 does, and leaves out an empty kind', () => {
    expect(lineOf(term(24))).toBe('24 × tu mediana de 44 s con propuestas');
  });

  it('adds both kinds, the one with proposals first', () => {
    expect(lineOf(term(24), term(6, 'PT1M10S'))).toBe(
      '24 × tu mediana de 44 s con propuestas + 6 × tu mediana de 1 min 10 s sin propuestas',
    );
  });

  it("says when the median is the organisation's", () => {
    expect(lineOf(term(0), term(6, 'PT2M', false))).toBe(
      '6 × la mediana de la organización de 2 min sin propuestas',
    );
  });

  it('says that a kind which nobody has timed still lacks its median', () => {
    expect(lineOf(term(24), term(6, null, false))).toBe(
      '24 × tu mediana de 44 s con propuestas + 6 × una mediana por medir sin propuestas',
    );
  });

  it('rounds a median to the second and never writes none', () => {
    expect(lineOf(term(2, 'PT44.5S'))).toBe('2 × tu mediana de 45 s con propuestas');
    expect(lineOf(term(2, 'PT0.2S'))).toBe('2 × tu mediana de 1 s con propuestas');
  });

  it('gives no line when no sequence waits', () => {
    expect(lineOf(term(0))).toBeUndefined();
  });
});

describe('the time that a batch should take', () => {
  it("is the core's figure while a median stands behind a kind with sequences", () => {
    const terms = { with_proposals: term(24), without_proposals: term(6, null) };

    expect(estimateOf({ expected_duration: 'PT20M', duration_terms: terms })).toBe('20 min');
  });

  it('is unknown when no kind with sequences has a median, even if an empty kind has one', () => {
    const terms = { with_proposals: term(24, null), without_proposals: term(0) };

    expect(estimateOf({ expected_duration: 'PT0S', duration_terms: terms })).toBeUndefined();
  });
});

describe('the fields that a batch asks', () => {
  it('reads as one phrase that keeps the first capital and an acronym', () => {
    expect(askedWords(['Especie', 'Cuántos', 'Qué hace'])).toBe('Especie, cuántos y qué hace');
    expect(askedWords(['Sexo', 'ADN visible'])).toBe('Sexo y ADN visible');
    expect(askedWords(['Sexo', 'Identificación'])).toBe('Sexo e identificación');
  });
});

describe('the figures of the disk', () => {
  const room = {
    media_size: GIB,
    free_above_floor: 0,
    disk_name: 'C:',
    disk_size: 256 * GIB,
    free_room: Math.ceil(1.1 * GIB),
  };

  it('writes the line of frame 51:2767', () => {
    expect(diskLine(diskWords(room))).toBe('Disco C: 254,9 de 256 GB usados · quedan 1,1 GB');
  });

  it('adds up the space in use and the free space as written, when the free space is cut down', () => {
    const disk = diskWords({ ...room, free_room: Math.round(1.16 * GIB) });

    expect([disk.used, disk.free, disk.size]).toStrictEqual(['254,9', '1,1 GB', '256']);
  });

  it('rounds the size of the disk to the nearest tenth', () => {
    const disk = diskWords({ ...room, disk_size: Math.round(238.47 * GIB) });

    expect(disk.size).toBe('238,5');
  });

  it('closes a mount point with a colon', () => {
    expect(diskLine(diskWords({ ...room, disk_name: '/' }))).toMatch(/^Disco \/: 254,9 de 256 GB/u);
  });
});

describe('what a batch lacks with some room above the floor (UC-01 E5)', () => {
  it("takes the free space from the disk's figure, which need not be the room plus 2 GB", () => {
    const room = {
      media_size: 2 * GIB,
      free_above_floor: GIB,
      disk_name: 'C:',
      disk_size: 256 * GIB,
      free_room: 3.5 * GIB,
    };

    expect(shortageOf(room)).toMatchObject({ kind: 'some-room', free: 3.5 * GIB });
  });
});
