/**
 * The rules of what PACHA tells the coordinator before it copies anything: what stops the import
 * (UC-14 V2, E8, E9, E14, E18), which visits the card lacks (V11) and where the files outside
 * the period may go (E2).
 *
 * The rules need no React, so each one has a test of its own.
 */

import type { components } from '../../../shared/api/schema.ts';
import type { SelectOption } from '../../components/SelectField.tsx';
import { CallOutcome, type OperationPath, type OperationResult } from '../../api/local-api.ts';
import { pageLocale } from '../../language.ts';
import { localDay, offsetSuffix } from '../field-register/view.ts';
import { realTimeOf } from './import-flow.ts';
import { dayLabel, durationSeconds } from './format.ts';
import { INTERVAL } from './texts.ts';

type Schemas = components['schemas'];

/** The location that the core reads for a folder of this computer (ArchiveImport uses the same). */
export const THIS_COMPUTER = 'this computer';

/**
 * Says whether every file of the card is already recorded (UC-14 V2).
 *
 * @param recorded - The files that count_files_already_imported counted.
 * @param fileCount - The files of the card.
 * @returns Whether nothing is left to import.
 */
export function wholeCardRecorded(recorded: number, fileCount: number): boolean {
  return recorded >= fileCount;
}

/**
 * Says whether the card would leave less than the minimum free on this computer (UC-14 E8).
 *
 * The core refuses the import on the same rule, card size more than free space less the
 * minimum, so the screen and import_card agree on a card that just fits.
 *
 * @param check - The sizes that get_free_space_check gave.
 * @returns Whether the copy would leave less than the minimum.
 */
export function lacksRoom(check: Schemas['FreeSpaceCheck']): boolean {
  return check.free_space - check.card_size < check.minimum_free;
}

/**
 * Writes the minimum that PACHA keeps free, which the core counts in binary units.
 *
 * @param bytes - The minimum, such as 2 147 483 648.
 * @returns Text such as «2 GB», the figure that UC-14 E8 names.
 */
export function minimumLabel(bytes: number): string {
  return `${(bytes / 1024 ** 3).toLocaleString(pageLocale('es-ES'), { maximumFractionDigits: 1 })}\u00a0GB`;
}

/**
 * Words what is wrong with a grouping interval (UC-14 E9.1).
 *
 * @param check - The answer of get_grouping_interval_check.
 * @returns The message for the field, or undefined for an interval the core accepts.
 */
export function intervalProblem(check: Schemas['GroupingIntervalCheck']): string | undefined {
  if (check.valid) {
    return undefined;
  }
  const limit = durationSeconds(check.minimum_exclusive) ?? 0;
  return INTERVAL.above(limit);
}

/**
 * Says whether the core refused to read the card's folder, so the card may be lost, broken or
 * kept by a storage provider (UC-14 E14, E18).
 *
 * The core's refusal names get_card_reading_problem as the query that gives the reason, which
 * sets it apart from the other refusals of an input.
 *
 * @param result - How get_card_import_preview ended.
 * @returns Whether the folder could not be read.
 */
export function unreadableFolder<P extends OperationPath>(result: OperationResult<P>): boolean {
  if (result.outcome !== CallOutcome.Refused) {
    return false;
  }
  const { problems } = (result.refusal as { body: unknown }).body as {
    problems?: readonly { message?: unknown }[];
  };
  return (problems ?? []).some(
    ({ message }) => typeof message === 'string' && message.includes('get_card_reading_problem'),
  );
}

/**
 * Reads the date and time she typed as the card's first photo, on this computer's clock.
 *
 * No operation gives the time of the first photo before the card's visits are in PACHA, so she
 * reads it on the card, and the time takes the offset of this computer on that day.
 *
 * @param local - The field's value, such as `2025-03-01T08:14`.
 * @returns The time with seconds and offset, or undefined for an empty or half-typed field.
 */
export function withLocalOffset(local: string): string | undefined {
  const minutes = -new Date(local).getTimezoneOffset();
  return Number.isNaN(minutes) ? undefined : realTimeOf(local, offsetSuffix(minutes));
}

/**
 * Gives the entry that the card goes to: the first visit after the first photo that took a card
 * out, which is any visit but a placement (D-664, D-683).
 *
 * @param entries - The proposed entries, in the order of their visits.
 * @param firstPhoto - The time of the card's first photo.
 * @returns The identifier of the entry, or undefined when no visit took a card out after it.
 */
