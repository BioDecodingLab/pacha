import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  aTask,
  CANCEL_TASKS,
  CANCELLED_UPLOAD,
  FAILED_DOWNLOAD,
  FAILED_TASKS,
  listedAfter,
  MAIN_TASKS,
  NOW,
  nth,
  RETRY_TASKS,
  WAITING_TASKS,
} from './fixtures.ts';
import {
  countsOf,
  filterOf,
  finishedAt,
  hasProgress,
  hoursText,
  metaLineOf,
  pillOf,
  PillState,
  progressWarns,
  restartedLineOf,
  secondsOf,
  sizeText,
  stateLabelOf,
  TaskFilter,
  tasksOf,
  timeLeftText,
} from './task-view.ts';
import { heavyWorkRuns } from '../../../shared/heavy-work.ts';
import { daysAtLimitText } from './texts.ts';

const STATES = [
  'Running',
  'Queued',
  'WaitingForDailyLimit',
  'Stopping',
  'Finished',
  'Failed',
  'Interrupted',
  'Cancelled',
] as const;
const KINDS = [
  'Import',
  'Upload',
  'Synchronisation',
  'Inference',
  'Training',
  'Evaluation',
] as const;

const tasks = fc.array(
  fc
    .record({ state: fc.constantFrom(...STATES), kind: fc.constantFrom(...KINDS) })
    .map((fields) => aTask('00000000-0000-4000-8000-0000000000ff', fields)),
);

describe('the filters of the dialog', () => {
  it('put running, waiting and stopping tasks under «En curso» and the others apart', () => {
    expect(filterOf(nth(FAILED_TASKS, 3))).toBe(TaskFilter.Active);
    expect(filterOf(nth(RETRY_TASKS, 1))).toBe(TaskFilter.Active);
    expect(filterOf(nth(MAIN_TASKS, 0))).toBe(TaskFilter.Finished);
    expect([0, 1, 2].map((index) => filterOf(nth(FAILED_TASKS, index)))).toEqual([
      TaskFilter.Failed,
      TaskFilter.Failed,
      TaskFilter.Failed,
    ]);
  });

  it('count the four chips of the main flow as the Figma does: 4, 2, 2 and 0', () => {
    expect(countsOf(MAIN_TASKS)).toEqual({ all: 4, active: 2, finished: 2, failed: 0 });
  });

  it('split every list into three parts that «Todas» holds whole, for any list', () => {
    fc.assert(
      fc.property(tasks, (list) => {
        const counts = countsOf(list);
        const parts = [TaskFilter.Active, TaskFilter.Finished, TaskFilter.Failed];

        expect(parts.reduce((sum, filter) => sum + tasksOf(list, filter).length, 0)).toBe(
          list.length,
        );
        expect(tasksOf(list, TaskFilter.All)).toBe(list);
        for (const filter of parts) {
          expect(tasksOf(list, filter)).toHaveLength(counts[filter]);
        }
      }),
    );
  });
});

