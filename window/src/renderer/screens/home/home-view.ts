/**
 * The pure rules of the home: which frame a person's roles call for, what an item says and
 * opens, and how a moment reads. UC-51 main.2 fixes what each role sees.
 */

import type { components } from '../../../shared/api/schema.ts';
import { type ScreenId, screenId } from '../../shell/navigation.ts';
import { secondsOf } from '../background-work/task-view.ts';
import { CONVERSATIONS_SCREEN } from '../conversation/address.ts';
import { COMMITMENT_STEP } from '../founding/commitment.ts';
import { localDayOf, utcDayOf } from '../founding/replace-client.ts';
import { SPECIES_SCREEN } from '../observation-fields/address.ts';
import { CHECKLIST_STEPS } from '../founding/texts.ts';
import { RESUME_SCREEN } from '../start-to-annotate/address.ts';
import {
  HOME,
  HOME_PHRASES,
  ITEM_NOTE,
  ITEM_NOTE_ONE,
  ITEM_TITLE,
  ITEM_TITLE_ONE,
  LATE_REASON,
  ITEM_VERB,
  OPEN,
  PLACES_NOTE,
} from './texts.ts';

type Role = components['schemas']['Role'];
type ItemKind = components['schemas']['PendingItemKind'];

/** One pending item of a role, as the core sends it. */
export type PendingItem = components['schemas']['PendingItem'];

/** The work of one role: its next thing and its items. */
export type RoleWork = components['schemas']['RoleWork'];

/** The frame that draws the home of a person, chosen by their roles. */
export const HomeLayout = {
  /** A member who holds no role yet (UC-51 V5, frame 961:187317). */
  AwaitingRole: 'awaiting-role',
  /** A coordinator, whatever their other roles (frame 52:2415). */
  Coordinator: 'coordinator',
  /** A person who only annotates (frame 48:1489). */
  Annotator: 'annotator',
  /** An expert, a specialist or an ML practitioner (frames 191:16621, 191:16740, 191:16815). */
  Reviewer: 'reviewer',
} as const;

/** One of the frames of the home. */
export type HomeLayout = (typeof HomeLayout)[keyof typeof HomeLayout];

/**
 * Chooses the frame of the home.
 *
 * A coordinator's frame lists the next thing of every role the person holds, so it serves their
 * other roles too. A person who annotates and also reviews sees the reviewer's frame, whose cards
 * show one next thing per role.
 *
 * @param roles - The roles of the person in force.
 * @returns The frame.
 */
export function layoutOf(roles: readonly Role[]): HomeLayout {
  if (roles.length === 0) {
    return HomeLayout.AwaitingRole;
  }
  if (roles.includes('coordinator')) {
    return HomeLayout.Coordinator;
  }
  return roles.every((role) => role === 'annotator') ? HomeLayout.Annotator : HomeLayout.Reviewer;
}

// The screen that serves the use case of each kind of item (UC-51 V1). A kind with none has no
// screen in the window yet, so the home shows the item without a control that leads nowhere. An
// item of a conversation names its sequence by its code alone, so it opens the screen of the
// conversations and never one of them (the planner's ruling under D-1114).
const TARGET: Readonly<Record<ItemKind, ScreenId | null>> = {
  BatchSequencesLeft: RESUME_SCREEN,
  AnswerToDoubt: CONVERSATIONS_SCREEN,
  ReviewBatchDoubts: screenId('revisar'),
  CorrectionAsked: screenId('revisar'),
  EvaluationAwaitingDecision: screenId('modelos'),
  ModelAwaitingDecision: screenId('modelos'),
  ConversationNamingHer: CONVERSATIONS_SCREEN,
  SequencesToPrioritise: null,
  UntestedModelReminder: screenId('modelos'),
  EscalatedSequence: screenId('revisar'),
  NamedReviewBatch: screenId('revisar'),
  AccessEnding: null,
  WorkByStage: null,
  IdleAssignment: screenId('lotes'),
  LateActsGroup: null,
  RefusedActs: null,
  MemberAwaitingRole: screenId('personas'),
  FieldNeedingAnotherExpert: screenId('lotes'),
  // Both items open the card of UC-46 V3, since a new client ends a lack of places as it ends a
  // secret that expires. The card stands outside the frame (App's REPLACE_CLIENT_SCREEN).
  ClientPlacesUsed: screenId('reemplazar-cliente'),
  ClientSecretRenewal: screenId('reemplazar-cliente'),
  // A founding step's subject chooses its act, so the kind as a whole has no screen (actOfStep).
  FoundingStepsLeft: null,
  RegisterNotesYearlyLine: null,
  RunInProgress: screenId('modelos'),
  EvaluationFinished: screenId('modelos'),
  PendingRetrainingRequest: screenId('modelos'),
  FailedRunOrEvaluation: screenId('modelos'),
  InterruptedRunOrEvaluation: screenId('modelos'),
};

