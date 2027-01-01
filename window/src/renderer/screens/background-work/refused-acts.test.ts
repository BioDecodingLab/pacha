import fc from 'fast-check';
import { beforeEach, describe, expect, it } from 'vitest';

import { acknowledgedRefusals, acknowledgeRefusal } from './acknowledged-refusals.ts';
import { aRefusedAct, BRUNO, KEY, NOW, TANIA } from './fixtures.ts';
import { refusedFiles, refusedFileWords } from './refused-acts.ts';

const acts = fc.array(
  fc
    .record({
      number: fc.integer({ min: 1, max: 4 }),
      reason: fc.constantFrom('KeyRevoked', 'ActNotAllowed', 'Unreadable' as const),
      author: fc.constantFrom(BRUNO, TANIA),
      computerKey: fc.constantFrom(KEY, 'a-second-key'),
      folder: fc.constantFrom('SharedFolder', 'CoordinatorsFolder' as const),
    })
    .map(({ number, reason, author, computerKey, folder }) => ({
      ...aRefusedAct(number, reason, author),
      record_file: { computer_key: computerKey, folder, number },
    })),
);

describe('the files that do not count', () => {
  it('count each record exactly once, under one entry per file, author and cause', () => {
    fc.assert(
      fc.property(acts, (listed) => {
        const files = refusedFiles(listed);
        const causes = new Set(
          listed.map((act) =>
            [...Object.values(act.record_file), act.author, act.reason].join(' '),
          ),
        );

        expect(files).toHaveLength(causes.size);
        expect(files.reduce((total, file) => total + file.records, 0)).toBe(listed.length);
      }),
    );
  });

  it('come with the latest arrival first', () => {
    const older = { ...aRefusedAct(1, 'KeyRevoked'), arrived_at: '2026-11-10T09:00:00.000Z' };
    const newer = { ...aRefusedAct(2, 'KeyRevoked'), arrived_at: '2026-11-12T09:00:00.000Z' };

    expect(refusedFiles([older, newer]).map((file) => file.arrivedAt)).toEqual([
      newer.arrived_at,
      older.arrived_at,
    ]);
  });

  const UNREADABLE = 'PACHA no pudo leer';
  const SENT = 'Una persona del equipo envió, con la llave 56b11927…,';

  it.each([
    [
      'Unreadable',
      1,
      'Registro que no se puede leer',
      `${UNREADABLE} un registro de un archivo de una persona del equipo. El archivo, firmado con la llave 56b11927…, llegó a las 9:05. El registro se guarda marcado «no contado», con su razón, y ninguna coordinadora puede contarlo.`,
    ],
    [
      'Unreadable',
      2,
      'Registros que no se pueden leer',
      `${UNREADABLE} 2 registros de un archivo de una persona del equipo. El archivo, firmado con la llave 56b11927…, llegó a las 9:05. Los registros se guardan marcados «no contados», con su razón, y ninguna coordinadora puede contarlos.`,
    ],
    [
      'ActNotAllowed',
      2,
      'Actos que no cuentan',
      `${SENT} 2 actos que no podía hacer. Los actos llegaron a las 9:05. Se guardan marcados «no contados», con su razón, y ninguna coordinadora puede contarlos.`,
    ],
  ] as const)('say the cause %s of %i records', (reason, records, title, detail) => {
    const listed = Array.from({ length: records }, () => aRefusedAct(1, reason));
    const [file] = refusedFiles(listed);

    const text =
      file && refusedFileWords(file, { now: NOW, nameOf: () => undefined, onDrive: false });

    expect(text).toEqual({ title, detail });
  });
});

describe('the files whose card she read', () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it('are kept for each person apart, and survive a memory that does not read', () => {
    acknowledgeRefusal(TANIA, 'one');
    acknowledgeRefusal(TANIA, 'two');

    expect([...acknowledgedRefusals(TANIA)]).toEqual(['one', 'two']);
    expect([...acknowledgedRefusals(BRUNO)]).toEqual([]);
    window.localStorage.setItem(`pacha.refusals-read.${BRUNO}`, '{');
    expect([...acknowledgedRefusals(BRUNO)]).toEqual([]);
  });
});
