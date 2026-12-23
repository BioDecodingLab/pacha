/**
 * How the screen reads the core: the text of each way a call fails, and the names behind the
 * identifiers that a preview and a report hold.
 *
 * Reading stays apart from the screen's rules, so the screen only says what it reads (C15 of
 * D-1066). Each role reads names through the operations that admit it (D-190): the coordination
 * through the reads of the fields and deployments, and an ML practitioner through the reads of the
 * target fields and of a job's values.
 */

import type { components } from '../../../shared/api/schema.ts';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import type { FailedCall } from '../../api/loaded.ts';
import { useLoaded, type Loaded } from '../../api/loaded.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { FAILURE_TEXTS } from './texts.ts';
import { type Names, type ValueName } from './version-view.ts';

type Schemas = components['schemas'];

/**
 * Words a failed call for the person.
 *
 * @param result - The failed call.
 * @returns The text that the screen shows.
 */
export function failureText(result: FailedCall): string {
  switch (result.outcome) {
    case CallOutcome.CoreUnavailable:
      return FAILURE_TEXTS.noCore;
    case CallOutcome.NotSent:
      return FAILURE_TEXTS.notSent;
    case CallOutcome.Refused:
      switch (result.refusal.status) {
        case 403:
          return FAILURE_TEXTS.role;
        case 404:
          return FAILURE_TEXTS.unknown;
        case 501:
          return FAILURE_TEXTS.notBuilt;
        case 503:
          return FAILURE_TEXTS.unavailable;
        default:
          return FAILURE_TEXTS.fault;
      }
  }
}

/** The person who reads, and the reads that her roles admit. */
export interface Reader {
  readonly member: PersonId;
  readonly coordinator: boolean;
  /** Whether she is an ML practitioner, who alone reads the registered models (D-190). */
  readonly practitioner: boolean;
}

/** A field that a model can learn, as the sentence offers it. */
export interface FieldOption {
  readonly field: string;
  readonly name: string;
}

/** The fields that the reader can choose, or why the core gave none. */
export interface FieldsRead {
  readonly fields: readonly FieldOption[];
  /** Why the read failed, in words; undefined when it answered. */
  readonly problem: string | undefined;
}

/**
 * Reads the fields that the reader's role lists.
 *
 * @param api - The local API.
 * @param reader - The person and her role.
 * @returns The fields; a failed read gives none and says why, since no version can be asked for
 *     without a field.
 */
export async function readFields(api: LocalApi, reader: Reader): Promise<FieldsRead> {
  const result = reader.coordinator
    ? await api.call('/annotation/list_observation_fields', { member: reader.member })
    : await api.call('/annotation/list_target_fields', { ml_practitioner: reader.member });
  return result.outcome === CallOutcome.Done
    ? { fields: result.answer, problem: undefined }
    : { fields: [], problem: failureText(result) };
}

/** The names that one read gave, and why it gave none when it failed. */
interface Found<Entry> {
  readonly found: readonly Entry[];
  readonly problem: string | undefined;
}

// A refusal for her role leaves the names out by design. Any other failure is a read to try
// again, and the screen says so instead of blaming her role.
function unread(result: FailedCall): { readonly found: []; readonly problem: string | undefined } {
  const refused = result.outcome === CallOutcome.Refused && result.refusal.status === 403;
  return { found: [], problem: refused ? undefined : failureText(result) };
}

async function readValues(
  api: LocalApi,
  reader: Reader,
  field: string,
): Promise<Found<readonly [string, ValueName]>> {
  if (reader.coordinator) {
    const result = await api.call('/annotation/get_observation_field', {
      member: reader.member,
      field,
    });
    return result.outcome === CallOutcome.Done
      ? {
          found: result.answer.values.map((value) => [
            value.value,
            { name: value.name, scientificName: value.scientific_name, rank: null },
          ]),
          problem: undefined,
        }
      : unread(result);
  }
  const result = await api.call('/annotation/list_job_values', {
    ml_practitioner: reader.member,
    job: field,
  });
  return result.outcome === CallOutcome.Done
    ? {
        found: result.answer.map((value) => [
          value.value,
          { name: value.name, scientificName: value.scientific_name, rank: value.rank },
        ]),
        problem: undefined,
      }
    : unread(result);
}

