/**
 * The rules of the import screen that need no React: what the screen asks the core, and what
 * still stops the coordinator from importing.
 *
 * The screen reads the card twice or more before it copies anything: once with what she gave
 * at step 1, then again each time she changes the grouping interval, picks another visit or
 * corrects the clock, because the core alone counts the sequences and the period (UC-14 main.2,
 * E4.4). The confirmation repeats the last request she saw and names the visit she confirmed or
 * chose, so the import makes what the preview showed (UC-14 main.3).
 */

import type { components } from '../../../shared/api/schema.ts';
import { isoDuration } from './format.ts';

type Schemas = components['schemas'];

/** The grouping interval that PACHA proposes unless the coordinator changes it (D-260). */
export const DEFAULT_INTERVAL_SECONDS = 30;

/** What the coordinator has chosen so far on the screen. */
export interface ImportChoices {
  /** The card's folder, such as `E:\DCIM\ST03_R1`. */
  readonly folder: string;
  /** Whether the files are time-lapse photos, each a sequence of its own (UC-14 V4, D-680). */
  readonly timeLapse: boolean;
  /** The grouping interval in seconds, more than 0. */
  readonly intervalSeconds: number;
  /** The visit she chose in place of the one PACHA found, if any (UC-14 main.3). */
  readonly visit: Schemas['CardVisit'] | undefined;
  /** Whether she placed the files outside the period in this deployment (UC-14 E2.2). */
  readonly outsideHere: boolean;
  /** The real time of each control photo, or null where she says none is known (UC-14 E4.2). */
  readonly controlPhotoTimes: ReadonlyMap<string, string | null>;
  /** Whether the card was read again with the control photos' times (UC-14 E4.4). */
  readonly clockCorrected: boolean;
}

/**
 * Gives the choices of a card just given at step 1.
 *
 * @param folder - The card's folder.
 * @param timeLapse - Whether the files are time-lapse photos.
 * @returns The choices, with the default interval and nothing else decided.
 */
export function firstChoices(folder: string, timeLapse: boolean): ImportChoices {
  return {
    folder: folder.trim(),
    timeLapse,
    intervalSeconds: DEFAULT_INTERVAL_SECONDS,
    visit: undefined,
    outsideHere: false,
    controlPhotoTimes: new Map(),
    clockCorrected: false,
  };
}

/**
 * Gives the visit that takes the card: the one she chose, else the one PACHA found.
 *
 * A reading with a chosen deployment still answers that deployment's first visit, so the screen
 * keeps her choice itself; otherwise a later visit of the same deployment would be lost.
 *
 * @param choices - What the coordinator chose.
 * @param preview - What the core read on the card.
 * @returns The visit that the import and its result name.
 */
export function takingVisit(
  choices: ImportChoices,
  preview: Schemas['CardImportPreview'],
): Schemas['CardVisit'] {
  return choices.visit ?? preview.visit;
}

/**
 * Gives every visit that may have taken the card out, the one PACHA found first.
 *
 * @param preview - What the core read on the card.
 * @returns The visit PACHA found, then the other candidates (UC-14 main.3).
 */
export function cardVisits(preview: Schemas['CardImportPreview']): readonly Schemas['CardVisit'][] {
  return [preview.visit, ...preview.other_visit_candidates];
}

/**
 * Takes another visit for the card.
 *
 * The files outside the period belong to one deployment's dates, so a visit of another deployment
 * takes back her answer on them (UC-14 E2).
 *
 * @param choices - What the coordinator chose.
 * @param preview - What the core read on the card.
 * @param visit - The visit she chose.
 * @returns The choices with the visit.
 */
export function chooseVisit(
  choices: ImportChoices,
  preview: Schemas['CardImportPreview'],
  visit: Schemas['CardVisit'],
): ImportChoices {
  const sameDeployment = visit.deployment === takingVisit(choices, preview).deployment;
  return { ...choices, visit, outsideHere: sameDeployment && choices.outsideHere };
}

