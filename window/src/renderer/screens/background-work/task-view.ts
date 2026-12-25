/**
 * The rules that turn the core's background tasks into what the dialog and the pill show.
 *
 * The functions here are pure: each takes a task, or the list, and gives words, counts or a
 * choice, so the unit and property tests check every rule without drawing anything (C18 of
 * D-1066). The core decides which actions a task allows; the window only shows them (UC-50).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { BackgroundTask } from '../../../shared/heavy-work.ts';
import { calendarDayOf } from '../../text/calendar-day.ts';
import {
  cancelledOnText,
  checkpointText,
  completePhotosText,
  daysAtLimitText,
  finishedText,
  hoursWords,
  keptCardsText,
  keptForRetryText,
  listedText,
  restartText,
  stoppedText,
  roomText,
  STATE_LABEL,
  TASK_DOING,
  TimeUnit,
  timeLeftWords,
  unitsText,
  WORK,
} from './texts.ts';

export type { BackgroundTask };

type TaskState = components['schemas']['TaskState'];

/** The four filters of the dialog, as the Figma's chips name them. */
export const TaskFilter = {
  /** Every task. */
  All: 'all',
  /** The tasks running, waiting or stopping. */
  Active: 'active',
  /** The tasks that ended well. */
  Finished: 'finished',
  /** The tasks that failed, were interrupted or were cancelled, each with its reason. */
  Failed: 'failed',
} as const;

/** One of the four filters. */
export type TaskFilter = (typeof TaskFilter)[keyof typeof TaskFilter];

const ACTIVE_STATES: ReadonlySet<TaskState> = new Set([
  'Running',
  'Queued',
  'WaitingForDailyLimit',
  'Stopping',
]);

// The dialog's footnote puts cancelled and interrupted tasks under «Fallidas», with their reason
// (Figma frame 51:2836).
const FAILED_STATES: ReadonlySet<TaskState> = new Set(['Failed', 'Interrupted', 'Cancelled']);

/**
 * Tells which filter a task belongs to, besides «Todas».
 *
 * @param task - The task.
 * @returns The filter of its state.
 */
export function filterOf(task: BackgroundTask): Exclude<TaskFilter, 'all'> {
  if (ACTIVE_STATES.has(task.state)) {
    return TaskFilter.Active;
  }
  return FAILED_STATES.has(task.state) ? TaskFilter.Failed : TaskFilter.Finished;
}

/**
 * Keeps the tasks of one filter, in the core's order.
 *
 * @param tasks - The whole list.
 * @param filter - The chosen filter.
 * @returns The tasks that the filter shows.
 */
export function tasksOf(
  tasks: readonly BackgroundTask[],
  filter: TaskFilter,
): readonly BackgroundTask[] {
  return filter === TaskFilter.All ? tasks : tasks.filter((task) => filterOf(task) === filter);
}

/**
 * Counts the tasks of each filter, for the chips.
 *
 * @param tasks - The whole list.
 * @returns The count of each filter; «Todas» counts every task.
 */
export function countsOf(tasks: readonly BackgroundTask[]): Readonly<Record<TaskFilter, number>> {
  const counts = { all: tasks.length, active: 0, finished: 0, failed: 0 };
  for (const task of tasks) {
    counts[filterOf(task)] += 1;
  }
  return counts;
}

// The core names a cancelled training run by this reason, since the run ends Failed and keeps
// its checkpoint seven days (UC-50 V1.2; D-816).
const CANCELLED_RUN_REASON = 'cancelada';

/**
 * Tells whether the task is a training run that the person cancelled.
 *
 * @param task - The task.
 * @returns True for a run that ended Failed with the reason «cancelada».
 */
export function isCancelledRun(task: BackgroundTask): boolean {
  return (
    task.kind === 'Training' && task.state === 'Failed' && task.failure === CANCELLED_RUN_REASON
  );
}

/**
 * Gives the badge of the task's state.
 *
 * @param task - The task.
 * @returns The badge's text, such as «En curso» or «Fallida · cancelada».
 */
export function stateLabelOf(task: BackgroundTask): string {
  return isCancelledRun(task) ? WORK.cancelledRun : STATE_LABEL[task.state];
}

/**
 * Tells whether the progress of the task warns, as a failed or interrupted task does.
 *
 * @param task - The task.
 * @returns True when the bar turns red.
 */
export function progressWarns(task: BackgroundTask): boolean {
  return task.state === 'Failed' || task.state === 'Interrupted';
}

const DURATION = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$/u;

/**
 * Reads an ISO 8601 duration as the core writes it, such as «PT15M» or «P5DT3H».
 *
 * @param text - The duration.
 * @returns The seconds, or undefined for a text that is no duration this rule reads.
 */
