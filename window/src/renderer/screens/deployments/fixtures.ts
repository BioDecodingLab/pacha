/**
 * The invented data of the deployments screen's stories and tests, and a fake core that answers
 * as UC-13's scenarios do.
 *
 * Every camera, station, survey and name is invented: the prefix «RIV» and the stations «Mirador
 * alto» and «Cascada escondida» name no real place (D-1082). Moments fall at 15:00 UTC, so a
 * computer at any offset from UTC−12 to UTC+8 writes the same day.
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
import type { components } from '../../../shared/api/schema.ts';
import type { ShellList } from '../../../shared/api/shell-lists.ts';

type Schemas = components['schemas'];
type Summary = Schemas['DeploymentSummary'];
type Detail = Schemas['DeploymentDetail'];

/** The coordinator of the stories and tests. */
export const MEMBER = personId('6a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c4d');

/** The stories' today. */
export const TODAY = '2026-10-19';

/** The identifiers of the invented cameras. */
export const CAMERA = {
  r201: '11111111-2222-4333-8444-000000000201',
  r202: '11111111-2222-4333-8444-000000000202',
  r205: '11111111-2222-4333-8444-000000000205',
  r207: '11111111-2222-4333-8444-000000000207',
  r209: '11111111-2222-4333-8444-000000000209',
  r212: '11111111-2222-4333-8444-000000000212',
  r218: '11111111-2222-4333-8444-000000000218',
  r299: '11111111-2222-4333-8444-000000000299',
} as const;

/** The identifiers of the invented stations. */
export const STATION = {
  st03: '55555555-6666-4777-8888-000000000003',
  st04: '55555555-6666-4777-8888-000000000004',
  st16: '55555555-6666-4777-8888-000000000016',
  st20: '55555555-6666-4777-8888-000000000020',
} as const;

/** The identifiers of the invented surveys. */
export const SURVEY = {
  m25: '33333333-4444-4555-8666-000000000025',
  m26: '33333333-4444-4555-8666-000000000026',
  trial: '33333333-4444-4555-8666-000000000099',
} as const;

/** The identifiers of the invented deployments. */
export const DEPLOYMENT = {
  d0301: '77777777-8888-4999-8aaa-000000000301',
  d0302: '77777777-8888-4999-8aaa-000000000302',
  d0303: '77777777-8888-4999-8aaa-000000000303',
  d0401: '77777777-8888-4999-8aaa-000000000401',
  d1601: '77777777-8888-4999-8aaa-000000001601',
  d2001: '77777777-8888-4999-8aaa-000000002001',
  created: '77777777-8888-4999-8aaa-00000000c0de',
} as const;

function camera(
  id: string,
  identifier: string,
  state: Schemas['CameraState'],
  station: string | null,
): Schemas['CameraSummary'] {
  return {
    camera: id,
    identifier,
    camera_make: 'Reconyx',
    camera_model: 'HyperFire 2',
    owner: 'Reserva Los Alisos',
    state,
    station,
    deleted: false,
  };
}

/** The cameras of the organisation, one in each state that UC-13 E1 names. */
export const CAMERAS: readonly Schemas['CameraSummary'][] = [
  camera(CAMERA.r201, 'RIV 201', 'Deployed', 'ST03'),
  camera(CAMERA.r202, 'RIV 202', 'Deployed', 'ST04'),
  camera(CAMERA.r205, 'RIV 205', 'Registered', null),
  camera(CAMERA.r207, 'RIV 207', 'Registered', null),
  camera(CAMERA.r209, 'RIV 209', 'Faulty', null),
  camera(CAMERA.r212, 'RIV 212', 'Lost', null),
  camera(CAMERA.r218, 'RIV 218', 'Registered', null),
  // A deleted camera, which neither the form nor the filter offers.
  { ...camera(CAMERA.r299, 'RIV 299', 'Registered', null), deleted: true },
];

/** The surveys of the organisation. */
export const SURVEYS: readonly Schemas['SurveyListItem'][] = [
  {
    survey: SURVEY.m25,
    name: 'Monitoreo 2025',
    code: 'MON25',
    period: { start: '2025-03-03', end: '2025-10-31' },
    deployments_count: 1,
  },
  {
    survey: SURVEY.m26,
    name: 'Monitoreo 2026',
    code: 'MON26',
    period: { start: '2026-01-12', end: '2026-12-15' },
    deployments_count: 4,
  },
  {
    survey: SURVEY.trial,
    name: 'Prueba de cámaras',
    code: 'PRU26',
    period: { start: '2026-09-01', end: '2026-09-30' },
    deployments_count: 0,
  },
];

