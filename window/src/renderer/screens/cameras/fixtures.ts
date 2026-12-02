/**
 * The invented data of the cameras screen's stories and tests, and a fake core that answers
 * each camera as UC-12's scenarios do.
 *
 * Every camera, station, card and owner is invented: the prefix «RIV» and the owners «Reserva
 * Los Alisos» and «Colegio San Telmo» name no real place or organisation (D-1082).
 */

import { personId } from '../../api/current-person.tsx';
import { FakeLocalApi, type RecordedCall } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { ShellList } from '../../../shared/api/shell-lists.ts';
import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** The coordinator of the stories and tests. */
export const MEMBER = personId('6a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d');

/** The stories' today, the day of UC-12's scenarios. */
export const TODAY = '2026-10-19';

/** The invented owners. */
export const OWNER = 'Reserva Los Alisos';
const SCHOOL = 'Colegio San Telmo';

/** The identifiers of the invented cameras. */
export const IDS = {
  r201: '11111111-2222-4333-8444-000000000201',
  r202: '11111111-2222-4333-8444-000000000202',
  r204: '11111111-2222-4333-8444-000000000204',
  r205: '11111111-2222-4333-8444-000000000205',
  r207: '11111111-2222-4333-8444-000000000207',
  r209: '11111111-2222-4333-8444-000000000209',
  r210: '11111111-2222-4333-8444-000000000210',
  r213: '11111111-2222-4333-8444-000000000213',
  r203: '11111111-2222-4333-8444-000000000203',
  r211: '11111111-2222-4333-8444-000000000211',
} as const;

const STATION = '55555555-6666-4777-8888-000000000001';

function summary(
  camera: string,
  identifier: string,
  state: Schemas['CameraState'],
  make: string | null,
  model: string | null,
  station: string | null = null,
  owner: string | null = OWNER,
): Schemas['CameraSummary'] {
  return {
    camera,
    identifier,
    state,
    camera_make: make,
    camera_model: model,
    station,
    owner,
    deleted: false,
  };
}

/** The live cameras of the list, in the core's order. */
export const CAMERAS: readonly Schemas['CameraSummary'][] = [
  summary(IDS.r201, 'RIV 201', 'Deployed', 'Bushnell', '119938C', 'RIV03'),
  summary(IDS.r202, 'RIV 202', 'Deployed', 'Bushnell', '119938C', 'RIV04'),
  summary(IDS.r204, 'RIV 204', 'Deployed', 'Reconyx', 'HyperFire 2', 'RIV06'),
  summary(IDS.r205, 'RIV 205', 'Faulty', 'Browning', 'Recon Force Elite HP5'),
  summary(IDS.r207, 'RIV 207', 'Registered', 'Bushnell', '119938C', null, SCHOOL),
  summary(IDS.r209, 'RIV 209', 'Lost', 'Browning', 'Recon Force Elite HP5'),
  summary(IDS.r210, 'RIV 210', 'Registered', 'Reconyx', 'HyperFire 2'),
  summary(IDS.r213, 'RIV 213', 'Deployed', null, null, 'RIV11'),
];

/** The deleted cameras: RIV 203 comes back as it was, RIV 211 needs another identifier. */
export const DELETED: readonly Schemas['DeletedCameraOffer'][] = [
  {
    camera: {
      ...summary(IDS.r203, 'RIV 203', 'Registered', 'Reconyx', 'HyperFire 2'),
      deleted: true,
    },
    needs_fix: false,
  },
  {
    camera: {
      ...summary(IDS.r211, 'RIV 211', 'Registered', 'Reconyx', 'HyperFire 2'),
      deleted: true,
    },
    needs_fix: true,
  },
];

/** The identifiers of the events that the undo and the change of result name. */
const EVENTS = {
  failed205: '99999999-0000-4000-8000-000000000205',
  working210: '99999999-0000-4000-8000-000000000210',
} as const;

