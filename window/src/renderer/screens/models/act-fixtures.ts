/**
 * The invented models, values and answers that the tests, the stories and the journeys of the
 * two acts on a row share. No name, species record or code is real (D-1082).
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { done } from './fixtures.ts';
import { refusal } from './import-fixtures.ts';
import type { CategoryMapping, JobValue } from './import-model.ts';
import type { ModelRemoval, ModelUse } from './model-acts.ts';
import type { ModelId, ModelRow } from './model-view.ts';
import { modelId } from './model-view.ts';

/** The identifiers of the fields that the models fill. */
export const JOBS = {
  species: '44444444-3333-4444-8555-000000000001',
  detection: '44444444-3333-4444-8555-000000000002',
} as const;

/** The identifiers of the invented models. */
export const ACT_IDS = {
  labValle: modelId('33333333-3333-4444-8555-000000000001'),
  detectorLarge: modelId('33333333-3333-4444-8555-000000000002'),
  detector: modelId('33333333-3333-4444-8555-000000000003'),
  speciesV4: modelId('33333333-3333-4444-8555-000000000004'),
  trained: modelId('33333333-3333-4444-8555-000000000005'),
} as const;

interface ActRowFacts {
  readonly model: ModelId;
  readonly name: string;
  readonly version: string;
  readonly size?: string;
  readonly kind?: ModelRow['model_kind'];
  readonly state?: ModelRow['state'];
  readonly source?: string;
  readonly jobs?: readonly string[];
  readonly trainedHere?: boolean;
  readonly weightsRetired?: boolean;
}

/**
 * Builds a row of the list with the facts that the acts read.
 *
 * @param facts - What the row says; a fact left out takes the value of an imported classifier.
 * @returns The row.
 */
export function actRow(facts: ActRowFacts): ModelRow {
  return {
    model: facts.model,
    model_name: facts.name,
    model_version: facts.version,
    model_size: facts.size ?? null,
    model_kind: facts.kind ?? 'Classifier',
    jobs: [...(facts.jobs ?? [JOBS.species])],
    state: facts.state ?? 'Registered',
    public_source: facts.source ?? null,
    trained_here: facts.trainedHere ?? false,
    dataset_version_name: facts.trainedHere === true ? 'valle-2025-v2' : null,
    local_use_only: false,
    untested: false,
    weights_retired: facts.weightsRetired ?? false,
  };
}

/** The models of the list, in the order in which the core would give them. */
export const ACT_MODELS: readonly ModelRow[] = [
  actRow({
    model: ACT_IDS.trained,
    name: 'Selvanet',
    version: 'v3',
    trainedHere: true,
    state: 'Current',
  }),
  actRow({
    model: ACT_IDS.detector,
    name: 'MegaDetector',
    version: 'v6',
    kind: 'Detector',
    state: 'Current',
    source: 'Microsoft AI for Good',
    jobs: [JOBS.detection],
  }),
  actRow({
    model: ACT_IDS.speciesV4,
    name: 'SpeciesNet',
    version: 'v4',
    state: 'Accepted',
    source: 'Google',
  }),
  actRow({
    model: ACT_IDS.detectorLarge,
    name: 'MegaDetector',
    version: 'v6',
    size: 'large',
    kind: 'Detector',
    source: 'Microsoft AI for Good',
    jobs: [JOBS.detection],
  }),
  actRow({ model: ACT_IDS.labValle, name: 'Lab-Valle', version: '1.2' }),
];

/** The identifiers of the invented values, which the tests read through. */
export const VALUE_IDS = {
  animal: '55555555-3333-4444-8555-000000000001',
  pudu: '55555555-3333-4444-8555-000000000002',
  puma: '55555555-3333-4444-8555-000000000003',
  oldFox: '55555555-3333-4444-8555-000000000004',
} as const;

