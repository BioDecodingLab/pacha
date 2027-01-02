/**
 * The rules of the import that the screen applies before it calls the core: which meanings a
 * mapping needs, which deployments a confirmation holds, how her choices reach the core and how
 * the core's answers read.
 */

import type { components } from '../../../shared/api/schema.ts';
import { computerOffset, formatMomentAt } from '../deployments/deployment-view.ts';
import { ACTION_LABELS } from './texts.ts';

type Schemas = components['schemas'];

export type Meaning = Schemas['VisitAnswerKind'];
export type Match = Schemas['QuestionMatch'];
export type Changed = Schemas['ChangedQuestion'];
export type Doubt = Schemas['ImportDoubt'];
export type Built = Schemas['BuiltDeployment'];
export type Preview = Schemas['ImportPreview'];
export type Resolution = Schemas['DoubtResolution'];
export type Correction = Schemas['GroupingCorrection'];

// The core refuses a mapping without these three (FR7-4), so the screen asks for them first.
const NEEDED: readonly Meaning[] = ['Action', 'DateAndTime', 'Camera'];

// These doubts wait for a camera that she names, and the screen offers no choice of one yet,
// so their deployments stay out of the confirmation (UC-13 E14.1, row FRN-3 of
// docs/design/field-register.md, whose camera confirm_import takes).
const WAITS_FOR_CAMERA: ReadonlySet<Doubt['kind']> = new Set([
  'EntryWithoutCameraLabel',
  'SwapWithoutCameraBrought',
  'SameCameraAtTwoPlaces',
]);

// The core records these only with their fix. A missing retrieval needs an end, so a refusal
// of its fix would leave PACHA nothing to record (UC-13 E14.1, D-652).
const FIX_ONLY: ReadonlySet<Doubt['kind']> = new Set([
  'PlacementNotInRegister',
  'VisitWithoutDeployment',
  'MissingRetrieval',
]);

/** Her answer to one doubt. */
export interface Answer {
  readonly accepted: boolean;
  /**
   * The day of the retrieval that she gives for a missing one, such as «2025-07-02». It is
   * undefined while the last photo with a confirmed time ends the deployment.
   */
  readonly endDay?: string | undefined;
}

/**
 * Says whether a doubt lets her refuse its fix.
 *
 * @param doubt - The doubt.
 * @returns True unless the core records it only with its fix or not at all.
 */
export function canRefuse(doubt: Doubt): boolean {
  return !FIX_ONLY.has(doubt.kind) && !WAITS_FOR_CAMERA.has(doubt.kind);
}

/**
 * Says whether a doubt's visit has no deployment to join: its camera has none open that began
 * before the visit, so the core refuses the only fix (UC-13 V14.3, D-652).
 *
 * @param doubt - The doubt.
 * @returns True for a visit without a deployment whose fix names none.
 */
export function lacksDeployment(doubt: Doubt): boolean {
  return doubt.kind === 'VisitWithoutDeployment' && doubt.built_deployment === null;
}

/**
 * Says whether PACHA can record a doubt at all.
 *
 * @param doubt - The doubt.
 * @returns False for a doubt that waits for a camera she names, or whose visit has no
 *     deployment to join.
 */
export function canResolve(doubt: Doubt): boolean {
  return !WAITS_FOR_CAMERA.has(doubt.kind) && !lacksDeployment(doubt);
}

/**
 * Says whether the last photo of a deployment can end it, instead of a date she gives.
 *
 * A deployment that this import plans holds no medium yet, so only her date ends it.
 *
 * @param doubt - The doubt.
 * @param endable - The deployments that a photo can end: recorded ones, or those of them
 *     that hold media.
 * @returns True for a missing retrieval of such a deployment.
 */
export function endsAtLastPhoto(doubt: Doubt, endable: ReadonlySet<string>): boolean {
  return doubt.kind === 'MissingRetrieval' && endable.has(doubt.built_deployment ?? '');
}

/**
 * Gives the needed meanings that no match fills.
 *
 * @param matches - The matches she would save.
 * @returns The meanings still missing, in their order.
 */
export function missingMeanings(matches: readonly Match[]): readonly Meaning[] {
  const filled = new Set(matches.map((match) => match.meaning));
  return NEEDED.filter((meaning) => !filled.has(meaning));
}

