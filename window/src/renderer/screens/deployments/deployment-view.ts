/**
 * The rules of the deployments screen that need no window: who may do what, how the list's
 * filters become the core's filter, how a form's text becomes a new deployment, and how the
 * core's moments and offsets read on screen.
 *
 * The rules sit apart from the components so that a test checks them with values alone
 * (C15 of D-1066). The core decides every state, date and night; this file only reads what the
 * person typed and words what the core answered (UC-13).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { Role } from '../../api/sign-in.tsx';

type Schemas = components['schemas'];

/** One deployment of the list, as `list_deployments` gives it. */
export type DeploymentSummary = Schemas['DeploymentSummary'];

/** One deployment with its place, effort, visits and counts, as `get_deployment` gives it. */
export type DeploymentDetail = Schemas['DeploymentDetail'];

/** A deployment's state in the field register. */
export type DeploymentState = Schemas['DeploymentState'];

/** The warnings that a person confirms before a deployment saves. */
export type DeploymentWarning = Schemas['DeploymentWarning'];

/** The kinds of clash that `list_date_conflicts` names. */
export type DateConflictKind = Schemas['DateConflictKind'];

/** A camera of the list, as `list_cameras` gives it. */
export type CameraSummary = Schemas['CameraSummary'];

/** A survey of the list, as `list_surveys` gives it. */
export type SurveyListItem = Schemas['SurveyListItem'];

/** A point on Earth in decimal degrees. */
export type Position = Schemas['Position'];

/** The place of a station, as much of it as the person's role may read. */
export type StationPlace = Schemas['StationPlace'];

/** A visit of a deployment's history. */
export type VisitView = Schemas['VisitView'];

/** What the new deployment sends, before the warnings that the person confirmed. */
export type NewDeployment = Schemas['NewDeployment'];

/** What a person may do on the screen. */
export const DeploymentAccess = {
  /** Lists, reads and records deployments; the one enforcement point still judges each act. */
  Coordinator: 'coordinator',
  /** Reads deployments at the station's generalised position, without any act (D-672). */
  Reader: 'reader',
} as const;

/** One of the two accesses to the screen. */
export type DeploymentAccess = (typeof DeploymentAccess)[keyof typeof DeploymentAccess];

/**
 * Gives the access that a person's roles grant on this screen.
 *
 * Deployments belong to the coordinator, and an expert or a specialist reads them (D-672). An
 * annotator sees a deployment only inside the sequence she annotates, and an ML practitioner
 * only by location identifier (D-675), so neither lists them here.
 *
 * @param roles - The roles of the person's grants in force now.
 * @returns The access, or undefined for a person whose roles give none.
 */
export function accessOf(roles: readonly Role[]): DeploymentAccess | undefined {
  if (roles.includes('coordinator')) {
    return DeploymentAccess.Coordinator;
  }
  if (roles.includes('expert') || roles.includes('specialist')) {
    return DeploymentAccess.Reader;
  }
  return undefined;
}

/** The value of a filter that sends no condition. */
export const ANY = 'any';

/** How the filter «Periodo» narrows the list. */
export const PeriodKind = {
  /** Every period. */
  Any: 'any',
  /** The deployments that overlap two dates the person typed. */
  Between: 'between',
} as const;

/** One of the two kinds of period filter. */
export type PeriodKind = (typeof PeriodKind)[keyof typeof PeriodKind];

/** The four filters above the list, as the person set them. */
export interface ListFilters {
  /** The survey's identifier, or `ANY`. */
  readonly survey: string;
  /** The camera's identifier, or `ANY`. */
  readonly camera: string;
  /** The state, or `ANY`. */
  readonly state: DeploymentState | typeof ANY;
  /** Whether the period filter narrows the list. */
  readonly periodKind: PeriodKind;
  /** The first day of the period, such as «2026-01-01», or empty. */
  readonly from: string;
  /** The last day of the period, or empty. */
  readonly to: string;
}

/** The filters at the start: none narrows the list. */
export const NO_FILTERS: ListFilters = {
  survey: ANY,
  camera: ANY,
  state: ANY,
  periodKind: PeriodKind.Any,
  from: '',
  to: '',
};