/** The values of the species field: three current and one retired. */
export const SPECIES_VALUES: readonly JobValue[] = [
  value(VALUE_IDS.animal, 'animal, sin especie'),
  value(VALUE_IDS.pudu, 'pudú del norte', 'Pudu mephistophiles'),
  value(VALUE_IDS.puma, 'puma', 'Puma concolor'),
  value(VALUE_IDS.oldFox, 'zorro antiguo', undefined, 'Retired'),
];

function value(
  id: string,
  name: string,
  scientific?: string,
  status: JobValue['status'] = 'Current',
): JobValue {
  return {
    value: id,
    name,
    name_translations: [],
    scientific_name: scientific ?? null,
    rank: scientific === undefined ? null : 'species',
    status,
  };
}

/** The mapping of Lab-Valle 1.2 before the practitioner changes it. */
export const MAPPING: readonly CategoryMapping[] = [
  { model_category: 'Pudu mephistophiles', mapped_value: VALUE_IDS.animal },
  { model_category: 'Puma concolor', mapped_value: VALUE_IDS.puma },
];

/** A use of a model, as `list_model_uses` answers it. */
export function use(
  kind: ModelUse['use_kind'],
  facts: { readonly since?: string; readonly otherModel?: string } = {},
): ModelUse {
  return {
    use_kind: kind,
    since: facts.since ?? '2026-10-03T10:01:00',
    other_model: facts.otherModel ?? null,
    training_run: null,
    job: null,
  };
}

/** What the deletion of MegaDetector v6 large removes. */
export const REMOVAL: ModelRemoval = {
  model_name: 'MegaDetector',
  model_version: 'v6',
  model_size: 'large',
  weights_size: 610,
};

/**
 * Gives a core that knows the invented models, accepts each act and removes what is deleted.
 *
 * @param rows - The models of the list.
 * @returns The fake core; a test or a story replaces any answer that it needs.
 */
export function actsApi(rows: readonly ModelRow[] = ACT_MODELS): FakeLocalApi {
  return new FakeLocalApi()
    .answer('/models/list_registered_models', done(rows))
    .answer('/models/list_category_mappings', answered(MAPPING))
    .answer('/annotation/list_job_values', answered(SPECIES_VALUES))
    .answer('/models/update_category_mappings', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/models/delete_model', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/models/get_model_removal', { outcome: CallOutcome.Done, answer: REMOVAL })
    .answer('/models/list_model_uses', { outcome: CallOutcome.Done, answer: [] });
}

/**
 * Gives the answer of a read that succeeds with a list.
 *
 * @param answer - The list.
 * @returns The done result, typed by the operation that receives it.
 */
export function answered<T>(answer: readonly T[]): {
  readonly outcome: typeof CallOutcome.Done;
  readonly answer: T[];
} {
  return { outcome: CallOutcome.Done, answer: [...answer] };
}

/**
 * Gives the 404 that `get_model_removal` answers while a removal does not count yet.
 *
 * @returns The refusal.
 */
export function notRemovedYet(): OperationResult<'/models/get_model_removal'> {
  return refusal<'/models/get_model_removal'>(404);
}

/**
 * Gives a core whose list leaves out a model once its deletion is asked for, as the list does
 * once the removal counts.
 *
 * @param model - The model that the story deletes.
 * @returns The fake core.
 */
export function deletingApi(model: ModelId): FakeLocalApi {
  return new (class extends FakeLocalApi {
    override call<P extends OperationPath>(
      path: P,
      input: OperationInput<P>,
    ): Promise<OperationResult<P>> {
      if (path === '/models/delete_model') {
        this.answer(
          '/models/list_registered_models',
          done(ACT_MODELS.filter((row) => row.model !== model)),
        );
      }
      return super.call(path, input);
    }
  })()
    .answer('/models/list_registered_models', done(ACT_MODELS))
    .answer('/models/delete_model', { outcome: CallOutcome.Done, answer: undefined })
    .answer('/models/get_model_removal', { outcome: CallOutcome.Done, answer: REMOVAL });
}
