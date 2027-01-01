/**
 * The reads of the core that the partition screen needs before it proposes, and the words of
 * every call that did not succeed (UC-06).
 */

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import type { FailedCall, Loaded } from '../../api/loaded.ts';
import { type PartitionDraft, type PartitionScope, requestOf } from './partition-view.ts';
import { FAILURES } from './texts.ts';

type Schemas = components['schemas'];

/** A field that a batch may ask, with the name the organisation gives it. */
export interface FieldChoice {
  readonly field: string;
  readonly name: string;
  readonly finalIn: number;
  readonly refusal: Schemas['FieldRefusalReason'] | null;
}

/** A station of the survey, by its code. */
export interface StationChoice {
  readonly station: string;
  readonly code: string;
}

/** What the sentence offers, read once. */
export interface Choices {
  readonly surveys: readonly Schemas['SurveyListItem'][];
  readonly fields: readonly Schemas['ObservationFieldListItem'][];
  readonly cameras: ReadonlyMap<string, string>;
  readonly lastSize: number;
  /** The size of the last review batches, in doubtful fields (UC-06 V5). */
  readonly lastReviewSize: number;
  /** The names of the people, for the holders of locks and of batches. */
  readonly people: ReadonlyMap<string, string>;
  /** The set that an expert released last, when her role may read it (UC-06 V3). */
  readonly set: Schemas['PrioritisedSetSummary'] | undefined;
}

/** The stations and deployments of one survey. */
export interface SurveyPlaces {
  readonly stations: readonly StationChoice[];
  readonly deployments: readonly {
    readonly deployment: string;
    readonly station: string;
    readonly code: string;
  }[];
}

/**
 * Words a call that did not succeed.
 *
 * @param failed - The call's result.
 * @returns What happened and what she can do, in Spanish.
 */
export function failureText(failed: FailedCall): string {
  if (failed.outcome === CallOutcome.CoreUnavailable) {
    return FAILURES.noCore;
  }
  if (failed.outcome === CallOutcome.NotSent) {
    return FAILURES.notSent;
  }
  switch (failed.refusal.status) {
    case 403:
      return FAILURES.role;
    case 404:
      return FAILURES.unknown;
    case 501:
      return FAILURES.notBuilt;
    case 503:
      return FAILURES.unavailable;
    default:
      return FAILURES.fault;
  }
}

/**
 * Reads what the sentence offers: surveys, fields, cameras, the last size, people's names and
 * the last released set.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @returns The choices, or the words of the first read that failed. The people and the set stay
 *   empty when her role may not read them, since the screen still works without them.
 */
export async function readChoices(api: LocalApi, coordinator: PersonId): Promise<Loaded<Choices>> {
  const [surveys, fields, cameras, size, reviewSize, people, set] = await Promise.all([
    api.call('/field_register/list_surveys', { member: coordinator }),
    api.call('/annotation/list_observation_fields', { member: coordinator }),
    api.call('/field_register/list_cameras', { member: coordinator, owner: null, state: null }),
    api.call('/annotation/get_last_batch_size', { coordinator, kind: 'Annotation' }),
    api.call('/annotation/get_last_batch_size', { coordinator, kind: 'Review' }),
    api.call('/synchronisation/get_people_listing', { coordinator, role: null, status: null }),
    api.call('/annotation/get_latest_prioritised_set', { expert: coordinator }),
  ]);
  if (surveys.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(surveys) };
  }
  if (fields.outcome !== CallOutcome.Done) {
    // The general words of status 501 would send her to filters that she has not set.
    const unbuilt = fields.outcome === CallOutcome.Refused && fields.refusal.status === 501;
    return { kind: 'failed', message: unbuilt ? FAILURES.noFieldNames : failureText(fields) };
  }
  if (cameras.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(cameras) };
  }
  if (size.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(size) };
  }
  return {
    kind: 'ready',
    value: {
      surveys: surveys.answer,
      fields: fields.answer,
      cameras: new Map(cameras.answer.map((camera) => [camera.camera, camera.identifier])),
      lastSize: size.answer,
      // A coordinator who cut no review batch yet, or a core that cannot say, starts at 30, the
      // first size of UC-06 V5.
      lastReviewSize: reviewSize.outcome === CallOutcome.Done ? reviewSize.answer : 30,
      people: new Map(
        people.outcome === CallOutcome.Done
          ? people.answer.people.map((person) => [person.person, person.full_name])
          : [],
      ),
      set: set.outcome === CallOutcome.Done ? set.answer : undefined,
    },
  };
}

/**
 * Reads the stations and deployments of one survey.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param survey - The survey, or undefined before she picks one.
 * @returns The places, empty without a survey.
 */
export async function readPlaces(
  api: LocalApi,
  coordinator: PersonId,
  survey: string | undefined,
): Promise<Loaded<SurveyPlaces>> {
  if (survey === undefined) {
    return { kind: 'ready', value: { stations: [], deployments: [] } };
  }
  const listed = await api.call('/field_register/list_deployments', {
    member: coordinator,
    filter: { survey, camera: null, period: null, purposes: [], state: null },
  });
  if (listed.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(listed) };
  }
  const stations = new Map<string, string>();
  for (const deployment of listed.answer) {
    stations.set(deployment.station, deployment.place?.code ?? deployment.station.slice(0, 8));
  }
  return {
    kind: 'ready',
    value: {
      stations: [...stations]
        .map(([station, code]) => ({ station, code }))
        .sort((first, second) => first.code.localeCompare(second.code)),
      deployments: listed.answer.map((deployment) => ({
        deployment: deployment.deployment,
        station: deployment.station,
        code: deployment.code ?? deployment.place?.code ?? deployment.deployment.slice(0, 8),
      })),
    },
  };
}