interface Place {
  readonly code: string;
  readonly name: string;
  readonly position: Schemas['Position'];
  readonly generalised: Schemas['Position'];
  readonly height: number;
}

const PLACES: Readonly<Record<string, Place>> = {
  [STATION.st03]: {
    code: 'ST03',
    name: 'Mirador alto',
    position: { latitude: -0.4501, longitude: -78.5502 },
    generalised: { latitude: -0.45, longitude: -78.55 },
    height: 3412,
  },
  [STATION.st04]: {
    code: 'ST04',
    name: 'Quebrada seca',
    position: { latitude: -0.5012, longitude: -78.6003 },
    generalised: { latitude: -0.5, longitude: -78.6 },
    height: 3105,
  },
  [STATION.st16]: {
    code: 'ST16',
    name: 'Filo del páramo',
    position: { latitude: -0.4003, longitude: -78.5004 },
    generalised: { latitude: -0.4, longitude: -78.5 },
    height: 3590,
  },
  [STATION.st20]: {
    code: 'ST20',
    name: 'Cascada escondida',
    position: { latitude: -0.4766, longitude: -78.5649 },
    generalised: { latitude: -0.48, longitude: -78.56 },
    height: 3380,
  },
};

function placeOf(station: string, reader: boolean): Schemas['StationPlace'] {
  const place = PLACES[station];
  if (place === undefined) {
    throw new Error(`The fixture has no station ${station}.`);
  }
  return {
    code: place.code,
    exact_coordinates: reader ? null : place.position,
    generalised_position: place.generalised,
    habitat: reader ? null : 'Bosque montano, borde de sendero',
    height: reader ? null : place.height,
    height_band: { from_metres: 3000, to_metres: 3500 },
    location_name: reader ? null : place.name,
  };
}

const day = (value: string): string => `${value}T15:00:00Z`;

interface Stay {
  readonly id: string;
  readonly code: string;
  readonly camera: string;
  readonly station: string;
  readonly start: string;
  readonly end: string | null;
  readonly state: Schemas['DeploymentState'];
  readonly nights: number;
  /** The nights that its survey counts, when some fall outside the survey's period. */
  readonly surveyNights?: number;
  readonly surveys: readonly string[];
  /** The photos and videos of the deployment, 664 unless a stay says otherwise. */
  readonly media?: number;
  /** Why the deployment has no media, once the fake recorded it. */
  readonly reason?: string;
  /** A period without work that was recorded before any end. */
  readonly stopped?: Schemas['EffortExclusion'];
  /** What an end that the fake applied changed. */
  readonly ended?: {
    readonly cameraState: Schemas['CameraState'];
    readonly cause: Schemas['EndCause'];
    readonly exclusions: readonly Schemas['EffortExclusion'][];
  };
}

const STAYS: readonly Stay[] = [
  {
    id: DEPLOYMENT.d0301,
    code: 'ST03 CAM 207 2026-02-02',
    camera: CAMERA.r207,
    station: STATION.st03,
    start: day('2026-02-02'),
    end: day('2026-04-30'),
    state: 'Archived',
    nights: 87,
    surveys: [SURVEY.m26],
  },
  {
    id: DEPLOYMENT.d0302,
    code: 'ST03 CAM 201 2026-05-15',
    camera: CAMERA.r201,
    station: STATION.st03,
    start: day('2026-05-15'),
    end: null,
    state: 'Active',
    nights: 157,
    surveys: [SURVEY.m26],
  },
  {
    id: DEPLOYMENT.d0401,
    code: 'ST04 CAM 202 2026-05-15',
    camera: CAMERA.r202,
    station: STATION.st04,
    start: day('2026-05-15'),
    end: null,
    state: 'Active',
    nights: 157,
    surveys: [SURVEY.m26],
  },
  {
    id: DEPLOYMENT.d1601,
    code: 'ST16 CAM 212 2026-02-04',
    camera: CAMERA.r212,
    station: STATION.st16,
    start: day('2026-02-04'),
    end: day('2026-08-27'),
    state: 'Ended',
    nights: 204,
    surveys: [SURVEY.m26],
  },
  {
    id: DEPLOYMENT.d2001,
    code: 'ST20 CAM 205 2025-10-20',
    camera: CAMERA.r205,
    station: STATION.st20,
    start: day('2025-10-20'),
    end: day('2026-01-20'),
    state: 'Ingested',
    nights: 92,
    surveys: [SURVEY.m25],
  },
];

