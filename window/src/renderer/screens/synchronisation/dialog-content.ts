/**
 * Builds what the pill and the dialog show from the facts that the core gave: the pill's words
 * and colour, and the dialog's tile, title, description and rows for each standing (UC-10
 * main, V1 to V3, E1, E3).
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
import type { SyncGlyphName } from './glyphs.tsx';
import {
  changedText,
  CONTENT,
  offlineForText,
  offlineText,
  outboxText,
  PILL,
  pillWithOutbox,
  receivedText,
  ROW,
  sentText,
  synchronisedTitle,
  takesText,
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
      return shown(pillWithOutbox([PILL.newKeyNeeded], waiting), PillTone.Warning, 'cloud-slash');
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
  /** The tile's icon. */
  readonly glyph: SyncGlyphName;
  /** The dialog's title. */
  readonly title: string;
  /** The line under the title, or undefined when the rows say it all. */
  readonly description: string | undefined;
  /** The rows of the report or of the failure. */
  readonly rows: readonly DataRow[];
  /** A line under the rows that says what the window could not read, such as the plan. */
  readonly unread: string | undefined;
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

function outboxRow(facts: ExchangeFacts): DataRow {
  return { label: ROW.outbox, value: outboxText(facts.status?.records_waiting ?? 0) };
}

function reportRows(facts: ExchangeFacts): readonly DataRow[] {
  const { report } = facts;
  if (report === undefined) {
    return [outboxRow(facts)];
  }
  const { final, other } = fieldChangesOf(report);
  return [
    { label: ROW.sent, value: sentText(report.records_sent, report.media_sent) },
    { label: ROW.received, value: receivedText(report.records_received, report.media_received) },
    { label: ROW.changed, value: changedText(final, other) },
    outboxRow(facts),
    // The Figma's row names the card, but the report lists media identifiers only, so the row
    // counts the photos (D-1117).
    ...(report.media_waiting.length > 0
      ? [{ label: ROW.photos, value: waitingPhotosText(report.media_waiting.length) }]
      : []),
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
 * @returns The tile, title, description and rows.
 */
export function contentOf(facts: ExchangeFacts, now: Date): DialogContent {
  const none = { description: undefined, rows: [], unread: undefined } as const;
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
      };
    case Standing.Synchronised:
    case Standing.Waiting:
      return {
        tone: TileTone.Success,
        glyph: 'cloud-check',
        title: synchronisedTitle(facts.lastSucceededAt, now),
        description: CONTENT.synchronisedDescription,
        rows: reportRows(facts),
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
      };
    }
    case Standing.StoppedHalfway:
      return {
        tone: TileTone.Warning,
        glyph: 'cloud-arrow-up',
        title: CONTENT.stoppedTitle,
        description: CONTENT.stoppedDescription,
        rows: [lastWorkedRow(facts, now, false), outboxRow(facts)],
        unread: undefined,
      };
    case Standing.NewKeyNeeded:
      return {
        tone: TileTone.Warning,
        glyph: 'cloud-slash',
        title: CONTENT.newKeyTitle,
        description: CONTENT.newKeyDescription,
        rows: [lastWorkedRow(facts, now, false), outboxRow(facts)],
        unread: undefined,
      };
  }
}
