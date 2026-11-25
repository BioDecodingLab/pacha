/**
 * Invented tasks and notices for the tests and the stories, after the scenarios of UC-50 and
 * UC-51 V2 with invented names (D-1082).
 */

import { personId } from '../../api/current-person.tsx';
import type { components } from '../../../shared/api/schema.ts';
import type { BackgroundTask } from './task-view.ts';

type Notice = components['schemas']['Notice'];

/** The person of every fixture. */
export const MEMBER = personId('0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182');

/** The present of every fixture: Monday 16 November 2026 at 11:00 in the morning. */
export const NOW = new Date(2026, 10, 16, 11, 0);

const ORGANISATION = 'Reserva Los Robles';

/**
 * Makes a task, with no progress and no action unless the case gives them.
 *
 * @param task - The task's identifier.
 * @param fields - The fields that the case sets.
 * @returns The task as the core gives it.
 */
export function aTask(task: string, fields: Partial<BackgroundTask>): BackgroundTask {
  return {
    task,
    kind: 'Import',
    organisation: ORGANISATION,
    state: 'Running',
    units_done: null,
    units_total: null,
    time_left: null,
    speed: null,
    days_left_at_limit: null,
    room_on_this_computer: null,
    result: null,
    failure: null,
    kept: null,
    listed_until: null,
    daily_reminder: false,
    waits_for_other_person: false,
    restart_reason: null,
    offered: [],
    ...fields,
  };
}

const IN_FIVE_DAYS = new Date(2026, 10, 21, 10, 0).toISOString();

/**
 * Gives the day a task that ended at a moment leaves the list, seven days later, as the core
 * does for a finished or cancelled task (UC-50 main.2).
 *
 * @param end - When the task ended.
 * @returns The day the task leaves the list, as the core writes it.
 */
export function listedAfter(end: Date): string {
  return new Date(end.getTime() + 7 * 86_400_000).toISOString();
}

/** The main flow of UC-50: an import finished, the model on its card, the upload and a sync. */
export const MAIN_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000001', {
    state: 'Finished',
    units_done: 6,
    units_total: 6,
    result: '6 fotos',
    listed_until: listedAfter(new Date(2026, 10, 16, 10, 52)),
  }),
  aTask('00000000-0000-4000-8000-000000000002', {
    kind: 'Inference',
    units_done: 4,
    units_total: 6,
    time_left: 'PT2S',
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000003', {
    kind: 'Upload',
    units_done: 1,
    units_total: 6,
    time_left: 'PT15M',
    days_left_at_limit: 0.1,
    room_on_this_computer: 55_000_000,
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000004', {
    kind: 'Synchronisation',
    state: 'Finished',
    units_done: 1,
    units_total: 1,
    listed_until: listedAfter(new Date(2026, 10, 16, 10, 40)),
  }),
];

/**
 * UC-50 V1: a cancelled training run, an evaluation that warns, a discarded dataset, a sync and
 * an archive import that keeps its finished cards. The core sends `kept` for every cancelled or
 * stopping task, as the units it had finished, and a time left for every task with units done and
 * a total, whatever its state.
 */
export const CANCEL_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000011', {
    kind: 'Training',
    organisation: 'Grupo de ecología',
    state: 'Failed',
    failure: 'cancelada',
    units_done: 9,
    units_total: 24,
    time_left: 'PT25H',
    kept: '9',
    listed_until: IN_FIVE_DAYS,
  }),
  aTask('00000000-0000-4000-8000-000000000012', {
    kind: 'Evaluation',
    units_done: 6,
    units_total: 10,
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000013', {
    kind: 'DatasetGeneration',
    state: 'Cancelled',
    kept: '0',
    listed_until: IN_FIVE_DAYS,
  }),
  aTask('00000000-0000-4000-8000-000000000014', {
    kind: 'Synchronisation',
    organisation: 'Grupo de ecología',
    units_done: 1,
    units_total: 2,
  }),
  aTask('00000000-0000-4000-8000-000000000015', {
    kind: 'ArchiveImport',
    state: 'Cancelled',
    units_done: 30,
    units_total: 40,
    time_left: 'PT20M',
    kept: '30',
    listed_until: IN_FIVE_DAYS,
  }),
];

/** UC-50 V2 and E2: an export that starts again, one that continues, one that stops safely. */
export const RETRY_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000021', {
    kind: 'Export',
    units_done: 1,
    units_total: 20,
    restart_reason: 'Anonymisation',
    offered: ['Cancel'],
  }),
  aTask('00000000-0000-4000-8000-000000000022', {
    kind: 'Export',
    state: 'Stopping',
    units_done: 11,
    units_total: 20,
    kept: '11',
  }),
];

/**
 * UC-50 E1 and V4: a failed download, an interrupted import, a dismissed upload. Each keeps the
 * time left that the core computed before it stopped.
 */
export const FAILED_TASKS: readonly BackgroundTask[] = [
  aTask('00000000-0000-4000-8000-000000000031', {
    kind: 'Download',
    state: 'Failed',
    failure: 'se cortó la conexión',
    units_done: 40,
    units_total: 120,
    time_left: 'PT2M',
    offered: ['Retry', 'Dismiss'],
  }),
  aTask('00000000-0000-4000-8000-000000000032', {
    state: 'Interrupted',
    units_done: 211,
    units_total: 400,
    time_left: 'PT9M',
    offered: ['Retry', 'Dismiss'],
  }),
  aTask('00000000-0000-4000-8000-000000000033', {
    kind: 'Upload',
    state: 'Cancelled',
    units_done: 2,
    units_total: 6,
    time_left: 'PT40M',
    kept: '2',
    daily_reminder: true,
    offered: ['StartAgain'],
  }),
  aTask('00000000-0000-4000-8000-000000000034', {
    kind: 'Inference',
    state: 'Queued',
    organisation: null,
    waits_for_other_person: true,
  }),
];

/**
 * Makes a notice raised at a time of the fixture's days.
 *
 * @param notice - The notice's identifier.
 * @param text - The notice's text.
 * @param raised - When it was raised.
 * @param read - Whether the person marked it read.
 * @returns The notice as the core gives it.
 */
export function aNotice(notice: string, text: string, raised: Date, read = false): Notice {
  return {
    kind: 'DoubtAnswered',
    reason: null,
    assignment: null,
    field: null,
    notice,
    text,
    read,
    raised_at: raised.toISOString(),
  };
}

/** The notices of UC-51 V2: two unread today, one read yesterday. */
export const NOTICES: readonly Notice[] = [
  aNotice(
    '00000000-0000-4000-8000-000000000101',
    'Las fotos de tu lote ya están en tu computadora',
    new Date(2026, 10, 16, 9, 12),
  ),
  aNotice(
    '00000000-0000-4000-8000-000000000102',
    'El conteo de la secuencia RIV03_R1-0398 se reabrió y necesita más respuestas',
    new Date(2026, 10, 16, 8, 40),
  ),
  aNotice(
    '00000000-0000-4000-8000-000000000103',
    'Respondieron tu duda sobre la secuencia RIV03_R1-0412',
    new Date(2026, 10, 15, 18, 5),
    true,
  ),
];

/**
 * Gives one item of a fixture's list, so a test names it by its place.
 *
 * @param items - The list.
 * @param index - The item's place, from 0.
 * @returns The item.
 * @throws Error when the list holds no item at that place, a fault of the test.
 */
export function nth<T>(items: readonly T[], index: number): T {
  const item = items[index];
  if (item === undefined) {
    throw new Error(`The list holds no item at place ${String(index)}.`);
  }
  return item;
}