/**
 * Gives a deployment as the list gives it.
 *
 * @param stay - The deployment of the fixture.
 * @param reader - Whether the person reads at the generalised position.
 * @returns The summary.
 */
function summaryOf(stay: Stay, reader: boolean): Summary {
  return {
    deployment: stay.id,
    code: stay.code,
    camera: stay.camera,
    station: stay.station,
    place: placeOf(stay.station, reader),
    start: stay.start,
    end: stay.end,
    state: stay.state,
    trap_nights: stay.nights,
  };
}

function detailOf(stay: Stay, reader: boolean): Detail {
  const cameraState =
    stay.ended?.cameraState ??
    CAMERAS.find((candidate) => candidate.camera === stay.camera)?.state ??
    'Registered';
  const surveys = SURVEYS.filter((survey) => stay.surveys.includes(survey.survey));
  return {
    deployment: stay.id,
    code: stay.code,
    camera: stay.camera,
    camera_state: cameraState,
    camera_settings: { camera_delay: 'PT30S', capture_setting: '3 fotos y video de 15 s' },
    carcass: null,
    detection_geometry:
      stay.id === DEPLOYMENT.d0302
        ? {
            height: 0.45,
            tilt: 10,
            heading: 270,
            distance: 3,
            angle_of_view_degrees: null,
            marked_area_square_metres: null,
          }
        : null,
    effort_exclusions:
      stay.ended !== undefined
        ? [...(stay.stopped === undefined ? [] : [stay.stopped]), ...stay.ended.exclusions]
        : stay.stopped !== undefined
          ? [stay.stopped]
          : stay.id === DEPLOYMENT.d0302
            ? [
                {
                  kind: 'PeriodWithoutWork',
                  period: { start: '2026-06-01', end: '2026-06-14' },
                  reason: 'batería agotada',
                },
              ]
            : [],
    end: stay.end,
    end_cause: stay.ended?.cause ?? (stay.end === null ? null : 'retrieved and working'),
    group:
      stay.id === DEPLOYMENT.d0302
        ? {
            deployments: STAYS.filter(
              (other) => other.id === DEPLOYMENT.d0301 || other.id === stay.id,
            ).map((other) => summaryOf(other, reader)),
            nights_between_not_counted: 15,
            recording_nights: 244,
          }
        : null,
    media_count: stay.media ?? 664,
    no_media_reason: stay.reason ?? null,
    place: placeOf(stay.station, reader),
    purposes: [],
    // A sequence groups media, so a deployment without media has none.
    sequence_counts:
      stay.media === 0
        ? []
        : [
            { state: 'Complete', count: 61 },
            { state: 'Open', count: 21 },
            { state: 'Unannotated', count: 130 },
          ],
    set_up_by: reader ? null : ['Nora Salcedo', 'Mateo Ibarra'],
    start: stay.start,
    state: stay.state,
    station: stay.station,
    survey_efforts: surveys.map((survey) => ({
      survey: survey.survey,
      survey_name: survey.name,
      trap_nights: stay.surveyNights ?? stay.nights,
    })),
    trap_nights: stay.nights,
    utc_offset: '-PT5H',
    visits: [
      visit(stay, 0, 'placement', stay.start, [], []),
      {
        ...visit(stay, 1, 'revision', revisionOf(stay), ['ST03_R1'], []),
        ...revisionEntry(reader),
      },
      ...(stay.end === null ? [] : [visit(stay, 2, 'retrieval', stay.end, ['ST03_R2'], [])]),
    ],
  };
}

// What the entry of Epicollect says of each revision: every role reads the standard answers, and
// the core gives the answers kept as written to a coordinator only (D-650).
function revisionEntry(
  reader: boolean,
): Pick<Schemas['VisitView'], 'answers' | 'camera_on' | 'clock_found_wrong'> {
  const kept = {
    question: 'Observaciones',
    answer: 'Huellas frente a la cámara',
    kept_as_written: true,
  };
  return { camera_on: true, clock_found_wrong: false, answers: reader ? [] : [kept] };
}

