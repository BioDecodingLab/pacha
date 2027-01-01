/**
 * Builds what the pill and the dialog show from the facts that the core gave: the pill's words
 * and colour, and the dialog's tile, title, description and rows for each standing (UC-10
 * main, V1 to V3, E1 to E3, E7, E11, E12, E14).
 *
 * The functions are pure, so a test checks each standing without a window.
 */

import {
  type DataRow,
  type ExchangeReport,
  type ExchangeStatus,
  fieldChangesOf,
  type FirstSynchronisationPlan,
  PillTone,
  secondsOf,
  Standing,
} from './sync-view.ts';
import type { components } from '../../../shared/api/schema.ts';
import { shortKey } from '../background-work/notice-kinds.ts';
import type { SyncGlyphName } from './glyphs.tsx';
import type { UnstampedFile } from './unstamped-files.ts';
import {
  changedText,
  CONTENT,
  missingFileText,
  offlineForText,
  offlineText,
  outboxText,
  PILL,
  pillWithOutbox,
  receivedText,
  ROW,
  sentText,
  shortfallText,
  synchronisedTitle,
  takesText,
  unstampedText,
  volumeText,
  waitingPhotosText,
  waitingPillText,
  whenText,
} from './texts.ts';

/** Everything the core said, which the pill and the dialog are drawn from. */
export interface ExchangeFacts {
  /** Where the computer stands. */
  readonly standing: Standing;
  /** How the last exchange ended, or undefined when none has ended. */
  readonly status: ExchangeStatus | undefined;
  /** When the last exchange that succeeded ended. */
  readonly lastSucceededAt: Date | undefined;
  /** The seconds without a connection, when `get_outbox_summary` answered. */
  readonly offlineSeconds: number | undefined;
  /** What the last completed exchange sent, received and changed. */
  readonly report: ExchangeReport | undefined;
  /** What a first exchange will download, read while none has ended. */
  readonly plan: FirstSynchronisationPlan | undefined;
  /** The records in the outbox, when `get_outbox_summary` answered. */
  readonly answersWaiting: number | undefined;
  /** The files that went a day without their stamps, read from a coordinator's notices. */
  readonly unstamped: readonly UnstampedFile[];
  /** The readable codes of her batches by identifier, read when photos did not fit. */
  readonly batchCodes: ReadonlyMap<string, string>;
  /** Whether this window made the new key that the computer asked for (UC-10 E12). */
  readonly keyMade: boolean;
}

/** What the pill shows. */
export interface PillSummary {
  /** The words of the pill. */
  readonly text: string;
  /** Its colour, which the icon and the words repeat. */
  readonly tone: PillTone;
  /** Its icon. */
  readonly glyph: SyncGlyphName;
  /** Whether an exchange runs, which turns the icon. */
  readonly working: boolean;
}

/**
 * Says what the pill shows.
 *
 * @param facts - What the core said.
 * @param working - Whether an exchange that this window started runs now.
 * @returns The pill's words, colour and icon.
 */
export function pillOf(facts: ExchangeFacts, working: boolean): PillSummary {
  const waiting = facts.status?.records_waiting ?? 0;
  if (working) {
    return { text: PILL.working, tone: PillTone.Neutral, glyph: 'cloud-arrow-up', working: true };
  }
  const shown = (text: string, tone: PillTone, glyph: SyncGlyphName): PillSummary => ({
    text,
    tone,
    glyph,
    working: false,
  });
  switch (facts.standing) {
    case Standing.Unknown:
      return shown(PILL.unknown, PillTone.Neutral, 'cloud-arrow-up');
    case Standing.Never:
      return shown(PILL.never, PillTone.Warning, 'cloud-arrow-up');
    case Standing.Synchronised:
      return shown(PILL.synchronised, PillTone.Success, 'cloud-check');
    case Standing.Waiting:
      return shown(waitingPillText(waiting), PillTone.Warning, 'cloud-arrow-up');
    case Standing.Offline: {
      // The first words are «Sin conexión», then how long it has lasted when the outbox summary
      // says so (frame 62:8867).
      const offline =
        facts.offlineSeconds === undefined ? undefined : offlineText(facts.offlineSeconds);
      return shown(
        pillWithOutbox([PILL.offline, ...(offline === undefined ? [] : [offline])], waiting),
        PillTone.Warning,
        'cloud-slash',
      );
    }
    case Standing.StoreFull:
      return shown(pillWithOutbox([PILL.storeFull], waiting), PillTone.Warning, 'cloud-slash');
    case Standing.StoreRefused:
      return shown(pillWithOutbox([PILL.storeRefused], waiting), PillTone.Warning, 'cloud-slash');
    case Standing.StoppedHalfway:
      return shown(
        pillWithOutbox([PILL.stoppedHalfway], waiting),
        PillTone.Warning,
        'cloud-arrow-up',
      );
    case Standing.NewKeyNeeded:
      // Once this window made the key, none is missing, so the pill says only what waits, which
      // holds at least the registration of the new key (UC-10 E12).
      return facts.keyMade
        ? shown(waitingPillText(waiting), PillTone.Warning, 'cloud-arrow-up')
        : shown(pillWithOutbox([PILL.newKeyNeeded], waiting), PillTone.Warning, 'cloud-slash');
  }
}