/**
 * Turns the person's filters into the filter that `list_deployments` takes.
 *
 * A period that has one date, or whose end comes before its start, sends no condition, so the
 * list never narrows to nothing while the person is still typing. The purposes of the visits
 * have no list on this screen yet, so none is sent (UC-13 Listing).
 *
 * @param filters - The filters as the person set them.
 * @returns The core's filter.
 */
export function filterInput(filters: ListFilters): Schemas['DeploymentFilter'] {
  const complete =
    filters.periodKind === PeriodKind.Between && filters.from !== '' && filters.to >= filters.from;
  return {
    survey: filters.survey === ANY ? null : filters.survey,
    camera: filters.camera === ANY ? null : filters.camera,
    state: filters.state === ANY ? null : filters.state,
    period: complete && filters.to !== '' ? { start: filters.from, end: filters.to } : null,
    purposes: [],
  };
}

/**
 * Tells whether any filter narrows the list, so an empty list says which kind of empty it is.
 *
 * @param filters - The filters as the person set them.
 * @returns True when the filter sends a condition.
 */
export function narrows(filters: ListFilters): boolean {
  const input = filterInput(filters);
  return (
    input.survey !== null || input.camera !== null || input.state !== null || input.period !== null
  );
}

/** One station that the form offers, known from the deployments that stand there. */
export interface StationOption {
  /** The station's identifier. */
  readonly station: string;
  /** The station's code, which every role reads. */
  readonly code: string;
  /** The place's name, which only a coordinator reads. */
  readonly locationName: string | null;
  /** The exact position, which only a coordinator reads. */
  readonly position: Position | null;
}

/**
 * Lists the stations that hold at least one deployment, once each and in order of code.
 *
 * No operation lists the stations, so the form offers the stations of the deployments it knows;
 * a station that holds none is added as a new one (UC-13 Create, step 1).
 *
 * @param deployments - The deployments of the organisation.
 * @returns The stations.
 */
export function stationsOf(deployments: readonly DeploymentSummary[]): readonly StationOption[] {
  const found = new Map<string, StationOption>();
  for (const { station, place } of deployments) {
    if (!found.has(station) && place !== null) {
      found.set(station, {
        station,
        code: place.code,
        locationName: place.location_name,
        position: place.exact_coordinates,
      });
    }
  }
  return [...found.values()].toSorted((left, right) => left.code.localeCompare(right.code));
}

/** The figures above the list. */
export interface ListFigures {
  /** The deployments that are Active. */
  readonly active: number;
  /** All the deployments of the list. */
  readonly total: number;
  /** The camera-nights of the list, which the core derived for each deployment. */
  readonly nights: number;
  /** The stations that the list's deployments stand at. */
  readonly stations: number;
}

/**
 * Counts the figures of a list.
 *
 * @param rows - The deployments of the list.
 * @returns The counts; a deployment without nights adds none.
 */
export function listFigures(rows: readonly DeploymentSummary[]): ListFigures {
  return {
    active: rows.filter((row) => row.state === 'Active').length,
    total: rows.length,
    nights: rows.reduce((sum, row) => sum + (row.trap_nights ?? 0), 0),
    stations: new Set(rows.map((row) => row.station)).size,
  };
}

/**
 * Writes a coordinate with a comma and a true minus sign, as the Figma does: «−0,4766».
 *
 * @param value - The coordinate in degrees.
 * @returns The coordinate in Spanish.
 */
export function formatDegrees(value: number): string {
  return String(value).replace('-', '−').replace('.', ',');
}

/**
 * Writes a position as «−0,4766 · −78,5649».
 *
 * @param position - The position.
 * @returns Its latitude and longitude.
 */
export function formatPosition(position: Position): string {
  return `${formatDegrees(position.latitude)} · ${formatDegrees(position.longitude)}`;
}

const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

const MINUTE_MS = 60_000;

const DURATION = /^(-)?P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$/;

