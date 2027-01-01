/**
 * How the screen of the observation fields reads the core and words its refusals.
 *
 * Reading and wording a failure stay apart from the screen's drawing, so the screen only says
 * what it asks for (C15 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import type { FailedCall, Loaded } from '../../api/loaded.ts';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { missingColumn } from './fields-view.ts';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** A field of the list, with its detail. */
export interface Field {
  readonly item: Schemas['ObservationFieldListItem'];
  readonly view: Schemas['ObservationFieldView'];
}

/**
 * Tells whether a coordinator's mark keeps a field from some members.
 *
 * @param field - The field.
 * @returns True for a restricted field, also when she is not admitted to it.
 */
export function isRestricted(field: Field): boolean {
  const { readers, hidden } = field.view;
  return hidden || (readers !== null && readers !== 'every member');
}

/**
 * Names the exception of a refused call, which the local API sends in the refusal's body.
 *
 * @param result - The failed call.
 * @returns The exception's name, or undefined when the call was not refused with one.
 */
export function exceptionOf(result: FailedCall): string | undefined {
  if (result.outcome !== CallOutcome.Refused) {
    return undefined;
  }
  const { body } = result.refusal as { readonly body?: { readonly exception?: string } };
  return body?.exception;
}

/**
 * Words a failed call that no rule of UC-43 explains.
 *
 * @param result - The failed call.
 * @returns The text that the screen shows.
 */
export function failureText(result: FailedCall): string {
  const { failures } = TEXTS;
  switch (result.outcome) {
    case CallOutcome.CoreUnavailable:
      return failures.noCore;
    case CallOutcome.NotSent:
      return failures.notSent;
    case CallOutcome.Refused:
      switch (result.refusal.status) {
        case 403:
          return failures.role;
        case 501:
          return failures.notBuilt;
        case 503:
          return failures.unavailable;
        default:
          return failures.fault;
      }
  }
}

/** What a refusal needs to be explained in words. */
export interface Asked {
  readonly api: LocalApi;
  readonly member: PersonId;
  readonly fields: readonly Field[];
  /** The columns of the table that she gave, one of which the core may find missing (E7). */
  readonly columns?: readonly string[] | undefined;
  /** Whether the table goes to the species list. */
  readonly species?: boolean | undefined;
  /** The field she works on, absent while she creates one. */
  readonly field?: string | undefined;
  /** The names that her act gave, one of which another field or value holds (E1). */
  readonly names?: readonly string[] | undefined;
  /** The fields that her draft depends on, which may form a circle (E9). */
  readonly dependsOn?: readonly string[] | undefined;
}

// The core names the holder of a name in a second read, and only a name that a field or value
// holds answers it.
async function heldBy(asked: Asked): Promise<string> {
  return (await holderAmong(asked)) ?? TEXTS.nameHeld(asked.names?.[0] ?? '');
}

/**
 * Says which field or value holds one of the names that she wrote.
 *
 * @param asked - The names, the member and the field that she changes.
 * @returns The sentence that names the holder, or undefined when no name of hers has one.
 */
export async function holderAmong(asked: Asked): Promise<string | undefined> {
  const { api, member, field, names = [] } = asked;
  for (const name of names) {
    const result = await api.call('/annotation/get_name_holder', {
      member,
      name,
      field: field ?? null,
    });
    if (result.outcome !== CallOutcome.Done) {
      continue;
    }
    // The core answers with the names of the holding field and value, and with no identifier.
    const holder = result.answer;
    const retired = holder.retired ? TEXTS.nameHeldRetired : '';
    const held =
      holder.value === null
        ? TEXTS.nameHeldField(name, holder.field)
        : TEXTS.nameHeldValue(name, holder.value, holder.field);
    return `${held}${retired}`;
  }
  return undefined;
}

async function dependentNames(asked: Asked): Promise<string> {
  const { api, member, field = '' } = asked;
  const result = await api.call('/annotation/list_dependent_fields', { member, field });
  return result.outcome === CallOutcome.Done ? result.answer.join(', ') : '';
}

async function circleNames(asked: Asked): Promise<string> {
  const { api, member, field = '', dependsOn = [] } = asked;
  const result = await api.call('/annotation/list_dependency_circle', {
    member,
    field,
    depends_on: [...dependsOn],
  });
  return result.outcome === CallOutcome.Done ? result.answer.join(' → ') : '';
}

/**
 * Says why the core refused an act, with the names that the rule of UC-43 asks the screen to
 * give (E1, E3, E4, E7, E9, E11 and E12).
 *
 * @param asked - What she asked for.
 * @param result - The refused call.
 * @returns The sentence that the screen shows.
 */
export async function explain(asked: Asked, result: FailedCall): Promise<string> {
  switch (exceptionOf(result)) {
    case 'NameAlreadyHeld':
      return heldBy(asked);
    case 'FieldOrValueInUse':
      return TEXTS.inUse;
    case 'FieldHasCurrentDependents':
      return TEXTS.dependents(await dependentNames(asked));
    case 'DependentFieldsNotRestricted':
      return TEXTS.restrictDependents(await dependentNames(asked));
    case 'DependencyCircle':
      return TEXTS.circle(await circleNames(asked));
    case 'FieldChangedMeanwhile':
      return TEXTS.changedMeanwhile;
    case 'ValueTableLacksColumn':
      return TEXTS.lacksColumn(missingColumn(asked.columns ?? [], asked.species === true));
    default:
      return failureText(result);
  }
}

// The core gives the dependencies of a field by name, and its writes take identifiers. A name
// is unique among the organisation's fields (E1), so each name finds its field.
function withDependencyIdentifiers(fields: readonly Field[]): readonly Field[] {
  const identifiers = new Map(fields.map((each) => [each.view.name, each.item.field]));
  return fields.map((each) => ({
    item: each.item,
    view: {
      ...each.view,
      depends_on: each.view.depends_on.map((name) => identifiers.get(name) ?? name),
    },
  }));
}

/**
 * Reads the organisation's fields, each with its detail, which the list's own read lacks.
 *
 * @param api - The local API.
 * @param member - The person who reads.
 * @returns The fields in the order of the core's list, or why one cannot be read.
 */
export async function readFields(
  api: LocalApi,
  member: PersonId,
): Promise<Loaded<readonly Field[]>> {
  const listed = await api.call('/annotation/list_observation_fields', { member });
  if (listed.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(listed) };
  }
  const read = await Promise.all(
    listed.answer.map(async (item) => ({
      item,
      result: await api.call('/annotation/get_observation_field', { member, field: item.field }),
    })),
  );
  const fields: Field[] = [];
  for (const { item, result } of read) {
    if (result.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(result) };
    }
    fields.push({ item, view: result.answer });
  }
  return { kind: 'ready', value: withDependencyIdentifiers(fields) };
}