/** The colouring of the dialog's tile. */
export const TileTone = {
  /** Green: the exchange succeeded. */
  Success: 'success',
  /** Amber: something waits, or the core knows nothing yet. */
  Warning: 'warning',
  /** Red: the store is full or refuses this computer. */
  Danger: 'danger',
} as const;

/** One of the three colourings of the tile. */
export type TileTone = (typeof TileTone)[keyof typeof TileTone];

/** What the dialog shows besides its buttons. */
export interface DialogContent {
  /** The tile's colouring. */
  readonly tone: TileTone;
  /** The tile's icon: a cloud, or the circle of a warning for a restored computer. */
  readonly glyph: SyncGlyphName | 'warning-circle';
  /** The dialog's title. */
  readonly title: string;
  /** The line under the title, or undefined when the rows say it all. */
  readonly description: string | undefined;
  /** The rows of the report or of the failure. */
  readonly rows: readonly DataRow[];
  /** A line under the rows that says what the window could not read, such as the plan. */
  readonly unread: string | undefined;
  /** Whether the rows tell of an exception, which leaves the request soft. */
  readonly reportsException: boolean;
}

function lastWorkedRow(facts: ExchangeFacts, now: Date, withSeconds: boolean): DataRow {
  return {
    label: ROW.lastWorked,
    value:
      facts.lastSucceededAt === undefined
        ? CONTENT.neverSynchronised
        : whenText(facts.lastSucceededAt, now, withSeconds),
  };
}

function outboxRow(facts: ExchangeFacts, waiting = facts.status?.records_waiting ?? 0): DataRow {
  return { label: ROW.outbox, value: outboxText(waiting) };
}

// One row for a list, its first sentence as the value and each other one under it, so a list of
// two files never repeats a label.
function listRow(label: string, sentences: readonly string[], note?: string): readonly DataRow[] {
  const [first, ...rest] = sentences;
  if (first === undefined) {
    return [];
  }
  return [{ label, value: first, also: rest, note }];
}

function spaceText({ amount, unit }: components['schemas']['DiskSpace']): string {
  return volumeText(amount, unit);
}

// What the last exchange found besides its counts: the files that a series lacks (E14) and the
// photos that did not fit (E7).
function findingRows(
  report: ExchangeReport,
  batchCodes: ReadonlyMap<string, string>,
): readonly DataRow[] {
  return [
    ...listRow(
      ROW.missingFile,
      report.files_missing.map(({ number, computer_key, folder }) =>
        missingFileText(number, shortKey(computer_key), folder),
      ),
      CONTENT.missingNote,
    ),
    ...listRow(
      ROW.notFitted,
      report.media_not_fitted.map(({ batch, room_needed, room_free }) =>
        shortfallText(batchCodes.get(batch), spaceText(room_needed), spaceText(room_free)),
      ),
    ),
  ];
}

function stampRows(facts: ExchangeFacts, now: Date): readonly DataRow[] {
  return listRow(
    ROW.stamps,
    facts.unstamped.map(({ number, computer, seenAt }) =>
      unstampedText(number, shortKey(computer), whenText(seenAt, now)),
    ),
  );
}

// The rows of a success, and whether any of them tells of an exception.
function reportRows(
  facts: ExchangeFacts,
  now: Date,
  afterNewKey: boolean,
): Pick<DialogContent, 'rows' | 'reportsException'> {
  const { report } = facts;
  const stamps = stampRows(facts, now);
  if (report === undefined) {
    return { rows: [...stamps, outboxRow(facts)], reportsException: stamps.length > 0 };
  }
  const { final, other } = fieldChangesOf(report);
  const exceptions = [
    // The exchange that follows a new key receives first and drops what the store holds, so
    // the dialog says so beside what it sent (UC-10 E12.3, D-601).
    ...(afterNewKey
      ? [{ label: ROW.removed, value: CONTENT.removed, note: CONTENT.removedNote }]
      : []),
    ...findingRows(report, facts.batchCodes),
    ...stamps,
  ];
  const rows = [
    { label: ROW.sent, value: sentText(report.records_sent, report.media_sent) },
    { label: ROW.received, value: receivedText(report.records_received, report.media_received) },
    { label: ROW.changed, value: changedText(final, other) },
    ...exceptions,
    outboxRow(facts),
    // The Figma's row names the card, but the report lists media identifiers only, so the row
    // counts the photos (D-1117).
    ...(report.media_waiting.length > 0
      ? [{ label: ROW.photos, value: waitingPhotosText(report.media_waiting.length) }]
      : []),
  ];
  return { rows, reportsException: exceptions.length > 0 };
}