/** What still stops the import, each shown beside the button that it disables. */
export const Blocker = {
  /** The camera's clock jumped and nobody corrected the times yet (UC-14 E4). */
  Clock: 'clock',
  /** Files fall outside the period and she has not said where they belong (UC-14 E2). */
  Outside: 'outside',
} as const;

/** One thing that still stops the import. */
export type Blocker = (typeof Blocker)[keyof typeof Blocker];

/**
 * Lists what still stops the import.
 *
 * @param preview - What the core read on the card.
 * @param clock - Where the card's times jump, if the core could tell.
 * @param choices - What the coordinator chose.
 * @returns The blockers, empty when she may import.
 */
export function blockers(
  preview: Schemas['CardImportPreview'],
  clock: Schemas['ClockCheck'] | undefined,
  choices: ImportChoices,
): readonly Blocker[] {
  const found: Blocker[] = [];
  if (clock !== undefined && clock.jumps.length > 0 && !choices.clockCorrected) {
    found.push(Blocker.Clock);
  }
  if (preview.files_outside_period > 0 && !choices.outsideHere) {
    found.push(Blocker.Outside);
  }
  return found;
}

/**
 * Gives the real times that the core reads, one per control photo she answered.
 *
 * @param choices - What the coordinator chose.
 * @returns One entry per control photo, in the order she answered them.
 */
function controlPhotoTimes(choices: ImportChoices): Schemas['ControlPhotoTime'][] {
  return [...choices.controlPhotoTimes].map(([control_photo, real_time]) => ({
    control_photo,
    real_time,
  }));
}

/**
 * Places the files outside the period in the card's deployment, once she said they belong there.
 *
 * @param choices - What the coordinator chose.
 * @param outside - The files outside the period.
 * @param deployment - The deployment of the visit that takes the card.
 * @returns One placement per file, or none (UC-14 E2.2).
 */
function placements(
  choices: ImportChoices,
  outside: readonly Schemas['FileView'][],
  deployment: string,
): Schemas['FilePlacement'][] {
  return choices.outsideHere ? outside.map(({ file }) => ({ deployment, file })) : [];
}

/**
 * Builds the request of a preview from the coordinator's choices.
 *
 * @param choices - What the coordinator chose.
 * @param before - The reading she answered, whose files outside the period she may have placed.
 * @returns The request that get_card_import_preview reads.
 */
export function previewRequest(
  choices: ImportChoices,
  before?: {
    readonly preview: Schemas['CardImportPreview'];
    readonly outside: readonly Schemas['FileView'][];
  },
): Schemas['CardImportRequest'] {
  return {
    card_folder: choices.folder,
    folder_station: null,
    deployment: choices.visit?.deployment ?? null,
    time_lapse: choices.timeLapse,
    grouping_interval: choices.timeLapse ? null : isoDuration(choices.intervalSeconds),
    excluded_files: [],
    file_placements:
      before === undefined
        ? []
        : placements(choices, before.outside, takingVisit(choices, before.preview).deployment),
    control_photo_times: controlPhotoTimes(choices),
    arrival_photo_answers: [],
  };
}

/**
 * Builds the confirmation of the import from the preview she saw and her choices.
 *
 * @param choices - What the coordinator chose.
 * @param preview - The last preview.
 * @param outside - The files outside the period.
 * @returns The confirmation that import_card reads, with the visit that takes the card.
 */
export function confirmationOf(
  choices: ImportChoices,
  preview: Schemas['CardImportPreview'],
  outside: readonly Schemas['FileView'][],
): Schemas['CardImportConfirmation'] {
  const visit = takingVisit(choices, preview);
  return {
    card_folder: choices.folder,
    visit: visit.visit,
    time_lapse: choices.timeLapse,
    grouping_interval: choices.timeLapse ? null : isoDuration(choices.intervalSeconds),
    excluded_files: [],
    file_placements: placements(choices, outside, visit.deployment),
    control_photo_times: controlPhotoTimes(choices),
    arrival_photo_answers: [],
    files_without_time: null,
    camera_details: null,
  };
}

