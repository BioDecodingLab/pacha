/**
 * The invented data of the export screen's stories and tests, and a fake core that answers the
 * operations of UC-11.
 *
 * Every survey and person is invented (D-1082), and the species are real names of Andean mammals.
 * The figures are those of frames 58:5621 and 959:174266, so a story shows what the Figma draws.
 */

import { personId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { type SurveyItem, surveyId } from './export-form.ts';
import type { ExportedPackage, ExportPreview } from './result-view.ts';
import type { SurveyFacts } from './scope-view.ts';
import type { BackgroundTask } from './use-export-task.ts';

type Schemas = components['schemas'];

/** The coordinator of the stories and tests. */
export const MEMBER = personId('9c4b7e21-6a3d-4f58-8e0a-1d5c2b7f9a36');

/** The identifiers of the invented surveys. */
export const IDS = {
  monitoreo: surveyId('33333333-4444-4555-8666-000000000001'),
  cobertura: surveyId('33333333-4444-4555-8666-000000000002'),
  piloto: surveyId('33333333-4444-4555-8666-000000000003'),
} as const;

/** The surveys of the organisation, as `list_surveys` gives them. */
export const SURVEYS: readonly SurveyItem[] = [
  {
    survey: IDS.monitoreo,
    name: 'Monitoreo 2025',
    code: 'MON25',
    deployments_count: 6,
    period: { start: '2025-02-10', end: '2025-06-30' },
  },
  {
    survey: IDS.cobertura,
    name: 'Cobertura 2025',
    code: 'COB25',
    deployments_count: 4,
    period: { start: '2025-07-01', end: '2025-07-31' },
  },
  {
    survey: IDS.piloto,
    name: 'Piloto 2024',
    code: 'PIL24',
    deployments_count: 2,
    period: { start: '2024-03-01', end: '2024-04-15' },
  },
];

function detail(
  item: SurveyItem,
  design: Schemas['SamplingDesign'],
  contributors: readonly (readonly [string, string])[],
): SurveyFacts {
  return {
    survey: item.survey,
    name: item.name,
    code: item.code,
    period: item.period,
    design,
    state: 'Live',
    area: null,
    deployments: null,
    species: [],
    trap_nights: 0,
    contributors: contributors.map(([name, role]) => ({
      name,
      role,
      kind: 'person',
      is_account: false,
      member: null,
    })),
  };
}

const [MONITOREO, COBERTURA, PILOTO] = SURVEYS as [SurveyItem, SurveyItem, SurveyItem];

/** What `get_survey` gives for each survey: its design and its contributors with their roles. */
export const DETAILS: ReadonlyMap<string, SurveyFacts> = new Map([
  [
    IDS.monitoreo,
    detail(MONITOREO, 'systematicRandom', [
      ['Nora Salcedo', 'coordinadora'],
      ['Instituto Andino de Fauna', 'editora'],
    ]),
  ],
  [
    IDS.cobertura,
    detail(COBERTURA, 'targeted', [
      ['Nora Salcedo', 'coordinadora'],
      ['Fermín Olaizola', 'técnico'],
    ]),
  ],
  [IDS.piloto, detail(PILOTO, 'simpleRandom', [['Fermín Olaizola', 'técnico']])],
]);

/** The licences that the organisation set: the data licence, and none for the photos. */
export const DEFAULTS: Schemas['DefaultLicences'] = {
  data_licence: 'CC BY 4.0',
  media_licence: '',
};

/** What the core says one package would hold: the figures of frame 959:174266. */
export const PREVIEW: ExportPreview = {
  evidence_level: 'Final fields',
  packages: [
    {
      design: 'systematicRandom',
      deployments: 6,
      media: 4812,
      observations: 1307,
      species: ['Tapirus pinchaque', 'Puma concolor', 'Mazama rufina', 'Pecari tajacu'],
      individuals: 12,
    },
  ],
  left_out: [
    { reason: 'MediaShowingPeople', count: 96 },
    { reason: 'ExactCoordinates', count: 6 },
    { reason: 'FieldBelowEvidenceLevel', count: 318 },
    { reason: 'RestrictedField', count: 1 },
    { reason: 'MediumInPapeleraOrErased', count: 1200 },
  ],
  observation_tags: ['44444444-5555-4666-8777-000000000001'],
  package_marks: [],
};

/** The package that an export of «Monitoreo 2025» writes. */
export const WRITTEN: ExportedPackage = {
  name: 'camaras-del-sendero-norte-2025-aleatorio-sistematico',
  design: 'systematicRandom',
  destination: '/exportes',
  validated_against: 'Camtrap DP 1.0.2',
  locked: false,
};

/** A package that an earlier export left in the same folder. */
export const EARLIER: ExportedPackage = {
  name: 'piloto-2024-aleatorio-simple',
  design: 'simpleRandom',
  destination: '/exportes',
  validated_against: 'Camtrap DP 1.0.2',
  locked: false,
};

/**
 * Makes an export task of the background work.
 *
 * @param id - The task's identifier.
 * @param state - Its state.
 * @param parts - The fields to set beyond the state.
 * @returns The task, as `list_background_tasks` lists it.
 */
export function exportTask(
  id: string,
  state: BackgroundTask['state'],
  parts: Partial<BackgroundTask> = {},
): BackgroundTask {
  return {
    task: id,
    kind: 'Export',
    state,
    daily_reminder: false,
    days_left_at_limit: null,
    failure: null,
    kept: null,
    listed_until: null,
    offered: [],
    organisation: null,
    restart_reason: null,
    result: null,
    room_on_this_computer: null,
    speed: null,
    time_left: null,
    units_done: null,
    units_total: null,
    waits_for_other_person: false,
    ...parts,
  };
}

/**
 * Gives the result of an operation that succeeded.
 *
 * @param answer - The operation's answer.
 * @returns The result.
 */
export function done<P extends OperationPath>(
  answer: Extract<OperationResult<P>, { outcome: 'done' }>['answer'],
): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer };
}