/**
 * Reads an offset from UTC that the core writes as an ISO 8601 duration.
 *
 * @param duration - The duration, such as «-PT5H» or «PT5H30M».
 * @returns The offset in minutes, negative west of UTC.
 * @throws Error when the text is no duration, a fault of the core, which checks its answers.
 */
export function parseOffsetMinutes(duration: string): number {
  const match = DURATION.exec(duration);
  if (match === null) {
    throw new Error(`«${duration}» is no ISO 8601 duration; the core writes offsets that way.`);
  }
  const [, sign, days, hours, minutes, seconds] = match;
  const total =
    Number(days ?? 0) * 1440 +
    Number(hours ?? 0) * 60 +
    Number(minutes ?? 0) +
    Number(seconds ?? 0) / 60;
  return sign === '-' ? -total : total;
}

/**
 * Writes an offset in minutes as the ISO 8601 duration that the core takes.
 *
 * @param minutes - The offset, negative west of UTC.
 * @returns The duration, such as «-PT5H» or «PT5H30M».
 */
export function offsetDuration(minutes: number): string {
  const size = Math.abs(minutes);
  const hours = Math.floor(size / 60);
  const rest = size % 60;
  const body = `${hours > 0 ? `${String(hours)}H` : ''}${rest > 0 ? `${String(rest)}M` : ''}`;
  return `${minutes < 0 ? '-' : ''}PT${body === '' ? '0S' : body}`;
}

/**
 * Reads a length of time that the core writes as an ISO 8601 duration, in whole seconds.
 *
 * @param duration - The duration, such as «PT30S».
 * @returns The length in seconds, rounded.
 * @throws Error when the text is no duration, a fault of the core.
 */
export function durationSeconds(duration: string): number {
  return Math.round(parseOffsetMinutes(duration) * 60);
}

/**
 * Writes the length of a pause between shots as the ISO 8601 duration that the core takes.
 *
 * @param seconds - The pause in whole seconds.
 * @returns The duration, such as «PT30S».
 */
export function secondsDuration(seconds: number): string {
  return `PT${String(seconds)}S`;
}

/**
 * Writes an offset as «−5», «+5:30» or «+0», the tail of «UTC−5».
 *
 * @param minutes - The offset, negative west of UTC.
 * @returns The offset in Spanish.
 */
export function offsetLabel(minutes: number): string {
  const size = Math.abs(minutes);
  const hours = String(Math.floor(size / 60));
  const rest = size % 60;
  const clock = rest === 0 ? hours : `${hours}:${String(rest).padStart(2, '0')}`;
  return `${minutes < 0 ? '−' : '+'}${clock}`;
}

/** The offsets that the form offers, in minutes: the time zones of the world's calendars. */
export const OFFSET_CHOICES: readonly number[] = [
  -720, -660, -600, -570, -540, -480, -420, -360, -300, -240, -210, -180, -120, -60, 0, 60, 120,
  180, 210, 240, 270, 300, 330, 345, 360, 390, 420, 480, 525, 540, 570, 600, 630, 660, 720, 765,
  780, 840,
];

/**
 * Gives the offset of this computer's clock, the form's start for a person who has not chosen.
 *
 * @param now - The moment to read the offset at.
 * @returns The offset in minutes east of UTC, or 0 when the form offers no such choice.
 */
export function computerOffset(now: Date): number {
  const minutes = -now.getTimezoneOffset();
  return OFFSET_CHOICES.includes(minutes) ? minutes : 0;
}

/**
 * Places a typed wall-clock moment at an offset, as the core takes a start.
 *
 * @param local - The moment as a date-time field writes it, such as «2026-10-19T09:30».
 * @param offsetMinutes - The offset of the place, in minutes.
 * @returns The moment with its offset, such as «2026-10-19T09:30:00-05:00».
 */
export function momentAtOffset(local: string, offsetMinutes: number): string {
  const size = Math.abs(offsetMinutes);
  const clock = `${String(Math.floor(size / 60)).padStart(2, '0')}:${String(size % 60).padStart(2, '0')}`;
  const withSeconds = local.length === 16 ? `${local}:00` : local;
  return `${withSeconds}${offsetMinutes < 0 ? '-' : '+'}${clock}`;
}

