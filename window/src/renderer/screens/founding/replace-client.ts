/**
 * The rules of the card that replaces the organisation's client that need no drawing: which fact
 * the coordinator still owes, the day her current secret expires and the line on the new expiry
 * (UC-46 V3).
 *
 * The card keeps these rules here, apart from React, so the unit and property tests check each
 * rule alone (C15 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  type AccountKind,
  type ClientAudience,
  type ClientGuideStep,
  needsAudience,
  publishedConfirmed,
  requiresSecret,
  type StorageKind,
} from './founding.ts';
import { REPLACE_TEXTS } from './texts.ts';

type PendingWork = components['schemas']['PendingWork'];

/** A fact that the coordinator owes before the card checks the new client. */
export const ReplaceFact = {
  /** Her storage: no card chooses it for her, so no client is checked against a guess. */
  Storage: 'storage',
  /** Her kind of account, which the guide and the check need beside the storage. */
  AccountKind: 'account-kind',
  /** The client of a Google Workspace account: Internal or External (UC-46 V4). */
  Audience: 'audience',
  /** Her confirmation that a Google client is published (P1 of get_client_check). */
  Publishing: 'publishing',
  /** The client's identifier, which the check and the command both need (P3). */
  ClientId: 'client-id',
  /** The secret of a client that its storage refuses without it (D-1114). */
  ClientSecret: 'client-secret',
} as const;

/** One fact that the coordinator owes. */
export type ReplaceFact = (typeof ReplaceFact)[keyof typeof ReplaceFact];

/** What the coordinator gave so far; a choice she has not made stays undefined. */
export interface ReplaceDraft {
  readonly storage?: StorageKind | undefined;
  readonly accountKind?: AccountKind | undefined;
  readonly audience?: ClientAudience | undefined;
  readonly publishConfirmed: boolean;
  readonly clientId: string;
  readonly secret: string;
}

/** The choice that the guide and the check take: the storage, the account and the audience. */
export interface GuideChoice {
  readonly storage: StorageKind;
  readonly account_kind: AccountKind;
  readonly audience: ClientAudience | null;
}

/**
 * Gives the choice that reads the guide, once she made every choice that her account needs.
 *
 * Only a Google Workspace account chooses an audience (P1 of list_client_guide_steps), so a
 * choice made earlier for another account goes nowhere.
 *
 * @param draft - What she chose so far.
 * @returns The choice, or undefined while a storage, a kind of account or a needed audience is
 *     still missing.
 */
export function guideChoiceOf(
  draft: Pick<ReplaceDraft, 'storage' | 'accountKind' | 'audience'>,
): GuideChoice | undefined {
  const { storage, accountKind } = draft;
  if (storage === undefined || accountKind === undefined) {
    return undefined;
  }
  if (!needsAudience(storage, accountKind)) {
    return { storage, account_kind: accountKind, audience: null };
  }
  return draft.audience === undefined
    ? undefined
    : { storage, account_kind: accountKind, audience: draft.audience };
}

/**
 * Lists the facts that the coordinator still owes, in the order of the card.
 *
 * The audience counts only for a Google Workspace account, and the publishing only when the
 * guide holds the step that publishes a client. A guide that was not read has no such step to
 * show, so the caller reads it before it asks this question (UC-46 main.1, V4). The secret
 * counts only for a storage that refuses a client without it.
 *
 * @param draft - What she gave.
 * @param steps - The pages of the guide for her choice, or undefined while it is not read.
 * @returns The missing facts; empty when the client may go to the check.
 */
export function missingFacts(
  draft: ReplaceDraft,
  steps: readonly ClientGuideStep[] | undefined,
): readonly ReplaceFact[] {
  const missing: ReplaceFact[] = [];
  if (draft.storage === undefined) {
    missing.push(ReplaceFact.Storage);
  }
  if (draft.accountKind === undefined) {
    missing.push(ReplaceFact.AccountKind);
  }
  if (
    draft.storage !== undefined &&
    draft.accountKind !== undefined &&
    needsAudience(draft.storage, draft.accountKind) &&
    draft.audience === undefined
  ) {
    missing.push(ReplaceFact.Audience);
  }
  if (steps !== undefined && !publishedConfirmed(steps, draft.publishConfirmed)) {
    missing.push(ReplaceFact.Publishing);
  }
  if (draft.clientId.trim() === '') {
    missing.push(ReplaceFact.ClientId);
  }
  if (draft.storage !== undefined && requiresSecret(draft.storage) && draft.secret.trim() === '') {
    missing.push(ReplaceFact.ClientSecret);
  }
  return missing;
}

