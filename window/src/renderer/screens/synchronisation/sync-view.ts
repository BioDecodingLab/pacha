/**
 * The rules that turn what the core says of the exchanges into what the pill and the dialog
 * show: where the computer stands, what the pill says, and the rows of the report (UC-10 main,
 * V1 to V3, E1 to E3, E12).
 *
 * The rules are pure functions of the core's answers, so a test checks each one without a
 * window. The words themselves live in `texts.ts`.
 */

import type { components } from '../../../shared/api/schema.ts';
import type { Role } from '../../api/sign-in.tsx';

/** What `get_exchange_status` gives: how the last exchange ended and what waits to be sent. */
export type ExchangeStatus = components['schemas']['ExchangeStatus'];

/** What `get_exchange_report` gives: what the last completed exchange sent, received and changed. */
export type ExchangeReport = components['schemas']['ExchangeReport'];

/** What `get_first_synchronisation_plan` gives: what a first exchange will download (UC-10 V2.1). */
export type FirstSynchronisationPlan = components['schemas']['FirstSynchronisationPlan'];

/** The scope of a request: records and media, or records only (UC-10 V3). */
export type SynchronisationScope = components['schemas']['SynchronisationScope'];

/** One open assignment as `list_open_assignments` gives it, with its batch and code. */
export type AssignmentSummary = components['schemas']['AssignmentSummary'];

/** Where the computer stands with the cloud store, which the pill and the dialog repeat. */
export const Standing = {
  /** The core has not answered, so the window knows nothing yet. */
  Unknown: 'unknown',
  /** No exchange has ended on this computer (UC-10 V2). */
  Never: 'never',
  /** The last exchange succeeded and nothing waits in the outbox. */
  Synchronised: 'synchronised',
  /** The last exchange succeeded and records wait in the outbox. */
  Waiting: 'waiting',
  /** The cloud store could not be reached (UC-10 E1). */
  Offline: 'offline',
  /** The store is full, or only its reserve is left (UC-10 E3). */
  StoreFull: 'store-full',
  /** The store refuses this computer (UC-10 E3). */
  StoreRefused: 'store-refused',
  /** The last exchange stopped halfway (UC-10 E2). */
  StoppedHalfway: 'stopped-halfway',
  /** The core asks for a new key before it sends anything (UC-10 E12). */
  NewKeyNeeded: 'new-key-needed',
} as const;

/** One of the places where a computer can stand. */
export type Standing = (typeof Standing)[keyof typeof Standing];

/**
 * The standing of each way an exchange ends. A success maps to Synchronised here, and `standingOf`
 * turns it into Waiting when records wait in the outbox.
 */
const STANDING_OF_OUTCOME: Readonly<Record<ExchangeStatus['outcome'], Standing>> = {
  Succeeded: Standing.Synchronised,
  NotConnected: Standing.Offline,
  StoppedHalfway: Standing.StoppedHalfway,
  StoreRefused: Standing.StoreRefused,
  StoreFull: Standing.StoreFull,
  NewKeyNeeded: Standing.NewKeyNeeded,
};

/**
 * Says where the computer stands.
 *
 * @param known - Whether the core answered; false before its first answer and when it fails.
 * @param status - How the last exchange ended, or undefined when none has ended yet.
 * @returns The standing; a success with records in the outbox is Waiting, since the next send
 *     takes them (UC-10 V1).
 */
export function standingOf(known: boolean, status: ExchangeStatus | undefined): Standing {
  if (!known) {
    return Standing.Unknown;
  }
  if (status === undefined) {
    return Standing.Never;
  }
  const standing = STANDING_OF_OUTCOME[status.outcome];
  return standing === Standing.Synchronised && status.records_waiting > 0
    ? Standing.Waiting
    : standing;
}

// The roles that the role matrix admits to `get_outbox_summary` (D-190). The core's one point of
// enforcement writes every refusal into the log of refused acts (QA-5), so a window that asked
// as a coordinator would fill the log with its own routine reads.
const OUTBOX_READERS: ReadonlySet<Role> = new Set<Role>(['annotator', 'expert', 'specialist']);

/**
 * Whether the person may read the outbox summary, which gives the time offline.
 *
 * @param roles - The roles of the person's grants in force now.
 * @returns True when one role is annotator, expert or specialist.
 */
export function mayReadOutbox(roles: readonly Role[]): boolean {
  return roles.some((role) => OUTBOX_READERS.has(role));
}

// The roles that the role matrix admits to `list_open_assignments` (D-190), for the same reason
// as the outbox readers: the window never asks a person whom the core would refuse.
const ASSIGNMENT_HOLDERS: ReadonlySet<Role> = new Set<Role>([...OUTBOX_READERS, 'coordinator']);

/**
 * Whether the person may list her open assignments, which give the codes of her batches.
 *
 * @param roles - The roles of the person's grants in force now.
 * @returns True when one role is annotator, expert, specialist or coordinator.
 */
export function mayListAssignments(roles: readonly Role[]): boolean {
  return roles.some((role) => ASSIGNMENT_HOLDERS.has(role));
}