/**
 * Names a kind of item for its count, in the singular for one.
 *
 * @param kind - The kind of the item.
 * @param count - How many the item counts.
 * @returns The title.
 */
export function titleOf(kind: ItemKind, count: number): string {
  return (count === 1 ? ITEM_TITLE_ONE[kind] : undefined) ?? ITEM_TITLE[kind];
}

/**
 * Gives the screen that opening an item of a kind shows.
 *
 * @param kind - The kind of the item.
 * @returns The screen, or null while the window has none for the kind.
 */
export function targetOf(kind: ItemKind): ScreenId | null {
  return TARGET[kind];
}

/**
 * What a control of the home does: it opens a screen, or it opens the dialog of the
 * confidentiality commitment over the home.
 */
export type Act =
  { readonly kind: 'screen'; readonly screen: ScreenId } | { readonly kind: 'commitment' };

const toScreen = (route: string): Act => ({ kind: 'screen', screen: screenId(route) });

// What each founding step opens (UC-46 step 4; the arbiter's ruling of 31 December 2026 under
// D-1114).
const STEP_ACT: Readonly<Record<string, Act>> = {
  [COMMITMENT_STEP]: { kind: 'commitment' },
  InvitePeople: toScreen('personas'),
  GiveSpeciesTable: { kind: 'screen', screen: SPECIES_SCREEN },
  ImportCameraRegister: toScreen('camaras'),
  ConnectEpicollect: toScreen('campanas'),
  ImportCardArchive: toScreen('tarjetas'),
  ReviewConsensusRule: toScreen('regla'),
};

/**
 * Gives what a step left of the founding does.
 *
 * @param step - The step's key, which the core sends as the item's subject.
 * @returns The act, or null for a step that the window does not know.
 */
export function actOfStep(step: string): Act | null {
  return STEP_ACT[step] ?? null;
}

/**
 * Gives what the next thing of a role does.
 *
 * @param kind - The kind of the next thing.
 * @param subject - What it names, which chooses the act of a founding step.
 * @returns The act, or null while the window has none.
 */
export function actOf(kind: ItemKind, subject: string): Act | null {
  if (kind === 'FoundingStepsLeft') {
    return actOfStep(subject);
  }
  const screen = targetOf(kind);
  return screen === null ? null : { kind: 'screen', screen };
}

/**
 * Gives the verb of an item's button.
 *
 * @param kind - The kind of the item.
 * @returns The verb, «Abrir» for a kind without its own.
 */
export function verbOf(kind: ItemKind): string {
  return ITEM_VERB[kind] ?? OPEN;
}

const DAY = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long', year: 'numeric' });
const WEEKDAY = new Intl.DateTimeFormat('es', { weekday: 'long', day: 'numeric', month: 'long' });
const TIME = new Intl.DateTimeFormat('es', { hour: '2-digit', minute: '2-digit' });

/**
 * Writes a date in full, such as «31 de diciembre de 2026».
 *
 * @param moment - An ISO 8601 date and time.
 * @returns The date in the computer's time zone.
 */
