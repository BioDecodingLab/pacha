/**
 * The rules of the import screen that need no React: what the screen asks the core, how many
 * files an import copies, and what still stops the coordinator from importing.
 *
 * Before the first reading, the screen asks the core which station the folder's name stands for,
 * and it asks the coordinator for the station when the name matches none (UC-14 main.1).
 *
 * The screen reads the card twice or more before it copies anything: once with what she gave
 * at step 1, then again each time she changes the grouping interval, picks another visit or
 * corrects the clock, because the core alone counts the sequences and the period (UC-14 main.2,
 * E4.4). The confirmation repeats the last request she saw and names the visit she confirmed or
 * chose, so the import makes what the preview showed (UC-14 main.3).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { SelectOption } from '../../components/SelectField.tsx';
import { CallOutcome, type OperationPath, type OperationResult } from '../../api/local-api.ts';
import { pageLocale } from '../../language.ts';
import { isoDuration } from './format.ts';

type Schemas = components['schemas'];

/** The grouping interval that PACHA proposes unless the coordinator changes it (D-260). */
export const DEFAULT_INTERVAL_SECONDS = 30;

/** What the coordinator has chosen so far on the screen. */
export interface ImportChoices {
  /** The card's folder, such as `E:\DCIM\ST03_R1`. */
  readonly folder: string;
  /** Whether the files are time-lapse photos, each a sequence of its own (UC-14 V4, D-680). */
  readonly timeLapse: boolean;
  /**
   * The station of the card's folder, which the core found or she picked, so a preview reads
   * the visits at that station (UC-14 main.1, main.2). It is undefined until PACHA knows it.
   */
  readonly folderStation: string | undefined;
  /** The grouping interval in seconds, more than 0. */
  readonly intervalSeconds: number;
  /** The visit she chose in place of the one PACHA found, if any (UC-14 main.3). */
  readonly visit: Schemas['CardVisit'] | undefined;
  /** Whether she placed the files outside the period in this deployment (UC-14 E2.2). */
  readonly outsideHere: boolean;
  /** The other deployment where she placed the files outside the period, if she did (E2.2). */
  readonly outsideDeployment: string | undefined;
  /** The real time of each control photo, or null where she says none is known (UC-14 E4.2). */
  readonly controlPhotoTimes: ReadonlyMap<string, string | null>;
  /** Whether the card was read again with the control photos' times (UC-14 E4.4). */
  readonly clockCorrected: boolean;
  /** Her answer on the files without a readable time, until she gives none (UC-14 E5.2). */
  readonly withoutTime: Schemas['FilesWithoutTimeChoice'] | undefined;
  /** The deployment where she placed the files of another camera, if she placed them (E7.2). */
  readonly otherCameraDeployment: string | undefined;
  /** Whether she left out the files already recorded under another deployment (UC-14 E11.2). */
  readonly otherDeploymentLeftOut: boolean;
  /** Her answers on arrival photos, one per visit she answered (UC-14 E19.2). */
  readonly arrivalAnswers: readonly Schemas['ArrivalPhotoAnswer'][];
}

/**
 * The files of the card that PACHA sets apart at step 2, the question on an arrival photo and the
 * files that a card given again copies.
 *
 * Each list comes from its own operation, because the preview only counts the files outside the
 * period (UC-14 E5.1, E7.1, E10.1, E11.1, E19.1).
 */
export interface CardLists {
  /** The files that carry no readable time (UC-14 E5.1). */
  readonly withoutTime: readonly Schemas['FileView'][];
  /** The files whose serial number names another camera (UC-14 E7.1). */
  readonly otherCamera: readonly Schemas['FileView'][];
  /** The names that two or more files of the card share (UC-14 E10.1). */
  readonly sameName: readonly Schemas['SameNameFiles'][];
  /**
   * The files that PACHA already holds, each with its deployment, the taking one included; only
   * the files of another deployment are set apart (UC-14 E11.1).
   */
  readonly otherDeployment: readonly Schemas['FileInOtherDeployment'][];
  /** The arrival photo that PACHA asks about, if one lies beyond the tolerance (UC-14 E19.1). */
  readonly arrival: Schemas['ArrivalPhotoQuestion'] | undefined;
  /**
   * The files whose earlier copy failed or is missing, on a card given again (UC-14 V1.1). It is
   * undefined while the screen has not asked, since an empty list says that nothing is left.
   */
  readonly toCopyAgain: readonly Schemas['FileToCopy'][] | undefined;
}