describe('the words of a task', () => {
  it('turns the bar red for a failed or interrupted task and green in the six other states', () => {
    const tones = STATES.map((state) =>
      progressWarns(aTask('00000000-0000-4000-8000-000000000052', { state })),
    );

    expect(tones).toEqual([false, false, false, false, false, true, true, false]);
  });

  it('names a cancelled training run «Fallida · cancelada», with the checkpoint it keeps', () => {
    const run = nth(CANCEL_TASKS, 0);

    expect(stateLabelOf(run)).toBe('Fallida · cancelada');
    expect(metaLineOf(run, NOW)).toBe(
      'Grupo de ecología · 9 de 24 · conserva el punto de control de la época 9 siete días · queda cinco días más en la lista',
    );
  });

  it('names no checkpoint for a run cancelled before its first epoch ended', () => {
    const run = aTask('00000000-0000-4000-8000-000000000042', {
      kind: 'Training',
      state: 'Failed',
      failure: 'cancelada',
      units_done: 0,
      units_total: 24,
      kept: '0',
    });

    expect(metaLineOf(run, NOW)).toBe('Reserva Los Robles · 0 de 24');
  });

  it('says that a cancelled task was discarded whole, with no count of what it had done (UC-50 V1, V4)', () => {
    const dismissedImport = aTask('00000000-0000-4000-8000-000000000043', {
      state: 'Cancelled',
      units_done: 211,
      units_total: 400,
      kept: '211',
      listed_until: listedAfter(NOW),
    });

    expect(metaLineOf(nth(CANCEL_TASKS, 2), NOW)).toBe(
      'Reserva Los Robles · se descartó entera · queda cinco días más en la lista',
    );
    expect(metaLineOf(dismissedImport, NOW)).toBe(
      'Reserva Los Robles · se descartó entera · queda siete días más en la lista',
    );
    expect([hasProgress(dismissedImport), hasProgress(nth(CANCEL_TASKS, 2))]).toEqual([
      false,
      false,
    ]);
  });

  it('keeps the photos of a cancelled download, with its count and its bar (UC-50 V1.2, V5)', () => {
    const download = aTask('00000000-0000-4000-8000-000000000050', {
      kind: 'Download',
      state: 'Cancelled',
      units_done: 40,
      units_total: 120,
      kept: '40',
      listed_until: listedAfter(new Date(NOW.getTime() - 2 * 86_400_000)),
    });
    const untouched = aTask('00000000-0000-4000-8000-000000000051', {
      kind: 'Download',
      state: 'Cancelled',
      units_done: 0,
      units_total: 120,
      kept: '0',
      listed_until: listedAfter(NOW),
    });

    expect(metaLineOf(download, NOW)).toBe(
      'Reserva Los Robles · cancelada el sábado · 40 de 120 completas · queda cinco días más en la lista',
    );
    expect(hasProgress(download)).toBe(true);
    expect(metaLineOf(untouched, NOW)).toBe(
      'Reserva Los Robles · se descartó entera · queda siete días más en la lista',
    );
  });

  it('keeps the finished cards of a cancelled archive import and discards only the card in progress (UC-50 V1.2)', () => {
    const oneCard = aTask('00000000-0000-4000-8000-000000000044', {
      kind: 'ArchiveImport',
      state: 'Cancelled',
      kept: '1',
    });
    const noCard = aTask('00000000-0000-4000-8000-000000000045', {
      kind: 'ArchiveImport',
      state: 'Cancelled',
      kept: '0',
    });

    expect(metaLineOf(nth(CANCEL_TASKS, 4), NOW)).toBe(
      'Reserva Los Robles · se descartó la tarjeta en curso · 30 de 40 · conserva 30 tarjetas terminadas · queda cinco días más en la lista',
    );
    expect(metaLineOf(oneCard, NOW)).toBe(
      'Reserva Los Robles · se descartó la tarjeta en curso · conserva 1 tarjeta terminada',
    );
    expect(metaLineOf(noCard, NOW)).toBe('Reserva Los Robles · se descartó entera');
  });

  it('writes the upload of the main flow with its time, its daily limit and its room', () => {
    expect(metaLineOf(nth(MAIN_TASKS, 2), NOW)).toBe(
      'Reserva Los Robles · continúa sola · 1 de 6 · faltan unos 15 min · menos de un día al límite diario · ocupan 55 MB en tu computadora hasta que suban',
    );
  });

  it('says when a finished task ended, as the Figma’s rows do, from the day it leaves the list', () => {
    expect(metaLineOf(nth(MAIN_TASKS, 0), NOW)).toBe(
      'Reserva Los Robles · terminada a las 10:52 · 6 fotos',
    );
    expect(metaLineOf(nth(MAIN_TASKS, 3), NOW)).toBe('Reserva Los Robles · terminada a las 10:40');
    expect(finishedAt(nth(MAIN_TASKS, 0))).toEqual(new Date(2026, 10, 16, 10, 52));
  });

  it('names the day of a task that finished before today, and says «a la» at one o’clock', () => {
    const endedAt = (end: Date): string =>
      metaLineOf(
        aTask('00000000-0000-4000-8000-000000000046', {
          state: 'Finished',
          listed_until: listedAfter(end),
        }),
        NOW,
      );

    expect(endedAt(new Date(2026, 10, 15, 18, 5))).toBe(
      'Reserva Los Robles · terminada ayer a las 18:05',
    );
    expect(endedAt(new Date(2026, 10, 10, 9, 30))).toBe(
      'Reserva Los Robles · terminada el 10 de noviembre a las 9:30',
    );
    expect(endedAt(new Date(2026, 10, 16, 1, 15))).toBe('Reserva Los Robles · terminada a la 1:15');
  });

  it('gives no end to a task that has not finished, or whose day of leaving is unknown', () => {
    expect(finishedAt(nth(CANCEL_TASKS, 2))).toBeUndefined();
    expect(finishedAt(aTask('00000000-0000-4000-8000-000000000047', { state: 'Finished' }))).toBe(
      undefined,
    );
    expect(
      finishedAt(
        aTask('00000000-0000-4000-8000-000000000048', {
          state: 'Finished',
          listed_until: 'mañana',
        }),
      ),
    ).toBeUndefined();
  });

  it('counts the days a cancelled task stays listed up to its last day, and none after it', () => {
    const leaving = (hours: number): string =>
      metaLineOf(
        aTask('00000000-0000-4000-8000-000000000049', {
          kind: 'Export',
          state: 'Cancelled',
          listed_until: new Date(NOW.getTime() + hours * 3_600_000).toISOString(),
        }),
        NOW,
      );

    expect(leaving(1)).toBe(
      'Reserva Los Robles · se descartó entera · queda un día más en la lista',
    );
    expect(leaving(25)).toContain('queda dos días más en la lista');
    expect(leaving(-1)).toBe('Reserva Los Robles · se descartó entera');
    expect(leaving(-25)).toBe('Reserva Los Robles · se descartó entera');
  });

  it('says why a retried export starts again, and that another stops at a safe point', () => {
    expect(metaLineOf(nth(RETRY_TASKS, 0), NOW)).toContain(
      'empieza otra vez desde el principio: desde la detención se anonimizó a un colaborador',
    );
    expect(metaLineOf(nth(RETRY_TASKS, 1), NOW)).toBe(
      'Reserva Los Robles · se detiene en el próximo punto seguro · 11 de 20',
    );
  });

  it('drops the reason of a restart once the restarted task ends, since the core keeps it', () => {
    const restarted = { ...nth(RETRY_TASKS, 0), offered: [] };

    for (const state of ['Finished', 'Failed', 'Interrupted', 'Cancelled'] as const) {
      expect(metaLineOf({ ...restarted, state }, NOW)).not.toContain('empieza otra vez');
    }
    expect(metaLineOf({ ...restarted, state: 'Queued' }, NOW)).toContain('empieza otra vez');
  });

  it('shows nothing of another person’s task but that it waits for it (D-936)', () => {
    const queued = aTask('00000000-0000-4000-8000-000000000041', {
      kind: 'Inference',
      state: 'Queued',
      organisation: 'Reserva Los Robles',
      units_done: 3,
      units_total: 9,
      waits_for_other_person: true,
    });

    expect(metaLineOf(queued, NOW)).toBe('Espera una tarea de otra persona en esta computadora');
  });

  it('writes the failure, the reminder of a cancelled upload and a synchronisation that stays', () => {
    const failed = nth(FAILED_TASKS, 0);
    const cancelledUpload = nth(FAILED_TASKS, 2);

    expect(metaLineOf(failed, NOW)).toContain('falló: se cortó la conexión');
    expect(metaLineOf(cancelledUpload, NOW)).toBe(
      'Reserva Los Robles · 2 de 6 completas · recordatorio de hoy: sus fotos aún no están en la nube',
    );
    expect(metaLineOf(nth(CANCEL_TASKS, 3), NOW)).toContain('no se puede cancelar');
    expect(metaLineOf(nth(CANCEL_TASKS, 2), NOW)).toContain('se descartó entera');
  });

  // The core keeps a task's time left after it stops (Progress.time_left in the shared kernel),
  // so only a task under way may say how long it still takes (UC-50 main.2, QA-9).
  it('gives no time left to a task that has stopped, though the core still sends one', () => {
    const download = nth(FAILED_TASKS, 0);

    for (const state of ['Finished', 'Failed', 'Interrupted', 'Cancelled'] as const) {
      expect(metaLineOf({ ...download, state }, NOW)).not.toContain('faltan');
    }
    expect(metaLineOf(download, NOW)).toBe(
      'Reserva Los Robles · falló: se cortó la conexión · recibiste 40 de 120; al reintentar sigue con las otras 80',
    );
    expect(metaLineOf(nth(FAILED_TASKS, 1), NOW)).toBe(
      'Reserva Los Robles · interrumpida porque PACHA se cerró o la computadora se apagó · 211 de 400 terminados; al reintentar sigue con los otros 189',
    );
    expect(metaLineOf({ ...download, state: 'Running', offered: [] }, NOW)).toBe(
      'Reserva Los Robles · continúa sola · 40 de 120 · faltan unos 2 min',
    );
  });
});