/**
 * Reads the interval that the coordinator typed.
 *
 * @param text - The field's text, in seconds, with a comma or a point for decimals.
 * @returns The interval, or undefined when it is no number of more than 0 (UC-14 E9).
 */
export function typedSeconds(text: string): number | undefined {
  const value = Number(text.trim().replace(',', '.'));
  return text.trim() !== '' && Number.isFinite(value) && value > 0 ? value : undefined;
}

/**
 * Gives a real time that the core reads, on the clock of the time the camera showed.
 *
 * The field of a date and time holds no time zone, and the coordinator reads the real time on
 * the field form of the same station, so the real time takes the offset of the camera's time.
 *
 * @param local - The field's value, such as `2026-05-05T10:00`.
 * @param shown - The time that the camera wrote, such as `2026-05-05T09:58:00-05:00`.
 * @returns The real time with seconds and the camera's offset, or undefined for an empty field.
 */
export function realTimeOf(local: string, shown: string): string | undefined {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(local)) {
    return undefined;
  }
  const offset = /(Z|[+-]\d{2}:\d{2})$/.exec(shown)?.[1] ?? '';
  return `${local}:00${offset}`;
}

/** How a copy stands once the screen lost the answer of import_card (UC-14 E3, UC-50). */
export const CopyStand = {
  /** The copy still runs, or nothing says yet that it stopped. */
  Copying: 'copying',
  /** The copy ended, and the card is imported (UC-14 main.4). */
  Imported: 'imported',
  /** The copy stopped and left files unchecked or missing (UC-14 E3.1). */
  Cut: 'cut',
  /** Somebody cancelled the copy, and PACHA discarded the card (UC-14 V15). */
  Cancelled: 'cancelled',
  /** The copy stopped and left no file to list. */
  Failed: 'failed',
} as const;

/** One way a copy stands. */
export type CopyStand = (typeof CopyStand)[keyof typeof CopyStand];

/**
 * Says whether a stopped copy left files that UC-14 E3.1 lists: unchecked or missing.
 *
 * A cut on the card's last file leaves no file missing and one unchecked, so both lists count.
 *
 * @param result - What the import recorded.
 * @returns Whether a file arrived unchecked or never arrived.
 */
export function leftFilesBehind(result: Schemas['CardImportResult']): boolean {
  return result.unverified_files.length > 0 || result.missing_files.length > 0;
}

/**
 * Tells how a copy stands from its background task, once the answer of import_card was lost.
 *
 * import_card answers only when the copy ends, and the window's connection may give up first
 * while the core keeps copying. The import's task then says whether the copy still runs.
 *
 * @param task - The state of the import's task, if the screen could read it.
 * @param result - What the import recorded so far, if the core could tell.
 * @returns How the copy stands.
 */
export function copyStand(
  task: Schemas['TaskState'] | undefined,
  result: Schemas['CardImportResult'] | undefined,
): CopyStand {
  switch (task) {
    case undefined:
    case 'Running':
    case 'Queued':
    case 'WaitingForDailyLimit':
    case 'Stopping':
      return CopyStand.Copying;
    case 'Cancelled':
      return CopyStand.Cancelled;
    case 'Finished':
      return result === undefined ? CopyStand.Failed : CopyStand.Imported;
    case 'Failed':
    case 'Interrupted':
      return result !== undefined && leftFilesBehind(result) ? CopyStand.Cut : CopyStand.Failed;
  }
}

/** How a call to the core ended for the screen: its answer, or the text of the problem. */
export type Reading<T> =
  { readonly ok: true; readonly answer: T } | { readonly ok: false; readonly problem: string };