/** A card that PACHA set nothing apart from and asks nothing about. */
export const NO_LISTS: CardLists = {
  withoutTime: [],
  otherCamera: [],
  sameName: [],
  otherDeployment: [],
  arrival: undefined,
  toCopyAgain: undefined,
};

/**
 * Says whether an earlier import recorded part of this card under the deployment that takes it
 * (UC-14 V1).
 *
 * The preview counts a file as already imported also when another deployment holds it, which is
 * no earlier import of this card (E11), so the screen reads the deployment of each file.
 *
 * @param recorded - The card's files that PACHA already holds, each with its deployment.
 * @param deployment - The deployment that takes the card.
 * @returns Whether the card is given again.
 */
export function givenAgain(
  recorded: readonly Schemas['FileInOtherDeployment'][],
  deployment: string,
): boolean {
  return recorded.some((file) => file.deployment === deployment);
}

/**
 * Says whether the import that just ended was a repeated one (UC-14 V1.3).
 *
 * The core counts replaced and added files only when an earlier import recorded a file of the
 * card, so both stay 0 for a first import.
 *
 * @param result - What get_card_import_result gave.
 * @returns Whether the import replaced or added a file of an earlier import.
 */
export function isRepeatedImport(result: Schemas['CardImportResult']): boolean {
  return result.replaced_files + result.added_files > 0;
}

/** What the screen read on a card and what the coordinator chose, which settles the counts. */
export interface ReadCardAnswers {
  /** What the core read. */
  readonly preview: Schemas['CardImportPreview'];
  /** What the coordinator chose. */
  readonly choices: ImportChoices;
  /** The files that PACHA set apart. */
  readonly lists: CardLists;
}

/**
 * Counts the files that the import copies, which the confirmation names (UC-14 main.3 and V1.1).
 *
 * A card given again copies only the files that list_files_to_copy_again names, because PACHA
 * already holds the others. The count leaves out the files that she leaves out: those without a
 * readable time (E5.2) and those under another deployment (E11.2). The arbiter decided this rule on
 * 25 December 2026, reopenable (D-1114).
 *
 * @param answers - The preview, her choices and the files set apart.
 * @returns The count, 0 when no file is left to copy (UC-14 V2).
 */
export function filesToCopy({ preview, choices, lists }: ReadCardAnswers): number {
  const { deployment } = takingVisit(choices, preview);
  const withoutTime = choices.withoutTime === 'LeaveOut' ? lists.withoutTime : [];
  const elsewhere = choices.otherDeploymentLeftOut
    ? filesInOtherDeployment(lists.otherDeployment, deployment).map(({ file }) => file)
    : [];
  const leftOut = new Set([...withoutTime, ...elsewhere].map(({ file }) => file));
  // The screen reads the list for every card given again, so the fallback to an empty list only
  // satisfies the type.
  return givenAgain(lists.otherDeployment, deployment)
    ? (lists.toCopyAgain ?? []).filter(({ file }) => !leftOut.has(file.file)).length
    : preview.file_count - leftOut.size;
}

/** What a repeated import copied, which its result names (UC-14 V1.3). */
export interface CopiedAgain {
  /** The files that it copied again in place of an earlier copy that failed. */
  readonly replaced: number;
  /** The new files that it recorded, without those whose copy failed its check. */
  readonly added: number;
}

