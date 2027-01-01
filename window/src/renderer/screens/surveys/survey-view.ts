/**
 * The pure rules of the surveys screen: what a person may do, how a survey's period reads
 * against today, and when a save must warn about trap-nights (UC-35).
 *
 * The core decides every rule of a survey. These functions only shape its answers for the
 * screen, so a component test and a property test check them without a core.
 */

import type { Role } from '../../api/sign-in.tsx';
import type { components } from '../../../shared/api/schema.ts';

/** A survey's period as the core gives it: two days in the form 2026-07-01. */
export type Period = components['schemas']['Period'];

/** One contributor as the screen holds her: what the core receives and the name her chip shows. */
export interface ChosenContributor {
  readonly name: string;
  readonly entry: components['schemas']['ContributorEntry'];
}

/** What the person may do on the screen, which follows her role (D-606, D-791). */
export const SurveyAccess = {
  /** Creates, changes, deletes and restores surveys, and adds or removes deployments. */
  Coordinator: 'coordinator',
  /** Consults surveys with their deployments and changes only a survey's design. */
  Expert: 'expert',
  /** Consults surveys, without editing anything. */
  Reader: 'reader',
} as const;

/** One of the three kinds of access. */
export type SurveyAccess = (typeof SurveyAccess)[keyof typeof SurveyAccess];

/**
 * Gives what a person may do with surveys, from the roles of her grants (D-606, D-791).
 *
 * @param roles - The roles of the person's grants in force now.
 * @returns Every act for a coordinator, the design alone for an expert, and consulting for
 *     every other role.
 */
export function surveyAccessOf(roles: readonly Role[]): SurveyAccess {
  if (roles.includes('coordinator')) {
    return SurveyAccess.Coordinator;
  }
  return roles.includes('expert') ? SurveyAccess.Expert : SurveyAccess.Reader;
}

/** Where a survey's period stands against today. */
export const SurveyStatus = {
  /** The period starts after today. */
  Upcoming: 'upcoming',
  /** Today falls inside the period, both ends included. */
  Running: 'running',
  /** The period ended before today. */
  Ended: 'ended',
} as const;

/** One of the three positions of a period. */
export type SurveyStatus = (typeof SurveyStatus)[keyof typeof SurveyStatus];

/**
 * Gives a date's day in the form that the core writes, from the computer's calendar.
 *
 * @param date - The date, such as today.
 * @returns The day, such as «2026-07-01».
 */
export function isoDay(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${String(date.getFullYear())}-${month}-${day}`;
}

/**
 * Places a period against today.
 *
 * Days in the form 2026-07-01 sort as text in the order of the calendar, so the comparison
 * needs no parsing.
 *
 * @param period - The survey's period.
 * @param today - Today's day, in the same form.
 * @returns Whether the period is upcoming, running or ended.
 */
export function surveyStatus(period: Period, today: string): SurveyStatus {
  if (today < period.start) {
    return SurveyStatus.Upcoming;
  }
  return today > period.end ? SurveyStatus.Ended : SurveyStatus.Running;
}

/** The trap-nights of a survey before and after one save, as get_trap_nights_change gives them. */
export interface TrapNightsChange {
  /** The trap-nights that the survey counts now. */
  readonly before: number;
  /** The trap-nights that it would count after the save. */
  readonly after: number;
}

/**
 * Says whether a save must warn before it changes a survey's trap-nights.
 *
 * UC-35 E3 warns only when the survey already counts some trap-nights and the save changes
 * them; a survey that counts none has no figure that a report could already hold (D-609).
 *
 * @param change - The trap-nights before and after the save.
 * @returns True when the save must warn first.
 */
export function needsTrapNightsWarning(change: TrapNightsChange): boolean {
  return change.before > 0 && change.after !== change.before;
}

/** A key of the core's answer and the value it carries, as the window words them. */
export interface KeyedText {
  /** The key, such as «name_returns». */
  readonly key: string;
  /** The value after the first colon, or none. */
  readonly value: string | undefined;
}

/**
 * Splits a key of the core's answer from its value.
 *
 * The core answers keys, never screen texts, and joins a value after the first colon, such as
 * «name_returns:Piloto 2024». A value may itself hold colons, so only the first one splits.
 *
 * @param text - The key, alone or with its value.
 * @returns The key and the value.
 */
export function readKeyed(text: string): KeyedText {
  const colon = text.indexOf(':');
  return colon === -1
    ? { key: text, value: undefined }
    : { key: text.slice(0, colon), value: text.slice(colon + 1) };
}

/**
 * Adds up the nights of some deployments.
 *
 * @param rows - The deployments, each with the nights it counts inside the survey's period.
 * @returns The sum, zero for no deployment.
 */
export function sumNights(rows: readonly { readonly nights_counted: number }[]): number {
  return rows.reduce((sum, row) => sum + row.nights_counted, 0);
}

/**
 * Says whether two periods differ.
 *
 * @param left - One period.
 * @param right - The other.
 * @returns True when a start or an end differs.
 */
export function periodsDiffer(left: Period, right: Period): boolean {
  return left.start !== right.start || left.end !== right.end;
}

/** A member of the organisation as the form's suggestions need her. */
export interface Member {
  readonly person: string;
  readonly full_name: string;
}

// A name as the search compares it: without accents and without case, so «raul» finds «Raúl».
const folded = (text: string): string =>
  text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLocaleLowerCase('es');

/**
 * Gives the members that the field offers while she types (UC-35 main-create, step 1).
 *
 * A member already among the contributors is not offered again, so one account is credited once.
 *
 * @param members - The members of the organisation.
 * @param typed - What the field holds.
 * @param added - The member of each contributor added so far; null for a typed name.
 * @returns The members whose full name holds what she typed, in alphabetical order.
 */
export function suggestedMembers<M extends Member>(
  members: readonly M[],
  typed: string,
  added: readonly (string | null)[],
): readonly M[] {
  const sought = folded(typed.trim());
  if (sought === '') {
    return [];
  }
  return members
    .filter((member) => !added.includes(member.person) && folded(member.full_name).includes(sought))
    .toSorted((left, right) => left.full_name.localeCompare(right.full_name, 'es'));
}

/**
 * Gives a recorded contributor in the form that a change sends back.
 *
 * `update_survey` replaces the whole list, so a contributor that stays goes back as she was: an
 * account by its member, and a typed name with its mark of person or institution (D-928).
 * `get_survey` gives the member of each account to a coordinator alone, so the page draws no
 * editor over a list that lacks one. The name is empty for a member who has not signed up or whom
 * a coordinator deleted, and the chip then says so.
 *
 * @param contributor - The contributor as `get_survey` gives her to a coordinator.
 * @param unnamed - What the screen calls an account without a name.
 * @returns The contributor as the screen holds her.
 */
export function keptContributor(
  contributor: components['schemas']['ContributorView'],
  unnamed: string,
): ChosenContributor {
  const { name, kind, role, member } = contributor;
  return {
    name: name === '' ? unnamed : name,
    entry:
      member === null
        ? { member: null, typed_name: name, typed_kind: kind, role }
        : { member, typed_name: null, typed_kind: null, role },
  };
}