/**
 * Says whether a title that leaves the mapping carried a needed datum.
 *
 * One such title is enough, because two questions may fill one datum, such as the date beside
 * the time (UC-13 E8). The other question hides the loss from `missingMeanings`.
 *
 * @param matches - The matches that are still current.
 * @param gone - The titles that leave the mapping.
 * @returns True when she has to match a needed question again.
 */
export function losesNeededTitle(matches: readonly Match[], gone: ReadonlySet<string>): boolean {
  return matches.some((match) => gone.has(match.question) && NEEDED.includes(match.meaning));
}

/**
 * Checks that the matches this computer remembers are still the saved mapping.
 *
 * A remembered question that the core calls new, or a missing one that this computer never
 * saved, shows that another computer saved a different mapping since.
 *
 * @param remembered - The matches this computer saved last.
 * @param changed - The questions that differ from the saved mapping.
 * @returns The remembered matches, or none when they are stale.
 */
export function currentMatches(
  remembered: readonly Match[],
  changed: readonly Changed[],
): readonly Match[] {
  const titles = new Set(remembered.map((match) => match.question));
  const stale = changed.some(({ change, question }) =>
    change === 'Missing' ? !titles.has(question) : titles.has(question),
  );
  return stale ? [] : remembered;
}

// The number that starts an export's column title, such as «14_», is its position in the form,
// which the core compares to tell a renamed question (QFR4-7).
const positionOf = (title: string): string | undefined => /^\d+_/.exec(title)?.[0];

/**
 * Says whether the titles of a file's questions are numbered from 1 with no gap.
 *
 * A file lists only the questions that differ from the saved mapping, so a matched question
 * leaves a gap in the numbers that the export writes before each title.
 *
 * @param titles - The titles, in any order.
 * @returns True when the numbers run 1, 2, 3 and so on.
 */
export function numberedFromOne(titles: readonly string[]): boolean {
  return titles
    .map((title) => Number.parseInt(positionOf(title) ?? '', 10))
    .sort((one, other) => one - other)
    .every((position, index) => position === index + 1);
}

/**
 * Gives the remembered titles that the form no longer asks, so they leave the mapping.
 *
 * The core reports a renamed question by its new title only. With the whole form, every
 * remembered title that it lacks is gone. A file shows only what differs, so there the old
 * title is the one at the renamed question's position.
 *
 * @param known - The matches that are still current.
 * @param changed - The questions that differ from the saved mapping.
 * @param form - Every title of the form, or null when only a file is read.
 * @returns The titles that are gone.
 */
export function goneTitles(
  known: readonly Match[],
  changed: readonly Changed[],
  form: readonly string[] | null,
): ReadonlySet<string> {
  const titles = (change: Changed['change']): string[] =>
    changed.filter((c) => c.change === change).map((c) => c.question);
  const renamed = new Set(titles('Renamed').flatMap((title) => positionOf(title) ?? []));
  const lost = known
    .map((match) => match.question)
    .filter((title) =>
      form === null ? renamed.has(positionOf(title) ?? '') : !form.includes(title),
    );
  return new Set([...titles('Missing'), ...lost]);
}

/**
 * Builds the mapping to save, which replaces the earlier one whole (D-650).
 *
 * @param kept - The current matches of the questions that the screen does not show.
 * @param shown - The questions that the screen shows.
 * @param chosen - Her choice for each shown question.
 * @param changed - The questions that differ, whose missing ones leave the mapping.
 * @returns The matches, one per matched question.
 */
export function matchesToSave(
  kept: readonly Match[],
  shown: readonly string[],
  chosen: ReadonlyMap<string, Meaning>,
  changed: readonly Changed[],
): Match[] {
  const gone = new Set(changed.filter((c) => c.change === 'Missing').map((c) => c.question));
  const hidden = kept.filter((m) => !shown.includes(m.question) && !gone.has(m.question));
  const picked = shown.flatMap((question) => {
    const meaning = chosen.get(question);
    return meaning === undefined ? [] : [{ question, meaning }];
  });
  return [...hidden, ...picked];
}

/**
 * Says whether a confirmation may hold a deployment: it has no doubt, or she answered each.
 *
 * @param doubts - The deployment's doubts.
 * @param answers - Her answers by doubt.
 * @param endable - The deployments whose last photo can end them.
 * @returns True when the core would record it.
 */