/**
 * Writes a moment as «15 may 2026, 10:10» at the deployment's offset.
 *
 * The same moment reads alike on every computer, because the offset is the place's and no
 * computer's (QA-7).
 *
 * @param moment - The moment, as the core writes it.
 * @param offsetMinutes - The offset of the deployment, in minutes.
 * @returns The moment in Spanish.
 */
export function formatMomentAt(moment: string, offsetMinutes: number): string {
  const local = new Date(new Date(moment).getTime() + offsetMinutes * MINUTE_MS);
  const clock = `${String(local.getUTCHours()).padStart(2, '0')}:${String(local.getUTCMinutes()).padStart(2, '0')}`;
  return `${formatDayAt(local)}, ${clock}`;
}

function formatDayAt(local: Date): string {
  return `${String(local.getUTCDate())} ${MONTHS[local.getUTCMonth()] ?? ''} ${String(local.getUTCFullYear())}`;
}

/**
 * Writes the day of a moment on this computer's calendar as «15 may 2026», as the list does.
 *
 * The list's `DeploymentSummary` carries no offset, so its days follow the computer, as the
 * cameras' history does.
 *
 * @param moment - The moment, as the core writes it.
 * @returns The day in Spanish.
 */
export function formatDayHere(moment: string): string {
  const date = new Date(moment);
  return `${String(date.getDate())} ${MONTHS[date.getMonth()] ?? ''} ${String(date.getFullYear())}`;
}

/** The value of the station field that stands for a station the person types in. */
export const NEW_STATION = 'new';

/** What the form holds while the person types: every value as text, since a field is text. */
export interface FormValues {
  /** The camera's identifier, or empty. */
  readonly camera: string;
  /** The station's identifier, `NEW_STATION`, or empty. */
  readonly station: string;
  /** The code of a new station. */
  readonly stationCode: string;
  /** The place's name of a new station. */
  readonly locationName: string;
  /** The latitude of a new station, as typed. */
  readonly latitude: string;
  /** The longitude of a new station, as typed. */
  readonly longitude: string;
  /** The start as a date-time field writes it, such as «2026-10-19T09:30». */
  readonly start: string;
  /** The place's offset from UTC, in minutes, as text. */
  readonly utcOffset: string;
  /** The identifiers of the surveys that the deployment joins. */
  readonly surveys: readonly string[];
  /** The names of those who set the camera up, separated by commas. */
  readonly setUpBy: string;
  /** The pause between shots in seconds, as typed. */
  readonly delay: string;
  /** The capture setting, as typed. */
  readonly capture: string;
  /** The camera's height in metres, as typed. */
  readonly height: string;
  /** The camera's tilt in degrees, as typed. */
  readonly tilt: string;
  /** The camera's heading in degrees, as typed. */
  readonly heading: string;
  /** The detection distance in metres, as typed. */
  readonly distance: string;
}

/**
 * Gives the form before the person types: nothing chosen, and the offset of her computer.
 *
 * @param offsetMinutes - The offset that the start field takes until she chooses another.
 * @returns The form's values, every text empty and no survey ticked.
 */
export function emptyForm(offsetMinutes: number): FormValues {
  return {
    camera: '',
    station: '',
    stationCode: '',
    locationName: '',
    latitude: '',
    longitude: '',
    start: '',
    utcOffset: String(offsetMinutes),
    surveys: [],
    setUpBy: '',
    delay: '',
    capture: '',
    height: '',
    tilt: '',
    heading: '',
    distance: '',
  };
}

/** The fields whose own check can fail before any call. */
export type FormField =
  | 'camera'
  | 'station'
  | 'stationCode'
  | 'locationName'
  | 'latitude'
  | 'longitude'
  | 'start'
  | 'surveys'
  | 'delay'
  | 'capture'
  | 'geometry';

/** The fields that failed their check, each with the kind of failure. */
export type FormProblems = Readonly<Partial<Record<FormField, FieldProblem>>>;