describe('the rows of the cases V3, V5 and E1', () => {
  it.each([
    ['Upload', true],
    ['Download', true],
    ['NotaryStamp', true],
    ['EpicollectFetch', true],
    ['Import', false],
    ['Synchronisation', false],
  ] as const)('says that a running %s carries on by itself: %s (UC-50 V3.1)', (kind, alone) => {
    const line = metaLineOf({ ...FAILED_DOWNLOAD, kind, state: 'Running', failure: null }, NOW);

    expect(line.includes('continúa sola')).toBe(alone);
  });

  it.each([
    ['Inference', 412, 900, '412 de 900 terminados; al reintentar sigue con los otros 488'],
    ['Training', 9, 24, '9 de 24 terminadas; al reintentar sigue desde el último punto de control'],
  ] as const)(
    'names every cause of an interrupted %s, and does not say that it failed (UC-50 V3.1, E1)',
    (kind, done, total, kept) => {
      const run = {
        ...FAILED_DOWNLOAD,
        kind,
        state: 'Interrupted',
        failure: 'CrashOrShutdown',
        units_done: done,
        units_total: total,
      } as const;

      expect(metaLineOf(run, NOW)).toBe(
        'Reserva Los Robles · interrumpida porque hubo un fallo de la tarjeta gráfica o al ' +
          `ejecutar el modelo, PACHA se cerró o la computadora se apagó · ${kept}`,
      );
    },
  );

  // Every code of the core's closed lists: the stop reasons of a run, the failed downloads and
  // the synchronisations that did not complete.
  const CODES = [
    'Cancelled',
    'CrashOrShutdown',
    'CheckpointDamaged',
    'OutOfGraphicsMemory',
    'MediaNotOnThisComputer',
    'MediaMissingOrChanged',
    'MediaErased',
    'HpcJobFailed',
    'ContinuedByNewRun',
    'WeightsDeleted',
    'ResultsFailChecksums',
    'NoRoomInLocalStore',
    'CannotContinue',
    'TrainingPackNotDownloaded',
    'NotDownloaded',
    'SignatureInvalid',
    'unreachable',
    'refused',
    'full',
    'stopped',
  ];

  // The reason of a line, which is its second part, after the words that open it.
  const causeOf = (code: string, state: 'Failed' | 'Interrupted'): string =>
    metaLineOf({ ...FAILED_DOWNLOAD, state, failure: code }, NOW)
      .split(' · ')[1]
      ?.replace(/^(falló:|interrumpida porque) /u, '') ?? '';

  it.each(CODES)('words the code %s in Spanish, for a failure and for an interruption', (code) => {
    const failed = metaLineOf({ ...FAILED_DOWNLOAD, failure: code }, NOW);
    const interrupted = metaLineOf(
      { ...FAILED_DOWNLOAD, state: 'Interrupted', failure: code },
      NOW,
    );

    expect(failed).toContain('· falló: ');
    expect(failed).not.toContain(code);
    expect(interrupted).toContain('· interrumpida porque ');
    expect(interrupted).not.toContain(code);
    expect(causeOf(code, 'Interrupted')).toBe(causeOf(code, 'Failed'));
  });

  it('gives each code a cause of its own', () => {
    const causes = CODES.map((code) => causeOf(code, 'Failed'));

    expect(new Set(causes).size).toBe(CODES.length);
  });

  it('writes the units done and left with their thousands separator', () => {
    const backup = {
      ...FAILED_DOWNLOAD,
      kind: 'Backup',
      units_done: 10000,
      units_total: 22000,
    } as const;

    expect(metaLineOf(backup, NOW)).toContain(
      '10.000 de 22.000 terminados; al reintentar sigue con los otros 12.000',
    );
  });

  it('calls a task that failed with no reason neither interrupted nor anything else', () => {
    const line = metaLineOf({ ...FAILED_DOWNLOAD, failure: null, offered: [] }, NOW);

    expect(line).toBe('Reserva Los Robles · 40 de 120');
  });

  it.each([
    ['Download', 40, 'recibiste 40 de 120; al reintentar sigue con las otras 80'],
    ['Upload', 119, '119 de 120 ya en la nube; al reintentar sigue con la otra'],
    ['ArchiveImport', 30, '30 de 120 terminadas; al reintentar sigue con las otras 90'],
    ['Evaluation', 6, '6 de 120 terminadas; al reintentar sigue con las otras 114'],
    ['Backup', 119, '119 de 120 terminados; al reintentar sigue con el otro'],
    ['Training', 9, '9 de 120 terminadas; al reintentar sigue desde el último punto de control'],
    ['Import', 120, '120 de 120 terminados'],
  ] as const)('says what a failed %s kept after %i units (UC-50 E1)', (kind, done, kept) => {
    const line = metaLineOf({ ...FAILED_DOWNLOAD, kind, units_done: done }, NOW);

    expect(line).toBe(`Reserva Los Robles · falló: se cortó la conexión · ${kept}`);
  });

  it.each([
    [{ organisation: null }, 'sigue con la próxima sincronización · 2 de 6 completas'],
    [{ units_done: null }, 'Reserva Los Robles · sigue con la próxima sincronización'],
  ])('leaves out of an accepted restart what the task lacks, %j (UC-50 V5.1)', (lacks, line) => {
    expect(restartedLineOf({ ...CANCELLED_UPLOAD, ...lacks })).toBe(line);
  });

  it('promises no retry to a task that offers none, or that finished no unit', () => {
    expect(metaLineOf({ ...FAILED_DOWNLOAD, offered: [] }, NOW)).toContain('· 40 de 120');
    expect(metaLineOf({ ...FAILED_DOWNLOAD, offered: [] }, NOW)).not.toContain('reintentar');
    expect(metaLineOf({ ...FAILED_DOWNLOAD, units_done: 0 }, NOW)).toContain('· 0 de 120');
    expect(metaLineOf({ ...FAILED_DOWNLOAD, units_done: 0 }, NOW)).not.toContain('reintentar');
  });

  it.each([
    [new Date(2026, 10, 16, 8, 0), 'cancelada hoy'],
    [new Date(2026, 10, 15, 8, 0), 'cancelada ayer'],
    [new Date(2026, 10, 13, 8, 0), 'cancelada el viernes'],
    // The present is a Monday, so the Monday of a week before says which one it is.
    [new Date(2026, 10, 9, 15, 0), 'cancelada el lunes pasado'],
  ])('names the day of a cancelled download, %s, as «%s» (UC-50 V5)', (end, day) => {
    const download = {
      ...CANCELLED_UPLOAD,
      kind: 'Download',
      daily_reminder: false,
      listed_until: listedAfter(end),
    } as const;

    expect(metaLineOf(download, NOW)).toContain(`· ${day} · 2 de 6 completas`);
  });
});