export function confirmable(
  doubts: readonly Doubt[],
  answers: ReadonlyMap<string, Answer>,
  endable: ReadonlySet<string>,
): boolean {
  return doubts.every((doubt) => {
    const answer = answers.get(doubt.doubt);
    if (!canResolve(doubt) || answer === undefined) {
      return false;
    }
    // A missing retrieval ends on her date, unless its last photo can end it.
    if (doubt.kind === 'MissingRetrieval' && answer.endDay === undefined) {
      return endsAtLastPhoto(doubt, endable);
    }
    return answer.endDay !== '';
  });
}

/**
 * Writes her answers as the core takes them, for the confirmed deployments only.
 *
 * @param doubts - The doubts of the confirmed deployments.
 * @param answers - Her answers by doubt.
 * @param offset - The offset of the import's time zone, as «-05:00».
 * @returns One resolution per answered doubt.
 */
export function resolutionsOf(
  doubts: readonly Doubt[],
  answers: ReadonlyMap<string, Answer>,
  offset: string,
): Resolution[] {
  return doubts.flatMap((doubt) => {
    const answer = answers.get(doubt.doubt);
    if (answer === undefined) {
      return [];
    }
    // The day she gives ends the deployment at the start of that day in the register's zone.
    const end =
      answer.accepted && answer.endDay !== undefined && answer.endDay !== ''
        ? `${answer.endDay}T00:00:00${offset}`
        : null;
    return [{ doubt: doubt.doubt, accepted_fix: answer.accepted, camera: null, end_date: end }];
  });
}

/**
 * Names the choice of hers that can make the core stop on a fault, which gives no reason.
 *
 * The core moves no recorded deployment to another camera. It ends a deployment at its last
 * photo only where a photo of it has a confirmed time (UC-13 E14.1).
 *
 * @param confirmation - What the confirmation carried.
 * @param deployments - The confirmed deployments.
 * @param recorded - The deployments that the register already holds.
 * @returns «camera», «photo», or undefined when neither choice is in the confirmation.
 */
export function faultCause(
  confirmation: Schemas['ImportConfirmation'],
  deployments: readonly Built[],
  recorded: ReadonlySet<string>,
): 'camera' | 'photo' | undefined {
  const moved = deployments.some(
    (built) =>
      recorded.has(built.built_deployment) &&
      confirmation.grouping_corrections.some(
        (one) => one.kind === 'Camera' && one.typed_label === built.camera_label,
      ),
  );
  if (moved) {
    return 'camera';
  }
  const atLastPhoto = deployments
    .flatMap((built) => built.doubts)
    .some(
      (doubt) =>
        doubt.kind === 'MissingRetrieval' &&
        confirmation.doubt_resolutions.some(
          (one) => one.doubt === doubt.doubt && one.end_date === null,
        ),
    );
  return atLastPhoto ? 'photo' : undefined;
}

/** The value of a grouping's choice that keeps its name as a new camera or station. */
export const KEEP_NEW = 'new';

/** A listed camera or station that a written name may join. */
export interface Listed {
  readonly id: string;
  readonly name: string;
}

/** One group of spellings that the preview reads as one camera or station, which she may move. */
export interface Grouped {
  readonly kind: 'Camera' | 'Station';
  readonly key: string;
  readonly spellings: readonly string[];
  /**
   * The names that its correction sends: a camera as the register reads it (D-620), or the
   * station names typed where a new deployment starts without a far-station doubt.
   */
  readonly labels: readonly string[];
  /** The listed camera or station that the preview joins, or undefined for a new one. */
  readonly joined: string | undefined;
  /** The deleted camera whose identifier one spelling or label is, which PACHA offers to restore. */
  readonly restorable: string | undefined;
  readonly options: readonly Listed[];
  /** Whether she may record the spellings as new, apart from the listed one. */
  readonly mayBeNew: boolean;
}