export function secondsOf(text: string): number | undefined {
  const match = DURATION.exec(text);
  if (match === null || text === 'P' || text.endsWith('T')) {
    return undefined;
  }
  // A part that the duration leaves out, such as the hours of «PT15M», reads as NaN, which
  // counts as zero.
  const [days = 0, hours = 0, minutes = 0, seconds = 0] = match
    .slice(1)
    .map((part) => Number(part))
    .map((value) => (Number.isNaN(value) ? 0 : value));
  return days * 86_400 + hours * 3600 + minutes * 60 + seconds;
}

/**
 * Says a time left in rough words, as the Figma does: «faltan unos 15 min».
 *
 * @param seconds - The time left.
 * @returns The phrase, rounded to the largest unit that fits.
 */
export function timeLeftText(seconds: number): string {
  // Each unit is chosen after rounding, so 59.6 s reads «falta un minuto» and no line reads
  // «60 s», «60 min» or «24 h».
  const wholeSeconds = Math.max(1, Math.round(seconds));
  if (wholeSeconds < 60) {
    return timeLeftWords(wholeSeconds, TimeUnit.Seconds);
  }
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) {
    return timeLeftWords(minutes, TimeUnit.Minutes);
  }
  const hours = Math.round(seconds / 3600);
  if (hours < 24) {
    return timeLeftWords(hours, TimeUnit.Hours);
  }
  // Days keep one decimal, as the Figma's «5,3 días» does.
  return timeLeftWords(Math.round(seconds / 8640) / 10, TimeUnit.Days);
}

/**
 * Says how many hours a cancel throws away, for the warning of UC-50 V1.1.
 *
 * @param text - The duration that the core gives.
 * @returns The hours in words, such as «14 horas», or «menos de una hora».
 */
export function hoursText(text: string): string {
  return hoursWords(Math.round((secondsOf(text) ?? 0) / 3600));
}

const SIZE_UNITS = ['bytes', 'KB', 'MB', 'GB', 'TB'] as const;

/**
 * Says a size in bytes with the unit that fits, as «55 MB».
 *
 * @param bytes - The size; PACHA counts 1,000 bytes to the kilobyte, as the storages do.
 * @returns The size in words.
 */
export function sizeText(bytes: number): string {
  let value = bytes;
  let unit = 0;
  while (value >= 1000 && unit < SIZE_UNITS.length - 1) {
    value /= 1000;
    unit += 1;
  }
  const shown = value.toLocaleString('es', { maximumFractionDigits: value < 10 ? 1 : 0 });
  return `${shown} ${SIZE_UNITS[unit] ?? 'TB'}`;
}

const DAY_MS = 86_400_000;

// A finished or cancelled task stays listed seven days from its end (UC-50 main.2; D-573). The
// contract's task carries no end time, so the window counts back from the day it leaves the list.
const LISTED_DAYS = 7;

/**
 * Tells when a finished task ended.
 *
 * @param task - The task.
 * @returns The moment, or undefined for a task that has not finished or a day the core omits.
 */
export function finishedAt(task: BackgroundTask): Date | undefined {
  const leaves = task.listed_until === null ? Number.NaN : Date.parse(task.listed_until);
  if (task.state !== 'Finished' || Number.isNaN(leaves)) {
    return undefined;
  }
  return new Date(leaves - LISTED_DAYS * DAY_MS);
}

// The core sends a count of whole units for every cancelled task, yet only two kinds name what
// they keep with it: an archive import its finished cards, and a cancelled training run its
// checkpoint (UC-50 V1.2; D-816).
function keptCount(task: BackgroundTask): number {
  const kept = task.kept === null ? 0 : Number(task.kept);
  return Number.isInteger(kept) && kept > 0 ? kept : 0;
}

function keepsCards(task: BackgroundTask): boolean {
  return task.kind === 'ArchiveImport' && task.state === 'Cancelled' && keptCount(task) > 0;
}

// A cancelled photo transfer stays stopped until she starts it again, and the restart skips the
// photos already complete, so the photos it moved stay (UC-50 V1.2, V5).
const PHOTO_TRANSFERS: ReadonlySet<BackgroundTask['kind']> = new Set(['Upload', 'Download']);

function keepsPhotos(task: BackgroundTask): boolean {
  return PHOTO_TRANSFERS.has(task.kind) && task.state === 'Cancelled' && (task.units_done ?? 0) > 0;
}

/**
 * Tells whether a cancelled task kept nothing of what it had done, such as an import dismissed
 * at 211 of its 400 files (UC-50 V1.2, V4.2).
 *
 * @param task - The task.
 * @returns True for a cancelled task with no finished card, no photo moved and no reminder.
 */