/** What is wrong with a field before any call. */
export type FieldProblem = 'missing' | 'not-a-number' | 'negative' | 'incomplete';

/**
 * Reads a number that a person typed, with a point or a comma as the decimal mark.
 *
 * @param text - The text of the field.
 * @returns The number, or undefined when the text is empty or no number.
 */
export function parseNumber(text: string): number | undefined {
  const trimmed = text.trim().replace(',', '.').replace('−', '-');
  if (trimmed === '') {
    return undefined;
  }
  const value = Number(trimmed);
  return Number.isFinite(value) ? value : undefined;
}

/** What the form gives once every field passes its own check. */
export interface ReadyForm {
  /** The deployment to send, without the warnings that the person confirms. */
  readonly deployment: Omit<NewDeployment, 'acknowledged_warnings'>;
  /** The typed position of a new station, whose range and distance the core judges (UC-13 E4). */
  readonly coordinates: Position | undefined;
}

/** The result of reading the form. */
export type FormReading =
  | { readonly kind: 'problems'; readonly problems: FormProblems }
  | ({ readonly kind: 'ready' } & ReadyForm);

const GEOMETRY_FIELDS = ['height', 'tilt', 'heading', 'distance'] as const;

/**
 * Reads the form: finds the fields that fail their own check, and otherwise builds what the core
 * takes. The core judges everything that depends on what it holds, such as the range of a
 * coordinate, the camera's state and the dates (UC-13 E1, E2, E4 and E5).
 *
 * @param values - The form as the person typed it.
 * @returns The problems, or the deployment to send.
 */
export function readForm(values: FormValues): FormReading {
  const newStation = values.station === NEW_STATION;
  const delay = parseNumber(values.delay);
  const geometry = readGeometry(values);
  const checks: readonly (readonly [FormField, FieldProblem | undefined])[] = [
    ['camera', values.camera === '' ? 'missing' : undefined],
    ['station', values.station === '' ? 'missing' : undefined],
    ['stationCode', newStation && values.stationCode.trim() === '' ? 'missing' : undefined],
    ['locationName', newStation && values.locationName.trim() === '' ? 'missing' : undefined],
    ['latitude', newStation ? coordinateProblem(values.latitude) : undefined],
    ['longitude', newStation ? coordinateProblem(values.longitude) : undefined],
    ['start', values.start === '' ? 'missing' : undefined],
    ['surveys', values.surveys.length === 0 ? 'missing' : undefined],
    ['delay', delayProblem(values.delay, delay)],
    ['capture', values.capture.trim() === '' ? 'missing' : undefined],
    ['geometry', geometry === 'problem' ? 'incomplete' : undefined],
  ];
  const problems: Partial<Record<FormField, FieldProblem>> = {};
  for (const [field, problem] of checks) {
    if (problem !== undefined) {
      problems[field] = problem;
    }
  }
  if (Object.keys(problems).length > 0 || delay === undefined || geometry === 'problem') {
    return { kind: 'problems', problems };
  }
  const offset = Number(values.utcOffset);
  const latitude = parseNumber(values.latitude);
  const longitude = parseNumber(values.longitude);
  const coordinates =
    latitude === undefined || longitude === undefined ? undefined : { latitude, longitude };
  return {
    kind: 'ready',
    coordinates: newStation ? coordinates : undefined,
    deployment: {
      camera: values.camera,
      station: newStation ? null : values.station,
      new_station:
        newStation && coordinates !== undefined
          ? {
              code: values.stationCode.trim(),
              location_name: values.locationName.trim(),
              coordinates,
            }
          : null,
      start: momentAtOffset(values.start, offset),
      utc_offset: offsetDuration(offset),
      surveys: [...new Set(values.surveys)],
      set_up_by: [...new Set(namesOf(values.setUpBy))],
      camera_settings: {
        camera_delay: secondsDuration(delay),
        capture_setting: values.capture.trim(),
      },
      detection_geometry: geometry === 'none' ? null : geometry,
    },
  };
}