function grouped(
  kind: Grouped['kind'],
  spellings: readonly string[],
  joined: string | null,
  listed: readonly Listed[],
  deleted: readonly Listed[],
  labels: readonly string[] = spellings,
): Grouped[] {
  // An entry without a label names no camera, and the core would record its empty text as a
  // spelling, which every later entry without a label would then join.
  const written = spellings.filter((spelling) => spelling.trim() !== '');
  if (written.length === 0) {
    return [];
  }
  const found = listed.find((one) => one.id === joined);
  // The register may list the camera as the team typed it or as it reads the label (D-620).
  const names = [...written, ...labels];
  const options =
    joined === null || found !== undefined
      ? listed
      : [...listed, { id: joined, name: written.join(', ') }];
  return [
    {
      kind,
      // Two groupings may share a spelling, so the station or camera tells them apart.
      key: `${kind}:${joined ?? KEEP_NEW}:${written.join()}`,
      spellings: written,
      labels,
      joined: joined ?? undefined,
      restorable: joined === null ? deleted.find((one) => names.includes(one.name))?.id : undefined,
      options,
      // A second camera with the identifier of a listed one would make the two indistinct.
      mayBeNew: found === undefined || !names.includes(found.name),
    },
  ];
}

/**
 * Gives the groupings of the preview that she may correct (UC-13 V9.3, D-647, D-789).
 *
 * A station grouping offers a choice only where it names a station typed where a new deployment
 * starts without a far-station doubt, since the import reads a deployment's station from its
 * first visit alone and the doubt has its own choice.
 *
 * @param preview - The preview.
 * @param cameras - The cameras of the register.
 * @param stations - The stations of the register.
 * @param deleted - The deleted cameras that she may restore.
 * @returns The groupings, cameras first.
 */
export function groupingsOf(
  preview: Preview,
  cameras: readonly Listed[],
  stations: readonly Listed[],
  deleted: readonly Listed[],
): readonly Grouped[] {
  return [
    ...preview.cameras.flatMap((one) =>
      grouped('Camera', one.spellings, one.camera, cameras, deleted, one.labels),
    ),
    ...preview.stations.flatMap((one) =>
      one.labels.length > 0
        ? grouped('Station', one.spellings, one.station, stations, [], one.labels)
        : [],
    ),
  ];
}

/**
 * Gives the value of a grouping's choice: hers, else PACHA's proposal (D-789).
 *
 * @param grouping - The grouping.
 * @param chosen - Her choices by grouping.
 * @returns A listed identifier, or `KEEP_NEW`.
 */
export function choiceOf(grouping: Grouped, chosen: ReadonlyMap<string, string>): string {
  return chosen.get(grouping.key) ?? grouping.restorable ?? grouping.joined ?? KEEP_NEW;
}

// Each grouping that shares a name with this one, or with one that does, and this one itself.
function sharing(grouping: Grouped, groupings: readonly Grouped[]): readonly Grouped[] {
  const found = [grouping];
  // The loop also visits the groupings that it appends.
  for (const one of found) {
    found.push(
      ...groupings.filter(
        (other) =>
          !found.includes(other) &&
          other.kind === one.kind &&
          other.labels.some((label) => one.labels.includes(label)),
      ),
    );
  }
  return found;
}

/**
 * Gives her choices once she has chosen a value for one grouping.
 *
 * Groupings that share a name take one choice, because the core applies a correction to every
 * deployment typed with that name, so a grouping that kept its own value would move unseen.
 * Going back to PACHA's proposal for one returns each of them to its own (UC-13 V9.3).
 *
 * @param groupings - The groupings that she can correct.
 * @param chosen - Her choices by grouping until now.
 * @param grouping - The grouping whose value she chose.
 * @param value - A listed identifier, or `KEEP_NEW`.
 * @returns Her choices by grouping.
 */
export function withChoice(
  groupings: readonly Grouped[],
  chosen: ReadonlyMap<string, string>,
  grouping: Grouped,
  value: string,
): ReadonlyMap<string, string> {
  const next = new Map(chosen);
  const proposed = value === choiceOf(grouping, new Map());
  for (const one of sharing(grouping, groupings)) {
    if (proposed) {
      next.delete(one.key);
    } else {
      next.set(one.key, value);
    }
  }
  return next;
}

/**
 * Writes her corrections of the groupings: one per camera label or station name, since the
 * core matches by these.
 *
 * A grouping that stays as the preview shows it needs no correction. Of the cameras, only a
 * label that a confirmed deployment carries leaves, since the core restores each deleted
 * camera that a correction names, and nothing may change for a deployment she leaves out (D-363,
 * D-789). Every correction of a station leaves, since alone it records nothing, and a move within
 * 30 m keeps the station of a deployment that she may leave out (UC-13 V9.3, E14.1).
 *
 * @param groupings - The groupings that she could correct.
 * @param chosen - Her choices by grouping.
 * @param confirmed - The deployments that the confirmation holds.
 * @returns The corrections that the confirmation carries.
 */
