/**
 * The screen «Tarjetas y medios», where a coordinator imports a card (UC-14).
 *
 * The coordinator gives the card's folder, sees what PACHA read on it before anything is copied,
 * confirms, follows the copy and reads the result. When the folder's name matches no station, the
 * screen asks for the station first (`StationCard.tsx`, frame 887:116045). The screen follows
 * the Figma frames of UC-14: 791:107161 and 791:106029 for what PACHA read, 894:118775 for files
 * outside the period, and 56:3974 and 886:116844 for the copy, its result and a cut copy
 * (D-1117). The files that the import sets apart, and a deployment that another computer changes
 * meanwhile, take the cards of `SetApartCards.tsx` (UC-14 E5 to E19).
 *
 * A card given again names the files that PACHA copies again and the sequences that changed
 * (UC-14 V1, frame 237:34873), and a cancelled copy says what PACHA removed or kept (V15, frame
 * 886:115989). The result also opens the card as the models alone read it (V13, `ModelsOnly.tsx`).
 *
 * The copy and its result also show the files that another computer's import of the same card
 * recorded meanwhile (UC-14 E16, frame 886:117080). The screen asks the core at each change of the
 * background work and once more with the result, and the cards follow each answer. An empty
 * answer hides them, so an ordinary import reads as step 4 of the main flow describes.
 */

import { type ReactNode, useEffect, useId, useRef, useState } from 'react';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import type { components } from '../../../shared/api/schema.ts';
import { useCurrentPerson } from '../../api/current-person.tsx';
import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type OperationAnswer,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import type { SelectOption } from '../../components/SelectField.tsx';
import { Switch } from '../../components/Switch.tsx';
import { type FieldCheck, TextField } from '../../components/TextField.tsx';
import { EVERY_DEPLOYMENT } from '../field-register/calls.ts';
import {
  answerArrivalPhoto,
  asksArrivalPhoto,
  Blocker,
  blockers,
  type CardLists,
  cardVisits,
  chooseVisit,
  confirmationOf,
  copiedAgain,
  CopyStand,
  copyStand,
  deploymentChanged,
  filesInOtherDeployment,
  filesToCopy,
  firstChoices,
  forAnotherDeployment,
  givenAgain,
  type ImportChoices,
  isRepeatedImport,
  IntervalHold,
  intervalHold,
  leftFilesBehind,
  otherCameraVisits,
  previewRequest,
  type Reading,
  recordedElsewhere,
  stationOptions,
  takingVisit,
} from './import-flow.ts';
import {
  type Cancellation,
  CancelledCard,
  type CancelledCopy,
  CopyCard,
  ResultCards,
  StoppedCard,
} from './ImportStep.tsx';
import { ModelsOnly } from './ModelsOnly.tsx';
import { ChangedSequencesCard, ToCopyCard } from './RepeatCards.tsx';
import {
  cardName,
  ClockCard,
  IntervalCard,
  OutsideCard,
  ReadCard,
  VisitCard,
} from './ReviewStep.tsx';
import { StationCard } from './StationCard.tsx';
import {
  ArrivalPhotoCard,
  ChangedCards,
  ElsewhereCards,
  OtherCameraCard,
  OtherDeploymentCard,
  SameNameCard,
  WithoutTimeCard,
} from './SetApartCards.tsx';
import {
  AGAIN,
  CANCELLED,
  CHANGED,
  CHOOSE,
  CLOCK,
  CONFIRM,
  COPY,
  ELSEWHERE,
  INTERVAL,
  MODELS_ONLY,
  PAGE,
  PROBLEMS,
  RESULT,
  STOPPED,
} from './texts.ts';
import './import-card.css';

type Schemas = components['schemas'];
type CardImportResult = Schemas['CardImportResult'];
type FileAlreadyRecorded = Schemas['FileAlreadyRecorded'];

/** What PACHA read on the card, and what the coordinator chose (UC-14 main.2). */
export interface Review {
  /** What the coordinator chose. */
  readonly choices: ImportChoices;
  /** What the core read. */
  readonly preview: Schemas['CardImportPreview'];
  /** Where the card's times jump, if the core could tell. */
  readonly clock: Schemas['ClockCheck'] | undefined;
  /** The files outside the deployment's period. */
  readonly outside: readonly Schemas['FileView'][];
  /**
   * The visits that may have taken the card out, as the first reading found them. A reading for
   * a chosen deployment lists only that deployment's visits, so the screen keeps the first list.
   */
  readonly visits: readonly Schemas['CardVisit'][];
  /** The files that PACHA set apart, and the question on an arrival photo (UC-14 E5 to E19). */
  readonly lists: CardLists;
}

/** What the readings of one copy told, which the end of that copy asks about. */
interface CopyReadings {
  /** The import's task, which alone says how it ended once the core discarded its card. */
  task?: string;
  /** The files copied at the last reading that counted any, which the cancelled card shows. */
  copied?: number;
}

