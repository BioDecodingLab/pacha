/**
 * Invented surveys, deployments and people for the stories and the component tests.
 *
 * Every name, code and place is invented, and none comes from the organisation's documents
 * (D-1082, C32 of D-1070). The figures repeat those of UC-35's scenarios, so a test reads the
 * same numbers as the use case.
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

type Schemas = components['schemas'];

/** The invented coordinator who acts in the fixtures. */
export const MEMBER = personId('0b6f1c52-5d7e-4d43-9a51-6a0d5c1f2e01');

/** Today in every story and test, so a survey's state never moves with the clock. */
export const TODAY = '2026-11-12';

const SURVEY_IDS = {
  current: '1f0e7a10-2c3b-4d5e-8f60-718293a4b5c6',
  last: '2a1b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d',
  test: '3b2c4d5e-6f7a-4b8c-9dae-1f2a3b4c5d6e',
  pilot: '4c3d5e6f-7a8b-4c9d-8eaf-2a3b4c5d6e7f',
};

/** The live surveys of the list (UC-35 Listing). */
export const SURVEYS: readonly Schemas['SurveyListItem'][] = [
  {
    survey: SURVEY_IDS.current,
    code: 'MON26',
    name: 'Monitoreo 2026',
    period: { start: '2026-01-12', end: '2026-12-15' },
    deployments_count: 12,
  },
  {
    survey: SURVEY_IDS.last,
    code: 'MON25',
    name: 'Monitoreo 2025',
    period: { start: '2025-03-03', end: '2025-10-31' },
    deployments_count: 7,
  },
  {
    survey: SURVEY_IDS.test,
    code: 'PRB27',
    name: 'Prueba de cámaras nuevas',
    period: { start: '2027-02-01', end: '2027-02-28' },
    deployments_count: 0,
  },
];

/** A survey deleted on 3 October 2026, whose name a newer survey took (UC-35 V2). */
export const DELETED: Schemas['DeletedSurveyItem'] = {
  survey: SURVEY_IDS.pilot,
  code: 'PIL24',
  name: 'Piloto 2024',
  deleted_at: '2026-10-03T15:00:00Z',
  needs_fix: true,
};

const DEPLOYMENT_NIGHTS: readonly [string, Schemas['DeploymentState'], number][] = [
  ['RIV03-0301', 'Archived', 239],
  ['RIV04-0401', 'Archived', 239],
  ['RIV06-0601', 'Archived', 239],
  ['RIV07-0701', 'Ingested', 239],
  ['RIV13-1301', 'Ingested', 239],
  ['RIV16-1601', 'Ended', 56],
  ['RIV20-2001', 'Archived', 12],
];

/** The members of the organisation that the form offers as contributors (UC-35 Create). */
export const PEOPLE: readonly Schemas['PersonListItem'][] = [
  {
    person: MEMBER,
    full_name: 'Nora Salcedo',
    roles: ['coordinator'],
    status: 'Active',
    open_load: 0,
  },
  {
    person: '0b6f1c52-5d7e-4d43-9a51-6a0d5c1f2e02',
    full_name: 'Norberto Quiroga',
    roles: ['annotator'],
    status: 'Active',
    open_load: 2,
  },
  {
    person: '0b6f1c52-5d7e-4d43-9a51-6a0d5c1f2e03',
    full_name: 'Clara Benítez',
    roles: ['expert'],
    // An inactive member is still a member, whom a survey may credit.
    status: 'Inactive',
    open_load: 0,
  },
];

/** Monitoreo 2025 as a coordinator sees it: exact area and every contributor (UC-35 Retrieve). */
export const SURVEY: Schemas['SurveyDetail'] = {
  survey: SURVEY_IDS.last,
  code: 'MON25',
  name: 'Monitoreo 2025',
  period: { start: '2025-03-03', end: '2025-10-31' },
  design: 'systematicRandom',
  state: 'Live',
  area: {
    positions: [
      { latitude: -0.64, longitude: -78.35 },
      { latitude: -0.58, longitude: -78.27 },
    ],
    precision: 0,
  },
  contributors: [
    {
      name: 'Nora Salcedo',
      kind: 'person',
      is_account: true,
      role: 'Investigadora principal',
      member: MEMBER,
    },
    {
      name: 'Instituto Andino de Fauna',
      kind: 'institution',
      is_account: false,
      role: 'Socio',
      member: null,
    },
    {
      name: 'Fermín Olaizola',
      kind: 'person',
      is_account: false,
      role: 'Técnico de campo',
      member: null,
    },
  ],
  deployments: DEPLOYMENT_NIGHTS.map(([code, state, nights], index) => ({
    deployment: `5d4e6f7a-8b9c-4dae-8fb0-${String(index).padStart(12, '0')}`,
    code,
    state,
    nights_counted: nights,
  })),
  trap_nights: 2055,
  species: ['Tapir de montaña', 'Oso andino', 'Puma'],
};

/**
 * The same survey as an expert sees it: a generalised area, no person typed by hand and no
 * member's identifier.
 */
export const EXPERT_SURVEY: Schemas['SurveyDetail'] = {
  ...SURVEY,
  area: { ...SURVEY.area, positions: SURVEY.area?.positions ?? [], precision: 1 },
  contributors: SURVEY.contributors
    .filter((contributor) => contributor.name !== 'Fermín Olaizola')
    .map((contributor) => ({ ...contributor, member: null })),
};