export function isDiscardedWhole(task: BackgroundTask): boolean {
  return (
    task.state === 'Cancelled' && !task.daily_reminder && !keepsCards(task) && !keepsPhotos(task)
  );
}

function keptParts(task: BackgroundTask): string[] {
  const kept = keptCount(task);
  if (kept > 0 && isCancelledRun(task)) {
    return [checkpointText(kept.toString())];
  }
  return keepsCards(task) ? [keptCardsText(kept)] : [];
}

// The kinds that only wait on the network, which PACHA carries on by itself after a restart
// (NETWORK_KINDS of the Desktop shell; UC-50 V3.1; D-571, D-572).
const NETWORK_KINDS: ReadonlySet<BackgroundTask['kind']> = new Set([
  'Upload',
  'Download',
  'NotaryStamp',
  'EpicollectFetch',
]);

function isCancelledTransfer(task: BackgroundTask): boolean {
  return PHOTO_TRANSFERS.has(task.kind) && task.state === 'Cancelled';
}

// What a failed or interrupted task kept, in place of its count, when the core offers a retry
// that continues from it (UC-50 E1, V3). A task with no retry, such as a damaged checkpoint,
// keeps its plain count, since no line may promise a retry that the core does not offer.
function keptForRetry(task: BackgroundTask): string | undefined {
  const { units_done: done, units_total: total } = task;
  if (!task.offered.includes('Retry') || done === null || total === null || done <= 0) {
    return undefined;
  }
  return keptForRetryText(task.kind, done, total);
}

// The count of a row. A finished task says when it ended in place of its count, as the Figma's
// rows do, and a task discarded whole has no count left to show (frame 398:88275, V1 and V4).
function countPart(task: BackgroundTask): string | undefined {
  const { units_done: done, units_total: total } = task;
  if (done === null || total === null || task.state === 'Finished' || isDiscardedWhole(task)) {
    return undefined;
  }
  if (isCancelledTransfer(task)) {
    return completePhotosText(done, total);
  }
  return keptForRetry(task) ?? unitsText(done, total);
}

// The parts that only a task with its own progress shows: a task that waits behind another
// person's shows none of them (D-936).
function progressParts(task: BackgroundTask): string[] {
  const count = countPart(task);
  const parts: string[] = count === undefined ? [] : [count];
  const left = task.time_left === null ? undefined : secondsOf(task.time_left);
  if (left !== undefined && ACTIVE_STATES.has(task.state)) {
    parts.push(timeLeftText(left));
  }
  if (task.days_left_at_limit !== null) {
    parts.push(daysAtLimitText(task.days_left_at_limit));
  }
  if (task.room_on_this_computer !== null) {
    parts.push(roomText(sizeText(task.room_on_this_computer)));
  }
  return parts;
}

// Why a task stopped that nobody stopped. A cancelled run of training says it in its badge.
function stopReasonParts(task: BackgroundTask): string[] {
  if (isCancelledRun(task)) {
    return [];
  }
  const interrupted = task.state === 'Interrupted';
  if (task.failure !== null) {
    return [stoppedText(task.failure, interrupted)];
  }
  return interrupted ? [WORK.interruptedByRestart] : [];
}

// The day of a cancelled photo transfer, the one cancelled task that reaches this rule with
// something kept. The task gives the day only when it says until when the row stays listed; an
// upload stays until its photos are up, so it gives none (D-573, D-936).
function cancelDayParts(task: BackgroundTask, now: Date): string[] {
  if (task.listed_until === null) {
    return [];
  }
  const cancelled = new Date(Date.parse(task.listed_until) - LISTED_DAYS * DAY_MS);
  return [cancelledOnText(cancelled, now)];
}

// What the state says before the count: a stop at a safe point, a turn in the queue, a reason,
// an end.
function stateParts(task: BackgroundTask, now: Date): string[] {
  switch (task.state) {
    case 'Running':
      return NETWORK_KINDS.has(task.kind) ? [WORK.continuesAlone] : [];
    case 'Queued':
      return [WORK.queued];
    case 'WaitingForDailyLimit':
      return [WORK.waitingForLimit];
    case 'Stopping':
      return [WORK.stopping];
    case 'Finished': {
      const end = finishedAt(task);
      return end === undefined ? [] : [finishedText(end, calendarDayOf(end, now))];
    }
    case 'Failed':
    case 'Interrupted':
      return stopReasonParts(task);
    case 'Cancelled':
      if (keepsCards(task)) {
        return [WORK.discardedCard];
      }
      return isDiscardedWhole(task) ? [WORK.discarded] : cancelDayParts(task, now);
  }
}

/**
 * Writes the grey line under a task's title, as the Figma's rows do.
 *
 * @param task - The task.
 * @param now - The present, which tells the day a finished task ended and how many days a
 *   cancelled one stays listed.
 * @returns The parts of the line, joined by « · ».
 */