// The rows of frame 754:102443, without the file numbers that no operation gives. Once the window
// made the key, only the outbox is left to say.
function newKeyRows(facts: ExchangeFacts): readonly DataRow[] {
  if (facts.keyMade) {
    return [outboxRow(facts)];
  }
  return [
    { label: ROW.whatItSaw, value: CONTENT.newKeySaw },
    { label: ROW.whyItStops, value: CONTENT.newKeyWhy },
    { label: ROW.whatToDo, value: CONTENT.newKeyToDo },
    outboxRow(facts),
  ];
}

function planRows(plan: FirstSynchronisationPlan): readonly DataRow[] {
  const seconds = secondsOf(plan.time_to_receive);
  return [
    { label: ROW.key, value: plan.computer_key },
    {
      label: ROW.toReceive,
      value: volumeText(plan.volume_to_receive.amount, plan.volume_to_receive.unit),
    },
    // A time that the window cannot read gets no row, so it never says a time that it did not
    // read; the line under the rows says so instead.
    ...(seconds === undefined ? [] : [{ label: ROW.takes, value: takesText(seconds) }]),
  ];
}

// The line under the plan's rows names what the window could not read: the whole plan, or only
// the time that the download takes.
function unreadOf(plan: FirstSynchronisationPlan | undefined): string | undefined {
  if (plan === undefined) {
    return CONTENT.neverPlanUnread;
  }
  return secondsOf(plan.time_to_receive) === undefined ? CONTENT.neverTimeUnread : undefined;
}

/**
 * Says what the dialog shows for the standing.
 *
 * @param facts - What the core said.
 * @param now - The present, which decides whether a time names its day.
 * @param afterNewKey - Whether the person made a new key in this opening of the dialog.
 * @returns The tile, title, description and rows.
 */
export function contentOf(facts: ExchangeFacts, now: Date, afterNewKey = false): DialogContent {
  const none = {
    description: undefined,
    rows: [],
    unread: undefined,
    reportsException: false,
  } as const;
  switch (facts.standing) {
    case Standing.Unknown:
      return { ...none, tone: TileTone.Warning, glyph: 'cloud-arrow-up', title: PILL.unknown };
    case Standing.Never:
      return {
        tone: TileTone.Warning,
        glyph: 'cloud-arrow-up',
        title: CONTENT.neverTitle,
        description: CONTENT.neverDescription,
        rows: facts.plan === undefined ? [] : planRows(facts.plan),
        unread: unreadOf(facts.plan),
        reportsException: false,
      };
    case Standing.Synchronised:
    case Standing.Waiting:
      return {
        tone: TileTone.Success,
        glyph: 'cloud-check',
        title: synchronisedTitle(facts.lastSucceededAt, now),
        description: CONTENT.synchronisedDescription,
        ...reportRows(facts, now, afterNewKey),
        unread: undefined,
      };
    case Standing.Offline: {
      const offline =
        facts.offlineSeconds === undefined ? undefined : offlineText(facts.offlineSeconds);
      return {
        tone: TileTone.Warning,
        glyph: 'cloud-slash',
        title: CONTENT.offlineTitle,
        description: CONTENT.offlineDescription,
        rows: [
          lastWorkedRow(facts, now, false),
          ...(offline === undefined
            ? []
            : [{ label: ROW.offlineFor, value: offlineForText(offline) }]),
          outboxRow(facts),
        ],
        unread: undefined,
        reportsException: false,
      };
    }
    case Standing.StoreFull:
    case Standing.StoreRefused: {
      const full = facts.standing === Standing.StoreFull;
      return {
        tone: TileTone.Danger,
        glyph: 'cloud-slash',
        title: full ? CONTENT.fullTitle : CONTENT.refusedTitle,
        description: undefined,
        rows: [
          {
            label: ROW.whatHappened,
            value: full ? CONTENT.fullWhat : CONTENT.refusedWhat,
            note: full ? CONTENT.fullRemedy : CONTENT.refusedRemedy,
          },
          { label: ROW.meanwhile, value: CONTENT.meanwhile },
          lastWorkedRow(facts, now, true),
          outboxRow(facts),
        ],
        unread: undefined,
        reportsException: false,
      };
    }
    case Standing.StoppedHalfway:
      return {
        tone: TileTone.Warning,
        glyph: 'cloud-arrow-up',
        title: CONTENT.stoppedTitle,
        description: CONTENT.stoppedDescription,
        // The summary and the status count the same outbox. The core refuses the summary to a
        // coordinator (D-190), so the status's count stands in for her.
        rows: [lastWorkedRow(facts, now, false), outboxRow(facts, facts.answersWaiting)],
        unread: undefined,
        reportsException: false,
      };
    case Standing.NewKeyNeeded:
      return {
        tone: TileTone.Danger,
        glyph: 'warning-circle',
        title: CONTENT.newKeyTitle,
        description: facts.keyMade ? CONTENT.newKeyMadeDescription : CONTENT.newKeyDescription,
        rows: newKeyRows(facts),
        unread: undefined,
        reportsException: false,
      };
  }
}