/**
 * Gives the result of an operation that the core refused.
 *
 * @param status - The refusal's HTTP status.
 * @param body - The refusal's body; the screen reads it only for a 409.
 * @returns The result.
 */
export function refused<P extends OperationPath>(
  status: 403 | 404 | 409 | 422 | 500 | 501 | 503,
  body: unknown = {},
): OperationResult<P> {
  // The generated type of each status allows one body, and the screen words a refusal by its
  // status, so the result is built through `unknown`.
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body },
  } as unknown as OperationResult<P>;
}

/** A fake core in which every operation of UC-11 answers, and `get_survey` answers by survey. */
export class ExportCore extends FakeLocalApi {
  /**
   * Gives the survey that the input names, so a scope of several surveys reads each of them.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The set result, or the survey's detail for `get_survey`.
   */
  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/field_register/get_survey') {
      const { survey } = input as OperationInput<'/field_register/get_survey'>;
      const found = DETAILS.get(survey);
      // The generic result type cannot name the answer of one operation, so the survey crosses
      // through unknown, as every other answer of a fake does.
      const result: unknown =
        found === undefined ? refused(404) : done<'/field_register/get_survey'>(found);
      this.answer(path, result as OperationResult<P>);
    }
    return super.call(path, input);
  }
}

/**
 * A fake core that changes some answers once the export call has succeeded, as the core does when
 * the task starts and the package reaches the destination: the background work then lists the
 * export, and the destination lists the package.
 */
export class ExportingCore extends ExportCore {
  readonly #afterExport = new Map<OperationPath, unknown>();
  #called = false;

  /**
   * Sets the result that every call to one operation receives after `export_package` succeeded.
   *
   * @param path - The operation's address.
   * @param result - The result that each later call receives.
   * @returns The fake.
   */
  afterExport<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#afterExport.set(path, result);
    return this;
  }

  /**
   * Records the call and answers; a call after a successful export gets the later result.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The set result, or the later one once the export call succeeded.
   */
  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const later = this.#called ? this.#afterExport.get(path) : undefined;
    if (later !== undefined) {
      this.answer(path, later as OperationResult<P>);
    }
    const result = await super.call(path, input);
    if (path === '/publication/export_package' && result.outcome === CallOutcome.Done) {
      this.#called = true;
    }
    return result;
  }
}

/**
 * Makes a fake core that answers the way a computer with three surveys and no export does.
 *
 * @param core - The fake to fill, for a test or a story that needs a subclass of its own.
 * @returns The fake; a test or a story changes an answer with `answer`.
 */
export function exportApi<Core extends ExportCore = ExportCore>(core?: Core): Core {
  // A caller that gives no fake gets a plain one, which is a `Core` whenever `Core` stays the default.
  const fake = core ?? (new ExportCore() as Core);
  return fake
    .answer('/field_register/list_surveys', done([...SURVEYS]))
    .answer('/publication/get_default_licences', done(DEFAULTS))
    .answer('/publication/list_export_problems', done([]))
    .answer('/publication/get_export_preview', done(PREVIEW))
    .answer('/publication/list_exported_packages', done([]))
    .answer('/publication/export_package', done(undefined))
    .answer('/publication/set_default_licences', done(undefined))
    .answer('/desktop_shell/list_background_tasks', done([]));
}
