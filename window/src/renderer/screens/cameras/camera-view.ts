/**
 * The rules of the cameras screen that need no core: which events a person may choose, which
 * dates the core allows, how the list counts and filters cameras, and how a pasted list becomes
 * rows (UC-12).
 *
 * Each rule is a plain function, so the unit tests check it without drawing the screen (C9 of
 * D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** A camera of the list, as list_cameras gives it. */
export type CameraSummary = Schemas['CameraSummary'];
/** One camera with its events and deployments, as get_camera gives it. */
export type CameraProfile = Schemas['CameraProfile'];
/** A state of a camera, such as Deployed. */
export type CameraState = Schemas['CameraState'];
/** A kind of event of a camera, such as «repaired». */
export type CameraEventKind = Schemas['CameraEventKind'];
/** One event of a camera's history. */
export type CameraEventView = Schemas['CameraEventView'];
/** One deployment of a camera, as get_camera lists it. */
export type DeploymentSummary = Schemas['DeploymentSummary'];
/** The dates that the core allows for a camera's next event. */
export type AllowedDates = Schemas['AllowedDates'];
/** A row of a list of cameras to register. */
export type CameraRow = Schemas['CameraRow'];
/** The list of recorded names that a name belongs to: makes, models or owners. */
export type CameraListKind = Schemas['CameraListKind'];

/** What the person may do on the screen; the core's one enforcement point decides (D-190). */
export const CameraAccess = {
  /** A coordinator, who registers, changes, deletes and restores cameras. */
  Coordinator: 'coordinator',
  /** Every other role, who sees the list and a camera's history read-only (D-635). */
  Reader: 'reader',
} as const;

/** One kind of access to the screen. */
export type CameraAccess = (typeof CameraAccess)[keyof typeof CameraAccess];

/** The states in the order of the Figma's legend: deployed first, retired last. */
export const STATE_ORDER: readonly CameraState[] = [
  'Deployed',
  'Registered',
  'Faulty',
  'Lost',
  'Retired',
];

/**
 * The events that a coordinator chooses in «Registrar un evento», in the order of frame
 * 694:95711. The registration and a correction never appear there: PACHA records them itself.
 */
export const CHOOSABLE_EVENTS: readonly CameraEventKind[] = [
  'retrieved and working',
  'retrieved and failed',
  'not found at a visit',
  'lost',
  'stolen',
  'repaired',
  'written off',
  'withdrawn from use',
  'fails a check before going out',
  'recovered',
  'recovered damaged',
];

/** The two retrievals, which the visits form of Manage deployments records (D-649, D-665). */
const RETRIEVALS: ReadonlySet<CameraEventKind> = new Set([
  'retrieved and working',
  'retrieved and failed',
]);

/** The events that end a deployment and ask for the last date the camera worked (D-395). */
const LOSSES: ReadonlySet<CameraEventKind> = new Set(['not found at a visit', 'lost', 'stolen']);

/**
 * Says whether an event belongs to the visits form instead of this screen.
 *
 * A retrieval also takes out a card and may bring another camera, so «Cámaras» records no
 * retrieval itself (UC-12 Update, D-665).
 *
 * @param kind - The event.
 * @returns True for the two retrievals.
 */
export function isRetrieval(kind: CameraEventKind): boolean {
  return RETRIEVALS.has(kind);
}

/**
 * Says whether an event asks for the last date the camera was verified working.
 *
 * @param kind - The event.
 * @returns True for not found at a visit, lost and stolen (UC-12 Update, D-395).
 */
export function needsLastVerifiedWorking(kind: CameraEventKind): boolean {
  return LOSSES.has(kind);
}

/**
 * Says whether an event asks for a reason, which only coordinators see (D-616, D-635).
 *
 * @param kind - The event.
 * @returns True for withdrawn from use.
 */
export function needsReason(kind: CameraEventKind): boolean {
  return kind === 'withdrawn from use';
}

