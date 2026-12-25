/** The pure rules of the screen that gives batches to people (UC-07). */

import type { components } from '../../../shared/api/schema.ts';
import { dayRange } from '../batches/follow-view.ts';

type Schemas = components['schemas'];

/** The people named on each batch, by the batch's identifier. */
export type Named = Readonly<Record<string, readonly string[]>>;

/** The time limit in days that she typed for a specialist, by batch and person. */
export type Limits = Readonly<Record<string, string>>;

/**
 * Gives the key of one person on one batch.
 *
 * @param batch - The batch's identifier.
 * @param person - The person's identifier.
 * @returns The key under which the screen keeps what concerns that pair.
 */
export function pairKey(batch: string, person: string): string {
  return `${batch} ${person}`;
}

/**
 * Reads a whole number of days of at least one.
 *
 * @param text - What she typed.
 * @returns The number, or undefined when the text is anything else (UC-07 E9).
 */
export function wholeDays(text: string): number | undefined {
  return /^[0-9]+$/u.test(text) && Number(text) >= 1 ? Number(text) : undefined;
}

/**
 * Says whether she typed a time limit that is not a whole number of days.
 *
 * The naming would leave such a limit out and the core would apply the one of the role grant
 * without telling her, so the confirmation waits until she corrects it (UC-07 V3).
 *
 * @param text - What she typed, empty when she typed nothing.
 * @returns Whether the text stands for no limit she could mean.
 */
export function isBadLimit(text: string): boolean {
  return text !== '' && wholeDays(text) === undefined;
}

/**
 * Words the day of an ISO date or time, such as «1 may 2025».
 *
 * @param iso - The date or time as the core wrote it.
 * @returns The day in the screen's short form.
 */
export function dayWord(iso: string): string {
  const day = iso.slice(0, 10);
  return dayRange({ start: day, end: day });
}

/**
 * Builds the namings of the act from what she checked.
 *
 * A batch with nobody named takes no part, and a person without a typed limit goes without one,
 * so that the core applies the limit of her role grant (UC-07 V3).
 *
 * @param named - The people named on each batch.
 * @param limits - The limits she typed.
 * @returns One naming for each batch with a person.
 */
export function namingsOf(named: Named, limits: Limits): Schemas['BatchNaming'][] {
  return Object.entries(named)
    .filter(([, people]) => people.length > 0)
    .map(([batch, people]) => ({
      batch,
      people: people.map((person) => {
        const days = wholeDays(limits[pairKey(batch, person)] ?? '');
        return {
          person,
          time_limit: days === undefined ? null : `P${String(days)}D`,
        };
      }),
    }));
}

/** How many fields of a review batch need one same number of agreeing answers. */
export interface NeedGroup {
  readonly answers: number;
  readonly fields: number;
}

/**
 * Groups the doubtful fields by the agreeing answers that each still needs (UC-07 V3.2).
 *
 * A field that needs no more answers takes no part.
 *
 * @param needs - The agreeing answers that each field still needs.
 * @returns The groups, from the fewest answers to the most.
 */
export function needGroups(needs: readonly Schemas['BatchFieldNeed'][]): NeedGroup[] {
  const counts = new Map<number, number>();
  for (const { agreeing_answers_needed: answers } of needs) {
    if (answers > 0) {
      counts.set(answers, (counts.get(answers) ?? 0) + 1);
    }
  }
  return [...counts]
    .sort(([first], [second]) => first - second)
    .map(([answers, fields]) => ({ answers, fields }));
}

/**
 * Counts the fields of a review batch that a number of people cannot make Final (D-505, D-941).
 *
 * @param needs - The agreeing answers that each field still needs.
 * @param people - How many people can still agree.
 * @returns How many fields need more agreeing answers than that.
 */
export function unfinishable(needs: readonly Schemas['BatchFieldNeed'][], people: number): number {
  return needs.filter((need) => need.agreeing_answers_needed > people).length;
}

/**
 * Writes a share between 0 and 1 as a Spanish percentage.
 *
 * @param share - The share.
 * @returns The percentage with no decimals, such as `88 %`.
 */
export function percent(share: number): string {
  return `${String(Math.round(share * 100))} %`;
}

/**
 * Picks the fields whose answers she discards.
 *
 * @param fields - The fields of the summary.
 * @param dropped - The fields she chose to discard.
 * @returns The identifiers in the order of the summary, which the act takes.
 */
export function discardedFields(
  fields: readonly Schemas['FieldAgreement'][],
  dropped: ReadonlySet<string>,
): string[] {
  return fields.map((each) => each.field).filter((field) => dropped.has(field));
}