/** One event of an invented history, before the fields that get_camera derives from the rest. */
export interface EventDraft {
  /** What happened. */
  readonly kind: Schemas['CameraEventKind'];
  /** The day it happened, or the day of the act for a correction. */
  readonly date: string;
  /** The event's identifier; the history makes one when the draft gives none. */
  readonly id?: string;
  /** For a correction, the place in the history of the event it undid. */
  readonly undoes?: number;
}

let events = 0;

// Each invented event takes the next number, so every one has its own identifier.
function nextEvent(): string {
  events += 1;
  return `eeeeeeee-0000-4000-8000-${String(events).padStart(12, '0')}`;
}

/**
 * Gives a camera's events as get_camera sends them: each with its identifier, a correction with
 * the event it undid, and each marked whether it stands, as the field register's
 * `events_that_stand` marks it (QFR2-10).
 *
 * @param drafts - The events, in the order of the camera's history.
 * @returns The events.
 */
export function historyOf(drafts: readonly EventDraft[]): Schemas['CameraEventView'][] {
  const named = drafts.map((draft) => ({ draft, id: draft.id ?? nextEvent() }));
  const linkOf = (draft: EventDraft): string | null =>
    draft.undoes === undefined ? null : (named[draft.undoes]?.id ?? null);
  const undone = new Set(drafts.map(linkOf));
  return named.map(({ draft, id }) => ({
    kind: draft.kind,
    date: draft.date,
    reason: null,
    correcting: draft.kind === 'correction',
    event: id,
    corrected: linkOf(draft),
    stands: draft.kind !== 'correction' && !undone.has(id),
  }));
}

let deployments = 0;

// Each invented deployment takes the next number, so every one has its own identifier.
function nextDeployment(): number {
  deployments += 1;
  return deployments;
}

function deployment(
  code: string,
  name: string,
  start: string,
  end: string | null,
  state: Schemas['DeploymentState'],
  camera: string | null = IDS.r205,
): Schemas['DeploymentSummary'] {
  return {
    deployment: `77777777-8888-4999-aaaa-${String(nextDeployment()).padStart(12, '0')}`,
    camera,
    code,
    station: STATION,
    start,
    end,
    state,
    trap_nights: null,
    place: {
      code,
      location_name: name,
      exact_coordinates: null,
      generalised_position: null,
      habitat: null,
      height: null,
      height_band: null,
    },
  };
}

/** RIV 205's events: registered, then retrieved with a failure on 2 June 2026. */
export const DRAFTS_205: readonly EventDraft[] = [
  { kind: 'registered', date: '2025-02-20' },
  { kind: 'retrieved and failed', date: '2026-06-02', id: EVENTS.failed205 },
];

/** RIV 210's events: registered, then retrieved working on 14 October 2026. */
export const DRAFTS_210: readonly EventDraft[] = [
  { kind: 'registered', date: '2025-01-15' },
  { kind: 'retrieved and working', date: '2026-10-14', id: EVENTS.working210 },
];

/** RIV 205, Faulty after a retrieval with a failure, as UC-12 Retrieve shows its camera. */
export const PROFILE_205: Schemas['CameraProfile'] = {
  identifier: 'RIV 205',
  camera_make: 'Browning',
  camera_model: 'Recon Force Elite HP5',
  serial_number: null,
  owner: OWNER,
  comment: 'La pantalla no enciende y el sensor no dispara desde el 2 jun.',
  state: 'Faulty',
  events: historyOf(DRAFTS_205),
  deployments: [
    deployment('RIV07', 'Pajonal alto', '2025-03-04T10:00:00Z', '2025-10-29T10:00:00Z', 'Ingested'),
    deployment('RIV07', 'Pajonal alto', '2026-02-02T10:00:00Z', '2026-06-02T10:00:00Z', 'Ingested'),
  ],
};

/**
 * RIV 205's events after its repair of 10 June (place 3) was undone on 16 June and recorded
 * again for 5 June, which sorts before it (UC-12 E4, D-622): Registered since 5 June.
 */