/** Where a typed day stands against the dates that the core allows. */
export const DayCheck = {
  /** The day lies within the allowed dates. */
  Allowed: 'allowed',
  /** The field holds no complete day. */
  Missing: 'missing',
  /** The day falls before the earliest allowed date. */
  TooEarly: 'too-early',
  /** The day falls after the latest allowed date, today. */
  TooLate: 'too-late',
} as const;

/** One result of checkDay. */
export type DayCheck = (typeof DayCheck)[keyof typeof DayCheck];

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

/**
 * Places a day against a range of allowed days.
 *
 * Days of the form 2026-10-19 sort as text in the order of the calendar, so the comparison
 * needs no parsing (UC-12 E4, E10, D-622).
 *
 * @param day - The typed day, which may be empty.
 * @param earliest - The first allowed day.
 * @param latest - The last allowed day.
 * @returns Where the day stands.
 */
export function checkDay(day: string, earliest: string, latest: string): DayCheck {
  if (!ISO_DAY.test(day)) {
    return DayCheck.Missing;
  }
  if (day < earliest) {
    return DayCheck.TooEarly;
  }
  return day > latest ? DayCheck.TooLate : DayCheck.Allowed;
}

/**
 * Counts the cameras of each state.
 *
 * @param cameras - The cameras of the list.
 * @returns One count per state, zero for a state that no camera has.
 */
export function countByState(cameras: readonly CameraSummary[]): Record<CameraState, number> {
  const counts: Record<CameraState, number> = {
    Deployed: 0,
    Registered: 0,
    Faulty: 0,
    Lost: 0,
    Retired: 0,
  };
  for (const camera of cameras) {
    counts[camera.state] += 1;
  }
  return counts;
}

/** What narrows the list: a text, states and owners; an empty list keeps every camera. */
export interface CameraFilter {
  /** Text that the identifier, the make or the model must contain, in any case. */
  readonly text: string;
  /** The states to keep. */
  readonly states: readonly CameraState[];
  /** The owners to keep, which only a coordinator sees (D-616). */
  readonly owners: readonly string[];
}

/**
 * Narrows the list by the person's search and filters.
 *
 * The window filters the cameras it already holds, so a change of filter costs no call.
 *
 * @param cameras - The cameras of the list.
 * @param filter - The search and the filters.
 * @returns The cameras that pass, in the list's order.
 */
export function filterCameras(
  cameras: readonly CameraSummary[],
  filter: CameraFilter,
): readonly CameraSummary[] {
  const text = filter.text.trim().toLocaleLowerCase('es');
  return cameras.filter((camera) => {
    const words = [camera.identifier, camera.camera_make ?? '', camera.camera_model ?? '']
      .join(' ')
      .toLocaleLowerCase('es');
    return (
      (text === '' || words.includes(text)) &&
      (filter.states.length === 0 || filter.states.includes(camera.state)) &&
      (filter.owners.length === 0 || filter.owners.includes(camera.owner ?? ''))
    );
  });
}

/** The names that the cameras already carry, which the form offers first (D-615, D-623). */
export interface RecordedNames {
  /** The makes, in alphabetical order. */
  readonly makes: readonly string[];
  /** The models of each make, in alphabetical order. */
  readonly modelsOf: ReadonlyMap<string, readonly string[]>;
  /** The owners, in alphabetical order. */
  readonly owners: readonly string[];
}

function sortedNames(names: Iterable<string>): readonly string[] {
  return [...new Set(names)].sort((left, right) => left.localeCompare(right, 'es'));
}

/**
 * Gathers the makes, models and owners that the listed cameras carry.
 *
 * No operation lists the recorded names, so the form offers those of the cameras it already
 * holds; a new name goes through the check of E6 (UC-12 E6, D-623).
 *
 * @param cameras - The cameras of the list.
 * @returns The names, each list in alphabetical order.
 */
