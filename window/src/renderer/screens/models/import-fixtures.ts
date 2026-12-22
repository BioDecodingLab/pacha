/**
 * The invented data of the import's stories and tests, and a fake core that answers the reads and
 * the import of the dialog.
 *
 * Every model, field, value and dataset version is invented, and every identifier is made up
 * (D-1082). The public models carry the names of their public sources, as the frames show them.
 * A fake answers each operation with one fixed result, whatever the input, so a test that needs
 * to know which field or model the dialog asked for reads the calls of the fake.
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome, type OperationPath, type OperationResult } from '../../api/local-api.ts';
import type {
  CategoryMapping,
  DatasetVersion,
  HardwareNeed,
  JobValue,
  ModelSummary,
  ModelToImport,
  TargetField,
} from './import-model.ts';
import { modelsApi } from './fixtures.ts';

/** The identifiers of the invented fields. */
export const FIELDS = {
  observationType: '44444444-5555-4666-8777-000000000001',
  species: '44444444-5555-4666-8777-000000000002',
} as const;

/** The field of the observation type, which a detector fills. */
export const TYPE_FIELD: TargetField = {
  field: FIELDS.observationType,
  name: 'Tipo de observación',
};

/** The fields that a model may fill, when the organisation offers more than one. */
export const TARGET_FIELDS: readonly TargetField[] = [
  TYPE_FIELD,
  { field: FIELDS.species, name: 'Especie' },
];

/** The identifiers of the invented values. */
export const VALUES = {
  animal: '66666666-7777-4888-8999-000000000001',
  person: '66666666-7777-4888-8999-000000000002',
  vehicle: '66666666-7777-4888-8999-000000000003',
  noSpecies: '66666666-7777-4888-8999-000000000004',
  tapir: '66666666-7777-4888-8999-000000000005',
  retired: '66666666-7777-4888-8999-000000000006',
} as const;

function value(
  id: string,
  name: string,
  more: Partial<Pick<JobValue, 'rank' | 'scientific_name' | 'status'>> = {},
): JobValue {
  return {
    value: id,
    name,
    name_translations: [],
    scientific_name: more.scientific_name ?? null,
    rank: more.rank ?? null,
    status: more.status ?? 'Current',
  };
}

/** The values of a field: five current ones, one of them a species, and a retired one. */
export const JOB_VALUES: readonly JobValue[] = [
  value(VALUES.animal, 'animal'),
  value(VALUES.person, 'persona'),
  value(VALUES.vehicle, 'vehículo'),
  value(VALUES.noSpecies, 'animal, sin especie'),
  value(VALUES.tapir, 'Danta de montaña', {
    scientific_name: 'Tapirus pinchaque',
    rank: 'species',
  }),
  value(VALUES.retired, 'Venado antiguo', { status: 'Retired' }),
];

/**
 * The public models of the table: a detector and two classifiers, each from its own source. The
 * list of registered models holds the first two, so the third is the one that a classifier of the
 * stories and tests can import.
 */
export const PUBLIC_MODELS: readonly ModelToImport[] = [
  {
    public_source: 'Microsoft AI for Good',
    weights_file: null,
    model_name: 'MegaDetector',
    model_version: 'v6',
    model_size: 'compacto',
  },
  {
    public_source: 'Google',
    weights_file: null,
    model_name: 'SpeciesNet',
    model_version: 'v4',
    model_size: 'estándar',
  },
  {
    public_source: 'Laboratorio Abierto',
    weights_file: null,
    model_name: 'BosqueNet',
    model_version: 'v2',
    model_size: 'base',
  },
];

/**
 * A large size of the public detector, which the hardware warning imports (UC-28 E4): the compact
 * size is the reference of its sentence.
 */
export const LARGE_DETECTOR: ModelToImport = {
  public_source: 'Microsoft AI for Good',
  weights_file: null,
  model_name: 'MegaDetector',
  model_version: 'v6',
  model_size: 'grande',
};

/** The lines that PACHA proposes for the detector: each category by its name. */
export const PROPOSALS: readonly CategoryMapping[] = [
  { model_category: 'animal', mapped_value: VALUES.animal },
  { model_category: 'person', mapped_value: VALUES.person },
  { model_category: 'vehicle', mapped_value: VALUES.vehicle },
];

/** The identifiers of the invented dataset versions and stations. */
export const VERSION_IDS = {
  valle2025: '88888888-9999-4aaa-8bbb-000000000001',
  valle2026: '88888888-9999-4aaa-8bbb-000000000002',
} as const;

/**
 * The stations of the invented versions, as the listing writes them. `StationPart.station` is
 * typed `str`, so each station here is a code and no identifier; the declaration needs
 * identifiers, which no operation gives the window.
 */
export const STATIONS = {
  taughtOne: 'EST-01',
  taughtTwo: 'EST-02',
  unseen: 'EST-03',
} as const;

