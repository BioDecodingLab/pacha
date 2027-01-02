/**
 * The fake core of the register's stories and tests, with invented cameras, stations and
 * people (D-1082).
 */

import type { components } from '../../../shared/api/schema.ts';
import { personId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationAnswer,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';

type Schemas = components['schemas'];

export const MEMBER = personId('10000000-0000-4000-8000-000000000001');
export const COLLEAGUE = '10000000-0000-4000-8000-000000000002';

export const ID = {
  cam22: '20000000-0000-4000-8000-000000000022',
  cam31: '20000000-0000-4000-8000-000000000031',
  cam40: '20000000-0000-4000-8000-000000000040',
  st06: '30000000-0000-4000-8000-000000000006',
  clean: '40000000-0000-4000-8000-000000000001',
  far: '40000000-0000-4000-8000-000000000002',
  doubt: '50000000-0000-4000-8000-000000000001',
  visit: '60000000-0000-4000-8000-000000000001',
  repeating: '60000000-0000-4000-8000-000000000002',
  other: '60000000-0000-4000-8000-000000000003',
  deployment: '70000000-0000-4000-8000-000000000001',
  survey: '80000000-0000-4000-8000-000000000001',
  // The core names a card by its identifier, never by its label (open point QFR4-9).
  card: '90000000-0000-4000-8000-000000000305',
} as const;

/** A successful result. */
export function ok<P extends OperationPath>(answer: OperationAnswer<P>): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer };
}

/** A refusal with a status, such as the 500 of a fault or the 503 of a silent service. */
export function refused<P extends OperationPath>(
  status: number,
  exception?: string,
): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body: { exception } },
  } as unknown as OperationResult<P>;
}

export const CONNECTED: Schemas['EpicollectConnectionView'] = {
  state: 'Connected',
  project_name: 'visitas-estaciones',
  // The core writes a stored moment in UTC; 17:40 at UTC−5.
  last_read_at: '2026-10-19T22:40:00Z',
  failure: null,
};

export const DISCONNECTED: Schemas['EpicollectConnectionView'] = {
  state: 'Disconnected',
  project_name: null,
  last_read_at: null,
  failure: null,
};

/** A visit of the preview, whose moments carry the offset of the request. */
export function visit(patch: Partial<Schemas['VisitView']> = {}): Schemas['VisitView'] {
  return {
    visit: ID.visit,
    action: 'revision',
    moment: '2026-10-18T09:50:00-05:00',
    camera: ID.cam22,
    camera_brought: null,
    camera_on: true,
    cards_in: [],
    cards_out: [ID.card],
    answers: [],
    added_by_hand: false,
    changed_at: null,
    changed_by: null,
    clock_found_wrong: null,
    camera_time_before_correction: null,
    no_longer_in_epicollect: false,
    ...patch,
  };
}

function built(
  id: string,
  camera: string,
  station: string,
  doubts: Schemas['ImportDoubt'][] = [],
): Schemas['BuiltDeployment'] {
  const held = camera === 'CAM 40' ? ID.cam40 : ID.cam22;
  return {
    built_deployment: id,
    camera_label: camera,
    station_label: station,
    start: '2025-02-27T09:00:00-05:00',
    end: '2025-07-02T10:00:00-05:00',
    visits:
      doubts.length > 0
        ? [visit({ camera: held, action: 'placement', moment: '2025-02-27T09:00:00-05:00' })]
        : [
            visit({ camera: held, action: 'placement', moment: '2025-02-27T09:00:00-05:00' }),
            visit({
              camera: held,
              visit: ID.repeating,
              action: 'retrieval',
              moment: '2025-07-02T10:00:00-05:00',
            }),
          ],
    doubts,
  };
}

export const FAR_DOUBT: Schemas['ImportDoubt'] = {
  doubt: ID.doubt,
  built_deployment: ID.far,
  kind: 'NewStationFarFromName',
  reason: '«Loma Verde» está a 400 m de la estación con ese nombre.',
  proposed_fix: 'Crear una estación nueva en ese punto.',
  visit: null,
};