export function dateText(moment: string): string {
  return DAY.format(new Date(moment));
}

const UTC_DAY = new Intl.DateTimeFormat('es', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
});

// The expiry of the client's secret and the last day of a grant are calendar days that the core
// places in UTC (D-371), so the computer's time zone must not move them.
const UTC_LIMITS: ReadonlySet<ItemKind> = new Set<ItemKind>([
  'AccessEnding',
  'ClientSecretRenewal',
]);

/**
 * Writes the time limit of an item in full.
 *
 * @param kind - The kind of the item, which says whether the limit is a day in UTC.
 * @param moment - The item's time limit, an ISO 8601 date and time.
 * @returns The date, such as «4 de diciembre de 2026».
 */
export function limitText(kind: ItemKind, moment: string): string {
  return UTC_LIMITS.has(kind) ? UTC_DAY.format(new Date(moment)) : dateText(moment);
}

const capitalised = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/**
 * Writes the line above the greeting, such as «Lunes 5 de octubre», as frame 191:16621 does.
 *
 * @param now - The present moment.
 * @returns The weekday and the date, with a capital first letter.
 */
export function todayText(now: Date): string {
  return capitalised(WEEKDAY.format(now).replace(',', ''));
}

/**
 * Greets by the hour of the day.
 *
 * @param now - The present moment.
 * @returns «Buenos días» before noon, «Buenas tardes» before 19:00, «Buenas noches» after.
 */
export function helloOf(now: Date): string {
  if (now.getHours() < 12) {
    return HOME.morning;
  }
  return now.getHours() < 19 ? HOME.afternoon : HOME.evening;
}

/**
 * Takes the name a greeting uses.
 *
 * @param displayName - The person's name as PACHA shows it.
 * @returns Its first word.
 */
export function firstNameOf(displayName: string): string {
  return displayName.trim().split(/\s+/u)[0] ?? '';
}

const startOfDay = (moment: Date): number =>
  new Date(moment.getFullYear(), moment.getMonth(), moment.getDate()).getTime();

const MINUTE_MS = 60_000;
const HOUR_MS = 3_600_000;
const DAY_MS = 86_400_000;

/**
 * Says how long ago something happened, as «hace 12 min», «hace 1 h», «ayer» or «hace 2 días».
 *
 * @param moment - An ISO 8601 date and time.
 * @param now - The present moment.
 * @returns The words; a moment of today counts in minutes or hours.
 */
export function agoText(moment: string, now: Date): string {
  const then = new Date(moment);
  // Days count by the calendar, so 23:00 of yesterday reads «ayer» an hour after midnight.
  const days = Math.round((startOfDay(now) - startOfDay(then)) / DAY_MS);
  if (days >= 2) {
    return HOME_PHRASES.waited(days);
  }
  if (days === 1) {
    return HOME.yesterday;
  }
  const elapsed = Math.max(0, now.getTime() - then.getTime());
  return elapsed < HOUR_MS
    ? HOME_PHRASES.minutesAgo(Math.max(1, Math.floor(elapsed / MINUTE_MS)))
    : HOME_PHRASES.hoursAgo(Math.floor(elapsed / HOUR_MS));
}

/**
 * Says when this computer last synchronised, as a sentence's end.
 *
 * @param moment - An ISO 8601 date and time.
 * @param now - The present moment.
 * @returns «hoy a las 10:52», or «el 3 de diciembre de 2026 a las 10:52».
 */
export function lastSynchronisedText(moment: string, now: Date): string {
  const then = new Date(moment);
  const time = TIME.format(then);
  return startOfDay(then) === startOfDay(now)
    ? HOME_PHRASES.today(time)
    : HOME_PHRASES.onDay(dateText(moment), time);
}

/**
 * Writes the time that the rest of a batch should take.
 *
 * @param duration - An ISO 8601 duration, such as «PT4M40S», or none.
 * @returns «unos 5 minutos, según tu mediana», or undefined without an estimate.
 */