/**
 * Counts the files that a repeated import copied, which its result names (UC-14 V1.3).
 *
 * A first import copied every file that the card's record holds as verified, so its result keeps
 * the core's `media_copied`. A repeated import counts the files that it added and replaced,
 * because an earlier import copied the others. The core counts in `added_files` also a new file
 * whose copy failed its check, so the count leaves that file out (UC-14 main.4). Both counts of
 * the core are 0 on a first import. They are also 0 on a repeated import that records no new file
 * and whose copies all fail; the card then holds more media than this import set out to copy. The
 * arbiter decided this rule on 25 December 2026, reopenable (D-1114).
 *
 * @param result - What get_card_import_result gave.
 * @param answers - The preview, her choices and the files set apart, as the import confirmed them.
 * @returns The counts of a repeated import, or undefined for a first import.
 */
export function copiedAgain(
  result: Schemas['CardImportResult'],
  answers: ReadCardAnswers,
): CopiedAgain | undefined {
  const { deployment } = takingVisit(answers.choices, answers.preview);
  const repeated =
    isRepeatedImport(result) ||
    (givenAgain(answers.lists.otherDeployment, deployment) &&
      result.media_recorded > filesToCopy(answers));
  if (!repeated) {
    return undefined;
  }
  // Another computer's unverified file can reach this one before the import starts, and
  // `added_files` does not count it, so the difference stops at 0 (UC-14 E16).
  const added = Math.max(0, result.added_files - unverifiedNewFiles(result, answers));
  return { replaced: result.replaced_files, added };
}

// Counts the unverified files that no earlier import of this card had recorded. A card given again
// names them in its list of files to copy. On a card that the screen read as new, the screen cannot
// tell them from another computer's unverified files, so it counts every unverified file, and the
// result may then count too few (UC-14 E16).
function unverifiedNewFiles(
  result: Schemas['CardImportResult'],
  { choices, preview, lists }: ReadCardAnswers,
): number {
  const again = givenAgain(lists.otherDeployment, takingVisit(choices, preview).deployment);
  const neverCopied = new Set(
    (lists.toCopyAgain ?? [])
      .filter(({ problem }) => problem === 'NeverCopied')
      .map(({ file }) => file.file),
  );
  return result.unverified_files.filter(({ file }) => !again || neverCopied.has(file)).length;
}

/**
 * Gives the choices of a card just given at step 1.
 *
 * @param folder - The card's folder.
 * @param timeLapse - Whether the files are time-lapse photos.
 * @returns The choices, with the default interval and nothing else decided.
 */
export function firstChoices(folder: string, timeLapse: boolean): ImportChoices {
  return {
    folder: folder.trim(),
    timeLapse,
    folderStation: undefined,
    intervalSeconds: DEFAULT_INTERVAL_SECONDS,
    visit: undefined,
    outsideHere: false,
    outsideDeployment: undefined,
    controlPhotoTimes: new Map(),
    clockCorrected: false,
    withoutTime: undefined,
    otherCameraDeployment: undefined,
    otherDeploymentLeftOut: false,
    arrivalAnswers: [],
  };
}

/**
 * Gives the stations that a card folder may come from, one option per station.
 *
 * A station holds several deployments, so list_deployments may name it several times. The
 * options follow the station's code, its numbers compared as numbers, so ST9 precedes ST10
 * (UC-14 main.1, D-1114).
 *
 * @param deployments - Every deployment that no coordinator deleted.
 * @returns The options, each with the station's code and, when its place gives one, its
 *   location name.
 */
export function stationOptions(
  deployments: readonly Schemas['DeploymentSummary'][],
): readonly SelectOption<string>[] {
  const places = new Map<string, Schemas['StationPlace']>();
  for (const { station, place } of deployments) {
    // The list gives a coordinator the place of every station (D-354), so the check for a
    // missing place only satisfies the type and hides no station from her.
    if (place !== null) {
      places.set(station, place);
    }
  }
  const byCode = new Intl.Collator(pageLocale('es'), { numeric: true });
  return [...places]
    .sort(([, one], [, other]) => byCode.compare(one.code, other.code))
    .map(([station, place]) => ({
      value: station,
      label: place.location_name === null ? place.code : `${place.code} · ${place.location_name}`,
    }));
}