export const PREVIEW: Schemas['ImportPreview'] = {
  deployments: [
    built(ID.clean, 'CAM 22', 'Rio Claro'),
    built(ID.far, 'CAM 40', 'Loma Verde', [FAR_DOUBT]),
  ],
  cameras: [
    {
      camera: ID.cam22,
      proposed_new: false,
      spellings: ['CAM 22', 'CAMCT22'],
      labels: ['CAM 22', 'PE 7'],
    },
    { camera: null, proposed_new: true, spellings: ['CAM 40'], labels: ['CAM 40'] },
  ],
  stations: [
    {
      station: ID.st06,
      proposed_new: false,
      spellings: ['Rio Claro'],
      labels: ['Rio Claro'],
      doubt: null,
    },
    {
      station: null,
      proposed_new: true,
      spellings: ['Bosque Alto'],
      labels: ['Bosque Alto'],
      doubt: null,
    },
  ],
  cards: [],
};

const CAMERA_ROW = {
  camera_make: null,
  camera_model: null,
  owner: null,
  state: 'Deployed',
  station: null,
} as const;

/** A changed hour, as the core writes it: in UTC, 11:53 and 09:53 at UTC−5. */
export const CHANGE: Schemas['VisitAnswerChange'] = {
  visit: ID.visit,
  question: 'DateAndTime',
  held_answer: '2025-05-07T16:53:00+00:00',
  epicollect_answer: '2025-05-07T14:53:00+00:00',
  coordinator_answer: null,
};

export const CAMERA_CHANGE: Schemas['VisitAnswerChange'] = {
  visit: ID.visit,
  question: '3_Camara',
  held_answer: 'CAM 22',
  epicollect_answer: 'CAM 23',
  coordinator_answer: null,
};

// An answer that Epicollect and she both changed, one that Epicollect emptied and one that
// only she corrected, to no answer (UC-13 V14.1).
export const MIXED_CHANGES: Schemas['VisitAnswerChange'][] = [
  { ...CAMERA_CHANGE, held_answer: 'CAM 24', coordinator_answer: 'CAM 24' },
  {
    visit: ID.visit,
    question: 'CameraOn',
    held_answer: 'yes',
    epicollect_answer: '',
    coordinator_answer: null,
  },
  {
    visit: ID.visit,
    question: 'ClockFoundWrong',
    held_answer: '',
    epicollect_answer: null,
    coordinator_answer: '',
  },
];

// A visit whose new camera has no open deployment that began before it, with the reason and
// the fix that the core gives (UC-13 V14.3).
export const LONE_VISIT_DOUBT: Schemas['ImportDoubt'] = {
  doubt: ID.doubt,
  built_deployment: null,
  kind: 'VisitWithoutDeployment',
  reason: 'La cámara no tiene un evento de muestreo en el lugar de esta visita.',
  proposed_fix:
    'Unir la visita al evento de muestreo abierto de la cámara, con su estación, o pasarla a otra cámara.',
  visit: ID.visit,
};

// A registered visit, whose moment the core writes in UTC.
const stored = (patch: Partial<Schemas['VisitView']> = {}): Schemas['VisitView'] =>
  visit({ moment: '2026-10-18T14:50:00Z', ...patch });

export const SUGGESTIONS: Schemas['DeletedEntrySuggestion'][] = [
  {
    visit: stored(),
    suggestion: 'DeleteVisit',
    reason: 'RepeatedByRegisteredVisit',
    card_to_move: ID.card,
    repeating_visit: ID.repeating,
  },
  {
    visit: stored({ visit: ID.other, moment: '2026-10-18T15:40:00Z', cards_out: [] }),
    suggestion: 'KeepVisit',
    reason: 'NotRepeatedByAnyVisit',
    card_to_move: null,
    repeating_visit: null,
  },
];