/** Where the import stands, which decides what the screen shows. */
type Stage =
  | { readonly kind: 'choose'; readonly busy: boolean; readonly problem?: string | undefined }
  | {
      /** The folder's name matches no station, so the page asks for it (UC-14 main.1). */
      readonly kind: 'station';
      /** What she gave at step 1, before PACHA knows the station. */
      readonly choices: ImportChoices;
      /** The name under which PACHA keeps her choice for the camera's later cards. */
      readonly folderName: string;
      readonly stations: readonly SelectOption<string>[];
      readonly picked: string | undefined;
      readonly saving: boolean;
      readonly problem?: string | undefined;
    }
  | {
      readonly kind: 'review';
      readonly review: Review;
      readonly busy: boolean;
      readonly problem?: string | undefined;
    }
  | {
      readonly kind: 'copying';
      readonly review: Review;
      readonly progress: Schemas['CardImportResult'] | undefined;
      /** Whether the answer of import_card was lost while the core may still copy. */
      readonly lost: boolean;
      readonly problem?: string | undefined;
    }
  | {
      readonly kind: 'imported';
      readonly review: Review;
      readonly result: Schemas['CardImportResult'];
      /** Whether she reads the card with the models' proposals alone (UC-14 V13). */
      readonly modelsOnly?: boolean;
    }
  | {
      /** Another computer deleted the deployment or changed its dates (UC-14 E17). */
      readonly kind: 'changed';
      readonly review: Review;
      readonly status: Schemas['DeploymentStatus'];
      readonly busy: boolean;
      readonly problem?: string | undefined;
    }
  | {
      readonly kind: 'stopped';
      readonly review: Review;
      readonly result: Schemas['CardImportResult'];
    }
  | { readonly kind: 'cancelled'; readonly cancelled: CancelledCopy };

/** The stage that asks for the folder's station. */
type StationStage = Extract<Stage, { readonly kind: 'station' }>;

/**
 * Says in Spanish why a call did not give its answer.
 *
 * @param result - How the call ended.
 * @returns The text of the problem, or undefined when the call succeeded.
 */
export function problemOf<P extends OperationPath>(result: OperationResult<P>): string | undefined {
  switch (result.outcome) {
    case CallOutcome.Done:
      return undefined;
    case CallOutcome.CoreUnavailable:
    case CallOutcome.NotSent:
      return PROBLEMS.unavailable;
    case CallOutcome.Refused: {
      const { status, body } = result.refusal as { status: number; body: unknown };
      const exception = (body as { exception?: unknown } | undefined)?.exception;
      if (exception === 'NoRoomForCard') {
        return PROBLEMS.noRoom;
      }
      if (exception === 'DeploymentChangedMeanwhile') {
        return PROBLEMS.deploymentChanged;
      }
      // The core also refuses a card while the cloud store has not confirmed the record of its
      // visit, which PACHA may still take back (UC-01 E9).
      if (exception === 'CloudStoreUnavailable') {
        return PROBLEMS.cloud;
      }
      const byStatus: Readonly<Record<number, string>> = {
        403: PROBLEMS.role,
        404: PROBLEMS.unknown,
        422: PROBLEMS.input,
        501: PROBLEMS.notBuilt,
        503: PROBLEMS.unavailable,
        507: PROBLEMS.storeClosed,
      };
      return byStatus[status] ?? PROBLEMS.fault;
    }
  }
}

// Turns a call's result into its answer or the text of its problem.
function answerOf<P extends OperationPath>(
  result: OperationResult<P>,
): Reading<OperationAnswer<P>> {
  return result.outcome === CallOutcome.Done
    ? { ok: true, answer: result.answer }
    : { ok: false, problem: problemOf(result) ?? PROBLEMS.fault };
}

/** The three steps of the import, as chips that say which is current (Figma 791:107161). */
function Steps({ current }: { readonly current: 1 | 2 | 3 | 4 }): ReactNode {
  return (
    <ol className="import-steps" aria-label={PAGE.stepsName}>
      {PAGE.steps.map((label, index) => {
        const step = index + 1;
        const state = step < current ? 'done' : step === current ? 'current' : 'next';
        return (
          <li
            key={label}
            className={`import-steps__step import-steps__step--${state}`}
            aria-current={state === 'current' ? 'step' : undefined}
          >
            <span className="import-steps__mark" aria-hidden="true">
              {state === 'done' ? <Glyph name="check" /> : String(step)}
            </span>
            {label}
            {state === 'done' ? <span className="visually-hidden">, {PAGE.stepDone}</span> : null}
          </li>
        );
      })}
    </ol>
  );
}

/** What the cards of another computer's import need from the import in hand. */
interface RecordedElsewhereProps {
  /** The files of the card that another computer recorded, as the last answer gave them. */
  readonly files: readonly FileAlreadyRecorded[];
  /** The import in hand, which gives the card's name and its file count. */
  readonly review: Review;
  /** The person who uses this computer, whom the cards call «Tú». */
  readonly person: string;
}

/** The band and the cards of UC-14 E16.1, drawn only while the last answer holds a file. */
function RecordedElsewhereCards({ files, review, person }: RecordedElsewhereProps): ReactNode {
  const summary = recordedElsewhere(files, person);
  if (summary === undefined) {
    return null;
  }
  return (
    <>
      {/* The cards appear in the middle of a copy, away from the focus. A status message with one
          fixed text tells a screen reader once, where the band's count would speak again at each
          answer (WCAG 2.2, 4.1.3, D-1106). */}
      <p role="status" className="visually-hidden">
        {ELSEWHERE.announce}
      </p>
      <ElsewhereCards
        summary={summary}
        total={review.preview.file_count}
        card={cardName(review.preview.card_label)}
      />
    </>
  );
}

/** What the import takes from the screen that holds it. */
export interface ImportCardScreenProps {
  /**
   * The tabs of «Tarjetas y medios», drawn under the header of step 1; a later step holds work
   * that another tab would drop, so it shows none.
   */
  readonly tabs?: ReactNode | undefined;
}

/**
 * Draws the import of a card, from the folder to the result.
 *
 * @returns The screen.
 */
export function ImportCardScreen({ tabs }: ImportCardScreenProps): ReactNode {
  const person = useCurrentPerson();
  return person === undefined ? (
    <div className="import-screen">
      <PageHeader title={PAGE.title} description={PAGE.description} />
      <EmptyState icon={<Glyph name="hand" />} title={PAGE.noPersonTitle} headingLevel={2}>
        {PAGE.noPerson}
      </EmptyState>
    </div>
  ) : (
    <ImportFlow person={person} tabs={tabs} />
  );
}