export const REPAIRED_AGAIN: Schemas['CameraEventView'][] = historyOf([
  ...DRAFTS_205,
  { kind: 'repaired', date: '2026-06-05' },
  { kind: 'repaired', date: '2026-06-10' },
  { kind: 'correction', date: '2026-06-16', undoes: 3 },
]);

/**
 * Gives RIV 205's events after a repair on 10 June, failed checks on 11 June (place 3) and
 * 12 June (place 4), and one correction on 15 June that undid one check; the other check was
 * recorded after the undo. Both histories list the same kinds and days, and only the
 * correction's link tells them apart: Faulty since 11 June, or since 12 June.
 *
 * @param undone - The place of the check that the correction undid.
 * @returns The events.
 */
export function checkedTwice(undone: 3 | 4): Schemas['CameraEventView'][] {
  return historyOf([
    ...DRAFTS_205,
    { kind: 'repaired', date: '2026-06-10' },
    { kind: 'fails a check before going out', date: '2026-06-11' },
    { kind: 'fails a check before going out', date: '2026-06-12' },
    { kind: 'correction', date: '2026-06-15', undoes: undone },
  ]);
}

/** RIV 201, Deployed on a trail since May, with an older deployment. */
export const PROFILE_201: Schemas['CameraProfile'] = {
  identifier: 'RIV 201',
  camera_make: 'Bushnell',
  camera_model: '119938C',
  serial_number: null,
  owner: OWNER,
  comment: 'Carcasa con candado.',
  state: 'Deployed',
  events: historyOf([{ kind: 'registered', date: '2024-10-03' }]),
  deployments: [
    deployment(
      'RIV02',
      'Quebrada fría',
      '2024-10-10T10:00:00Z',
      '2025-01-20T10:00:00Z',
      'Archived',
      IDS.r201,
    ),
    deployment('RIV03', 'Sendero norte', '2026-05-15T10:00:00Z', null, 'Active', IDS.r201),
  ],
};

/** RIV 210, retrieved working by mistake while another camera took its station (V7, V8). */
export const PROFILE_210: Schemas['CameraProfile'] = {
  identifier: 'RIV 210',
  camera_make: 'Reconyx',
  camera_model: 'HyperFire 2',
  serial_number: null,
  owner: OWNER,
  comment: null,
  state: 'Registered',
  events: historyOf(DRAFTS_210),
  deployments: [
    deployment(
      'RIV13',
      'Laguna baja',
      '2026-02-03T10:00:00Z',
      '2026-10-14T10:00:00Z',
      'Ended',
      IDS.r210,
    ),
  ],
};

/** RIV 213, Deployed with no make or model, whose card's photos name them (V6). */
export const PROFILE_213: Schemas['CameraProfile'] = {
  identifier: 'RIV 213',
  camera_make: null,
  camera_model: null,
  serial_number: null,
  owner: OWNER,
  comment: null,
  state: 'Deployed',
  events: historyOf([{ kind: 'registered', date: '2026-03-10' }]),
  deployments: [
    deployment('RIV11', 'Páramo alto', '2026-04-28T10:00:00Z', null, 'Active', IDS.r213),
  ],
};

/** RIV 204, recorded as a Reconyx while its photos say Bushnell (E7). */
export const PROFILE_204: Schemas['CameraProfile'] = {
  ...PROFILE_213,
  identifier: 'RIV 204',
  camera_make: 'Reconyx',
  camera_model: 'HyperFire 2',
  deployments: [
    deployment('RIV06', 'Bosque viejo', '2026-02-02T10:00:00Z', null, 'Active', IDS.r204),
  ],
};

/** RIV 205 as an expert sees it: no owner, no comment, no reason (D-635). */
export const READER_205: Schemas['CameraProfile'] = { ...PROFILE_205, owner: null, comment: null };

