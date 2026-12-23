/**
 * The pure rules of the calibration (UC-47): which rows the tables hold, what the accepted
 * calibration has become and how figures and times are written.
 *
 * The core learns and judges; the window only chooses what to show and words it.
 */

import type { components } from '../../../shared/api/schema.ts';
import { formatNumber } from '../consensus-rule/rule-view.ts';

type Schemas = components['schemas'];

/** One person's figure for one species group or one field, as a row of the tables. */
export interface LearnedRow {
  readonly person: string;
  /** The species group or the observation field. */
  readonly target: string;
  readonly reliability: number;
  readonly record: number;
  readonly inUse: number;
  readonly easy: number;
  readonly hard: number;
  readonly atBound: boolean;
}

/**
 * Lays out the figures of each person for each species group (D-723).
 *
 * @param preview - What the checked answers teach.
 * @returns One row per figure.
 */
export function groupRows(preview: Schemas['CalibrationPreview']): LearnedRow[] {
  return preview.group_reliabilities.map((each) => rowOf(each, each.group));
}

/**
 * Lays out the figures of each person for each observation field (D-723).
 *
 * @param preview - What the checked answers teach.
 * @returns One row per figure.
 */
export function fieldRows(preview: Schemas['CalibrationPreview']): LearnedRow[] {
  return preview.field_reliabilities.map((each) => rowOf(each, each.field));
}

function rowOf(
  each: Schemas['GroupReliability'] | Schemas['FieldReliability'],
  target: string,
): LearnedRow {
  return {
    person: each.person,
    target,
    reliability: each.reliability,
    record: each.record,
    inUse: each.in_use,
    easy: each.easy_score,
    hard: each.hard_score,
    atBound: each.at_bound,
  };
}

/**
 * Keeps the rows whose written figure would change, so that the dialog lists no figure that
 * reads the same before and after.
 *
 * @param rows - The rows of both tables.
 * @returns The rows whose value in use differs from the learned one as she reads them.
 */
export function changedRows(rows: readonly LearnedRow[]): LearnedRow[] {
  return rows.filter((row) => figure(row.inUse) !== figure(row.reliability));
}

/** What has become of a calibration that she accepted. */
export type Standing = 'saved' | 'otherCounted' | 'ruleChanged' | 'waiting';

/**
 * Tells what has become of an accepted calibration. It counts only if it is the one counted; a
 * third calibration means another coordinator's arrived first (UC-47 E2), and a newer rule
 * version means hers can never count (UC-47 E7, D-710).
 *
 * @param preview - The calibration that she accepted.
 * @param counted - The calibration counted now, or null when none counts yet.
 * @param ruleVersion - The version of the rule now in force.
 * @returns Where the calibration stands.
 */
export function standingOf(
  preview: Schemas['CalibrationPreview'],
  counted: string | null,
  ruleVersion: number,
): Standing {
  if (counted === preview.calibration) {
    return 'saved';
  }
  if (counted !== null && counted !== preview.replaces) {
    return 'otherCounted';
  }
  return ruleVersion > preview.rule_version ? 'ruleChanged' : 'waiting';
}

/**
 * Reads the instant that a UUID version 7 holds, since the core names a preview with one and
 * asks for that instant when it computes again (UC-47 E5).
 *
 * @param identifier - The preview's identifier.
 * @returns The instant in ISO form, or null when the identifier is of another version.
 */
export function instantOf(identifier: string): string | null {
  const digits = identifier.replaceAll('-', '');
  if (digits.charAt(12) !== '7') {
    return null;
  }
  return new Date(Number.parseInt(digits.slice(0, 12), 16)).toISOString();
}

/**
 * Writes a reliability. A figure above 0,99 keeps three decimals, so that the experts' bound of
 * 0,995 does not read as 1,00 (D-708).
 *
 * @param value - A share between 0 and 1.
 * @returns The text, such as «0,91».
 */
export function figure(value: number): string {
  return formatNumber(Number(value.toFixed(value > 0.99 ? 3 : 2)), 2);
}

/**
 * Writes a box or span weight, which is 1 divided by an average miss and so may be large
 * (D-709). From 10 up it reads whole, as UC-47 writes 30 and 11.
 *
 * @param value - The weight.
 * @returns The text, such as «30» or «2,5».
 */
export function weightText(value: number): string {
  return formatNumber(Number(value.toFixed(value < 10 ? 1 : 0)));
}

/**
 * Writes a share as a percentage with at most one decimal.
 *
 * @param value - A share between 0 and 1.
 * @returns The text, such as «96,8 %».
 */
export function percent(value: number): string {
  return `${formatNumber(Number((value * 100).toFixed(1)))}\u00a0%`;
}

const MONTHS = [
  'ene',
  'feb',
  'mar',
  'abr',
  'may',
  'jun',
  'jul',
  'ago',
  'sep',
  'oct',
  'nov',
  'dic',
] as const;

/**
 * Writes the day of an instant in this computer's time zone.
 *
 * @param iso - The instant.
 * @returns The text, such as «1 oct».
 */
export function dayText(iso: string): string {
  const at = new Date(iso);
  return `${String(at.getDate())} ${MONTHS[at.getMonth()] ?? ''}`;
}

/**
 * Writes the time of an instant in this computer's time zone.
 *
 * @param iso - The instant.
 * @returns The text, such as «10:46».
 */
export function timeOfDay(iso: string): string {
  const at = new Date(iso);
  const two = (part: number): string => String(part).padStart(2, '0');
  return `${two(at.getHours())}:${two(at.getMinutes())}`;
}

/**
 * Writes the month that a figure of the report covers.
 *
 * @param date - The first day of the month, such as «2026-08-01».
 * @returns The month and its year, since a report may span two years, such as «Agosto de
 *   2026». It starts with a capital, since it heads a group of rows.
 */
export function monthName(date: string): string {
  const month = new Intl.DateTimeFormat('es-EC', {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  });
  const words = month.format(new Date(`${date}T00:00:00Z`));
  return `${words.charAt(0).toUpperCase()}${words.slice(1)}`;
}

/**
 * Writes the short tail of an identifier, which tells apart two things that no read names.
 *
 * @param identifier - The identifier.
 * @returns Its last four characters.
 */
export function tail(identifier: string): string {
  return identifier.slice(-4);
}