/** The identifier of a station that the summary of a registered model names in its declaration. */
export const STATION_ID = 'aaaaaaaa-bbbb-4ccc-8ddd-000000000001';

function version(id: string, name: string, stations: DatasetVersion['stations']): DatasetVersion {
  return {
    absent_media: null,
    blanked_values: 0,
    categories: [],
    changes_from_parent: null,
    deletable: false,
    deletion_blockers: [],
    detector: { detector: 'MegaDetector v6', threshold: 0.2 },
    evaluations: [],
    evidence_level: 'Final fields',
    generated_by: 'Alba Quispe',
    generated_by_role: 'ML practitioner',
    generated_on: '2026-10-02',
    hash: 'f'.repeat(64),
    labels_changed: 0,
    line: name,
    media_moved: [],
    media_showing_people: null,
    name,
    no_longer_in_use: false,
    other_fields: [],
    parent: null,
    replaces_line: null,
    request: null,
    restricted_fields: [],
    runs: [],
    scope: { deployments: [], period: null, surveys: [] },
    split_notes: [],
    stations,
    target_fields: [],
    version: id,
  };
}

/** The dataset versions in use: one with two training stations and one unseen, and one more. */
export const DATASET_VERSIONS: readonly DatasetVersion[] = [
  version(VERSION_IDS.valle2025, 'valle-2025-v2', [
    { station: STATIONS.taughtOne, locality: null, part: 'Taught' },
    { station: STATIONS.taughtTwo, locality: null, part: 'Taught' },
    { station: STATIONS.unseen, locality: null, part: 'Unseen' },
  ]),
  version(VERSION_IDS.valle2026, 'valle-2026-v1', [
    { station: STATIONS.taughtOne, locality: null, part: 'Taught' },
  ]),
];

/** What the core keeps of the registered detector of the main journey (UC-28 step 2). */
export const DETECTOR_SUMMARY: ModelSummary = {
  model: '22222222-3333-4444-8555-000000000099',
  model_name: 'MegaDetector',
  model_version: 'v6',
  model_size: 'compacto',
  state: 'Registered',
  registered_on: '2026-09-28',
  provenance: 'Microsoft AI for Good',
  licence: 'MIT',
  local_use_only: false,
  mapping: [...PROPOSALS],
  declared_training: { training_answer: 'DidNotLearn', dataset_version: null, stations: [] },
  training_can_start: false,
  detection_threshold: 0.2,
};

/** A computer that has the hardware the model needs, which the core counts as a slowdown of 1. */
export const NO_HARDWARE_LACKING: HardwareNeed = { hardware: 'Processor', slowdown: 1 };

/** A model that is meant for a GPU, on a computer that has none (UC-28 E4). */
export const GPU_LACKING: HardwareNeed = { hardware: 'Gpu', slowdown: 3 };

/**
 * Gives a result that succeeded.
 *
 * @param answer - What the operation answers.
 * @returns The result that the fake hands the dialog.
 */
export function done<P extends OperationPath>(
  answer: Extract<OperationResult<P>, { outcome: 'done' }>['answer'],
): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer };
}

/**
 * Gives a refusal of an operation.
 *
 * The dialog words a refusal by its status and, for a 409 of the import, by the exception that
 * the body names, so a refusal carries both. The result is built through `unknown`, because the
 * generated type of each status allows one shape of body only.
 *
 * @param status - The refusal's HTTP status.
 * @param exception - The exception that the body names, if any.
 * @returns The result that the fake hands the dialog.
 */
export function refusal<P extends OperationPath>(
  status: number,
  exception?: string,
): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body: exception === undefined ? {} : { exception } },
  } as unknown as OperationResult<P>;
}

/**
 * Gives a fake core that lists the invented models and answers every read of the dialog.
 *
 * The import itself succeeds, and the summary is the one of the registered detector; a test
 * changes any answer before it acts.
 *
 * @param fields - The fields that the organisation offers; one, so the dialog takes it by itself.
 * @returns The fake.
 */
export function importApi(fields: readonly TargetField[] = [TYPE_FIELD]): FakeLocalApi {
  return modelsApi()
    .answer('/annotation/list_target_fields', done([...fields]))
    .answer('/annotation/list_job_values', done([...JOB_VALUES]))
    .answer('/models/list_public_models', done([...PUBLIC_MODELS]))
    .answer('/models/list_proposed_category_mappings', done([...PROPOSALS]))
    .answer('/models/list_unmatched_categories', done([]))
    .answer('/models/get_licence_restriction', done([]))
    .answer('/models/get_hardware_need', done(NO_HARDWARE_LACKING))
    .answer(
      '/models/get_dataset_version_listing',
      done({ versions: [...DATASET_VERSIONS], versions_left_out: 0 }),
    )
    .answer('/models/get_model_summary', done(DETECTOR_SUMMARY))
    .answer('/models/import_external_model', done(undefined));
}
