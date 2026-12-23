/**
 * The reads of the calibration, and the names that the rows show.
 *
 * The calibration names people, species groups, fields and values by identifiers. Other reads
 * give their names, and a name that no read gives is written as the tail of its identifier.
 */

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import type { Loaded } from '../../api/loaded.ts';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { failureText, type NameState } from '../consensus-rule/calls.ts';
import { tail } from './calibration-view.ts';
import { TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** The calibration counted now, or null when the roles' starting values rule. */
export type Counted = Schemas['CalibrationEntry'] | null;

/**
 * Reads the calibration counted now. The core answers 404 while none counts.
 *
 * @param api - The local API.
 * @param coordinator - The person who reads.
 * @returns The entry, null when none counts, or why the read failed.
 */
export async function readCounted(api: LocalApi, coordinator: PersonId): Promise<Loaded<Counted>> {
  const result = await api.call('/annotation/get_counted_calibration', { coordinator });
  if (result.outcome === CallOutcome.Done) {
    return { kind: 'ready', value: result.answer };
  }
  if (result.outcome === CallOutcome.Refused && result.refusal.status === 404) {
    return { kind: 'ready', value: null };
  }
  return { kind: 'failed', message: failureText(result) };
}

/**
 * Reads the names of the people. A failed read leaves no name, so the rows show identifiers.
 *
 * @param api - The local API.
 * @param coordinator - The person who reads.
 * @returns The full name of each person.
 */
export async function readPeople(
  api: LocalApi,
  coordinator: PersonId,
): Promise<ReadonlyMap<string, string>> {
  const result = await api.call('/synchronisation/get_people_listing', {
    coordinator,
    role: null,
    status: null,
  });
  if (result.outcome !== CallOutcome.Done) {
    return new Map();
  }
  return new Map(result.answer.people.map((each) => [each.person, each.full_name]));
}

/** How the calibration writes each thing that the core names by its identifier. */
export interface CalibrationNames {
  readonly person: (id: string) => string;
  readonly group: (id: string) => string;
  readonly field: (id: string) => string;
  readonly value: (id: string) => string;
}

/**
 * Gathers the names from the reads that give them.
 *
 * @param people - The names of the people.
 * @param named - The names of the species and fields, as the rule page read them.
 * @param ranks - The species groups that the rule in force accepts.
 * @returns How to write each identifier.
 */
export function namesOf(
  people: ReadonlyMap<string, string>,
  named: NameState,
  ranks: readonly Schemas['AcceptedRank'][],
): CalibrationNames {
  const groups = new Map(
    ranks.flatMap((each) =>
      each.species_group === null ? [] : [[each.species_group, each.name] as const],
    ),
  );
  const known = named.kind === 'ready' ? named.value : undefined;
  return {
    person: (id) => people.get(id) ?? TEXTS.names.person(tail(id)),
    group: (id) => groups.get(id) ?? TEXTS.names.group(tail(id)),
    field: (id) => known?.fields.get(id) ?? TEXTS.names.field(tail(id)),
    value: (id) => known?.values.get(id) ?? TEXTS.names.value(tail(id)),
  };
}