/** What the sentence offers to ask of one level. */
export interface FieldChoices {
  /** Whether nothing of the level can enter any batch, so it offers no field (UC-06 E1). */
  readonly shut: boolean;
  readonly fields: readonly FieldChoice[];
}

/**
 * Reads the fields that a batch of the scope may ask, with their names and how often each is
 * Final already (UC-06 main.1, D-502).
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param scope - The level, or undefined while the sentence names none.
 * @param named - The organisation's fields with their names.
 * @returns The choices, none without a scope or for a level that nothing can enter.
 */
export async function readFieldChoices(
  api: LocalApi,
  coordinator: PersonId,
  scope: PartitionScope | undefined,
  named: Choices['fields'],
): Promise<Loaded<FieldChoices>> {
  if (scope === undefined) {
    return { kind: 'ready', value: { shut: false, fields: [] } };
  }
  const askable = await api.call('/annotation/list_askable_fields', { coordinator, scope });
  if (askable.outcome === CallOutcome.Refused && askable.refusal.status === 409) {
    return { kind: 'ready', value: { shut: true, fields: [] } };
  }
  if (askable.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(askable) };
  }
  const names = new Map(named.map((field) => [field.field, field.name]));
  const fields = askable.answer.map((field) => ({
    field: field.field,
    name: names.get(field.field) ?? field.field.slice(0, 8),
    finalIn: field.final_in,
    refusal: field.refusal,
  }));
  return { kind: 'ready', value: { shut: false, fields } };
}

/**
 * Counts by cause why nothing of a level can enter, when its scope offers no field (UC-06 E1).
 *
 * No proposal exists for such a level, so the counts have their own operation. In a review
 * request the field is a filter (UC-06 V5), so the sentence is sent once as written: with no
 * field, which means every field, or with the chosen fields. A request with one field that
 * nobody chose would count a doubt of any other field as left out by a filter.
 *
 * An annotation request must name a field. The operation refuses a field that may not be asked,
 * and each field that may be asked gives the same counts, since no sequence of such a level has
 * anything left to ask. The organisation's fields are therefore tried in turn until the core
 * takes one.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param shut - The sentence whose level offers no field, or undefined while something can enter.
 * @param named - The organisation's fields.
 * @returns The counts, none while something can enter or when the core gives none.
 */
export async function readLeftOut(
  api: LocalApi,
  coordinator: PersonId,
  shut: PartitionDraft | undefined,
  named: Choices['fields'],
): Promise<Loaded<readonly Schemas['LeftOutGroup'][]>> {
  if (shut === undefined) {
    return { kind: 'ready', value: [] };
  }
  const drafts =
    shut.kind === 'Review' ? [shut] : named.map(({ field }) => ({ ...shut, fields: [field] }));
  for (const draft of drafts) {
    const request = requestOf(draft);
    if (request === undefined) {
      break;
    }
    const listed = await api.call('/annotation/list_left_out_groups', { coordinator, request });
    if (listed.outcome === CallOutcome.Done) {
      return { kind: 'ready', value: listed.answer };
    }
  }
  return { kind: 'ready', value: [] };
}

/** The largest batch size of one level, with the level that the core was asked about. */
export interface SizeLimit {
  /** The level as JSON, so that the screen never applies the limit of another level. */
  readonly level: string;
  /** The largest size, or undefined when the core names none. */
  readonly max: number | undefined;
}

/**
 * Reads the largest batch size that fits the level (UC-06 E4, D-508).
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param scope - The level, or undefined while the sentence names none.
 * @returns The limit. A level with no sequence has none, because E1 speaks for it.
 */
export async function readSizeLimit(
  api: LocalApi,
  coordinator: PersonId,
  scope: PartitionScope | undefined,
): Promise<Loaded<SizeLimit>> {
  const level = JSON.stringify(scope ?? null);
  let max: number | undefined;
  if (scope !== undefined) {
    const range = await api.call('/annotation/get_batch_size_range', { coordinator, scope });
    if (range.outcome === CallOutcome.Done && range.answer.max > 0) {
      max = range.answer.max;
    }
  }
  return { kind: 'ready', value: { level, max } };
}

/**
 * Counts what stays out of a request that has no proposal to count it: one whose size does not
 * fit (UC-06 E4), or whose level another coordinator holds (E3).
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param sentence - The sentence that has no proposal, or undefined while one may come.
 * @returns The counts, or undefined while there are none to give.
 */
export async function readCounts(
  api: LocalApi,
  coordinator: PersonId,
  sentence: PartitionDraft | undefined,
): Promise<Loaded<readonly Schemas['LeftOutGroup'][] | undefined>> {
  // The causes do not depend on the size, so the smallest one asks for them.
  const request = sentence === undefined ? undefined : requestOf({ ...sentence, size: '1' });
  if (request === undefined) {
    return { kind: 'ready', value: undefined };
  }
  const listed = await api.call('/annotation/list_left_out_groups', { coordinator, request });
  return { kind: 'ready', value: listed.outcome === CallOutcome.Done ? listed.answer : undefined };
}