/**
 * Maps each batch of the assignments to its readable code (D-348), so the dialog can name it.
 *
 * @param assignments - Her open assignments.
 * @returns The codes by batch identifier; a batch without a code is left out.
 */
export function batchCodesOf(
  assignments: readonly AssignmentSummary[],
): ReadonlyMap<string, string> {
  return new Map(assignments.flatMap(({ batch, code }) => (code === null ? [] : [[batch, code]])));
}

/** The colouring of the pill, which its icon and text repeat so that colour never speaks alone. */
export const PillTone = {
  /** Green: everything went up and came down. */
  Success: 'success',
  /** Amber: something waits, or the cloud cannot be reached. */
  Warning: 'warning',
  /** Grey: the window knows nothing yet. */
  Neutral: 'neutral',
} as const;

/** One of the three colourings of the pill. */
export type PillTone = (typeof PillTone)[keyof typeof PillTone];

/** Whether a standing shows the dialog's failure layout, which has no report and no switch. */
export function isFailure(standing: Standing): boolean {
  return (
    standing === Standing.Offline ||
    standing === Standing.StoreFull ||
    standing === Standing.StoreRefused ||
    standing === Standing.StoppedHalfway ||
    standing === Standing.NewKeyNeeded
  );
}

/**
 * Whether the dialog offers «Sincronizar ahora». A computer that waits for a new key sends
 * nothing until the person makes one, so a request would only be refused (UC-10 E12). Once the
 * window made the key, a request is how the exchange that uses it starts.
 *
 * @param standing - Where the computer stands.
 * @param keyMade - Whether this window already made the new key that the computer asked for.
 * @returns True when a request can go.
 */
export function canRequest(standing: Standing, keyMade: boolean): boolean {
  if (standing === Standing.NewKeyNeeded) {
    return keyMade;
  }
  return standing !== Standing.Unknown;
}

/**
 * Whether the dialog offers «Crear una llave nueva» (UC-10 E12). The status keeps asking for a
 * key until the next exchange ends, so the dialog offers no second one once this window made it.
 *
 * @param standing - Where the computer stands.
 * @param keyMade - Whether this window already made the new key.
 * @returns True when the act shows.
 */
export function offersNewKey(standing: Standing, keyMade: boolean): boolean {
  return standing === Standing.NewKeyNeeded && !keyMade;
}

/**
 * Whether the dialog offers the switch «Solo registros ahora; fotos cuando haya mejor conexión»
 * (UC-10 V3). Frame 51:2790 draws it for a computer that works, and the frames of the failures
 * (755:103675) draw none.
 *
 * @param standing - Where the computer stands.
 * @returns True when the switch shows.
 */
export function offersRecordsOnly(standing: Standing): boolean {
  return (
    standing === Standing.Never ||
    standing === Standing.Synchronised ||
    standing === Standing.Waiting
  );
}

/**
 * Whether «Sincronizar ahora» is amber. The Figma draws it amber after a plain success (frame
 * 51:2790) and soft when the store is full (755:103675) or when the report tells of an exception:
 * a file without stamps, a new key or a missing file (756:104529, 754:103150, 754:104260). A
 * retry is then no decision. While the computer still asks for a key that this window made, the
 * request is the one step left, so it is amber, as the act of frame 754:102443 is.
 *
 * @param standing - Where the computer stands.
 * @param reportsException - Whether the dialog's rows tell of an exception.
 * @returns True when the button is the amber one.
 */
export function requestIsPrimary(standing: Standing, reportsException: boolean): boolean {
  if (standing === Standing.NewKeyNeeded) {
    return true;
  }
  return !isFailure(standing) && !reportsException;
}

/**
 * Counts the seconds of an ISO 8601 duration as the core writes it, such as «PT1H» or «P1DT2H».
 *
 * @param text - The duration.
 * @returns The seconds, or undefined for a text that is no duration this rule reads.
 */
export function secondsOf(text: string): number | undefined {
  const match = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$/u.exec(text);
  if (match === null || text === 'P' || text.endsWith('T')) {
    return undefined;
  }
  const [days = 0, hours = 0, minutes = 0, seconds = 0] = match
    .slice(1)
    .map((part) => Number(part))
    .map((value) => (Number.isNaN(value) ? 0 : value));
  return days * 86_400 + hours * 3600 + minutes * 60 + seconds;
}

/** One row of the dialog: a label, a value and, under the value, an optional grey line. */
export interface DataRow {
  /** The label, such as «Enviado». */
  readonly label: string;
  /** The value, in one line or two. */
  readonly value: string;
  /** Further lines of the value, in the same type, such as a second missing file. */
  readonly also?: readonly string[] | undefined;
  /** A grey line under the value, such as the remedy of a full store. */
  readonly note?: string | undefined;
}

/** Counts the fields of a report that reached Final and those that changed to another state. */
export function fieldChangesOf(report: ExchangeReport): { final: number; other: number } {
  const final = report.fields_changed.filter((change) => change.state === 'Final').length;
  return { final, other: report.fields_changed.length - final };
}