/**
 * Gives the visit that takes the card: the one she chose, else the one PACHA found.
 *
 * A reading with a chosen deployment still answers that deployment's first visit, so the screen
 * keeps her choice itself; otherwise a later visit of the same deployment would be lost.
 *
 * @param choices - What the coordinator chose.
 * @param preview - What the core read on the card.
 * @returns The visit that the import and its result name.
 */
export function takingVisit(
  choices: ImportChoices,
  preview: Schemas['CardImportPreview'],
): Schemas['CardVisit'] {
  return choices.visit ?? preview.visit;
}

/**
 * Gives every visit that may have taken the card out, the one PACHA found first.
 *
 * @param preview - What the core read on the card.
 * @returns The visit PACHA found, then the other candidates (UC-14 main.3).
 */
export function cardVisits(preview: Schemas['CardImportPreview']): readonly Schemas['CardVisit'][] {
  return [preview.visit, ...preview.other_visit_candidates];
}

/**
 * Gives the choices for another deployment, without the answers that the old one received.
 *
 * Three answers depend on the deployment that takes the card: the files outside its period, the
 * files of a camera other than its own, and the files already under another deployment. Another
 * deployment therefore takes back all three, and step 2 asks them again (UC-14 E2, E7, E11). Both
 * a visit of another deployment and «Elegir otro despliegue» (E17.2) go through this function, so
 * the two keep one list of answers.
 *
 * @param choices - What the coordinator chose.
 * @param visit - The visit of the other deployment, or undefined for the visit that PACHA finds.
 * @returns The choices with the visit and without the three answers.
 */
export function forAnotherDeployment(
  choices: ImportChoices,
  visit: Schemas['CardVisit'] | undefined,
): ImportChoices {
  return {
    ...choices,
    visit,
    outsideHere: false,
    outsideDeployment: undefined,
    otherCameraDeployment: undefined,
    otherDeploymentLeftOut: false,
  };
}

/**
 * Takes another visit for the card.
 *
 * A visit of the same deployment keeps her answers; a visit of another deployment takes them back
 * through forAnotherDeployment.
 *
 * @param choices - What the coordinator chose.
 * @param preview - What the core read on the card.
 * @param visit - The visit she chose.
 * @returns The choices with the visit.
 */
export function chooseVisit(
  choices: ImportChoices,
  preview: Schemas['CardImportPreview'],
  visit: Schemas['CardVisit'],
): ImportChoices {
  const sameDeployment = visit.deployment === takingVisit(choices, preview).deployment;
  return sameDeployment ? { ...choices, visit } : forAnotherDeployment(choices, visit);
}

/**
 * Gives the files that PACHA holds under a deployment other than the one that takes the card.
 *
 * list_files_in_other_deployment reads the card's folder alone, so it also gives the files that
 * PACHA holds under the taking deployment, as when she gives a card again after a cut copy (UC-14
 * V1). The import recognises those files by their fingerprints, so only the others need her answer
 * (UC-14 E11.1). The screen keeps the list across a change of visit, so it filters on each use.
 *
 * @param files - The files that list_files_in_other_deployment gave.
 * @param deployment - The deployment of the visit that takes the card.
 * @returns The files under another deployment, in the core's order.
 */
export function filesInOtherDeployment(
  files: readonly Schemas['FileInOtherDeployment'][],
  deployment: string,
): readonly Schemas['FileInOtherDeployment'][] {
  return files.filter((file) => file.deployment !== deployment);
}

/**
 * Gives the deployments where the files of another camera may go: those of the card's visits
 * whose camera is not the camera of the visit that takes the card.
 *
 * Two cameras of one station both have visits among the card's candidates, so the second
 * camera's deployment is among them (UC-14 E7, D-664).
 *
 * @param visits - The visits that may have taken the card out.
 * @param taking - The visit that takes the card.
 * @returns One visit per other deployment, the earliest first.
 */
