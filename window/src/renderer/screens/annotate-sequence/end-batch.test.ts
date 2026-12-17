import { describe, expect, it } from 'vitest';

import { CallOutcome } from '../../api/local-api.ts';
import { countTiles, type EndedBatch, endedParagraph, isOpen } from './end-batch.ts';
import { END_TEXTS } from './end-texts.ts';
import { endFailure } from './failure.ts';
import { FAILURE_TEXTS } from './texts.ts';

const COUNTS = { answered: 37, flagged: 2, blank: 1 };

// The batch of frame 512:91681: two doubts and 1,8 GB freed. A no-break space joins the figure and
// its unit, as the screen writes sizes.
const ENDED: EndedBatch = {
  counts: COUNTS,
  code: 'KUY26-0516-5b02',
  completed: true,
  freed: 1.8e9,
};

describe('isOpen', () => {
  it.each([
    ['Issued', true],
    ['Being worked', true],
    ['Complete', false],
    ['Handed back', false],
    ['Reassigned', false],
    ['Cancelled', false],
  ] as const)('says that an assignment %s is open: %s', (state, open) => {
    expect(isOpen(state)).toBe(open);
  });
});

describe('countTiles', () => {
  it('gives the counts in the order of the frame, each with its label', () => {
    expect(countTiles(COUNTS)).toEqual([
      { key: 'answered', number: '37', label: 'respondidas' },
      { key: 'flagged', number: '2', label: 'con duda' },
      { key: 'blank', number: '1', label: 'vacía' },
    ]);
  });

  it('agrees each label with its count, one against many', () => {
    const tiles = countTiles({ answered: 1, flagged: 1, blank: 0 });

    expect(tiles.map((tile) => tile.label)).toEqual(['respondida', 'con duda', 'vacías']);
  });

  it('groups the thousands of a long batch with a no-break space', () => {
    const [answered] = countTiles({ answered: 2412, flagged: 0, blank: 0 });

    expect(answered?.number).toBe('2\u00a0412');
  });
});

describe('endedParagraph', () => {
  it('says what frame 512:91681 says', () => {
    expect(endedParagraph(ENDED)).toBe(
      'Tu asignación de KUY26-0516-5b02 quedó Completada. Tus 2 dudas ya están con los expertos. PACHA liberó 1,8\u00a0GB de tu computadora; la nube guarda las fotos y videos.',
    );
  });

  it('claims no Complete assignment that the screen did not see', () => {
    expect(endedParagraph({ ...ENDED, completed: false })).not.toContain('Completada');
  });

  it('says nothing of the space when its read failed, since the screen did not see it', () => {
    const text = endedParagraph({ ...ENDED, freed: null });

    expect(text).not.toContain('liberó');
    expect(text).not.toContain(END_TEXTS.nothingToFree);
    expect(text).toContain('quedó Completada');
  });

  it('names the assignment without a code when the core left it unknown', () => {
    expect(endedParagraph({ ...ENDED, code: null })).toContain('Tu asignación quedó Completada.');
  });

  it('writes one doubt in the singular and says nothing of doubts when there are none', () => {
    const one = endedParagraph({ ...ENDED, counts: { ...COUNTS, flagged: 1 } });
    const none = endedParagraph({ ...ENDED, counts: { ...COUNTS, flagged: 0 } });

    expect(one).toContain('Tu duda ya está con los expertos.');
    expect(none).not.toContain('expertos');
  });

  it('says that the computer held no media when nothing was freed', () => {
    const text = endedParagraph({ ...ENDED, freed: 0 });

    expect(text).toContain(END_TEXTS.nothingToFree);
    expect(text).not.toContain('liberó');
  });
});

describe('the sentence on the batch of the question', () => {
  it.each([
    [40, 'KUY26-0516-5b02', 'Respondiste las 40 secuencias del lote KUY26-0516-5b02.'],
    [1, 'KUY26-0516-5b02', 'Respondiste la secuencia del lote KUY26-0516-5b02.'],
    [2412, null, 'Respondiste las 2\u00a0412 secuencias de tu lote.'],
    [null, null, 'Respondiste todas las secuencias de tu lote.'],
  ] as const)('names %s sequences of the batch %s: %s', (size, code, text) => {
    expect(END_TEXTS.summary(size, code)).toBe(text);
  });
});

describe('endFailure', () => {
  const refused = (status: number, body: unknown) =>
    ({ outcome: CallOutcome.Refused, refusal: { status, body } }) as never;

  it('says that ending needs a connection when the cloud store does not answer', () => {
    const result = refused(503, { exception: 'CloudStoreUnavailable' });

    expect(endFailure(result)).toBe(END_TEXTS.needsConnection);
  });

  it('words a 503 of another cause as the canvas words an unavailable core', () => {
    const result = refused(503, { exception: 'TrustedTimeUnknown' });

    expect(endFailure(result)).toBe(`${END_TEXTS.notEnded} ${FAILURE_TEXTS.unavailable}`);
  });

  it('says that the cloud store refuses this computer when it takes no writes', () => {
    const result = refused(507, { exception: 'CloudNeeded', store: 'Full' });

    expect(endFailure(result)).toBe(END_TEXTS.cloudRefuses);
  });

  it.each([
    [403, FAILURE_TEXTS.role],
    [404, FAILURE_TEXTS.unknown],
    [501, FAILURE_TEXTS.notBuilt],
  ])('words a %s with the canvas words and says that nothing ended', (status, cause) => {
    expect(endFailure(refused(status, {}))).toBe(`${END_TEXTS.notEnded} ${cause}`);
  });

  it('names the fault of the end, not of a sequence, for a status that the contract lacks', () => {
    expect(endFailure(refused(500, { exception: 'CoreFault' }))).toBe(
      `${END_TEXTS.notEnded} ${END_TEXTS.fault}`,
    );
  });

  it('words a core that does not answer as the canvas does', () => {
    const result = { outcome: CallOutcome.CoreUnavailable } as const;

    expect(endFailure(result)).toBe(`${END_TEXTS.notEnded} ${FAILURE_TEXTS.noCore}`);
  });
});