/** The import for one person, who acts as the coordinator. */
function ImportFlow({
  person,
  tabs,
}: ImportCardScreenProps & { readonly person: string }): ReactNode {
  const api = useLocalApi();
  const [folder, setFolder] = useState('');
  const [timeLapse, setTimeLapse] = useState(false);
  const [folderTouched, setFolderTouched] = useState(false);
  const [stage, setStage] = useState<Stage>({ kind: 'choose', busy: false });
  // The files that another computer's import of the card recorded, as the last answer gave them
  // (UC-14 E16.1). The number of the latest question lets an answer that arrives late give way
  // to a newer one, so the cards never return to a count that the core already replaced.
  const [elsewhere, setElsewhere] = useState<readonly FileAlreadyRecorded[]>([]);
  const elsewhereAsked = useRef(0);
  // The readings of the copy in hand, kept outside React's state because the import's call
  // reads them after its long await. Each copy takes a new record, so a reading that ends after
  // the next copy began writes only into its own.
  const inHand = useRef<CopyReadings>({});
  // A copy may record files before it ends or is refused, so the next reading of the same card
  // asks again what PACHA holds (UC-14 E17.3).
  const copyTried = useRef(false);
  const screen = useRef<HTMLDivElement>(null);

  // Each later step, the way back to step 1 included, moves the focus to the page's heading, so
  // a screen reader announces where the import stands and the keyboard starts from the top of the
  // step (WCAG 2.2, 2.4.3, D-1106). The step that opens the screen leaves the focus where it was.
  // A card left to the models takes a view of its own, although its stage stays the same.
  const view = stage.kind === 'imported' && stage.modelsOnly === true ? 'models' : stage.kind;
  const focusedStep = useRef(view);
  useEffect(() => {
    if (view === focusedStep.current) {
      return;
    }
    focusedStep.current = view;
    const heading = screen.current?.querySelector('h1');
    if (heading !== null && heading !== undefined) {
      heading.tabIndex = -1;
      heading.focus();
    }
  }, [view]);

  async function readCard(choices: ImportChoices, before?: Review): Promise<Reading<Review>> {
    const request = previewRequest(choices, before);
    const preview = answerOf(
      await api.call('/media/get_card_import_preview', { coordinator: person, request }),
    );
    if (!preview.ok) {
      return preview;
    }
    const clock = answerOf(
      await api.call('/media/get_clock_check', { coordinator: person, card: choices.folder }),
    );
    const outside =
      preview.answer.files_outside_period === 0
        ? undefined
        : answerOf(
            await api.call('/media/list_files_outside_period', {
              coordinator: person,
              card_folder: choices.folder,
              deployment: takingVisit(choices, preview.answer).deployment,
            }),
          );
    const lists = await readLists(choices, preview.answer, request, before);
    if (!lists.ok) {
      return lists;
    }
    return {
      ok: true,
      answer: {
        choices,
        preview: preview.answer,
        // A clock check that fails leaves the preview usable: the card's times then stand as
        // the core read them, and the coordinator can still correct them after the import.
        clock: clock.ok ? clock.answer : undefined,
        outside: outside?.ok === true ? outside.answer : [],
        visits: before?.visits ?? cardVisits(preview.answer),
        lists: lists.answer,
      },
    };
  }

  // Reads the files that the import sets apart. A list that fails fails the reading, because
  // import_card needs her answer on every file set apart (P5 and P6 of its contract).
  async function readLists(
    choices: ImportChoices,
    preview: Schemas['CardImportPreview'],
    request: Schemas['CardImportRequest'],
    before: Review | undefined,
  ): Promise<Reading<CardLists>> {
    const folder = { coordinator: person, card_folder: choices.folder };
    const deployment = takingVisit(choices, preview).deployment;
    // Three lists depend on the card's folder alone, so a reading of the same card keeps them;
    // the files of another camera depend on the deployment too (UC-14 E5.1, E10.1, E11.1).
    const kept = before?.lists;
    // A copy changes what PACHA holds, so it puts the list of held files and the list of files to
    // copy again out of date.
    const held = copyTried.current ? undefined : kept;
    const sameDeployment =
      before !== undefined && takingVisit(before.choices, before.preview).deployment === deployment;
    const withoutTime =
      kept === undefined
        ? answerOf(await api.call('/media/list_files_without_time', folder))
        : { ok: true as const, answer: kept.withoutTime };
    const sameName =
      kept === undefined
        ? answerOf(await api.call('/media/list_same_name_files', folder))
        : { ok: true as const, answer: kept.sameName };
    const otherDeployment =
      held === undefined
        ? answerOf(await api.call('/media/list_files_in_other_deployment', folder))
        : { ok: true as const, answer: held.otherDeployment };
    const otherCamera =
      kept !== undefined && sameDeployment
        ? { ok: true as const, answer: kept.otherCamera }
        : answerOf(await api.call('/media/list_files_of_other_camera', { ...folder, deployment }));
    // The preview leaves an error on arrival empty while PACHA still asks about its arrival
    // photo, so the screen asks for the question only then (UC-14 E19.1, D-1036).
    const arrival = asksArrivalPhoto(preview, choices)
      ? answerOf(
          await api.call('/media/get_arrival_photo_question', { coordinator: person, request }),
        )
      : { ok: true as const, answer: undefined };
    if (!withoutTime.ok) {
      return withoutTime;
    }
    if (!sameName.ok) {
      return sameName;
    }
    if (!otherDeployment.ok) {
      return otherDeployment;
    }
    if (!otherCamera.ok) {
      return otherCamera;
    }
    if (!arrival.ok) {
      return arrival;
    }
    // Only a card given again has copies to repeat: the core would name every file of a new card
    // as never copied (UC-14 V1.1). A list once read holds for the card's folder.
    const toCopyAgain =
      held?.toCopyAgain !== undefined || !givenAgain(otherDeployment.answer, deployment)
        ? { ok: true as const, answer: held?.toCopyAgain }
        : answerOf(await api.call('/media/list_files_to_copy_again', folder));
    if (!toCopyAgain.ok) {
      return toCopyAgain;
    }
    copyTried.current = false;
    return {
      ok: true,
      answer: {
        withoutTime: withoutTime.answer,
        sameName: sameName.answer,
        otherDeployment: otherDeployment.answer,
        otherCamera: otherCamera.answer,
        arrival: arrival.answer,
        toCopyAgain: toCopyAgain.answer,
      },
    };
  }

  // Asks which station the folder's name stands for before the first preview, so the preview
  // reads the visits at that station, and asks her for it when the name matches none (UC-14
  // main.1, main.2 and V4.1).
  async function findStation(choices: ImportChoices): Promise<void> {
    setStage({ kind: 'choose', busy: true });
    const found = answerOf(
      await api.call('/media/get_folder_station', {
        coordinator: person,
        card_folder: choices.folder,
      }),
    );
    if (!found.ok) {
      setStage({ kind: 'choose', busy: false, problem: found.problem });
      return;
    }
    const { station, folder_name: folderName } = found.answer;
    if (station !== null) {
      await read({ ...choices, folderStation: station });
      return;
    }
    const deployments = answerOf(
      await api.call('/field_register/list_deployments', {
        member: person,
        filter: EVERY_DEPLOYMENT,
      }),
    );
    if (!deployments.ok) {
      setStage({ kind: 'choose', busy: false, problem: deployments.problem });
      return;
    }
    setStage({
      kind: 'station',
      choices,
      folderName,
      stations: stationOptions(deployments.answer),
      picked: undefined,
      saving: false,
    });
  }

  // Saves her choice for the camera's later cards, then reads the card at that station. A
  // refused save keeps the card and her pick, so she can try again (UC-14 main.1).
  async function saveStation(ask: StationStage, station: string): Promise<void> {
    setStage({ ...ask, saving: true, problem: undefined });
    const problem = problemOf(
      await api.call('/media/save_folder_mapping', {
        coordinator: person,
        folder_name: ask.folderName,
        station,
      }),
    );
    if (problem !== undefined) {
      setStage({ ...ask, saving: false, problem });
      return;
    }
    await read({ ...ask.choices, folderStation: station });
  }

  async function read(choices: ImportChoices, before?: Review): Promise<void> {
    setStage(
      before === undefined
        ? { kind: 'choose', busy: true }
        : { kind: 'review', review: before, busy: true },
    );
    const reading = await readCard(choices, before);
    if (reading.ok) {
      setStage({ kind: 'review', review: reading.answer, busy: false });
    } else if (before === undefined) {
      setStage({ kind: 'choose', busy: false, problem: reading.problem });
    } else {
      setStage({ kind: 'review', review: before, busy: false, problem: reading.problem });
    }
  }

  async function readResult(review: Review): Promise<Reading<Schemas['CardImportResult']>> {
    return answerOf(
      await api.call('/media/get_card_import_result', {
        coordinator: person,
        card_label: review.preview.card_label,
        visit: takingVisit(review.choices, review.preview).visit,
      }),
    );
  }

  // Asks which files of the card another computer recorded. A failed call leaves the cards as the
  // last answer drew them, because it says nothing new about the other import.
  async function readElsewhere(
    review: Review,
  ): Promise<readonly FileAlreadyRecorded[] | undefined> {
    elsewhereAsked.current += 1;
    const asked = elsewhereAsked.current;
    const files = await api.call('/media/list_files_recorded_by_other_import', {
      coordinator: person,
      card_label: review.preview.card_label,
    });
    if (files.outcome !== CallOutcome.Done) {
      return undefined;
    }
    if (asked === elsewhereAsked.current) {
      setElsewhere(files.answer);
    }
    return files.answer;
  }

  async function readTaskState(task: string): Promise<Schemas['TaskState'] | undefined> {
    const read = await api.call('/desktop_shell/get_background_task', { member: person, task });
    return read.outcome === CallOutcome.Done ? read.answer.state : undefined;
  }

  // Reads what a cancel left (UC-14 V15.2). A repeated import keeps its new files when the cancel
  // came while it copied the failed ones again, so the screen asks what the card holds. A first
  // import discards the card whole only if no other computer recorded files of it (E16.1).
  async function readCancellation(review: Review, readings: CopyReadings): Promise<Cancellation> {
    const { deployment } = takingVisit(review.choices, review.preview);
    if (givenAgain(review.lists.otherDeployment, deployment)) {
      const read = await readResult(review);
      return { kind: 'repeated', added: read.ok ? read.answer.added_files : undefined };
    }
    const others = await readElsewhere(review);
    return others?.length === 0 ? { kind: 'whole', copied: readings.copied } : { kind: 'shared' };
  }

  // Shows the cancelled copy. The screen reads only once the copy stopped, because the core
  // removes the files of a cancelled import then.
  async function showCancelled(review: Review, readings: CopyReadings): Promise<void> {
    const left = await readCancellation(review, readings);
    const cancelledCopy: Stage = {
      kind: 'cancelled',
      cancelled: {
        card: cardName(review.preview.card_label),
        fileCount: review.preview.file_count,
        station: takingVisit(review.choices, review.preview).station,
        left,
      },
    };
    setStage((now) => (now.kind === 'copying' && now.review === review ? cancelledCopy : now));
  }

  // Gives the stage that a copy reaches once the screen knows how it stands.
  function stageAfterCopy(review: Review, stand: CopyStand, result?: CardImportResult): Stage {
    if (stand === CopyStand.Imported && result !== undefined) {
      return { kind: 'imported', review, result };
    }
    if (stand === CopyStand.Cut && result !== undefined) {
      return { kind: 'stopped', review, result };
    }
    return { kind: 'review', review, busy: false, problem: PROBLEMS.fault };
  }

  // Reads the import's figures again; once the answer of import_card was lost, it also reads the
  // import's task, which alone says whether the copy still runs, ended, stopped or was cancelled.
  async function follow(review: Review, lost: boolean): Promise<void> {
    const readings = inHand.current;
    // Each step of the copy may also meet files that another computer recorded meanwhile, so the
    // screen asks for them beside the figures (UC-14 main.4, E16.1).
    const [read] = await Promise.all([readResult(review), readElsewhere(review)]);
    const result = read.ok ? read.answer : undefined;
    if (result !== undefined) {
      readings.task = result.import_task;
      // A reading after a cancel may show a card that the core already discards, with no file,
      // so only a reading with files counts.
      if (result.media_copied > 0) {
        readings.copied = result.media_copied;
      }
    }
    const state =
      lost && readings.task !== undefined ? await readTaskState(readings.task) : undefined;
    const stand = lost ? copyStand(state, result) : CopyStand.Copying;
    if (stand === CopyStand.Cancelled) {
      await showCancelled(review, readings);
      return;
    }
    setStage((now) => {
      // A reading that ends after the screen moved on, such as to another card's copy, belongs
      // to a copy that the screen no longer shows.
      if (now.kind !== 'copying' || now.review !== review) {
        return now;
      }
      return stand === CopyStand.Copying
        ? { ...now, progress: result ?? now.progress }
        : stageAfterCopy(review, stand, result);
    });
  }

  async function importCard(review: Review): Promise<void> {
    const readings: CopyReadings = {};
    inHand.current = readings;
    copyTried.current = true;
    // A new copy starts with no files of another computer, and a late answer about an earlier
    // card no longer counts.
    elsewhereAsked.current += 1;
    setElsewhere([]);
    setStage({ kind: 'copying', review, progress: undefined, lost: false });
    const copy = await api.call('/media/import_card', {
      coordinator: person,
      confirmation: confirmationOf(review.choices, review.preview, review.outside, review.lists),
    });
    // import_card answers only when the copy ends, and the window's connection to the core may
    // give up first while the core goes on copying. The screen then keeps following the copy
    // through its task, so a long copy never shows as cut (UC-14 E3, UC-50).
    if (copy.outcome === CallOutcome.CoreUnavailable) {
      setStage((now) =>
        now.kind === 'copying' && now.review === review ? { ...now, lost: true } : now,
      );
      await follow(review, true);
      return;
    }
    // She may have cancelled the copy, here or in the background work (UC-50). A cancel that
    // arrives after the last file discards nothing (UC-14 V15), so only the task's state says
    // whether the card was cancelled.
    const { task } = readings;
    if (task !== undefined && (await readTaskState(task)) === 'Cancelled') {
      await showCancelled(review, readings);
      return;
    }
    // The core answers a copy that the disk or the card cut with a fault (500), after it marked
    // the file in hand unverified. A refusal, such as the lack of room (E8), sends her back to
    // step 2 with its reason.
    if (deploymentChanged(copy) && (await showChange(review))) {
      return;
    }
    const copied = copy.outcome === CallOutcome.Done;
    const cut = copy.outcome === CallOutcome.Refused && copy.refusal.status === 500;
    // The result shows the other computer's files as they stand when the copy ends (UC-14 E16.1).
    const [result] = await Promise.all([
      copied || cut ? readResult(review) : undefined,
      copied ? readElsewhere(review) : undefined,
    ]);
    if (copied && result?.ok === true) {
      setStage({ kind: 'imported', review, result: result.answer });
    } else if (cut && result?.ok === true && leftFilesBehind(result.answer)) {
      setStage({ kind: 'stopped', review, result: result.answer });
    } else {
      setStage({
        kind: 'review',
        review,
        busy: false,
        problem: problemOf(copy) ?? (result?.ok === false ? result.problem : PROBLEMS.fault),
      });
    }
  }

  // Another computer deleted the deployment or changed its dates, so the screen shows it as it is
  // now (UC-14 E17.1). When that reading fails, step 2 says what happened in words.
  async function showChange(review: Review): Promise<boolean> {
    const status = await api.call('/field_register/get_deployment_status', {
      member: person,
      deployment: takingVisit(review.choices, review.preview).deployment,
    });
    if (status.outcome !== CallOutcome.Done) {
      return false;
    }
    setStage({ kind: 'changed', review, status: status.answer, busy: false });
    return true;
  }

  // She restored the deleted deployment, so the import returns to step 2 with the same choices,
  // and the files already recorded stay with it (UC-14 E17.2, E17.3; UC-13 V10).
  async function restore(review: Review, status: Schemas['DeploymentStatus']): Promise<void> {
    setStage({ kind: 'changed', review, status, busy: true });
    const restored = await api.call('/field_register/restore_deployment', {
      coordinator: person,
      deployment: status.deployment,
      fixes: null,
    });
    if (restored.outcome === CallOutcome.Done) {
      await read(review.choices, review);
      return;
    }
    // A conflict that arose since the deletion needs the fixes of the deployments screen (UC-13
    // E13), which this screen does not offer.
    const conflict = restored.outcome === CallOutcome.Refused && restored.refusal.status === 409;
    const problem = conflict ? PROBLEMS.restoreConflict : problemOf(restored);
    setStage({ kind: 'changed', review, status, busy: false, problem });
  }

  // The core announces each step of the copy as a change of the background work (D-1059), so
  // the screen reads the import's figures again only then, without a timer of its own.
  useListChanges(ShellList.BackgroundTasks, () => {
    if (stage.kind === 'copying') {
      void follow(stage.review, stage.lost);
    }
  });

  // Cancelling before the copy, or starting another card, forgets the card: nothing was copied
  // or the import is over (UC-14 V6).
  function startAgain(): void {
    setFolder('');
    setTimeLapse(false);
    setFolderTouched(false);
    setStage({ kind: 'choose', busy: false });
  }

  async function cancelTask(task: string): Promise<string | undefined> {
    return problemOf(await api.call('/desktop_shell/cancel_task', { member: person, task }));
  }

  if (stage.kind === 'copying') {
    const { review, progress } = stage;
    const task = progress?.import_task;
    return (
      <div className="import-screen" ref={screen}>
        <PageHeader
          title={COPY.title(cardName(review.preview.card_label))}
          description={COPY.subtitle}
        />
        <Banner tone={BannerTone.Info} icon={<Glyph name="arrows-clockwise" />}>
          {PAGE.background}
        </Banner>
        <Steps current={3} />
        {stage.problem === undefined ? null : (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {stage.problem}
          </Banner>
        )}
        <RecordedElsewhereCards files={elsewhere} review={review} person={person} />
        <CopyCard fileCount={review.preview.file_count} progress={progress} finished={false} />
        <div className="import-actions">
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="close" />}
            disabled={task === undefined}
            onClick={() => {
              if (task === undefined) {
                return;
              }
              void cancelTask(task).then((problem) => {
                if (problem !== undefined) {
                  setStage((now) =>
                    now.kind === 'copying' ? { ...now, problem: PROBLEMS.cancelFailed } : now,
                  );
                }
              });
            }}
          >
            {COPY.cancel}
          </Button>
        </div>
      </div>
    );
  }

  if (stage.kind === 'imported') {
    const { review, result } = stage;
    const card = cardName(review.preview.card_label);
    const repeated = isRepeatedImport(result);
    const again = copiedAgain(result, review);
    if (stage.modelsOnly === true) {
      return (
        <div className="import-screen" ref={screen}>
          <ModelsOnly
            person={person}
            card={card}
            result={result}
            onBack={() => {
              setStage({ kind: 'imported', review, result });
            }}
          />
        </div>
      );
    }
    return (
      <div className="import-screen" ref={screen}>
        <PageHeader
          title={again === undefined ? RESULT.title(card) : AGAIN.title(card)}
          description={
            again === undefined
              ? RESULT.subtitle(result.media_copied, result.files_left_out.length)
              : AGAIN.subtitle(again.replaced, again.added)
          }
          actions={
            <>
              {result.classification.models.length === 0 ? null : (
                <Button
                  variant={ButtonVariant.Soft}
                  onClick={() => {
                    setStage({ kind: 'imported', review, result, modelsOnly: true });
                  }}
                >
                  {MODELS_ONLY.start}
                </Button>
              )}
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name="plus" />}
                onClick={startAgain}
              >
                {RESULT.another}
              </Button>
            </>
          }
        />
        <Banner tone={BannerTone.Info} icon={<Glyph name="arrows-clockwise" />}>
          {PAGE.background}
        </Banner>
        <Steps current={4} />
        <RecordedElsewhereCards files={elsewhere} review={review} person={person} />
        {repeated ? (
          // Frame 237:34873 sets the two cards side by side.
          <div className="import-result">
            <CopyCard fileCount={review.preview.file_count} progress={result} finished />
            <ChangedSequencesCard
              person={person}
              folder={review.preview.card_label}
              result={result}
            />
          </div>
        ) : (
          <CopyCard fileCount={review.preview.file_count} progress={result} finished />
        )}
        <ResultCards result={result} card={card} carriesGps={review.preview.carries_gps} />
      </div>
    );
  }

  if (stage.kind === 'changed') {
    const { review, status } = stage;
    const card = cardName(review.preview.card_label);
    return (
      <div className="import-screen" ref={screen}>
        <PageHeader title={CHANGED.title(card)} description={CHANGED.subtitle} />
        <Steps current={3} />
        {stage.problem === undefined ? null : (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {stage.problem}
          </Banner>
        )}
        <ChangedCards
          status={status}
          card={card}
          busy={stage.busy}
          onRestore={() => {
            void restore(review, status);
          }}
          onChooseAnother={() => {
            // Another deployment comes with another visit, which step 2 offers among the
            // card's visits, so the reading forgets the visit and the answers tied to it.
            void read(forAnotherDeployment(review.choices, undefined), review);
          }}
          onReadAgain={() => {
            void read(review.choices, review);
          }}
        />
      </div>
    );
  }

  if (stage.kind === 'cancelled') {
    const { card, fileCount, left } = stage.cancelled;
    const copied = left.kind === 'whole' ? left.copied : undefined;
    return (
      <div className="import-screen" ref={screen}>
        <PageHeader
          title={CANCELLED.title(card)}
          description={CANCELLED.subtitle(copied, fileCount)}
          actions={
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="plus" />}
              onClick={startAgain}
            >
              {CANCELLED.again}
            </Button>
          }
        />
        <CancelledCard cancelled={stage.cancelled} />
      </div>
    );
  }

  if (stage.kind === 'stopped') {
    const card = cardName(stage.review.preview.card_label);
    return (
      <div className="import-screen" ref={screen}>
        <PageHeader
          title={STOPPED.title(card)}
          description={STOPPED.subtitle}
          actions={
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="arrows-clockwise" />}
              onClick={() => {
                void read(stage.review.choices);
              }}
            >
              {STOPPED.again}
            </Button>
          }
        />
        <StoppedCard result={stage.result} card={card} />
      </div>
    );
  }

  const review = stage.kind === 'review' ? stage : undefined;
  const busy = stage.kind === 'station' ? false : stage.busy;
  const { problem } = stage;
  const folderMissing = folder.trim() === '';
  return (
    <div className="import-screen" ref={screen}>
      <PageHeader title={PAGE.title} description={PAGE.description} />
      {review === undefined ? tabs : null}
      {review === undefined ? null : (
        <Banner tone={BannerTone.Info} icon={<Glyph name="arrows-clockwise" />}>
          {PAGE.background}
        </Banner>
      )}
      <Steps current={review === undefined ? 1 : 2} />
      {problem === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {problem}
        </Banner>
      )}
      {stage.kind === 'station' ? (
        <StationCard
          folder={stage.choices.folder}
          folderName={stage.folderName}
          stations={stage.stations}
          picked={stage.picked}
          saving={stage.saving}
          onPick={(picked) => {
            setStage({ ...stage, picked });
          }}
          onConfirm={(station) => {
            void saveStation(stage, station);
          }}
          onBack={() => {
            setStage({ kind: 'choose', busy: false });
          }}
        />
      ) : review === undefined ? (
        <form
          className="import-card import-choose"
          aria-labelledby="import-choose-title"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            setFolderTouched(true);
            if (!folderMissing) {
              void findStation(firstChoices(folder, timeLapse));
            }
          }}
        >
          <h2 id="import-choose-title" className="import-card__title">
            {CHOOSE.title}
          </h2>
          <p className="import-card__subtitle">{CHOOSE.subtitle}</p>
          <TextField
            label={CHOOSE.folder}
            icon={<Glyph name="stack" />}
            placeholder={CHOOSE.folderPlaceholder}
            value={folder}
            disabled={busy}
            check={
              folderTouched && folderMissing
                ? { kind: 'error', message: CHOOSE.folderMissing }
                : undefined
            }
            onChange={(event) => {
              setFolder(event.currentTarget.value);
            }}
          />
          <div className="import-choose__switch">
            <Switch
              label={CHOOSE.timeLapse}
              checked={timeLapse}
              disabled={busy}
              onCheckedChange={setTimeLapse}
            />
            <p className="import-card__note">{CHOOSE.timeLapseNote}</p>
          </div>
          <div>
            <Button
              variant={ButtonVariant.Primary}
              type="submit"
              icon={<Glyph name="search" />}
              busy={busy}
              disabled={busy}
            >
              {busy ? CHOOSE.reading : CHOOSE.read}
            </Button>
          </div>
        </form>
      ) : (
        <ReviewCards
          review={review.review}
          busy={busy}
          onRead={(choices) => {
            void read(choices, review.review);
          }}
          onChoose={(choices) => {
            setStage({ kind: 'review', review: { ...review.review, choices }, busy: false });
          }}
          onImport={() => {
            void importCard(review.review);
          }}
          onCancel={startAgain}
          onBack={() => {
            setStage({ kind: 'choose', busy: false });
          }}
        />
      )}
    </div>
  );
}

