/**
 * What this computer keeps between imports: the mapping it saved last and the last time zone.
 *
 * No operation reads the saved mapping back, so the screen keeps its own copy to send the
 * whole mapping again, which `save_form_mapping` replaces whole. The copy holds question
 * titles only, never an answer.
 */

import type { Match } from './view.ts';

const MAPPING_KEY = 'pacha.field-register.mapping';
const OFFSET_KEY = 'pacha.field-register.offset';

/**
 * Keeps the mapping that the core just saved.
 *
 * @param matches - The saved matches.
 */
export function rememberMapping(matches: readonly Match[]): void {
  window.localStorage.setItem(MAPPING_KEY, JSON.stringify(matches));
}

/**
 * Gives the mapping that this computer saved last.
 *
 * @returns The matches, or none when this computer never saved one.
 */
export function rememberedMapping(): readonly Match[] {
  const text = window.localStorage.getItem(MAPPING_KEY);
  return text === null ? [] : (JSON.parse(text) as Match[]);
}

/**
 * Keeps the time zone of an import, which the next one starts from (UC-13 V6.1).
 *
 * @param minutes - The offset in minutes east of UTC.
 */
export function rememberOffset(minutes: number): void {
  window.localStorage.setItem(OFFSET_KEY, String(minutes));
}

/**
 * Gives the time zone of the last import.
 *
 * @returns The offset in minutes, or undefined before the first import.
 */
export function rememberedOffset(): number | undefined {
  const text = window.localStorage.getItem(OFFSET_KEY);
  return text === null ? undefined : Number(text);
}