export function recordedNames(cameras: readonly CameraSummary[]): RecordedNames {
  const models = new Map<string, string[]>();
  for (const { camera_make: make, camera_model: model } of cameras) {
    if (make !== null && model !== null) {
      models.set(make, [...(models.get(make) ?? []), model]);
    }
  }
  return {
    makes: sortedNames(cameras.flatMap((camera) => camera.camera_make ?? [])),
    modelsOf: new Map([...models].map(([make, names]) => [make, sortedNames(names)])),
    owners: sortedNames(cameras.flatMap((camera) => camera.owner ?? [])),
  };
}

/**
 * Gives the camera's last event that stands: no correction, and undone by none (D-612, D-624).
 *
 * get_camera lists the events in the order that finds the last event, and marks each one that
 * stands, so the last marked event is the one that decides the camera's state. The order alone
 * cannot tell it: after an undo, an event recorded again on an earlier day sorts before the one
 * it replaced (UC-12 E4, D-622).
 *
 * @param events - The camera's events, in the order of its history.
 * @returns The event, or undefined while no event stands on this computer.
 */
export function lastStanding(events: readonly CameraEventView[]): CameraEventView | undefined {
  return events.findLast((event) => event.stands);
}

/**
 * Finds one of the camera's events by its identifier, such as the event that a correction undid
 * or the one that get_undo_preview names.
 *
 * @param events - The camera's events.
 * @param id - The event's identifier.
 * @returns The event, or undefined while its record has not reached this computer.
 */
export function eventWithId(
  events: readonly CameraEventView[],
  id: string | null,
): CameraEventView | undefined {
  return id === null ? undefined : events.find((event) => event.event === id);
}

/**
 * Gives the event that a refused undo names in its title: the last event that stands, unless it
 * is the registration, which no undo takes back (D-624).
 *
 * A refusal of E8 or E9 names no event, so the dialog takes it from the history.
 *
 * @param events - The camera's events, in the order of its history.
 * @returns The event, or undefined when only the registration stands.
 */
export function refusedUndoEvent(events: readonly CameraEventView[]): CameraEventView | undefined {
  const standing = lastStanding(events);
  return standing?.kind === 'registered' ? undefined : standing;
}

/**
 * Says whether an event other than the registration still stands, so an undo can name it.
 *
 * The registration starts the history and no undo takes it back (D-624).
 *
 * @param profile - The camera.
 * @returns True when the undo has an event to name.
 */
export function offersUndo(profile: CameraProfile): boolean {
  return profile.events.some((event) => event.stands && event.kind !== 'registered');
}

/** What the history panel offers on the camera's last event that stands. */
export interface UndoOffer {
  /** Whether «Deshacer el último evento» shows. */
  readonly undo: boolean;
  /** Whether «Cambiar el resultado del retiro» shows. */
  readonly resultChange: boolean;
}

/** The offer when no event but the registration stands. */
export const NO_UNDO: UndoOffer = { undo: false, resultChange: false };

/**
 * Gives the offer from what the core said of the last event that stands.
 *
 * Whether a change of result fits depends on the camera's later deployments, which the core
 * checks, so the panel asks get_undo_preview, or get_undo_refusal when E8 or E9 refuses the undo;
 * both say whether the change fits (UC-12 V8.1, D-626, D-636). A failed read keeps the undo,
 * whose dialog reads again and says why it fails, and drops the change of result.
 *
 * @param offersResultChange - What the core's answer says of the change, or undefined when the
 *     read failed.
 * @returns The offer.
 */
export function undoOfferOf(offersResultChange: boolean | undefined): UndoOffer {
  return { undo: true, resultChange: offersResultChange === true };
}

/**
 * Gives the day in this computer's time zone of a moment, such as a deployment's start.
 *
 * @param moment - The moment, such as «2026-05-15T10:00:00Z».
 * @returns Its day, such as «2026-05-15».
 */