/** What the confirmation says beside the button that each blocker disables. */
const BLOCKER_TEXTS: Readonly<Record<Blocker, string>> = {
  [Blocker.Clock]: CLOCK.pending,
  [Blocker.Outside]: CONFIRM.outsideFirst,
  [Blocker.WithoutTime]: CONFIRM.withoutTimeFirst,
  [Blocker.OtherCamera]: CONFIRM.otherCameraFirst,
  [Blocker.OtherDeployment]: CONFIRM.otherDeploymentFirst,
  [Blocker.ArrivalPhoto]: CONFIRM.arrivalFirst,
};

// What the confirmation says of the files that this import copies (UC-14 main.3, V1 and V2).
function summaryOf(review: Review, toCopy: number): string {
  const { preview, choices, lists } = review;
  if (toCopy === 0) {
    // Nothing is left either because PACHA holds every file, or because she left out the rest.
    const answered = { preview, choices: { ...choices, withoutTime: undefined }, lists };
    return filesToCopy(answered) === 0 ? CONFIRM.allRecorded : CONFIRM.allLeftOut;
  }
  if (givenAgain(lists.otherDeployment, takingVisit(choices, preview).deployment)) {
    return CONFIRM.summaryAgain(toCopy);
  }
  return choices.timeLapse
    ? CONFIRM.summaryTimeLapse(toCopy)
    : CONFIRM.summary(toCopy, preview.sequence_count);
}