export function estimateText(duration: string | null): string | undefined {
  const seconds = duration === null ? undefined : secondsOf(duration);
  return seconds === undefined
    ? undefined
    : HOME_PHRASES.minutes(Math.max(1, Math.round(seconds / 60)));
}

const NAMES_A_REVIEW_BATCH: ReadonlySet<ItemKind> = new Set<ItemKind>([
  'ReviewBatchDoubts',
  'NamedReviewBatch',
]);

// The subject of a late group ends in its reason, a value of NotCountedReason, which the window
// words (D-1063). The person's name or the batch's code may be missing, so the reason is read from
// the end.
function lateGroupOf(subject: string): string {
  const parts = subject.split(', ');
  const reason = parts.pop() ?? '';
  const words = LATE_REASON[reason] ?? reason;
  return parts.length === 0 ? capitalised(words) : [...parts, words].join(', ');
}

/**
 * Says in words what the subject of an item names.
 *
 * The core names a batch by its code alone, a founding step by its key and the reason of a late
 * group by its value, so the window words each of them.
 *
 * @param kind - The kind of the item.
 * @param subject - The item's subject, as the core sends it.
 * @returns The words that the home shows.
 */
export function namedOf(kind: ItemKind, subject: string): string {
  if (kind === 'BatchSequencesLeft') {
    return HOME_PHRASES.batchTitle(subject);
  }
  if (kind === 'FoundingStepsLeft') {
    return CHECKLIST_STEPS[subject] ?? subject;
  }
  if (kind === 'LateActsGroup') {
    return lateGroupOf(subject);
  }
  return NAMES_A_REVIEW_BATCH.has(kind) ? HOME_PHRASES.reviewBatch(subject) : subject;
}

/**
 * Writes the line under an item: what it names, what it asks, its limit and its wait.
 *
 * @param item - The pending item.
 * @returns The sentences, joined, or an empty text when the item says nothing more.
 */
export function detailOf(item: PendingItem): string {
  const usual = (item.count === 1 ? ITEM_NOTE_ONE[item.kind] : undefined) ?? ITEM_NOTE[item.kind];
  const note = item.warning === null ? (usual ?? '') : PLACES_NOTE[item.warning];
  const times = [
    item.time_limit === null ? '' : HOME_PHRASES.due(limitText(item.kind, item.time_limit)),
    item.waited_days === null ? '' : HOME_PHRASES.waited(item.waited_days),
  ].filter((text) => text !== '');
  const subject = item.subject === null ? '' : namedOf(item.kind, item.subject);
  const line = [subject, ...times].filter((text) => text !== '').join(' · ');
  // Only an item without a subject opens its line with its limit or its wait, which then takes
  // the capital. A subject keeps the letters that its owner wrote.
  const named = subject === '' ? capitalised(line) : line;
  return [named === '' ? '' : `${named}.`, note].filter((text) => text !== '').join(' ');
}

/** What the card of a role's next thing says. */
export interface NextCard {
  /** The role whose next thing it is. */
  readonly role: Role;
  /** The kind of item, which names the screen to open. */
  readonly kind: ItemKind;
  /** What the next thing names, as the core sends it. */
  readonly subject: string;
  /** What is next, in words; the core names a review batch by its code alone. */
  readonly title: string;
  /** Why it comes first (UC-51 main.2). */
  readonly reason: string;
}

// Why the core put the item first: the batch the person holds, else the nearest time limit, else
// the longest wait (UC-51 main.2). The next thing carries no time, so the item it came from gives
// it.
function reasonOf(work: RoleWork): string {
  const next = work.next_thing;
  const item = work.items.find((one) => one.kind === next?.kind && one.subject === next.subject);
  if (item === undefined || next === null) {
    return '';
  }
  const title = titleOf(item.kind, item.count);
  if (item.kind === 'BatchSequencesLeft' || item.kind === 'ReviewBatchDoubts') {
    return `${title}: ${String(item.count)}.`;
  }
  if (item.time_limit !== null) {
    return `${title}: ${HOME_PHRASES.due(dateText(item.time_limit))}.`;
  }
  if (item.waited_days === null) {
    return `${title}.`;
  }
  // Only an assignment waits for an answer; an escalation or a failed run just waits.
  return item.kind === 'IdleAssignment'
    ? HOME_PHRASES.unanswered(title, item.waited_days)
    : HOME_PHRASES.waitedMost(title, item.waited_days);
}