export function localDayOf(moment: string): string {
  const date = new Date(moment);
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${String(date.getFullYear())}-${month}-${day}`;
}

/**
 * The state that each event leaves the camera in, as UC-12 Update lists the changes; a correction
 * returns the camera to a state that the history does not name.
 */
export const STATE_AFTER: Readonly<Record<CameraEventKind, CameraState | null>> = {
  registered: 'Registered',
  'retrieved and working': 'Registered',
  'retrieved and failed': 'Faulty',
  'not found at a visit': 'Lost',
  lost: 'Lost',
  stolen: 'Lost',
  'fails a check before going out': 'Faulty',
  repaired: 'Registered',
  'written off': 'Retired',
  'withdrawn from use': 'Retired',
  recovered: 'Registered',
  'recovered damaged': 'Faulty',
  correction: null,
};

/**
 * Gives the state that an event's row names after its arrow, such as Faulty for «Retiro con
 * falla → Dañada».
 *
 * The arrow names a change of state (UC-12 Update). The registration starts the history and
 * changes no state, and a correction does not say which state it returns to, so neither row
 * carries an arrow.
 *
 * @param kind - The event.
 * @returns The state after the event, or undefined when the row names none.
 */
export function stateShownAfter(kind: CameraEventKind): CameraState | undefined {
  return kind === 'registered' ? undefined : (STATE_AFTER[kind] ?? undefined);
}

/**
 * Gives the event that left the camera in its state: its last event that stands.
 *
 * An undo or a change of result adds a correction dated the day of the act, which leaves the
 * camera in a state that an older event made (D-624, D-626). Example: retrieved and failed on
 * 2 June, repaired on 10 June, and the repair undone on 16 June; the camera is Faulty since
 * 2 June, not since the day of the undo.
 *
 * @param profile - The camera.
 * @returns The event, or undefined while no event stands on this computer.
 */
export function stateEvent(profile: CameraProfile): CameraEventView | undefined {
  return lastStanding(profile.events);
}

/**
 * Gives the camera's open deployment, which a Deployed camera always has.
 *
 * @param profile - The camera.
 * @returns The deployment without an end, if any.
 */
export function currentDeployment(profile: CameraProfile): DeploymentSummary | undefined {
  return profile.deployments.find((deployment) => deployment.end === null);
}

/**
 * Gives the day since which the camera holds its state.
 *
 * No event makes a camera Deployed: saving its deployment does (UC-12 Update). A Deployed camera
 * therefore dates its state from its current deployment's start, as frame 693:94412 does, even
 * when a later registration (V9) or correction (V5) follows it. Every other state dates from the
 * event that led to it (`stateEvent`).
 *
 * @param profile - The camera.
 * @returns The day, such as «2026-05-15», or undefined while no event stands on this computer.
 */
export function stateDay(profile: CameraProfile): string | undefined {
  const current = currentDeployment(profile);
  if (profile.state === 'Deployed' && current !== undefined) {
    return localDayOf(current.start);
  }
  return stateEvent(profile)?.date;
}

/**
 * Lists the camera's deployments from the first to start to the last.
 *
 * @param profile - The camera.
 * @returns The deployments, oldest first.
 */
export function deploymentsByStart(profile: CameraProfile): readonly DeploymentSummary[] {
  return profile.deployments.toSorted(
    (left, right) => Date.parse(left.start) - Date.parse(right.start),
  );
}

/**
 * One row of the history's events: an event, or the start of a deployment. A correction's row
 * carries the event it undid, which the row names (frames 688:93313 and 691:93543).
 */
export type HistoryRow =
  | {
      readonly kind: 'event';
      readonly event: CameraEventView;
      readonly undone: CameraEventView | undefined;
    }
  | { readonly kind: 'deployment'; readonly deployment: DeploymentSummary };

// Says whether a deployment's start goes before an event. On the same day, an event comes first,
// as a registration or a repair comes before the camera's placement, unless the event ends a
// deployment that started and ended that day.
function startsBefore(deployment: DeploymentSummary, event: CameraEventView): boolean {
  const start = localDayOf(deployment.start);
  if (start !== event.date) {
    return start < event.date;
  }
  const endsThatDay = deployment.end !== null && localDayOf(deployment.end) === start;
  return endsThatDay && (isRetrieval(event.kind) || needsLastVerifiedWorking(event.kind));
}

/**
 * Lists the history's rows, newest first: each event, and the start of each deployment, as
 * frames 693:94412 and 691:94529 draw «Desplegada en …» among the events.
 *
 * The events keep the core's order, and each deployment's start goes in by its day. A
 * correction's row names the event it undid, as «Deshizo "Dada de baja" del 19 oct 2026».
 *
 * @param profile - The camera.
 * @returns The rows, the newest first.
 */
export function historyRows(profile: CameraProfile): readonly HistoryRow[] {
  const starts = deploymentsByStart(profile);
  const rows: HistoryRow[] = [];
  let next = 0;
  for (const event of profile.events) {
    let deployment = starts[next];
    while (deployment !== undefined && startsBefore(deployment, event)) {
      rows.push({ kind: 'deployment', deployment });
      next += 1;
      deployment = starts[next];
    }
    rows.push({ kind: 'event', event, undone: eventWithId(profile.events, event.corrected) });
  }
  for (const deployment of starts.slice(next)) {
    rows.push({ kind: 'deployment', deployment });
  }
  return rows.toReversed();
}

/**
 * Reads the rows that a coordinator pasted from a spreadsheet (UC-12 V3).
 *
 * Each line holds the identifier, then the make, the model and the owner, split by tabulators,
 * as a spreadsheet copies them, or by semicolons. An empty cell gives no value, and a line
 * without an identifier is no row.
 *
 * @param text - The pasted text.
 * @returns The rows, in the order of the lines.
 */
export function parseRows(text: string): readonly CameraRow[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.split(/\t|;/).map((cell) => cell.trim()))
    .filter(([identifier = '']) => identifier !== '')
    .map(([identifier = '', make = '', model = '', owner = '']) => ({
      identifier,
      camera_make: make === '' ? null : make,
      camera_model: model === '' ? null : model,
      owner: owner === '' ? null : owner,
    }));
}

/**
 * Lists the names of the rows that no camera carries yet, each once, for the check of E6.
 *
 * @param rows - The pasted rows.
 * @param recorded - The names the cameras already carry.
 * @returns Each new name with its list, in the order the rows give them.
 */
export function newNamesOf(
  rows: readonly CameraRow[],
  recorded: RecordedNames,
): readonly { readonly kind: CameraListKind; readonly name: string }[] {
  const known: Record<CameraListKind, ReadonlySet<string>> = {
    Make: new Set(recorded.makes),
    Model: new Set([...recorded.modelsOf.values()].flat()),
    Owner: new Set(recorded.owners),
  };
  const seen = new Set<string>();
  const names: { kind: CameraListKind; name: string }[] = [];
  const add = (kind: CameraListKind, name: string | null): void => {
    const key = `${kind}:${name ?? ''}`;
    if (name !== null && !known[kind].has(name) && !seen.has(key)) {
      seen.add(key);
      names.push({ kind, name });
    }
  };
  for (const row of rows) {
    add('Make', row.camera_make);
    add('Model', row.camera_model);
    add('Owner', row.owner);
  }
  return names;
}

/**
 * Replaces in each row the names that the coordinator swapped for recorded ones (UC-12 E6).
 *
 * @param rows - The pasted rows.
 * @param chosen - For each `kind:name` key, the name she chose.
 * @returns The rows with the chosen names.
 */
export function withChosenNames(
  rows: readonly CameraRow[],
  chosen: ReadonlyMap<string, string>,
): readonly CameraRow[] {
  const pick = (kind: CameraListKind, name: string | null): string | null =>
    name === null ? null : (chosen.get(`${kind}:${name}`) ?? name);
  return rows.map((row) => ({
    identifier: row.identifier,
    camera_make: pick('Make', row.camera_make),
    camera_model: pick('Model', row.camera_model),
    owner: pick('Owner', row.owner),
  }));
}