// What the interval's field says of a value that holds the import back (UC-14 E9). A long reading
// keeps the button disabled, so the field says that PACHA is reading the card (D-1106). The text
// names no interval, because after a failed preview the reading under way may use another one.
function intervalCheckOf(hold: IntervalHold | undefined, busy: boolean): FieldCheck | undefined {
  switch (hold) {
    case IntervalHold.Refused:
      return { kind: 'error', message: INTERVAL.invalid };
    case IntervalHold.Unread:
      return { kind: 'warning', message: busy ? INTERVAL.reading : INTERVAL.unread };
    case undefined:
      return undefined;
  }
}

/** What step 2 shows and offers. */
interface ReviewCardsProps {
  readonly review: Review;
  readonly busy: boolean;
  readonly onRead: (choices: ImportChoices) => void;
  /** Keeps an answer that changes nothing PACHA reads, such as leaving files out. */
  readonly onChoose: (choices: ImportChoices) => void;
  readonly onImport: () => void;
  readonly onCancel: () => void;
  readonly onBack: () => void;
}

/** The cards of step 2 and the confirmation of the import (UC-14 main.2 and main.3). */
function ReviewCards({
  review,
  busy,
  onRead,
  onChoose,
  onImport,
  onCancel,
  onBack,
}: ReviewCardsProps): ReactNode {
  const { choices, preview, clock, outside, visits, lists } = review;
  const stopping = blockers(preview, clock, choices, lists);
  const card = cardName(preview.card_label);
  const { arrival } = lists;
  const taking = takingVisit(choices, preview);
  const otherDeployment = filesInOtherDeployment(lists.otherDeployment, taking.deployment);
  // The field's text lives here, because the button waits for it too (UC-14 E9).
  const [intervalText, setIntervalText] = useState(String(choices.intervalSeconds));
  const intervalMessageId = useId();
  const hold = intervalHold(intervalText, choices.intervalSeconds);
  const intervalCheck = intervalCheckOf(hold, busy);
  const toCopy = filesToCopy(review);
  // A kept list outlives a change of visit, and the card under another deployment is a new one.
  const filesShownAgain = givenAgain(lists.otherDeployment, taking.deployment)
    ? (lists.toCopyAgain ?? [])
    : [];
  // The button names everything that holds it back, so a screen reader says why (D-1106).
  const reasons = [
    ...stopping.map((blocker) => `import-blocker-${blocker}`),
    ...(intervalCheck === undefined ? [] : [intervalMessageId]),
    ...(toCopy === 0 ? ['import-summary'] : []),
  ];
  return (
    <>
      <ReadCard preview={preview} />
      {filesShownAgain.length === 0 ? null : <ToCopyCard files={filesShownAgain} card={card} />}
      <VisitCard
        preview={preview}
        visits={visits}
        chosen={taking}
        busy={busy}
        onChooseVisit={(visit) => {
          onRead(chooseVisit(choices, preview, visit));
        }}
      />
      {preview.files_outside_period === 0 ? null : (
        <OutsideCard
          files={outside}
          count={preview.files_outside_period}
          here={choices.outsideHere}
          onHere={(here) => {
            onRead({ ...choices, outsideHere: here });
          }}
        />
      )}
      {lists.withoutTime.length === 0 ? null : (
        <WithoutTimeCard
          files={lists.withoutTime}
          card={card}
          choice={choices.withoutTime}
          onChoose={(withoutTime) => {
            onChoose({ ...choices, withoutTime });
          }}
        />
      )}
      {lists.otherCamera.length === 0 ? null : (
        <OtherCameraCard
          files={lists.otherCamera}
          options={otherCameraVisits(visits, taking)}
          placedIn={choices.otherCameraDeployment}
          busy={busy}
          onPlace={(deployment) => {
            onRead({ ...choices, otherCameraDeployment: deployment });
          }}
        />
      )}
      {otherDeployment.length === 0 ? null : (
        <OtherDeploymentCard
          files={otherDeployment}
          leftOut={choices.otherDeploymentLeftOut}
          onLeaveOut={() => {
            onChoose({ ...choices, otherDeploymentLeftOut: true });
          }}
        />
      )}
      {lists.sameName.length === 0 ? null : <SameNameCard groups={lists.sameName} />}
      {arrival === undefined ? null : (
        <ArrivalPhotoCard
          question={arrival}
          busy={busy}
          onAnswer={(showsTeam) => {
            onRead(answerArrivalPhoto(choices, arrival, showsTeam));
          }}
        />
      )}
      {clock === undefined || clock.jumps.length === 0 ? null : (
        <ClockCard
          clock={clock}
          fileCount={preview.file_count}
          choices={choices}
          busy={busy}
          onCorrect={(times) => {
            onRead({ ...choices, controlPhotoTimes: times, clockCorrected: true });
          }}
        />
      )}
      <IntervalCard
        preview={preview}
        choices={choices}
        busy={busy}
        text={intervalText}
        onText={setIntervalText}
        check={intervalCheck}
        messageId={intervalMessageId}
        onInterval={(intervalSeconds) => {
          onRead({ ...choices, intervalSeconds });
        }}
      />
      <section className="import-card" aria-labelledby="import-confirm-title">
        <h2 id="import-confirm-title" className="import-card__title">
          {CONFIRM.title}
        </h2>
        <p className="import-card__subtitle" id="import-summary">
          {summaryOf(review, toCopy)}
        </p>
        {stopping.map((blocker) => (
          <p key={blocker} className="import-blocker" id={`import-blocker-${blocker}`}>
            <span aria-hidden="true">
              <Glyph name="info" />
            </span>
            {BLOCKER_TEXTS[blocker]}
          </p>
        ))}
        <div className="import-actions">
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="download" />}
            disabled={busy || stopping.length > 0 || hold !== undefined || toCopy === 0}
            aria-describedby={reasons.join(' ') || undefined}
            onClick={onImport}
          >
            {CONFIRM.import}
          </Button>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="close" />}
            disabled={busy}
            onClick={onCancel}
          >
            {CONFIRM.cancel}
          </Button>
          <Button variant={ButtonVariant.Soft} disabled={busy} onClick={onBack}>
            {CONFIRM.back}
          </Button>
        </div>
      </section>
    </>
  );
}