export function metaLineOf(task: BackgroundTask, now: Date): string {
  if (task.waits_for_other_person) {
    // A person never learns the name, organisation or progress of another person's task on a
    // shared computer (UC-50 main.2; D-936).
    return WORK.waitsForOther;
  }
  const parts: string[] = [];
  if (task.organisation !== null) {
    parts.push(task.organisation);
  }
  if (task.restart_reason !== null && ACTIVE_STATES.has(task.state)) {
    parts.push(restartText(task.restart_reason));
  }
  parts.push(...stateParts(task, now), ...progressParts(task));
  // The reminder closes the line of a cancelled upload, after its photos (frame 398:88275, V5).
  if (task.daily_reminder) {
    parts.push(WORK.reminder);
  }
  if (task.result !== null && task.state === 'Finished') {
    parts.push(task.result);
  }
  parts.push(...keptParts(task));
  if (
    !task.offered.includes('Cancel') &&
    task.kind === 'Synchronisation' &&
    task.state === 'Running'
  ) {
    parts.push(WORK.notCancellable);
  }
  // A finished task says when it ended; a cancelled one says how long it stays, as the case
  // frames of UC-50 V1 do (Figma 51:2836, 398:88275).
  if (task.listed_until !== null && (task.state === 'Cancelled' || isCancelledRun(task))) {
    const days = Math.ceil((Date.parse(task.listed_until) - now.getTime()) / DAY_MS);
    if (days >= 1) {
      parts.push(listedText(days));
    }
  }
  return parts.join(' · ');
}

/**
 * Writes the grey line of a cancelled photo transfer whose restart the core accepted. The list
 * still shows it cancelled until the next synchronisation takes it up, so the line says so in
 * place of the cancel, its reminder and the days it stays (UC-50 V5.1; D-370, D-1117).
 *
 * @param task - The cancelled transfer.
 * @returns The parts of the line, joined by « · ».
 */
export function restartedLineOf(task: BackgroundTask): string {
  const organisation = task.organisation === null ? [] : [task.organisation];
  const count = countPart(task);
  const photos = count === undefined ? [] : [count];
  return [...organisation, WORK.restartAccepted, ...photos].join(' · ');
}

/**
 * Tells whether the task has a share of progress to draw.
 *
 * @param task - The task.
 * @returns True when the core gives both counts, the total is above zero and the task was not
 *   discarded whole, since such a task has no progress left (frame 398:88275, cases V1 and V4).
 */
export function hasProgress(task: BackgroundTask): boolean {
  return (
    task.units_done !== null &&
    task.units_total !== null &&
    task.units_total > 0 &&
    !isDiscardedWhole(task)
  );
}

/** What the pill tells at a glance (QA-1). */
export const PillState = {
  /** A task runs or is stopping at a safe point. */
  Working: 'working',
  /** Tasks wait for their turn or for the storage's daily limit, and none runs. */
  Waiting: 'waiting',
  /** No task runs or waits. */
  Idle: 'idle',
} as const;

/** One of the states of the pill. */
export type PillState = (typeof PillState)[keyof typeof PillState];

/** What the pill of the top bar says. */
export interface PillSummary {
  /** The text of the pill, such as «Importando · 62 %». */
  readonly text: string;
  /** Whether PACHA works, waits or does neither, which draws the ring. */
  readonly state: PillState;
}

const WORKING_STATES: ReadonlySet<TaskState> = new Set(['Running', 'Stopping']);

/**
 * Sums up the list in the pill: the first task running, with its share, and how many more run or
 * wait. A list whose tasks only wait says so, since a volunteer must tell working from waiting
 * at a glance (QA-1).
 *
 * @param tasks - The whole list.
 * @returns The pill's text and state.
 */
export function pillOf(tasks: readonly BackgroundTask[]): PillSummary {
  const active = tasks.filter((task) => ACTIVE_STATES.has(task.state));
  const working = active.find((task) => WORKING_STATES.has(task.state));
  const first = working ?? active[0];
  if (first === undefined) {
    return { text: WORK.nothingRunning, state: PillState.Idle };
  }
  let text = working === undefined ? STATE_LABEL[first.state] : TASK_DOING[first.kind];
  if (working !== undefined && hasProgress(first)) {
    text += shareText(first);
  }
  if (active.length > 1) {
    text += ` · ${(active.length - 1).toString()} más`;
  }
  return { text, state: working === undefined ? PillState.Waiting : PillState.Working };
}

function shareText({ units_done: done, units_total: total }: BackgroundTask): string {
  return done === null || total === null
    ? ''
    : ` · ${Math.floor((100 * done) / total).toString()} %`;
}