/** The same survey as an annotator sees it: no area and no deployments (D-791). */
export const READER_SURVEY: Schemas['SurveyDetail'] = {
  ...EXPERT_SURVEY,
  area: null,
  deployments: null,
};

/** The deployments that a date range of a survey's period overlaps (UC-35 V3). */
export const TO_ADD: readonly Schemas['DeploymentToAdd'][] = [
  { deployment: '6e5f7a8b-9cad-4ebf-9a01-000000000001', code: 'RIV03-0302', nights_counted: 92 },
  { deployment: '6e5f7a8b-9cad-4ebf-9a01-000000000002', code: 'RIV04-0402', nights_counted: 92 },
  { deployment: '6e5f7a8b-9cad-4ebf-9a01-000000000003', code: 'RIV20-2002', nights_counted: 8 },
];

/** The trap-nights before and after adding the three deployments of {@link TO_ADD} (UC-35 V3). */
export const ADDITION_CHANGE = { before: 2055, after: 2247 } as const;

/** The trap-nights before and after removing RIV20-2001, which counts 12 nights (UC-35 E3). */
export const REMOVAL_CHANGE = { before: 2055, after: 2043 } as const;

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
 * Gives the refusal of 409 that an operation's contract names.
 *
 * @param exception - The exception, such as «SurveyNameInUse».
 * @returns The result.
 */
export function conflict<P extends OperationPath>(exception: string): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status: 409, body: { exception } },
  } as unknown as OperationResult<P>;
}

/**
 * Gives a fake core that answers every operation of the screen as UC-35's scenarios do.
 *
 * @param survey - The survey that get_survey gives, as a coordinator sees it by default.
 * @returns The fake, which a test may change before it acts.
 */
export function surveysApi(survey: Schemas['SurveyDetail'] = SURVEY): FakeLocalApi {
  return new FakeLocalApi()
    .answer('/field_register/list_surveys', done([...SURVEYS]))
    .answer('/field_register/list_deleted_surveys', done([DELETED]))
    .answer('/field_register/get_survey', done(survey))
    .answer('/field_register/get_survey_by_name', done(SURVEY))
    .answer('/field_register/create_survey', done(undefined))
    .answer(
      '/synchronisation/get_people_listing',
      done({ people: [...PEOPLE], coordinators_folder_holders: 1, only_active_coordinator: true }),
    )
    .answer('/field_register/update_survey', done(undefined))
    .answer('/field_register/delete_survey', done(undefined))
    .answer('/field_register/get_survey_state', done('Deleted'))
    .answer('/field_register/get_trap_nights_change', done({ ...ADDITION_CHANGE }))
    .answer('/field_register/list_deployments_to_add', done([...TO_ADD]))
    .answer(
      '/field_register/get_survey_deletion_warning',
      done({
        deployments: 7,
        counted_elsewhere: [
          {
            deployment: SURVEY.deployments?.[6]?.deployment ?? '',
            code: 'RIV20-2001',
            other_survey: 'Monitoreo 2026',
            nights: 8,
          },
        ],
      }),
    )
    .answer(
      '/field_register/list_survey_restore_conflicts',
      done([{ kind: 'NameTaken', proposed_name: 'Piloto 2024 (restaurada)', resolvable: true }]),
    )
    .answer('/field_register/restore_survey', done(undefined))
    .answer(
      '/field_register/get_survey_restore_undo_preview',
      done({
        changes: [
          'deleted_again',
          'name_returns:Piloto 2024',
          'deployments_stop_counting:3',
          'trap_nights_stop_counting:251',
        ],
        blocked_by: null,
      }),
    )
    .answer('/field_register/undo_survey_restore', done(undefined));
}

// The contributor that get_survey gives for one entry that a change sent.
function contributorOf(entry: Schemas['ContributorEntry']): Schemas['ContributorView'] {
  const { role, member, typed_name: typedName, typed_kind: typedKind } = entry;
  const person = PEOPLE.find((each) => each.person === member);
  return {
    name: person?.full_name ?? typedName ?? '',
    kind: typedKind ?? 'person',
    is_account: member !== null,
    role,
    member,
  };
}

/**
 * Makes a fake core keep the contributors that update_survey sends, so that get_survey then
 * gives them, as the core does (UC-35 main-update.1).
 *
 * @param api - The fake of {@link surveysApi}.
 * @returns The same fake.
 */
export function keepingContributors(api: FakeLocalApi): FakeLocalApi {
  const call = api.call.bind(api);
  api.call = <P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> => {
    const result = call(path, input);
    if (path === '/field_register/update_survey') {
      const { changes } = input as OperationInput<'/field_register/update_survey'>;
      const contributors = changes.contributors?.map(contributorOf) ?? [];
      api.answer('/field_register/get_survey', done({ ...SURVEY, contributors }));
    }
    return result;
  };
  return api;
}

/**
 * Makes a fake core never answer update_survey, so that a save stays under way.
 *
 * @param api - The fake of {@link surveysApi}.
 * @returns The same fake.
 */
export function neverSaving(api: FakeLocalApi): FakeLocalApi {
  const call = api.call.bind(api);
  api.call = <P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> =>
    path === '/field_register/update_survey' ? new Promise(() => undefined) : call(path, input);
  return api;
}