describe('the reading of times and sizes', () => {
  it('reads the durations that the core writes', () => {
    expect(secondsOf('PT2S')).toBe(2);
    expect(secondsOf('PT15M')).toBe(900);
    expect(secondsOf('P5DT7H12M30.5S')).toBe(5 * 86_400 + 7 * 3600 + 12 * 60 + 30.5);
    expect(secondsOf('P')).toBeUndefined();
    expect(secondsOf('PT')).toBeUndefined();
    expect(secondsOf('-PT2S')).toBeUndefined();
  });

  it('reads back every duration it could be given, whole days to seconds', () => {
    fc.assert(
      fc.property(
        fc.nat(400),
        fc.nat(23),
        fc.nat(59),
        fc.nat(59),
        (days, hours, minutes, seconds) => {
          const text = `P${String(days)}DT${String(hours)}H${String(minutes)}M${String(seconds)}S`;

          expect(secondsOf(text)).toBe(days * 86_400 + hours * 3600 + minutes * 60 + seconds);
        },
      ),
    );
  });

  it('rounds a time left to the largest unit at each edge, and says one unit in the singular', () => {
    expect(
      [0.2, 2, 59.4, 59.6, 89, 90, 3569, 3599, 3600, 5400, 86_399, 86_400 * 1.04, 86_400 * 5.3].map(
        timeLeftText,
      ),
    ).toEqual([
      'falta un segundo',
      'faltan unos 2 s',
      'faltan unos 59 s',
      'falta un minuto',
      'falta un minuto',
      'faltan unos 2 min',
      'faltan unos 59 min',
      'falta una hora',
      'falta una hora',
      'faltan unas 2 h',
      'falta un día',
      'falta un día',
      'faltan unos 5,3 días',
    ]);
  });

  it('says the days at the daily limit, one day in the singular', () => {
    expect([0.97, 1, 1.04, 1.06, 5.3].map(daysAtLimitText)).toEqual([
      'menos de un día al límite diario',
      'un día como mínimo al límite diario',
      'un día como mínimo al límite diario',
      '1,1 días como mínimo al límite diario',
      '5,3 días como mínimo al límite diario',
    ]);
  });

  it('says the hours that a cancel throws away', () => {
    expect([hoursText('PT20M'), hoursText('PT1H'), hoursText('PT14H')]).toEqual([
      'menos de una hora',
      'una hora',
      '14 horas',
    ]);
  });

  it('writes a size with its unit, as storages count it', () => {
    expect([sizeText(999), sizeText(55_000_000), sizeText(4_000_000_000_000)]).toEqual([
      '999 bytes',
      '55 MB',
      '4 TB',
    ]);
  });
});