export function takingOutEntry(
  entries: readonly Schemas['EntryOffer'][],
  firstPhoto: string,
): string | undefined {
  const after = Date.parse(firstPhoto);
  return entries.find((entry) => entry.action !== 'placement' && Date.parse(entry.moment) > after)
    ?.entry;
}

// The day of a moment on this computer's calendar, as the core takes a day (QFR-5).
function dayOnThisComputer(moment: Date): string {
  return localDay(moment.toISOString(), -moment.getTimezoneOffset());
}

/**
 * Gives the period that the list of other entries of the station covers.
 *
 * It starts one year before the card's first photo, which reaches the placement of a deployment
 * that ran for a season, and ends today, which reaches every later visit.
 *
 * @param firstPhoto - The time of the card's first photo.
 * @param now - The present.
 * @returns The first and last day that list_unregistered_entries reads.
 */
export function entryPeriod(firstPhoto: string, now: Date): Schemas['Period'] {
  const start = new Date(Date.parse(firstPhoto));
  start.setFullYear(start.getFullYear() - 1);
  return { start: dayOnThisComputer(start), end: dayOnThisComputer(now) };
}

/** Why the entries she would register cannot form one deployment (D-649, D-652). */
export const EntrySetProblem = {
  TwoCameras: 'two-cameras',
  SwapOrRelocation: 'swap-or-relocation',
  SecondPlacement: 'second-placement',
  AfterRetrieval: 'after-retrieval',
  NoPlacement: 'no-placement',
  /** The placement is in PACHA already, so its other visits belong to the register's screen. */
  PartlyRegistered: 'partly-registered',
} as const;

/** One of the values of {@link EntrySetProblem}. */
export type EntrySetProblem = (typeof EntrySetProblem)[keyof typeof EntrySetProblem];

/**
 * Says why the core would refuse to build one deployment from the entries she would register.
 *
 * register_deployment_from_entries builds the deployment only from a placement and the
 * revisions and retrieval that follow it, of one camera, and answers any other set with a
 * fault, so the screen says what is wrong before she sends it (D-649, D-652).
 *
 * @param entries - The entries she keeps, in the order of their visits.
 * @returns The first problem, or undefined for a set that forms one deployment or is empty.
 */
export function entrySetProblem(
  entries: readonly Schemas['EntryOffer'][],
): EntrySetProblem | undefined {
  const sent = entries.filter((entry) => !entry.registered);
  const actions = sent.map((entry) => entry.action);
  if (actions.length === 0) {
    return undefined;
  }
  if (new Set(sent.map((entry) => entry.camera_label)).size > 1) {
    return EntrySetProblem.TwoCameras;
  }
  if (actions.some((action) => action === 'swap' || action === 'relocation')) {
    return EntrySetProblem.SwapOrRelocation;
  }
  if (actions.slice(1).includes('placement')) {
    return EntrySetProblem.SecondPlacement;
  }
  if (actions.slice(0, -1).includes('retrieval')) {
    return EntrySetProblem.AfterRetrieval;
  }
  if (actions[0] !== 'placement') {
    return entries.some((entry) => entry.registered && entry.action === 'placement')
      ? EntrySetProblem.PartlyRegistered
      : EntrySetProblem.NoPlacement;
  }
  return undefined;
}

/**
 * Gives the entries she registers: those of the proposal and those she added, without the ones
 * she removed and the ones that PACHA already holds (UC-14 V11.2, D-654).
 *
 * @param entries - The entries of the proposal and those she added, in the order shown.
 * @param removed - The entries she removed.
 * @returns The identifiers that register_deployment_from_entries reads.
 */
export function entriesToRegister(
  entries: readonly Schemas['EntryOffer'][],
  removed: ReadonlySet<string>,
): readonly string[] {
  return entries
    .filter((entry) => !entry.registered && !removed.has(entry.entry))
    .map((entry) => entry.entry);
}

/**
 * Gives the other deployments where the files outside the period may go (UC-14 E2.2).
 *
 * @param deployments - The deployments that list_deployments gave, if the screen read them.
 * @param taking - The deployment of the visit that takes the card, which «Este despliegue» names.
 * @returns One option per other deployment, with its code, station and first day, or undefined
 *   while the list is not read.
 */
export function deploymentOptions(
  deployments: readonly Schemas['DeploymentSummary'][] | undefined,
  taking: string,
): readonly SelectOption<string>[] | undefined {
  return deployments
    ?.filter(({ deployment }) => deployment !== taking)
    .map(({ deployment, code, place, start }) => ({
      value: deployment,
      label: [code, place?.location_name ?? place?.code, dayLabel(start)]
        .filter((part) => part !== null && part !== undefined)
        .join(' · '),
    }));
}