export function otherCameraVisits(
  visits: readonly Schemas['CardVisit'][],
  taking: Schemas['CardVisit'],
): readonly Schemas['CardVisit'][] {
  const seen = new Set<string>([taking.deployment]);
  return visits.filter((visit) => {
    if (visit.camera === taking.camera || seen.has(visit.deployment)) {
      return false;
    }
    seen.add(visit.deployment);
    return true;
  });
}

/**
 * Says whether the preview waits for her answer on an arrival photo.
 *
 * The preview leaves a visit's error on arrival empty while PACHA still asks about its arrival
 * photo, so an empty error read from an arrival photo is the question of UC-14 E19.1.
 *
 * @param preview - What the core read on the card.
 * @param choices - What the coordinator chose, with her answers so far.
 * @returns Whether get_arrival_photo_question has a question to give.
 */
export function asksArrivalPhoto(
  preview: Schemas['CardImportPreview'],
  choices: ImportChoices,
): boolean {
  return preview.clock_errors_on_arrival.some(
    ({ visit, source, error }) =>
      source === 'ArrivalPhoto' &&
      error === null &&
      !choices.arrivalAnswers.some((answer) => answer.visit === visit),
  );
}

/**
 * Records her answer on an arrival photo (UC-14 E19.2).
 *
 * @param choices - What the coordinator chose.
 * @param question - The question she answered.
 * @param showsTeam - Whether the photo shows the team arriving.
 * @returns The choices with the answer, which replaces an earlier one on the same visit.
 */
export function answerArrivalPhoto(
  choices: ImportChoices,
  question: Schemas['ArrivalPhotoQuestion'],
  showsTeam: boolean,
): ImportChoices {
  const others = choices.arrivalAnswers.filter((answer) => answer.visit !== question.visit);
  return {
    ...choices,
    arrivalAnswers: [
      ...others,
      {
        visit: question.visit,
        arrival_photo: question.arrival_photo,
        shows_team_arriving: showsTeam,
      },
    ],
  };
}

/** What still stops the import, each shown beside the button that it disables. */
export const Blocker = {
  /** The camera's clock jumped and nobody corrected the times yet (UC-14 E4). */
  Clock: 'clock',
  /** Files fall outside the period and she has not said where they belong (UC-14 E2). */
  Outside: 'outside',
  /** Files carry no readable time and she has not said what PACHA does with them (E5). */
  WithoutTime: 'without-time',
  /** Files of another camera wait for a deployment (UC-14 E7). */
  OtherCamera: 'other-camera',
  /** Files already recorded under another deployment wait for her to leave them out (E11). */
  OtherDeployment: 'other-deployment',
  /** An arrival photo waits for her answer (UC-14 E19). */
  ArrivalPhoto: 'arrival-photo',
} as const;

/** One thing that still stops the import. */
export type Blocker = (typeof Blocker)[keyof typeof Blocker];

/**
 * Lists what still stops the import.
 *
 * @param preview - What the core read on the card.
 * @param clock - Where the card's times jump, if the core could tell.
 * @param choices - What the coordinator chose.
 * @param lists - The files that PACHA set apart, and the question on an arrival photo.
 * @returns The blockers, empty when she may import.
 */
export function blockers(
  preview: Schemas['CardImportPreview'],
  clock: Schemas['ClockCheck'] | undefined,
  choices: ImportChoices,
  lists: CardLists = NO_LISTS,
): readonly Blocker[] {
  const found: Blocker[] = [];
  if (clock !== undefined && clock.jumps.length > 0 && !choices.clockCorrected) {
    found.push(Blocker.Clock);
  }
  const placedOutside = choices.outsideHere || choices.outsideDeployment !== undefined;
  if (preview.files_outside_period > 0 && !placedOutside) {
    found.push(Blocker.Outside);
  }
  // import_card reads her answers as preconditions: each file set apart is placed or left out,
  // and the files without a readable time carry her choice (P5 and P6 of its contract).
  if (lists.withoutTime.length > 0 && choices.withoutTime === undefined) {
    found.push(Blocker.WithoutTime);
  }
  if (lists.otherCamera.length > 0 && choices.otherCameraDeployment === undefined) {
    found.push(Blocker.OtherCamera);
  }
  const taking = takingVisit(choices, preview).deployment;
  if (
    filesInOtherDeployment(lists.otherDeployment, taking).length > 0 &&
    !choices.otherDeploymentLeftOut
  ) {
    found.push(Blocker.OtherDeployment);
  }
  if (lists.arrival !== undefined) {
    found.push(Blocker.ArrivalPhoto);
  }
  return found;
}