function delayProblem(text: string, delay: number | undefined): FieldProblem | undefined {
  if (delay === undefined) {
    return text.trim() === '' ? 'missing' : 'not-a-number';
  }
  return delay < 0 ? 'negative' : undefined;
}

function coordinateProblem(text: string): FieldProblem | undefined {
  if (text.trim() === '') {
    return 'missing';
  }
  return parseNumber(text) === undefined ? 'not-a-number' : undefined;
}

// The four measures travel together or not at all, because the core keeps a deployment's
// geometry whole (FRQ3-3 of docs/design/field-register.md).
function readGeometry(values: FormValues): Schemas['DetectionGeometry'] | 'none' | 'problem' {
  const typed = GEOMETRY_FIELDS.map((field) => values[field].trim());
  if (typed.every((text) => text === '')) {
    return 'none';
  }
  const [height, tilt, heading, distance] = typed.map(parseNumber);
  if (
    height === undefined ||
    tilt === undefined ||
    heading === undefined ||
    distance === undefined ||
    height < 0 ||
    distance < 0
  ) {
    return 'problem';
  }
  return {
    height,
    tilt,
    heading,
    distance,
    angle_of_view_degrees: null,
    marked_area_square_metres: null,
  };
}

/**
 * Splits the names of those who set the camera up.
 *
 * @param text - The names separated by commas.
 * @returns The names, trimmed, without empty ones.
 */
export function namesOf(text: string): readonly string[] {
  return text
    .split(',')
    .map((name) => name.trim())
    .filter((name) => name !== '');
}

/**
 * Words a deployment as «ST16 CAM 212 2026-02-04 · RIV 212», for the lists that name one.
 *
 * @param code - The deployment's code, which can be absent in a summary.
 * @param camera - The camera's identifier on screen, or undefined when it is not known.
 * @returns The words.
 */
export function deploymentName(code: string | null, camera: string | undefined): string {
  return [code, camera]
    .filter((part) => part !== null && part !== undefined && part !== '')
    .join(' · ');
}

/** One line of a deployment's history. */
export interface HistoryRow {
  /** The visit's identifier. */
  readonly visit: string;
  /** The visit's action. */
  readonly action: VisitView['action'];
  /** The names of the cards that the visit put in or took out. */
  readonly cards: readonly string[];
  /** The identifier of the camera that the visit concerns. */
  readonly camera: string;
  /** Whether the team found the camera on, or null when the visit does not say. */
  readonly cameraOn: boolean | null;
  /** Whether the team found the camera's clock wrong, or null when the visit does not say. */
  readonly clockFoundWrong: boolean | null;
  /** The time the camera showed before the team corrected it, when the visit holds one. */
  readonly timeBeforeCorrection: string | null;
  /** The identifier of the camera that the team brought, when the visit holds one. */
  readonly cameraBrought: string | null;
  /** The answers kept as written, which only a coordinator may read (D-650). */
  readonly answers: VisitView['answers'];
  /** The moment of the visit. */
  readonly moment: string;
  /** Whether a person typed the visit by hand. */
  readonly byHand: boolean;
  /** Whether the visit's entry is gone from Epicollect (D-678). */
  readonly noLongerInEpicollect: boolean;
}

/**
 * Gives the visits of a deployment as history rows, in order of time.
 *
 * @param detail - The deployment.
 * @returns The rows, the placement first.
 */
export function historyRows(detail: DeploymentDetail): readonly HistoryRow[] {
  return detail.visits
    .map((visit): HistoryRow => ({
      visit: visit.visit,
      action: visit.action,
      cards: [...visit.cards_out, ...visit.cards_in],
      camera: visit.camera,
      cameraOn: visit.camera_on,
      clockFoundWrong: visit.clock_found_wrong,
      timeBeforeCorrection: visit.camera_time_before_correction,
      cameraBrought: visit.camera_brought,
      answers: visit.answers,
      moment: visit.moment,
      byHand: visit.added_by_hand,
      noLongerInEpicollect: visit.no_longer_in_epicollect,
    }))
    .toSorted((left, right) => left.moment.localeCompare(right.moment));
}
