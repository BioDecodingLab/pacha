/**
 * The rules of the species search: how a typed text finds a value of the organisation's list,
 * which values come first and how a rank is named (UC-02 step 3, Figma frame 46:841).
 *
 * The search runs in the window over the list that list_fields_to_answer gave, so each key she
 * types narrows the list at once and the core is not asked again.
 */

import type { components } from '../../../shared/api/schema.ts';
import { choiceName, type ChoiceView, type TaxonRank } from './answer-draft.ts';
import { RANK_WORDS } from './answer-texts.ts';

type Schemas = components['schemas'];

/** The most values that a search shows, so a list of thousands stays quick to read. */
export const RESULT_LIMIT = 30;

/** The most recent answers that the panel offers as chips. */
export const RECENT_LIMIT = 5;

/**
 * Writes a text the way the search compares it: without capitals and without accents, so
 * «Águila» matches «aguila» and «Tapir» matches «TAPIR».
 *
 * @param text - Any text.
 * @returns The text in lower case, without diacritical marks.
 */
export function foldText(text: string): string {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
}

function wordsOf(choice: ChoiceView): string {
  const names = [
    choice.name,
    choiceName(choice),
    ...choice.name_translations.map((entry: Schemas['LocalisedText']) => entry.text),
    choice.scientific_name ?? '',
  ];
  return foldText(names.join(' '));
}

/**
 * Says whether a value matches the typed text: every word of the text appears in the value's
 * name, in a translation of it or in its scientific name.
 *
 * @param choice - A value of the list.
 * @param query - The text she typed.
 * @returns True when every word of the text occurs; an empty text matches every value.
 */
export function matchesQuery(choice: ChoiceView, query: string): boolean {
  const words = foldText(query)
    .split(/\s+/u)
    .filter((word) => word !== '');
  const haystack = wordsOf(choice);
  return words.every((word) => haystack.includes(word));
}

/** What a search found. */
export interface SearchResult {
  /** The values to show, in the order of the list, at most RESULT_LIMIT. */
  readonly shown: readonly ChoiceView[];
  /** How many values match in all. */
  readonly total: number;
}

/**
 * Searches the list by name and by scientific name, at every rank.
 *
 * @param choices - The values of the field, in the order the core gave.
 * @param query - The text she typed.
 * @returns The first values that match and how many match in all.
 */
export function searchChoices(choices: readonly ChoiceView[], query: string): SearchResult {
  const found = choices.filter((choice) => matchesQuery(choice, query));
  return { shown: found.slice(0, RESULT_LIMIT), total: found.length };
}

// The core writes the time as an ISO 8601 text, and two texts with different offsets do not
// sort as the moments they name, so the order compares the moments.
function answeredAt(choice: ChoiceView): number {
  return Date.parse(choice.last_answered_at ?? '') || 0;
}

/**
 * Picks the values that she answered lately, the latest first.
 *
 * @param choices - The values of the field.
 * @returns The values with a time of her latest answer, ordered by that time, at most
 *   RECENT_LIMIT.
 */
export function recentChoices(choices: readonly ChoiceView[]): readonly ChoiceView[] {
  return choices
    .filter((choice) => choice.last_answered_at !== null)
    .toSorted((a, b) => answeredAt(b) - answeredAt(a))
    .slice(0, RECENT_LIMIT);
}

/**
 * Picks the values that the coordination shows first, in the order of the list.
 *
 * @param choices - The values of the field.
 * @returns The values marked shown first.
 */
export function firstChoices(choices: readonly ChoiceView[]): readonly ChoiceView[] {
  return choices.filter((choice) => choice.shown_first);
}

/**
 * Names a rank as the badges write it.
 *
 * @param rank - The rank of a species value.
 * @returns The word, such as «género».
 */
export function rankWord(rank: TaxonRank): string {
  return RANK_WORDS[rank];
}