describe('the pill and the heavy work', () => {
  it('names the first task under way with its share and how many more run or wait', () => {
    expect(pillOf(MAIN_TASKS)).toEqual({
      text: 'Ejecutando el modelo · 66 % · 1 más',
      state: PillState.Working,
    });
    // A task that waits leads the list, and one that runs behind it names the pill (QA-1).
    expect(pillOf([...WAITING_TASKS, nth(MAIN_TASKS, 1)])).toEqual({
      text: 'Ejecutando el modelo · 66 % · 2 más',
      state: PillState.Working,
    });
    expect(pillOf([nth(RETRY_TASKS, 1)]).state).toBe(PillState.Working);
  });

  it('says that PACHA waits, with no turning ring, when every active task waits (QA-1)', () => {
    expect(pillOf(WAITING_TASKS)).toEqual({ text: 'En cola · 1 más', state: PillState.Waiting });
    expect(pillOf([nth(WAITING_TASKS, 1)])).toEqual({
      text: 'Espera el límite diario',
      state: PillState.Waiting,
    });
    for (const list of [[], [nth(MAIN_TASKS, 0)], [FAILED_DOWNLOAD]]) {
      expect(pillOf(list)).toEqual({ text: 'Nada en segundo plano', state: PillState.Idle });
    }
  });

  it('keeps the computer awake only while a run of a model is under way', () => {
    expect(heavyWorkRuns(MAIN_TASKS)).toBe(true);
    expect(heavyWorkRuns(RETRY_TASKS)).toBe(false);
    expect(heavyWorkRuns(FAILED_TASKS)).toBe(false);
  });

  it('holds heavy work exactly when a training, evaluation or inference runs or stops', () => {
    fc.assert(
      fc.property(tasks, (list) => {
        const expected = list.some(
          (task) =>
            ['Training', 'Evaluation', 'Inference'].includes(task.kind) &&
            ['Running', 'Stopping'].includes(task.state),
        );

        expect(heavyWorkRuns(list)).toBe(expected);
      }),
    );
  });
});