const PLACE: Schemas['StationPlace'] = {
  code: 'ST06',
  exact_coordinates: null,
  generalised_position: null,
  habitat: null,
  height: null,
  height_band: null,
  location_name: 'Sendero norte',
};

export const DETAIL: Schemas['DeploymentDetail'] = {
  camera: ID.cam22,
  camera_settings: { camera_delay: 'PT30S', capture_setting: '3 fotos' },
  camera_state: 'Deployed',
  carcass: null,
  code: 'D25-0001',
  deployment: ID.deployment,
  detection_geometry: null,
  effort_exclusions: [],
  end: null,
  end_cause: null,
  group: null,
  media_count: 0,
  no_media_reason: null,
  place: PLACE,
  purposes: [],
  sequence_counts: [],
  set_up_by: null,
  start: '2025-02-27T14:00:00Z',
  state: 'Active',
  station: ID.st06,
  survey_efforts: [],
  trap_nights: 10,
  utc_offset: '-PT5H',
  visits: [
    stored(),
    stored({ visit: ID.repeating, moment: '2026-10-18T15:05:00Z' }),
    stored({ visit: ID.other, moment: '2026-10-18T15:40:00Z' }),
  ],
};

export const REBUILD: Schemas['DeploymentRebuild'] = {
  deployment: ID.deployment,
  before: { start: '2026-05-15T13:00:00Z', end: null, cards: [ID.card], trap_nights: 157 },
  after: { start: '2026-05-15T13:00:00Z', end: null, cards: [ID.card], trap_nights: 157 },
  doubts: [],
};

export const QUESTIONS: Schemas['FormQuestion'][] = [
  { position: 1, title: '1_Accion' },
  { position: 2, title: '2_Fecha_y_hora' },
  { position: 3, title: '3_Camara' },
  { position: 4, title: '4_Nombre_de_la_estacion' },
];

/**
 * Builds a core whose register holds a connected project, two deployments to preview and no
 * change since the last import. A story or a test replaces the answers that it needs.
 *
 * @returns The fake core.
 */
export function registerApi(): FakeLocalApi {
  return new FakeLocalApi()
    .answer('/field_register/get_epicollect_connection', ok(CONNECTED))
    .answer('/field_register/list_surveys', ok([]))
    .answer('/field_register/list_visits_deleted_in_epicollect', ok([]))
    .answer('/field_register/list_changed_questions', ok([]))
    .answer('/field_register/get_import_preview', ok(PREVIEW))
    .answer('/field_register/list_visit_answer_changes', ok([]))
    .answer(
      '/field_register/list_cameras',
      ok([
        { ...CAMERA_ROW, camera: ID.cam22, identifier: 'CAM 22', deleted: false },
        { ...CAMERA_ROW, camera: ID.cam31, identifier: 'CAM 31', deleted: false },
      ]),
    )
    .answer(
      '/field_register/list_deployments',
      ok([
        {
          deployment: ID.deployment,
          camera: ID.cam22,
          code: 'D25-0001',
          station: ID.st06,
          place: PLACE,
          start: '2025-02-27T14:00:00Z',
          end: null,
          state: 'Active',
          trap_nights: 10,
        },
      ]),
    )
    .answer('/field_register/list_deployment_rebuilds', ok([REBUILD]))
    .answer('/field_register/get_deployment', ok(DETAIL))
    .answer('/field_register/list_deleted_cameras', ok([]))
    .answer('/field_register/list_form_questions', ok(QUESTIONS))
    .answer('/field_register/confirm_import', ok(undefined))
    .answer('/field_register/confirm_visit_changes', ok(undefined))
    .answer('/field_register/save_form_mapping', ok(undefined))
    .answer(
      '/field_register/get_form_lists',
      ok({
        cameras: ['CAM 22', 'CAM 31'],
        stations: ['ST06'],
        cards: ['ST03_R5'],
        other_card_spellings: ['st3r5'],
        proposed_questions: ['ClockFoundWrong', 'CameraTimeBeforeCorrection'],
      }),
    );
}