/** The undo of RIV 205's retrieval: the deployment opens again (V5). */
export const UNDO_205: Schemas['UndoPreview'] = {
  event: EVENTS.failed205,
  event_kind: 'retrieved and failed',
  returns_to_state: 'Deployed',
  reopens_deployment: true,
  nights_returned_to_effort: 9,
  newer_deployment: null,
  offers_result_change: true,
};

/** The undo of RIV 210's retrieval, which also deletes the newer deployment at RIV13 (V7). */
export const UNDO_210: Schemas['UndoPreview'] = {
  event: EVENTS.working210,
  event_kind: 'retrieved and working',
  returns_to_state: 'Deployed',
  reopens_deployment: true,
  nights_returned_to_effort: null,
  newer_deployment: deployment(
    'RIV13',
    'Laguna baja',
    '2026-10-14T10:00:00Z',
    null,
    'Active',
    IDS.r207,
  ),
  offers_result_change: true,
};

/** The change of RIV 210's result, working to failed, with 6 nights leaving the effort (V8). */
export const RESULT_210: Schemas['ResultChangePreview'] = {
  event: UNDO_210.event,
  new_result: 'RetrievedFailed',
  new_state: 'Faulty',
  nights_leaving_effort: 6,
  nights_returning_to_effort: null,
};

/** The refusal of E8: the newer deployment at RIV07 already holds photos. */
export const REFUSAL_205: Schemas['UndoRefusal'] = {
  reason: 'NewerDeploymentHoldsMedia',
  later_deployment: deployment(
    'RIV07',
    'Pajonal alto',
    '2026-06-02T10:00:00Z',
    null,
    'Active',
    null,
  ),
  ended_deployment: null,
  offers_result_change: true,
};

/**
 * Gives a successful result.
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
 * @param exception - The exception, such as «CameraIdentifierInUse».
 * @returns The result.
 */
export function conflict<P extends OperationPath>(exception: string): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status: 409, body: { exception } },
  } as unknown as OperationResult<P>;
}

/**
 * A fake core that answers some operations per camera, so a story moves from one camera to
 * another as the core would; the other operations take one answer for every call.
 */
export class CamerasCore implements LocalApi {
  readonly #fixed = new FakeLocalApi();
  readonly #perCamera = new Map<string, unknown>();

  /** Every call, in order, for the tests to read. */
  get calls(): readonly RecordedCall[] {
    return this.#fixed.calls;
  }

  /**
   * Sets the result of every later call to one operation.
   *
   * @param path - The operation's address.
   * @param result - The result of each call.
   * @returns The fake, so a test sets several results in one expression.
   */
  answer<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#fixed.answer(path, result);
    return this;
  }

  /**
   * Sets the result of the calls to one operation that name one camera.
   *
   * @param path - The operation's address.
   * @param camera - The camera's identifier in the input.
   * @param result - The result of each call that names the camera.
   * @returns The fake.
   */
  answerFor<P extends OperationPath>(path: P, camera: string, result: OperationResult<P>): this {
    this.#perCamera.set(`${path}|${camera}`, result);
    return this;
  }

  /**
   * Gives the result set for the camera that the input names, or the one set for every call.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The result.
   */
  async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const fixed = await this.#fixed.call(path, input);
    const camera = (input as { readonly camera?: unknown }).camera;
    const own = typeof camera === 'string' ? this.#perCamera.get(`${path}|${camera}`) : undefined;
    return (own as OperationResult<P> | undefined) ?? fixed;
  }

  /**
   * Adds a listener of the changed lists.
   *
   * @param listener - Receives each list that the fake announces.
   * @returns A function that removes the listener.
   */
  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.#fixed.onListChanged(listener);
  }
}

/**
 * Gives a fake core that answers every operation of the screen as UC-12's scenarios do.
 *
 * @returns The fake, which a test may change before it acts.
 */