/** What get_open_assignment says of the batch that «Seguir anotando» opens. */
export type OpenedBatch = Pick<
  components['schemas']['AssignmentSummary'],
  'code' | 'sequences_left'
>;

/**
 * Makes the next thing of the annotator speak of the batch that «Seguir anotando» opens.
 *
 * A person may hold two batches (UC-07 main.3). The core then ranks first the one with the
 * nearest limit or the longest wait, while `#/seguir` opens the oldest assignment. The card
 * and its buttons must name one batch, so the assignment's batch takes the card. The estimate
 * belongs to the ranked batch, so another batch shows none.
 *
 * The count comes from the pending item of the assignment's batch, which counts what the canvas
 * counts. The assignment's `sequences_left` leaves out a sequence whose species waits for the
 * experts as «Especie sensible» and whose other fields are Final or answered, so it stands in only
 * when no item has the code.
 *
 * @param roles - The work of each role.
 * @param opened - The open assignment, or undefined until the core names it.
 * @returns The work, with the batch of the assignment as the annotator's next thing.
 */
export function resumedRoles(
  roles: readonly RoleWork[],
  opened: OpenedBatch | undefined,
): readonly RoleWork[] {
  const code = opened?.code ?? null;
  if (opened === undefined || code === null) {
    return roles;
  }
  return roles.map((work) => {
    const next = work.next_thing;
    if (next?.kind !== 'BatchSequencesLeft') {
      return work;
    }
    const listed = work.items.find((one) => one.kind === next.kind && one.subject === code);
    return {
      ...work,
      next_thing: {
        ...next,
        subject: code,
        remaining: listed?.count ?? opened.sequences_left,
        estimated_time: next.subject === code ? next.estimated_time : null,
      },
    };
  });
}

/**
 * Counts the days that are left before the client's secret expires.
 *
 * The core sends the reminder with the count 1, and its time limit is the first instant of the
 * expiry day in UTC. The days run from today on the computer's calendar to that day, as the card
 * that replaces the client reads it (UC-46 V3).
 *
 * @param roles - The work of each role.
 * @param now - The clock's moment.
 * @returns The work, in which the reminder counts the days left, never under zero.
 */
export function countedDays(roles: readonly RoleWork[], now: Date): readonly RoleWork[] {
  const today = Date.parse(localDayOf(now));
  return roles.map((work) => ({
    ...work,
    items: work.items.map((item) => {
      if (item.kind !== 'ClientSecretRenewal' || item.time_limit === null) {
        return item;
      }
      const day = utcDayOf(item.time_limit);
      return day === undefined
        ? item
        : { ...item, count: Math.max(0, (Date.parse(day) - today) / DAY_MS) };
    }),
  }));
}

/**
 * Gives the screen that a row of an item opens.
 *
 * No screen has an address for one batch, and `#/seguir` opens one of the held batches. The
 * row of another held batch therefore opens nothing.
 *
 * @param item - The pending item.
 * @param resumed - The code of the batch that «Seguir anotando» opens, if the person holds one.
 * @returns The screen, or null while the row opens nothing.
 */
export function screenOfItem(item: PendingItem, resumed: string | undefined): ScreenId | null {
  return item.kind === 'BatchSequencesLeft' && item.subject !== resumed
    ? null
    : targetOf(item.kind);
}

/**
 * Draws the idle assignments in one row, as frame 52:2415 does.
 *
 * The core sends one item for each assignment. The row counts them and names the one that has
 * waited longest, and it opens «Lotes», which lists them all.
 *
 * @param items - The items of a list.
 * @returns The list, with the assignments gathered where the first one stood.
 */