// A revision falls halfway through a deployment that ended, and on 2 July in one that is open.
function revisionOf(stay: Stay): string {
  if (stay.end === null) {
    return day('2026-07-02');
  }
  const days = Math.floor((Date.parse(stay.end) - Date.parse(stay.start)) / 2 / 86_400_000);
  return new Date(Date.parse(stay.start) + days * 86_400_000)
    .toISOString()
    .replace(/\.\d{3}Z$/, 'Z');
}

function visit(
  stay: Stay,
  index: number,
  action: Schemas['VisitAction'],
  moment: string,
  cardsOut: readonly string[],
  cardsIn: readonly string[],
): Schemas['VisitView'] {
  return {
    visit: `99999999-0000-4111-8222-${stay.id.slice(-8)}${String(index).padStart(4, '0')}`,
    action,
    added_by_hand: false,
    answers: [],
    camera: stay.camera,
    camera_brought: null,
    camera_on: null,
    camera_time_before_correction: null,
    cards_in: [...cardsIn],
    cards_out: [...cardsOut],
    changed_at: null,
    changed_by: null,
    clock_found_wrong: null,
    moment,
    no_longer_in_epicollect: false,
  };
}

/**
 * Gives the refusal of 409 that an operation's contract names.
 *
 * @param exception - The exception, such as «CameraNotAvailable».
 * @returns The result.
 */
export function conflict<P extends OperationPath>(exception: string): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status: 409, body: { exception } },
  } as unknown as OperationResult<P>;
}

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

const KILOMETRES_PER_DEGREE = 111.2;

function distanceKm(from: Schemas['Position'], to: Schemas['Position']): number {
  const north = (from.latitude - to.latitude) * KILOMETRES_PER_DEGREE;
  const east =
    (from.longitude - to.longitude) *
    KILOMETRES_PER_DEGREE *
    Math.cos((((from.latitude + to.latitude) / 2) * Math.PI) / 180);
  return Math.hypot(north, east);
}

const dayOf = (moment: string): string => moment.slice(0, 10);

// The fake's own answers carry no operation type, since the call that gets one is typed already.
const ok = (answer: unknown): { readonly outcome: 'done'; readonly answer: unknown } => ({
  outcome: CallOutcome.Done,
  answer,
});

// The deleted deployment of ST03, as it comes back from a restore that ends it on 6 October.
const RESTORED: Stay = {
  id: DEPLOYMENT.d0303,
  code: 'ST03 CAM 201 2026-01-08',
  camera: CAMERA.r201,
  station: STATION.st03,
  start: '2026-01-08T15:30:00Z',
  end: '2026-10-06T20:00:00Z',
  state: 'Ended',
  nights: 271,
  // The 4 nights before 12 January fall outside the survey of 2026.
  surveyNights: 267,
  surveys: [SURVEY.m26],
  media: 1884,
};

/**
 * A fake core that answers UC-13's operations from the invented deployments, and records a new
 * one when the screen creates it, so a story moves from the form to the list as the core would.
 * An answer that a test sets for one operation takes the place of the fake's own.
 */
export class DeploymentsCore implements LocalApi {
  readonly #fixed = new FakeLocalApi();
  readonly #overrides = new Set<OperationPath>();
  readonly #gates = new Map<OperationPath, Promise<void>>();
  readonly #stays: Stay[] = [...STAYS];
  readonly #reader: boolean;

  /**
   * Makes the core.
   *
   * @param reader - Whether the person reads at the generalised position, as an expert does.
   */
  constructor(reader = false) {
    this.#reader = reader;
  }

  /** Every call, in order, for the tests to read. */
  get calls(): readonly RecordedCall[] {
    return this.#fixed.calls;
  }

  /**
   * Brings the deleted deployment of ST03 back into the lists, as a restore does.
   *
   * @returns The core, so a story sets what follows in one expression.
   */
  bringBack(): this {
    this.#stays.push(RESTORED);
    return this;
  }

  /**
   * Takes every photo and video from one deployment, as a card that was never read leaves it.
   *
   * @param id - The deployment.
   * @returns The core, so a story sets what follows in one expression.
   */
  withoutMedia(id: string): this {
    this.#change(id, { media: 0 });
    return this;
  }