/**
 * Gives the real times that the core reads, one per control photo she answered.
 *
 * @param choices - What the coordinator chose.
 * @returns One entry per control photo, in the order she answered them.
 */
function controlPhotoTimes(choices: ImportChoices): Schemas['ControlPhotoTime'][] {
  return [...choices.controlPhotoTimes].map(([control_photo, real_time]) => ({
    control_photo,
    real_time,
  }));
}

/**
 * Places the files that she gave a deployment.
 *
 * @param choices - What the coordinator chose.
 * @param outside - The files outside the period.
 * @param otherCamera - The files of another camera.
 * @param deployment - The deployment of the visit that takes the card.
 * @returns One placement per file outside the period once she said they belong to the card's
 *   deployment or to another one (UC-14 E2.2), and one per file of another camera once she chose
 *   its deployment (UC-14 E7.2).
 */
function placements(
  choices: ImportChoices,
  outside: readonly Schemas['FileView'][],
  otherCamera: readonly Schemas['FileView'][],
  deployment: string,
): Schemas['FilePlacement'][] {
  const target = choices.outsideHere ? deployment : choices.outsideDeployment;
  const here =
    target === undefined ? [] : outside.map(({ file }) => ({ deployment: target, file }));
  const elsewhere = choices.otherCameraDeployment;
  return elsewhere === undefined
    ? here
    : [...here, ...otherCamera.map(({ file }) => ({ deployment: elsewhere, file }))];
}

/**
 * Builds the request of a preview from the coordinator's choices.
 *
 * @param choices - What the coordinator chose.
 * @param before - The reading she answered, whose files outside the period and of another camera
 *   she may have placed.
 * @returns The request that get_card_import_preview and get_arrival_photo_question read.
 */
export function previewRequest(
  choices: ImportChoices,
  before?: {
    readonly preview: Schemas['CardImportPreview'];
    readonly outside: readonly Schemas['FileView'][];
    readonly lists?: CardLists;
  },
): Schemas['CardImportRequest'] {
  return {
    card_folder: choices.folder,
    folder_station: choices.folderStation ?? null,
    deployment: choices.visit?.deployment ?? null,
    time_lapse: choices.timeLapse,
    grouping_interval: choices.timeLapse ? null : isoDuration(choices.intervalSeconds),
    excluded_files: [],
    file_placements:
      before === undefined
        ? []
        : placements(
            choices,
            before.outside,
            before.lists?.otherCamera ?? [],
            takingVisit(choices, before.preview).deployment,
          ),
    control_photo_times: controlPhotoTimes(choices),
    arrival_photo_answers: [...choices.arrivalAnswers],
  };
}

/**
 * Builds the confirmation of the import from the preview she saw and her choices.
 *
 * @param choices - What the coordinator chose.
 * @param preview - The last preview.
 * @param outside - The files outside the period.
 * @param lists - The files that PACHA set apart.
 * @returns The confirmation that import_card reads, with the visit that takes the card.
 */
