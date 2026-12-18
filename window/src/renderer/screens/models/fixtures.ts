/**
 * The invented data of the models screen's stories and tests, and a fake core that answers
 * `list_registered_models`.
 *
 * Every model and dataset version is invented: «Selvanet» and «selva-2025-v2» name no real model
 * or dataset (D-1082). The two public models carry the names of their public sources, which the
 * frame shows as «Público · Google».
 */

import { personId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import {
  type ModelKind,
  type ModelId,
  modelId,
  type ModelRow,
  type ModelState,
} from './model-view.ts';

/** The ML practitioner of the stories and tests. */
export const MEMBER = personId('9c4b7e21-6a3d-4f58-8e0a-1d5c2b7f9a36');

/** The identifiers of the invented models. */
export const IDS = {
  selvaV3: modelId('22222222-3333-4444-8555-000000000001'),
  speciesV4: modelId('22222222-3333-4444-8555-000000000002'),
  selvaV2: modelId('22222222-3333-4444-8555-000000000003'),
  selvaV4b: modelId('22222222-3333-4444-8555-000000000004'),
  detectorV6: modelId('22222222-3333-4444-8555-000000000005'),
  cuencasV1: modelId('22222222-3333-4444-8555-000000000006'),
} as const;

interface RowFacts {
  readonly model: ModelId;
  readonly name: string;
  readonly version: string;
  readonly kind: ModelKind;
  readonly state: ModelState;
  readonly size?: string;
  readonly source?: string;
  readonly datasetVersion?: string;
  readonly trainedHere?: boolean;
  readonly untested?: boolean;
  readonly weightsRetired?: boolean;
}

function row(facts: RowFacts): ModelRow {
  return {
    model: facts.model,
    model_name: facts.name,
    model_version: facts.version,
    model_size: facts.size ?? null,
    model_kind: facts.kind,
    jobs: [],
    state: facts.state,
    public_source: facts.source ?? null,
    trained_here: facts.trainedHere ?? false,
    dataset_version_name: facts.datasetVersion ?? null,
    local_use_only: false,
    untested: facts.untested ?? false,
    weights_retired: facts.weightsRetired ?? false,
  };
}

/**
 * The models of the list, in the order of the core (LM6 of `docs/design/models-and-datasets.md`):
 * by state, Current first and Rejected last, then by name, version and size without capitals or
 * accents, so «Cuencas» comes before «MegaDetector» among the Registered models.
 */
export const MODELS: readonly ModelRow[] = [
  row({
    model: IDS.selvaV3,
    name: 'Selvanet',
    version: 'v3',
    kind: 'Classifier',
    state: 'Current',
    trainedHere: true,
    datasetVersion: 'selva-2025-v2',
  }),
  row({
    model: IDS.speciesV4,
    name: 'SpeciesNet',
    version: 'v4',
    kind: 'Classifier',
    state: 'Accepted',
    source: 'Google',
  }),
  row({
    model: IDS.cuencasV1,
    name: 'Cuencas',
    version: 'v1',
    kind: 'Classifier',
    state: 'Registered',
  }),
  row({
    model: IDS.detectorV6,
    name: 'MegaDetector',
    version: 'v6',
    kind: 'Detector',
    state: 'Registered',
    size: 'compacto',
    source: 'Microsoft AI for Good',
    untested: true,
  }),
  row({
    model: IDS.selvaV2,
    name: 'Selvanet',
    version: 'v2',
    kind: 'Classifier',
    state: 'Superseded',
    trainedHere: true,
    datasetVersion: 'selva-2024-v1',
  }),
  row({
    model: IDS.selvaV4b,
    name: 'Selvanet',
    version: 'v4b',
    kind: 'Classifier',
    state: 'Rejected',
    trainedHere: true,
    weightsRetired: true,
  }),
];

/**
 * Gives the result of a call that succeeded.
 *
 * @param answer - The rows that the core lists.
 * @returns The result that the fake hands the screen.
 */
export function done(
  answer: readonly ModelRow[],
): OperationResult<'/models/list_registered_models'> {
  return { outcome: CallOutcome.Done, answer: [...answer] };
}

/**
 * Gives a refusal of the query.
 *
 * @param status - The refusal's HTTP status: an act outside the person's role (403), an unknown
 *     person (404), a fault of the core (500), a query that no task built yet (501) or a core
 *     that cannot answer now (503).
 * @returns The result that the fake hands the screen.
 */
export function refused(
  status: 403 | 404 | 500 | 501 | 503,
): OperationResult<'/models/list_registered_models'> {
  // The screen words a refusal by its status and never reads its body, so each refusal carries
  // an empty body, which the generated type of that status does not allow; the result is built
  // through `unknown` for that reason.
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body: {} },
  } as unknown as OperationResult<'/models/list_registered_models'>;
}

/**
 * Gives a fake core that lists the invented models.
 *
 * @param rows - The models that the core lists; the invented list by default.
 * @returns The fake, which a test may change before it acts.
 */
export function modelsApi(rows: readonly ModelRow[] = MODELS): FakeLocalApi {
  return new FakeLocalApi().answer('/models/list_registered_models', done(rows));
}