  /**
   * Ends one deployment on a day, as a retrieval visit already recorded does.
   *
   * @param id - The deployment.
   * @param end - The end, in UTC.
   * @returns The core, so a test sets what follows in one expression.
   */
  endedOn(id: string, end: string): this {
    this.#change(id, { end, state: 'Ended' });
    return this;
  }

  /**
   * Puts one open deployment at another station from a day on, as after its camera went out
   * again.
   *
   * @param id - The deployment.
   * @param place - The station, the readable code and the start, in UTC.
   * @returns The core, so a story sets what follows in one expression.
   */
  wentOutAgain(
    id: string,
    place: { readonly station: string; readonly code: string; readonly start: string },
  ): this {
    this.#change(id, { ...place, nights: 9 });
    return this;
  }

  /**
   * Gives one deployment a period without work, as one recorded months ago.
   *
   * @param id - The deployment.
   * @param period - The first and last day of the period.
   * @returns The core, so a test sets what follows in one expression.
   */
  stoppedBetween(id: string, period: Schemas['Period']): this {
    this.#change(id, { stopped: { kind: 'PeriodWithoutWork', period, reason: null } });
    return this;
  }

  #change(id: string, changes: Partial<Stay>): void {
    this.#stays.splice(
      0,
      this.#stays.length,
      ...this.#stays.map((stay) => (stay.id === id ? { ...stay, ...changes } : stay)),
    );
  }

  // Ends a stay as `update_deployment` does: a failed retrieval leaves the camera Faulty and the
  // nights since the last revision out of the effort (D-612, D-666).
  #end(id: string, change: Schemas['DeploymentChange']): void {
    const index = this.#stays.findIndex((stay) => stay.id === id);
    const stay = this.#stays[index];
    if (stay === undefined || change.end === null) {
      return;
    }
    const end = new Date(change.end).toISOString().replace('.000Z', 'Z');
    const failed = change.retrieval_result === 'RetrievedFailed';
    const idle = { start: '2026-10-08', end: dayOf(end) };
    const nights = (from: string, to: string): number =>
      Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);
    this.#stays[index] = {
      ...stay,
      end,
      state: 'Ended',
      nights: nights(dayOf(stay.start), dayOf(end)) - (failed ? nights(idle.start, idle.end) : 0),
      ended: {
        cameraState: failed ? 'Faulty' : 'Registered',
        cause: failed ? 'retrieved and failed' : 'retrieved and working',
        exclusions: failed ? [{ kind: 'PeriodWithoutWork', period: idle, reason: null }] : [],
      },
    };
  }

  /**
   * Sets the result of every later call to one operation, in place of the fake's own answer.
   *
   * @param path - The operation's address.
   * @param result - The result that each call receives.
   * @returns The core, so a test sets several results in one expression.
   */
  answer<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    this.#fixed.answer(path, result);
    this.#overrides.add(path);
    return this;
  }

  /**
   * Holds the answer of every later call to one operation until the returned function runs, so a
   * test acts while the call is under way. The core records each call when it arrives.
   *
   * @param path - The operation's address.
   * @returns The function that lets the held calls answer.
   */
  hold(path: OperationPath): () => void {
    let release: () => void = () => undefined;
    this.#gates.set(
      path,
      new Promise<void>((resolve) => {
        release = resolve;
      }),
    );
    return release;
  }

  /**
   * Answers a call from the invented data, unless a test set the operation's result.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The result.
   */
  async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const recorded = await this.#fixed.call(path, input);
    await this.#gates.get(path);
    if (this.#overrides.has(path)) {
      return recorded;
    }
    // The fake builds each answer from the operation's address, which the compiler cannot follow
    // into the switch, so the answer takes its type here.
    return this.#answerFor(path, input) as OperationResult<P>;
  }

  /**
   * Listens to the lists of the Desktop shell; the fake announces none.
   *
   * @param listener - Receives each changed list.
   * @returns A function that stops the listening.
   */
  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.#fixed.onListChanged(listener);
  }

  #answerFor(path: OperationPath, input: Record<string, unknown>): unknown {
    switch (path) {
      case '/field_register/list_cameras':
        return ok(CAMERAS.map((entry) => ({ ...entry })));
      case '/field_register/list_surveys':
        return ok(SURVEYS.map((entry) => ({ ...entry })));
      case '/field_register/list_deployments':
        return ok(this.#list(input['filter'] as Schemas['DeploymentFilter']));
      case '/field_register/get_deployment': {
        // A deleted deployment still has its page, which the restore reads.
        const stay = [...this.#stays, RESTORED].find(
          (candidate) => candidate.id === input['deployment'],
        );
        return stay === undefined
          ? {
              outcome: CallOutcome.Refused,
              refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
            }
          : ok(detailOf(stay, this.#reader));
      }
      case '/field_register/get_camera_status': {
        const entry = CAMERAS.find((candidate) => candidate.camera === input['camera']);
        const stay = this.#stays.findLast((candidate) => candidate.camera === input['camera']);
        const ended = stay?.ended;
        const state = ended?.cameraState ?? entry?.state ?? 'Registered';
        if (ended !== undefined) {
          return ok({
            camera: input['camera'],
            state,
            station: null,
            since: dayOf(stay?.end ?? ''),
          });
        }
        // As the core, a camera with an open deployment stands at its station since its start.
        const open = this.#stays.find(
          (candidate) => candidate.camera === input['camera'] && candidate.end === null,
        );
        return ok({
          camera: input['camera'],
          state,
          station:
            open === undefined ? (entry?.station ?? null) : (PLACES[open.station]?.code ?? null),
          since: open === undefined ? null : dayOf(open.start),
        });
      }
      case '/field_register/get_existing_registration':
        return ok(null);
      case '/field_register/list_date_conflicts':
        return ok(this.#conflicts(input['dates'] as Schemas['DatesToCheck']));
      case '/field_register/list_coordinate_problems':
        return ok(this.#coordinateProblems(input['coordinates'] as Schemas['Position'] | null));
      case '/field_register/get_survey_period_check':
        return ok(
          this.#periodCheck(input['start'] as string, input['surveys'] as readonly string[]),
        );
      case '/field_register/create_deployment':
        return this.#create(input['new_deployment'] as Schemas['NewDeployment']);
      case '/field_register/get_active_deployment': {
        const stay = this.#stays.findLast(
          (candidate) => candidate.camera === input['camera'] && candidate.end === null,
        );
        return ok(stay === undefined ? null : detailOf(stay, this.#reader));
      }
      case '/field_register/get_proposed_previous_deployment':
        return this.#proposed(input['station'] as string, input['start'] as string);
      case '/field_register/join_deployment_group':
        return ok(undefined);
      case '/field_register/get_deployment_group':
        return ok({
          deployments: this.#stays.slice(-2).map((stay) => summaryOf(stay, this.#reader)),
          nights_between_not_counted: 53,
          recording_nights: 204,
        });
      // The reads of the acts answer that nothing stands in their way, and every act succeeds,
      // until a story or a test gives another answer.
      case '/field_register/get_restore_outcome':
        return ok({
          deployment: null,
          undo_available: false,
          undo_changes: [],
          undo_blocked_by: [],
        });
      case '/field_register/list_deleted_deployments':
        return ok([]);
      case '/field_register/get_deployment_deletion_warning':
        return ok({ photo_count: 0, video_count: 0, answer_count: 0, open_batch_holds: [] });
      case '/field_register/get_reopen_offer':
        return ok({
          offer_available: false,
          replaced_deployment: null,
          replaced_camera_status: null,
        });
      case '/field_register/get_period_without_work_check':
        return ok({
          outside_deployment: false,
          overlapping_deployment: null,
          photo_count: 0,
          video_count: 0,
          nights_left_out: 7,
        });
      case '/media/get_media_time_bounds':
        return ok({ first_medium_time: null, last_confirmed_medium_time: null, card: null });
      case '/field_register/update_deployment':
        this.#end(input['deployment'] as string, input['change'] as Schemas['DeploymentChange']);
        return ok(null);
      case '/field_register/record_deployment_without_media':
        this.#change(input['deployment'] as string, { reason: input['reason'] as string });
        return ok(null);
      case '/field_register/delete_deployment':
      case '/field_register/restore_deployment':
      case '/field_register/undo_deployment_restore':
      case '/field_register/add_visit_by_hand':
      case '/field_register/record_camera_event':
      case '/field_register/record_habitat':
      case '/field_register/record_period_without_work':
      case '/media/record_card_problem':
        return ok(null);
      default:
        return { outcome: CallOutcome.CoreUnavailable };
    }
  }

  #list(filter: Schemas['DeploymentFilter']): readonly Summary[] {
    return this.#stays
      .filter(
        (stay) =>
          (filter.survey === null || stay.surveys.includes(filter.survey)) &&
          (filter.camera === null || stay.camera === filter.camera) &&
          (filter.state === null || stay.state === filter.state) &&
          (filter.period === null ||
            (dayOf(stay.start) <= filter.period.end &&
              (stay.end === null || dayOf(stay.end) >= filter.period.start))),
      )
      .map((stay) => summaryOf(stay, this.#reader));
  }

  #conflicts(dates: Schemas['DatesToCheck']): readonly Schemas['DateConflict'][] {
    const start = dates.start === null ? undefined : dayOf(dates.start);
    if (start === undefined) {
      return [];
    }
    if (start > TODAY) {
      return [{ kind: 'DateInFuture', conflicting_deployment: null }];
    }
    const other = this.#stays.find(
      (stay) =>
        stay.camera === dates.camera &&
        dayOf(stay.start) <= start &&
        (stay.end === null || dayOf(stay.end) >= start),
    );
    return other === undefined
      ? []
      : [
          {
            kind: 'OverlapsOtherDeployment',
            conflicting_deployment: summaryOf(other, this.#reader),
          },
        ];
  }

  #coordinateProblems(
    coordinates: Schemas['Position'] | null,
  ): readonly Schemas['CoordinateProblem'][] {
    if (coordinates === null) {
      return [{ kind: 'Missing', distance: null }];
    }
    if (Math.abs(coordinates.latitude) > 90 || Math.abs(coordinates.longitude) > 180) {
      return [{ kind: 'Invalid', distance: null }];
    }
    const nearest = Math.min(
      ...Object.values(PLACES).map((place) => distanceKm(coordinates, place.position)),
    );
    return nearest > 100 ? [{ kind: 'FarFromOtherDeployments', distance: nearest }] : [];
  }

  #periodCheck(start: string, surveys: readonly string[]): Schemas['SurveyPeriodCheck'] {
    const chosen = SURVEYS.filter((survey) => surveys.includes(survey.survey));
    const first = chosen.map((survey) => survey.period.start).toSorted()[0];
    const outside =
      first === undefined || dayOf(start) >= first
        ? 0
        : Math.round((Date.parse(first) - Date.parse(dayOf(start))) / 86_400_000);
    return {
      nights_outside_all_surveys: outside,
      survey_periods: chosen.map((survey) => ({
        survey: survey.survey,
        survey_name: survey.name,
        period: survey.period,
      })),
    };
  }

  #create(deployment: Schemas['NewDeployment']): unknown {
    const entry = CAMERAS.find((candidate) => candidate.camera === deployment.camera);
    if (entry?.state !== 'Registered') {
      return conflict('CameraNotAvailable');
    }
    const station = deployment.station ?? STATION.st20;
    this.#stays.push({
      id: DEPLOYMENT.created,
      code: `${PLACES[station]?.code ?? 'ST'} CAM ${entry.identifier.slice(-3)} ${dayOf(deployment.start)}`,
      camera: deployment.camera,
      station,
      start: deployment.start,
      end: null,
      state: 'Active',
      nights: 0,
      surveys: deployment.surveys,
    });
    return ok(undefined);
  }

  #proposed(station: string, start: string): unknown {
    const created = this.#stays.at(-1);
    const others = this.#stays.filter(
      (stay) => stay.station === station && stay.id !== created?.id,
    );
    const proposed = others
      .filter((stay) => stay.end !== null && dayOf(stay.end) <= dayOf(start))
      .toSorted((left, right) => (left.end ?? '').localeCompare(right.end ?? ''))
      .at(-1);
    return ok({
      new_deployment: created?.id ?? DEPLOYMENT.created,
      proposed: proposed === undefined ? null : summaryOf(proposed, this.#reader),
      station_deployments: others.map((stay) => summaryOf(stay, this.#reader)),
    });
  }
}

/**
 * Makes the fake core of the stories and tests.
 *
 * @param reader - Whether the person reads at the generalised position, as an expert does.
 * @returns The core.
 */
export function deploymentsApi(reader = false): DeploymentsCore {
  return new DeploymentsCore(reader);
}