export function confirmationOf(
  choices: ImportChoices,
  preview: Schemas['CardImportPreview'],
  outside: readonly Schemas['FileView'][],
  lists: CardLists = NO_LISTS,
): Schemas['CardImportConfirmation'] {
  const visit = takingVisit(choices, preview);
  return {
    card_folder: choices.folder,
    visit: visit.visit,
    time_lapse: choices.timeLapse,
    grouping_interval: choices.timeLapse ? null : isoDuration(choices.intervalSeconds),
    excluded_files: [],
    file_placements: placements(choices, outside, lists.otherCamera, visit.deployment),
    control_photo_times: controlPhotoTimes(choices),
    arrival_photo_answers: [...choices.arrivalAnswers],
    // The choice counts only for a card that holds such files (P6 of import_card).
    files_without_time: lists.withoutTime.length > 0 ? (choices.withoutTime ?? null) : null,
    camera_details: null,
  };
}

/**
 * Reads the number that the coordinator typed, with a comma or a point for decimals.
 *
 * @param text - The field's text.
 * @returns The number, zero or negative included, or undefined for a text that is no number.
 */
export function typedNumber(text: string): number | undefined {
  const value = Number(text.trim().replace(',', '.'));
  return text.trim() !== '' && Number.isFinite(value) ? value : undefined;
}

/**
 * Reads the interval that the coordinator typed.
 *
 * @param text - The field's text, in seconds, with a comma or a point for decimals.
 * @returns The interval, or undefined when it is no number of more than 0 (UC-14 E9).
 */
export function typedSeconds(text: string): number | undefined {
  const value = typedNumber(text);
  return value !== undefined && value > 0 ? value : undefined;
}

/** Why the interval's field holds the import back (UC-14 E9). */
export const IntervalHold = {
  /** The field shows no number of more than 0. */
  Refused: 'refused',
  /** The field shows an interval whose preview has not come back. */
  Unread: 'unread',
} as const;

/** One reason to hold the import back for the interval. */
export type IntervalHold = (typeof IntervalHold)[keyof typeof IntervalHold];

/**
 * Says whether the interval's field shows another value than the one that PACHA imports with.
 *
 * The field's text and the preview agree on a card of time-lapse photos, which shows no field.
 *
 * @param text - The field's text.
 * @param seconds - The interval that the last preview read.
 * @returns Why the import waits, or undefined when the field and the preview agree.
 */
export function intervalHold(text: string, seconds: number): IntervalHold | undefined {
  const typed = typedSeconds(text);
  if (typed === seconds) {
    return undefined;
  }
  return typed === undefined ? IntervalHold.Refused : IntervalHold.Unread;
}

/**
 * Gives a real time that the core reads, on the clock of the time the camera showed.
 *
 * The field of a date and time holds no time zone, and the coordinator reads the real time on
 * the field form of the same station, so the real time takes the offset of the camera's time.
 *
 * @param local - The field's value, such as `2026-05-05T10:00`.
 * @param shown - The time that the camera wrote, such as `2026-05-05T09:58:00-05:00`.
 * @returns The real time with seconds and the camera's offset, or undefined for an empty field.
 */
export function realTimeOf(local: string, shown: string): string | undefined {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(local)) {
    return undefined;
  }
  const offset = /(Z|[+-]\d{2}:\d{2})$/.exec(shown)?.[1] ?? '';
  return `${local}:00${offset}`;
}

/** How a copy stands once the screen lost the answer of import_card (UC-14 E3, UC-50). */
export const CopyStand = {
  /** The copy still runs, or nothing says yet that it stopped. */
  Copying: 'copying',
  /** The copy ended, and the card is imported (UC-14 main.4). */
  Imported: 'imported',
  /** The copy stopped and left files unchecked or missing (UC-14 E3.1). */
  Cut: 'cut',
  /** Somebody cancelled the copy, and PACHA discarded the card (UC-14 V15). */
  Cancelled: 'cancelled',
  /** The copy stopped and left no file to list. */
  Failed: 'failed',
} as const;

/** One way a copy stands. */
export type CopyStand = (typeof CopyStand)[keyof typeof CopyStand];

/**
 * Says whether a stopped copy left files that UC-14 E3.1 lists: unchecked or missing.
 *
 * A cut on the card's last file leaves no file missing and one unchecked, so both lists count.
 *
 * @param result - What the import recorded.
 * @returns Whether a file arrived unchecked or never arrived.
 */