export function gatheredAssignments(items: readonly PendingItem[]): readonly PendingItem[] {
  const idle = items.filter((item) => item.kind === 'IdleAssignment');
  const [first, ...rest] = idle;
  if (first === undefined || rest.length === 0) {
    return items;
  }
  const longest = rest.reduce(
    (found, item) => ((item.waited_days ?? 0) > (found.waited_days ?? 0) ? item : found),
    first,
  );
  const row: PendingItem = {
    ...longest,
    count: idle.length,
    subject: longest.subject === null ? null : HOME_PHRASES.amongThem(longest.subject),
  };
  return items.flatMap((item) => {
    if (item.kind !== 'IdleAssignment') {
      return [item];
    }
    return item === first ? [row] : [];
  });
}

/**
 * Makes the cards of «Lo siguiente», one per role that has a next thing.
 *
 * @param roles - The work of each role, in the core's order.
 * @returns The cards in the same order.
 */
export function nextCards(roles: readonly RoleWork[]): readonly NextCard[] {
  return roles.flatMap((work) =>
    work.next_thing === null
      ? []
      : [
          {
            role: work.role,
            kind: work.next_thing.kind,
            subject: work.next_thing.subject,
            title: namedOf(work.next_thing.kind, work.next_thing.subject),
            reason: reasonOf(work),
          },
        ],
  );
}

// The kinds that the frames draw outside the list of pending items: the strip of stages, the
// card of the founding steps, the yearly line, the access band and the monthly reminder.
const OWN_PLACE: ReadonlySet<ItemKind> = new Set<ItemKind>([
  'WorkByStage',
  'FoundingStepsLeft',
  'RegisterNotesYearlyLine',
  'AccessEnding',
  'UntestedModelReminder',
]);

/**
 * Gives the items of some kinds from every role.
 *
 * @param roles - The work of each role.
 * @param kind - The kind to take.
 * @returns The items of the kind, in the core's order.
 */
export function itemsOfKind(roles: readonly RoleWork[], kind: ItemKind): readonly PendingItem[] {
  return roles.flatMap((work) => work.items.filter((item) => item.kind === kind));
}

/**
 * Gives the items that the list of pending items shows.
 *
 * @param roles - The work of each role.
 * @returns The items of every role that have no place of their own.
 */
export function listedItems(roles: readonly RoleWork[]): readonly PendingItem[] {
  return roles.flatMap((work) => work.items.filter((item) => !OWN_PLACE.has(item.kind)));
}

// A batch's doubts and a run belong to the card that names them.
const NAMED_BY_ITS_CARD: ReadonlySet<ItemKind> = new Set<ItemKind>([
  'ReviewBatchDoubts',
  'RunInProgress',
]);

/**
 * Leaves out of a list the doubts and the run that a card of «Lo siguiente» already names, as
 * frames 52:2415, 191:16621 and 191:16815 do; frame 191:16740 lists the escalated sequence in
 * both places.
 *
 * @param items - The items of the list.
 * @param cards - The cards on the same screen.
 * @returns The other items, in their order.
 */
export function beyondCards(
  items: readonly PendingItem[],
  cards: readonly NextCard[],
): readonly PendingItem[] {
  return items.filter(
    (item) =>
      !(
        NAMED_BY_ITS_CARD.has(item.kind) &&
        cards.some((card) => card.kind === item.kind && card.subject === item.subject)
      ),
  );
}

/**
 * Says whether nothing awaits the person (UC-51 V4).
 *
 * The counts by stage ask nothing of the person, so they do not count; every other item does.
 *
 * @param roles - The work of each role.
 * @returns True without a next thing and without an item that asks something.
 */
export function nothingAwaits(roles: readonly RoleWork[]): boolean {
  return roles.every(
    (work) => work.next_thing === null && work.items.every((item) => item.kind === 'WorkByStage'),
  );
}