export function camerasApi(): CamerasCore {
  const allowed = { earliest: '2026-06-02', latest: TODAY, earliest_last_verified_working: null };
  return new CamerasCore()
    .answer('/field_register/list_cameras', done([...CAMERAS]))
    .answer('/field_register/list_deleted_cameras', done([...DELETED]))
    .answer('/field_register/get_camera', done(PROFILE_205))
    .answerFor('/field_register/get_camera', IDS.r201, done(PROFILE_201))
    .answerFor('/field_register/get_camera', IDS.r210, done(PROFILE_210))
    .answerFor('/field_register/get_camera', IDS.r213, done(PROFILE_213))
    .answerFor('/field_register/get_camera', IDS.r204, done(PROFILE_204))
    .answer('/field_register/get_make_model_proposal', done(null))
    .answerFor(
      '/field_register/get_make_model_proposal',
      IDS.r213,
      done({
        camera: IDS.r213,
        card: 'RIV11_R2',
        camera_make: 'Bushnell',
        camera_model: '119938C',
        serial_number: null,
      }),
    )
    .answer('/field_register/get_make_model_mismatch', done(null))
    .answerFor(
      '/field_register/get_make_model_mismatch',
      IDS.r204,
      done({
        camera: IDS.r204,
        card: 'RIV06_R5',
        photos_make: 'Bushnell',
        photos_model: '119938C',
        photos_serial_number: null,
        recorded_make: 'Reconyx',
        recorded_model: 'HyperFire 2',
        recorded_serial_number: null,
      }),
    )
    .answer('/field_register/get_allowed_event_dates', done(allowed))
    .answerFor(
      '/field_register/get_allowed_event_dates',
      IDS.r201,
      done({ earliest: '2026-05-15', latest: TODAY, earliest_last_verified_working: '2026-07-12' }),
    )
    .answer('/field_register/list_possible_camera_events', done(['repaired', 'written off']))
    .answerFor(
      '/field_register/list_possible_camera_events',
      IDS.r201,
      done([
        'retrieved and working',
        'retrieved and failed',
        'not found at a visit',
        'lost',
        'stolen',
      ]),
    )
    .answerFor(
      '/field_register/list_possible_camera_events',
      IDS.r207,
      done(['fails a check before going out', 'withdrawn from use']),
    )
    .answer('/field_register/record_camera_event', done(undefined))
    .answer('/field_register/get_undo_preview', done(UNDO_205))
    .answerFor('/field_register/get_undo_preview', IDS.r210, done(UNDO_210))
    .answer('/field_register/get_undo_refusal', done(REFUSAL_205))
    .answer('/field_register/undo_last_camera_event', done(undefined))
    .answer('/field_register/get_result_change_preview', done(RESULT_210))
    .answer('/field_register/change_retrieval_result', done(undefined))
    .answer('/field_register/get_camera_holding_identifier', done(null))
    .answer('/field_register/get_close_recorded_name', done(null))
    .answer('/field_register/create_camera', done(undefined))
    .answer('/field_register/update_camera', done(undefined))
    .answer('/field_register/list_deployments_naming_camera', done([...PROFILE_205.deployments]))
    .answer('/field_register/delete_camera', done(undefined))
    .answer('/field_register/list_camera_restore_conflicts', done([]))
    .answerFor(
      '/field_register/list_camera_restore_conflicts',
      IDS.r211,
      done([
        {
          conflict: 'IdentifierTaken',
          proposed_fix: { kind: 'AnotherIdentifier', new_identifier: 'RIV 211-b' },
        },
      ]),
    )
    .answer('/field_register/restore_camera', done(undefined))
    .answer(
      '/field_register/get_restore_undo_preview',
      done({ changes: ['deleted_again'], blocked_by: null }),
    )
    .answer('/field_register/undo_camera_restore', done(undefined))
    .answer('/field_register/list_registration_outcomes', done([]))
    .answer('/field_register/create_cameras', done(undefined))
    .answer('/field_register/correct_register_camera_grouping', done(undefined));
}