export function leftFilesBehind(result: Schemas['CardImportResult']): boolean {
  return result.unverified_files.length > 0 || result.missing_files.length > 0;
}

/**
 * Tells how a copy stands from its background task, once the answer of import_card was lost.
 *
 * import_card answers only when the copy ends, and the window's connection may give up first
 * while the core keeps copying. The import's task then says whether the copy still runs.
 *
 * @param task - The state of the import's task, if the screen could read it.
 * @param result - What the import recorded so far, if the core could tell.
 * @returns How the copy stands.
 */
export function copyStand(
  task: Schemas['TaskState'] | undefined,
  result: Schemas['CardImportResult'] | undefined,
): CopyStand {
  switch (task) {
    case undefined:
    case 'Running':
    case 'Queued':
    case 'WaitingForDailyLimit':
    case 'Stopping':
      return CopyStand.Copying;
    case 'Cancelled':
      return CopyStand.Cancelled;
    case 'Finished':
      return result === undefined ? CopyStand.Failed : CopyStand.Imported;
    case 'Failed':
    case 'Interrupted':
      return result !== undefined && leftFilesBehind(result) ? CopyStand.Cut : CopyStand.Failed;
  }
}

/** How a call to the core ended for the screen: its answer, or the text of the problem. */
export type Reading<T> =
  { readonly ok: true; readonly answer: T } | { readonly ok: false; readonly problem: string };

/** Who recorded the files that another computer's import of the same card recorded. */
export const Recorder = {
  /** The person who uses this computer, on another computer (UC-14 E16). */
  Self: 'self',
  /** One other coordinator. */
  Other: 'other',
  /** More than one person. */
  Several: 'several',
} as const;

/** One answer to who recorded the files. */
export type Recorder = (typeof Recorder)[keyof typeof Recorder];

/** What the screen says of the files that another computer's import recorded (UC-14 E16.1). */
export interface RecordedElsewhere {
  /** How many files the other import recorded. */
  readonly count: number;
  /** Who recorded them. */
  readonly who: Recorder;
  /** When the other import recorded its first file. */
  readonly first: string;
  /** When the other import recorded its last file so far. */
  readonly last: string;
}

/**
 * Sums up the files that another computer's import of the same card recorded.
 *
 * @param files - The files that list_files_recorded_by_other_import gave.
 * @param person - The person who uses this computer.
 * @returns The count, who recorded them and between which times, or undefined for no file.
 */
export function recordedElsewhere(
  files: readonly Schemas['FileAlreadyRecorded'][],
  person: string,
): RecordedElsewhere | undefined {
  // The core writes every time in RFC 3339 with the same offset, so the texts sort as the times.
  const times = files.map(({ imported_at }) => imported_at).toSorted();
  const [first, last] = [times[0], times.at(-1)];
  if (first === undefined || last === undefined) {
    return undefined;
  }
  const people = new Set(files.map(({ imported_by }) => imported_by));
  const who =
    people.size > 1 ? Recorder.Several : people.has(person) ? Recorder.Self : Recorder.Other;
  return { count: files.length, who, first, last };
}

/**
 * Says whether the core refused the import because another computer changed its deployment.
 *
 * @param result - How import_card ended.
 * @returns Whether the refusal names DeploymentChangedMeanwhile (UC-14 E17).
 */
export function deploymentChanged<P extends OperationPath>(result: OperationResult<P>): boolean {
  return refusedWith(result, 'DeploymentChangedMeanwhile');
}

/**
 * Says whether the core refused a call with one exception of its contract.
 *
 * @param result - How the call ended.
 * @param exception - The exception's name, such as NoRoomForCard.
 * @returns Whether the refusal names it.
 */
export function refusedWith<P extends OperationPath>(
  result: OperationResult<P>,
  exception: string,
): boolean {
  if (result.outcome !== CallOutcome.Refused) {
    return false;
  }
  const { body } = result.refusal as { body: unknown };
  return (body as { exception?: unknown } | undefined)?.exception === exception;
}