/**
 * Reads the deployments, which only the coordination reads.
 *
 * @param api - The local API.
 * @param reader - The person and her roles.
 * @returns The deployments, or none for an ML practitioner.
 */
export async function readDeployments(
  api: LocalApi,
  reader: Reader,
): Promise<Found<Schemas['DeploymentSummary']>> {
  if (!reader.coordinator) {
    return { found: [], problem: undefined };
  }
  const filter: Schemas['DeploymentFilter'] = {
    survey: null,
    period: null,
    state: null,
    camera: null,
    purposes: [],
  };
  const result = await api.call('/field_register/list_deployments', {
    member: reader.member,
    filter,
  });
  return result.outcome === CallOutcome.Done
    ? { found: result.answer, problem: undefined }
    : unread(result);
}

// Only an ML practitioner reads the registered models, which name a detector by its identifier.
async function readDetectors(
  api: LocalApi,
  reader: Reader,
): Promise<Found<readonly [string, string]>> {
  if (!reader.practitioner) {
    return { found: [], problem: undefined };
  }
  const result = await api.call('/models/list_registered_models', { member: reader.member });
  return result.outcome === CallOutcome.Done
    ? {
        found: result.answer.map((model) => [
          model.model,
          `${model.model_name} ${model.model_version}`,
        ]),
        problem: undefined,
      }
    : unread(result);
}

/**
 * Reads the names of the fields, of their values and of the stations.
 *
 * A name that no read gives stays absent, and the screen words it (version-view.ts). Until the
 * read of these fields ends, a name is neither given nor missing, so the hook gives nothing and
 * the page waits instead of saying that the reader has no name.
 *
 * @param api - The local API.
 * @param reader - The person and her role.
 * @param fieldIds - The fields whose values appear.
 * @param withStations - Whether the page shows stations by identifier.
 * @returns The names of these fields and stations; undefined until their read ends.
 */
export function useNames(
  api: LocalApi,
  reader: Reader,
  fieldIds: readonly string[],
  withStations: boolean,
): Names | undefined {
  const wanted = [...new Set(fieldIds)].sort();
  const roles = `${String(reader.coordinator)}/${String(reader.practitioner)}`;
  const key = `${reader.member}/${roles}/${String(withStations)}/${wanted.join()}`;
  // useLoaded keeps the last answer while it reads a new key, so each answer carries its key:
  // the list reads once with no field, before its versions bring theirs.
  const read: Loaded<{ readonly key: string; readonly names: Names }> = useLoaded(async () => {
    const [fields, values, deployments, detectors] = await Promise.all([
      readFields(api, reader),
      Promise.all(wanted.map((field) => readValues(api, reader, field))),
      withStations ? readDeployments(api, reader) : { found: [], problem: undefined },
      // A page that shows stations is one that shows the detectors too.
      withStations ? readDetectors(api, reader) : { found: [], problem: undefined },
    ]);
    return {
      kind: 'ready',
      value: {
        key,
        names: {
          fields: new Map(fields.fields.map((found) => [found.field, found.name])),
          values: new Map(values.flatMap((found) => found.found)),
          stations: new Map(
            deployments.found.flatMap((found) =>
              found.place === null ? [] : [[found.station, found.place.code] as const],
            ),
          ),
          detectors: new Map(detectors.found),
          problem: [fields, ...values, deployments, detectors]
            .map((found) => found.problem)
            .find((problem) => problem !== undefined),
        },
      },
    };
  }, key);
  return read.kind === 'ready' && read.value.key === key ? read.value.names : undefined;
}
