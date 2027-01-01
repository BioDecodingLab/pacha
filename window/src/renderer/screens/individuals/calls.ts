/** The reads of the catalogue screen and the words for a call that failed (UC-49). */

import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { FailedCall, Loaded } from '../../api/loaded.ts';
import type { PersonId } from '../../api/current-person.tsx';
import {
  type Characteristic,
  narrowedIds,
  speciesOfFields,
  type FieldView,
  type Species,
  type SpeciesGroup,
  wordsOfChosen,
} from './catalogue-view.ts';
import { FAILURE_TEXTS } from './texts.ts';

/**
 * Gives the name, without its folders, of the photo that a refusal says does not open.
 *
 * @param result - The failed call.
 * @returns The file's name, or undefined for any other failure.
 */
function unreadablePhoto(result: FailedCall): string | undefined {
  if (result.outcome !== CallOutcome.Refused || exceptionOf(result) !== 'PhotoUnreadable') {
    return undefined;
  }
  const body = (result.refusal as { readonly body?: { readonly file?: unknown } }).body;
  // A path of Windows uses either slash, and one of Linux or macOS the forward one.
  return typeof body?.file === 'string' ? body.file.split(/[\\/]/).pop() : undefined;
}

/**
 * Says in Spanish why a call did not give its answer.
 *
 * @param result - The failed call.
 * @returns The text to show.
 */
export function failureText(result: FailedCall): string {
  if (result.outcome === CallOutcome.CoreUnavailable) {
    return FAILURE_TEXTS.noCore;
  }
  if (result.outcome === CallOutcome.NotSent) {
    return FAILURE_TEXTS.notSent;
  }
  // Chromium decodes no HEIC or TIFF photo, so the window passes those on unjudged, and only the
  // core's refusal names one that does not open (UC-49 E5, E7).
  const photo = unreadablePhoto(result);
  if (photo !== undefined) {
    return FAILURE_TEXTS.unreadable(photo);
  }
  const byStatus: Readonly<Record<number, string>> = {
    403: FAILURE_TEXTS.role,
    404: FAILURE_TEXTS.unknown,
    501: FAILURE_TEXTS.notBuilt,
    503: FAILURE_TEXTS.unavailable,
  };
  return byStatus[result.refusal.status] ?? FAILURE_TEXTS.fault;
}

/**
 * Gives the name of the contract's exception that a 409 refusal carries.
 *
 * @param result - The failed call.
 * @returns The exception's name, or undefined for any other failure.
 */
export function exceptionOf(result: FailedCall): string | undefined {
  if (result.outcome !== CallOutcome.Refused || result.refusal.status !== 409) {
    return undefined;
  }
  const body = (result.refusal as { readonly body?: { readonly exception?: unknown } }).body;
  return typeof body?.exception === 'string' ? body.exception : undefined;
}

/**
 * Reads the catalogue: every species identified individually, with its list and its individuals.
 *
 * @param api - The local API.
 * @param expert - The expert who looks.
 * @param chosen - The characteristics that the filter holds.
 * @returns The groups, or why they cannot be read.
 */
export async function readCatalogue(
  api: LocalApi,
  expert: PersonId,
  chosen: readonly string[],
): Promise<Loaded<readonly SpeciesGroup[]>> {
  const listed = await api.call('/annotation/list_observation_fields', { member: expert });
  if (listed.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(listed) };
  }
  const fields: FieldView[] = [];
  for (const item of listed.answer) {
    const view = await api.call('/annotation/get_observation_field', {
      member: expert,
      field: item.field,
    });
    if (view.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(view) };
    }
    fields.push(view.answer);
  }
  const lists: { readonly species: Species; readonly list: readonly Characteristic[] }[] = [];
  for (const species of speciesOfFields(fields)) {
    const list = await api.call('/annotation/list_characteristics', {
      expert,
      species: species.id,
    });
    // The catalogue's reads refuse a species that is not identified individually as unknown.
    if (list.outcome === CallOutcome.Refused && list.refusal.status === 404) {
      continue;
    }
    if (list.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(list) };
    }
    lists.push({ species, list: list.answer });
  }
  const words = wordsOfChosen(
    lists.map((each) => each.list),
    chosen,
  );
  const groups: SpeciesGroup[] = [];
  for (const { species, list } of lists) {
    const narrowing = narrowedIds(list, words);
    const individuals = await api.call('/annotation/list_individuals', {
      expert,
      species: species.id,
      characteristics: [...narrowing],
    });
    if (individuals.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(individuals) };
    }
    groups.push({
      species,
      characteristics: list,
      individuals: individuals.answer,
      filteredOut: words.length > 0 && narrowing.length === 0,
    });
  }
  return { kind: 'ready', value: groups };
}