/**
 * Names the console of a storage as the notice says it: «la consola» until she picks one.
 *
 * @param storage - Her storage, if she picked one.
 * @returns The console's name, ready after «lo que da».
 */
export function consoleName(storage: StorageKind | undefined): string {
  const texts = REPLACE_TEXTS.notice;
  switch (storage) {
    case 'GoogleDrive':
      return texts.consoleGoogle;
    case 'OneDrive':
      return texts.consoleMicrosoft;
    case 'NetworkDrive':
    case undefined:
      return texts.consoleUnknown;
  }
}

const ZONE = /(?:Z|[+-]\d{2}(?::?\d{2})?)$/iu;
const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/u;

/**
 * Reads the UTC calendar day of a moment that the core sent.
 *
 * An expiry is a calendar day, and the core's moment carries no zone of the computer, so the
 * card reads the day in UTC whatever the computer's own zone (StorageClient.secret_expiry). A
 * moment written without a zone counts as UTC, since the core writes its moments in UTC.
 *
 * @param instant - An ISO 8601 moment, such as `2028-12-01T00:00:00Z`.
 * @returns The day as `2028-12-01`, or undefined when the text is no moment.
 */
export function utcDayOf(instant: string): string | undefined {
  const text = instant.trim();
  const parsed = DATE_ONLY.test(text)
    ? Date.parse(`${text}T00:00:00Z`)
    : Date.parse(ZONE.test(text) ? text : `${text}Z`);
  return Number.isNaN(parsed) ? undefined : new Date(parsed).toISOString().slice(0, 10);
}

/**
 * Gives the day on which the coordinator's current client secret expires, when PACHA reminds her.
 *
 * The core lists the item `ClientSecretRenewal` among a coordinator's items from 60 days before
 * the expiry, and its `time_limit` names the day (UC-51 main.2).
 *
 * @param work - What `get_pending_work` returned for her.
 * @returns The UTC day, or undefined without the reminder or without a readable time limit.
 */
export function renewalDay(work: PendingWork): string | undefined {
  const item = work.roles
    .find((role) => role.role === 'coordinator')
    ?.items.find((candidate) => candidate.kind === 'ClientSecretRenewal');
  const limit = item?.time_limit;
  return limit === undefined || limit === null ? undefined : utcDayOf(limit);
}

// The Figma writes the month as three lower-case letters; Intl's Spanish «sept» differs.
const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

function partsOf(day: string): readonly [number, number, number] {
  const [year = '', month = '', date = ''] = day.split('-');
  return [Number(year), Number(month), Number(date)];
}

/**
 * Writes a day as the Figma does: «1 dic 2028».
 *
 * @param day - The day as `2028-12-01`.
 * @returns The day in Spanish.
 */
export function dayLabel(day: string): string {
  const [year, month, date] = partsOf(day);
  return `${String(date)} ${MONTHS[month - 1] ?? ''} ${String(year)}`;
}

/**
 * Counts the whole months from one day to a later one.
 *
 * A month counts once the day of the month has come: from 2 October 2028 to 1 October 2030 are
 * 23 months, and to 2 October 2030 are 24.
 *
 * @param from - The first day, as `2028-10-02`.
 * @param to - The later day.
 * @returns The whole months between them.
 */
export function wholeMonths(from: string, to: string): number {
  const [fromYear, fromMonth, fromDate] = partsOf(from);
  const [toYear, toMonth, toDate] = partsOf(to);
  const months = (toYear - fromYear) * 12 + (toMonth - fromMonth);
  return toDate < fromDate ? months - 1 : months;
}

/**
 * Words the line under the secret on the day it expires, as frame 936:152574 does.
 *
 * @param expiry - The day she gave, as `2030-10-02`.
 * @param today - Today's day on her computer's calendar.
 * @returns «El secreto nuevo vence el 2 oct 2030, en 24 meses.», for example; a day that is
 *     today or past has no count to give, so the line holds the day alone.
 */
export function expiryLine(expiry: string, today: string): string {
  const texts = REPLACE_TEXTS.expiry;
  const day = dayLabel(expiry);
  if (expiry <= today) {
    return texts.day(day);
  }
  return texts.inMonths(day, wholeMonths(today, expiry));
}

/**
 * Gives a date as the day on the computer's own calendar.
 *
 * @param date - The moment, such as the clock's now.
 * @returns The day as `2028-10-02`.
 */
export function localDayOf(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${String(date.getFullYear())}-${month}-${day}`;
}