export function correctionsOf(
  groupings: readonly Grouped[],
  chosen: ReadonlyMap<string, string>,
  confirmed: readonly Built[],
): Correction[] {
  const cameras = new Set(confirmed.map((built) => built.camera_label));
  return groupings.flatMap((grouping) => {
    const value = choiceOf(grouping, chosen);
    if (value === (grouping.joined ?? KEEP_NEW)) {
      return [];
    }
    const listed = value === KEEP_NEW ? null : value;
    const used =
      grouping.kind === 'Station'
        ? grouping.labels
        : grouping.labels.filter((label) => cameras.has(label));
    return used.map((label) => ({
      kind: grouping.kind,
      typed_label: label,
      confirmed_as_new: listed === null,
      camera: grouping.kind === 'Camera' ? listed : null,
      station: grouping.kind === 'Station' ? listed : null,
      memory_card: null,
      restore_deleted_camera: value === grouping.restorable,
    }));
  });
}

// The start of a moment as the core writes it, which tells a time from the other answers.
const MOMENT = /^\d{4}-\d\d-\d\dT/;

/**
 * Words one answer as the screen shows it, in Spanish and in the import's time zone (UC-13 V14).
 *
 * @param answer - The answer as the core writes it.
 * @param offset - The offset of the import's zone, in minutes.
 * @returns The words, such as «Sí», «Retiro» or «7 may 2025, 11:53».
 */
export function answerLabel(answer: string, offset: number): string {
  if (answer === 'yes' || answer === 'no') {
    return answer === 'yes' ? 'Sí' : 'No';
  }
  if (MOMENT.test(answer)) {
    return formatMomentAt(answer, offset);
  }
  return Object.entries(ACTION_LABELS).find(([action]) => action === answer)?.[1] ?? answer;
}

/**
 * Counts with its noun, in the singular for one.
 *
 * @param count - How many.
 * @param one - The noun in the singular.
 * @param many - The noun in the plural.
 * @returns Such as «1 despliegue» or «164 despliegues».
 */
export function counted(count: number, one: string, many: string): string {
  return `${String(count)} ${count === 1 ? one : many}`;
}

const MONTHS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

/**
 * Words the day of a moment or a date as the Figma does, such as «19 oct 2026».
 *
 * The day is read from the text, so it stays the day of the moment's own offset.
 *
 * @param iso - A date or a moment in ISO 8601.
 * @returns The day in Spanish.
 */
export function dayLabel(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split('-');
  return `${String(Number(day))} ${MONTHS[Number(month) - 1] ?? ''} ${year ?? ''}`;
}

/**
 * Words a stored moment in this computer's zone, for one that no deployment places.
 *
 * The core writes stored moments in UTC, so the text's own day and hour are not the person's.
 *
 * @param iso - A moment in ISO 8601.
 * @returns The day and the time, such as «19 oct 2026, 09:12».
 */
export function momentHere(iso: string): string {
  return formatMomentAt(iso, computerOffset(new Date(iso)));
}

/**
 * Words the day of a stored moment at the offset of its place.
 *
 * @param iso - A moment in ISO 8601.
 * @param offset - The offset of the place, in minutes.
 * @returns The day, such as «19 oct 2026».
 */
export function dayAt(iso: string, offset: number): string {
  return dayLabel(localDay(iso, offset));
}

/**
 * Gives the day of a stored moment at the offset of its place, as the core takes a day.
 *
 * @param iso - A moment in ISO 8601.
 * @param offset - The offset of the place, in minutes.
 * @returns The day, such as «2026-10-19».
 */
export function localDay(iso: string, offset: number): string {
  return new Date(Date.parse(iso) + offset * 60_000).toISOString().slice(0, 10);
}

/**
 * Writes an offset as a moment's suffix, to place the day she gives in the register's zone.
 *
 * @param minutes - The offset in minutes east of UTC.
 * @returns The suffix, such as «-05:00».
 */
export function offsetSuffix(minutes: number): string {
  const size = Math.abs(minutes);
  const two = (value: number): string => String(value).padStart(2, '0');
  return `${minutes < 0 ? '-' : '+'}${two(Math.floor(size / 60))}:${two(size % 60)}`;
}
