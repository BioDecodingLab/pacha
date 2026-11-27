/**
 * The screen «Tarjetas y medios», where a coordinator imports a card (UC-14).
 *
 * The coordinator gives the card's folder, sees what PACHA read on it before anything is copied,
 * confirms, follows the copy and reads the result. The screen follows the Figma frames of UC-14:
 * 791:107161 and 791:106029 for what PACHA read, 894:118775 for files outside the period, and
 * 56:3974 and 886:116844 for the copy, its result and a cut copy (D-1117). The files that the
 * import sets apart, and a deployment that another computer changes meanwhile, take the cards of
 * `SetApartCards.tsx` (UC-14 E5 to E19).
 *
 * The copy and its result do not show the files of another computer's import (UC-14 E16) yet.
 * list_files_recorded_by_other_import also gives the files that this import recorded, and its
 * answer names no computer, so every ordinary copy would claim that another computer recorded her
 * own files. The cards of E16 wait for a query that leaves out the import in hand.
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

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
import { Switch } from '../../components/Switch.tsx';
import { TextField } from '../../components/TextField.tsx';
import {
  answerArrivalPhoto,
  asksArrivalPhoto,
  Blocker,
  blockers,
  type CardLists,
  cardVisits,
  chooseVisit,
  confirmationOf,
  CopyStand,
  copyStand,
  deploymentChanged,
  filesInOtherDeployment,
  firstChoices,
  forAnotherDeployment,
  type ImportChoices,
  leftFilesBehind,
  otherCameraVisits,
  previewRequest,
  type Reading,
  takingVisit,
} from './import-flow.ts';
import { CopyCard, ResultCards, StoppedCard } from './ImportStep.tsx';
import {
  cardName,
  ClockCard,
  IntervalCard,
  OutsideCard,
  ReadCard,
  VisitCard,
} from './ReviewStep.tsx';
import {
  ArrivalPhotoCard,
  ChangedCards,
  OtherCameraCard,
  OtherDeploymentCard,
  SameNameCard,
  WithoutTimeCard,
} from './SetApartCards.tsx';
import { CHANGED, CHOOSE, CLOCK, CONFIRM, COPY, PAGE, PROBLEMS, RESULT, STOPPED } from './texts.ts';
import './import-card.css';

type Schemas = components['schemas'];
type CardImportResult = Schemas['CardImportResult'];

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

/** Where the import stands, which decides what the screen shows. */
type Stage =
  | { readonly kind: 'choose'; readonly busy: boolean; readonly problem?: string | undefined }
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
  | { readonly kind: 'cancelled'; readonly card: string };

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
      const byStatus: Readonly<Record<number, string>> = {
        403: PROBLEMS.role,
        404: PROBLEMS.unknown,
        422: PROBLEMS.input,
        501: PROBLEMS.notBuilt,
        503: PROBLEMS.unavailable,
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

/**
 * Draws the import of a card, from the folder to the result.
 *
 * @returns The screen.
 */
export function ImportCardScreen(): ReactNode {
  const person = useCurrentPerson();
  return person === undefined ? (
    <div className="import-screen">
      <PageHeader title={PAGE.title} description={PAGE.description} />
      <EmptyState icon={<Glyph name="hand" />} title={PAGE.noPersonTitle} headingLevel={2}>
        {PAGE.noPerson}
      </EmptyState>
    </div>
  ) : (
    <ImportFlow person={person} />
  );
}

/** The import for one person, who acts as the coordinator. */
function ImportFlow({ person }: { readonly person: string }): ReactNode {
  const api = useLocalApi();
  const [folder, setFolder] = useState('');
  const [timeLapse, setTimeLapse] = useState(false);
  const [folderTouched, setFolderTouched] = useState(false);
  const [stage, setStage] = useState<Stage>({ kind: 'choose', busy: false });
  // The cancellation is noted outside React's state, because the import's call reads it after
  // its long await, when the state it closed over is old.
  const cancelled = useRef(false);
  const screen = useRef<HTMLDivElement>(null);
  const wasCancelled = (): boolean => cancelled.current;

  // Each new step moves the focus to the page's heading, so a screen reader announces where the
  // import stands and the keyboard starts from the top of the step (WCAG 2.2, 2.4.3, D-1106).
  useEffect(() => {
    const heading = screen.current?.querySelector('h1');
    if (heading !== null && heading !== undefined && stage.kind !== 'choose') {
      heading.tabIndex = -1;
      heading.focus();
    }
  }, [stage.kind]);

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
      kept === undefined
        ? answerOf(await api.call('/media/list_files_in_other_deployment', folder))
        : { ok: true as const, answer: kept.otherDeployment };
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
    return {
      ok: true,
      answer: {
        withoutTime: withoutTime.answer,
        sameName: sameName.answer,
        otherDeployment: otherDeployment.answer,
        otherCamera: otherCamera.answer,
        arrival: arrival.answer,
      },
    };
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

  async function readTaskState(task: string): Promise<Schemas['TaskState'] | undefined> {
    const read = await api.call('/desktop_shell/get_background_task', { member: person, task });
    return read.outcome === CallOutcome.Done ? read.answer.state : undefined;
  }

  // Gives the stage that a copy reaches once the screen knows how it stands.
  function stageAfterCopy(review: Review, stand: CopyStand, result?: CardImportResult): Stage {
    const card = cardName(review.preview.card_label);
    if (stand === CopyStand.Imported && result !== undefined) {
      return { kind: 'imported', review, result };
    }
    if (stand === CopyStand.Cut && result !== undefined) {
      return { kind: 'stopped', review, result };
    }
    if (stand === CopyStand.Cancelled) {
      return { kind: 'cancelled', card };
    }
    return { kind: 'review', review, busy: false, problem: PROBLEMS.fault };
  }

  // Reads the import's figures again; once the answer of import_card was lost, it also reads the
  // import's task, which alone says whether the copy still runs, ended, stopped or was cancelled.
  async function follow(review: Review, lost: boolean, knownTask?: string): Promise<void> {
    const read = await readResult(review);
    const result = read.ok ? read.answer : undefined;
    const task = result?.import_task ?? knownTask;
    const state = lost && task !== undefined ? await readTaskState(task) : undefined;
    const stand = lost ? copyStand(state, result) : CopyStand.Copying;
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
    cancelled.current = false;
    setStage({ kind: 'copying', review, progress: undefined, lost: false });
    const copy = await api.call('/media/import_card', {
      coordinator: person,
      confirmation: confirmationOf(review.choices, review.preview, review.outside, review.lists),
    });
    // The flag changes while the call awaits, which a direct read of it would hide from the
    // type checker, so a function reads it.
    if (wasCancelled()) {
      setStage({ kind: 'cancelled', card: cardName(review.preview.card_label) });
      return;
    }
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
    // The core answers a copy that the disk or the card cut with a fault (500), after it marked
    // the file in hand unverified. A refusal, such as the lack of room (E8), sends her back to
    // step 2 with its reason.
    if (deploymentChanged(copy) && (await showChange(review))) {
      return;
    }
    const cut = copy.outcome === CallOutcome.Refused && copy.refusal.status === 500;
    const result = copy.outcome === CallOutcome.Done || cut ? await readResult(review) : undefined;
    if (copy.outcome === CallOutcome.Done && result?.ok === true) {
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
      void follow(stage.review, stage.lost, stage.progress?.import_task);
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
              cancelled.current = true;
              void cancelTask(task).then((problem) => {
                if (problem !== undefined) {
                  cancelled.current = false;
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
    return (
      <div className="import-screen" ref={screen}>
        <PageHeader
          title={RESULT.title(card)}
          description={RESULT.subtitle(result.media_copied, result.files_left_out.length)}
          actions={
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="plus" />}
              onClick={startAgain}
            >
              {RESULT.another}
            </Button>
          }
        />
        <Banner tone={BannerTone.Info} icon={<Glyph name="arrows-clockwise" />}>
          {PAGE.background}
        </Banner>
        <Steps current={4} />
        <CopyCard fileCount={review.preview.file_count} progress={result} finished />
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
  const busy = stage.kind === 'review' || stage.kind === 'choose' ? stage.busy : false;
  const problem = stage.kind === 'review' || stage.kind === 'choose' ? stage.problem : undefined;
  const folderMissing = folder.trim() === '';
  return (
    <div className="import-screen" ref={screen}>
      <PageHeader title={PAGE.title} description={PAGE.description} />
      {stage.kind === 'cancelled' ? (
        <Banner tone={BannerTone.Success} icon={<Glyph name="check" />} role="status">
          {STOPPED.cancelled(stage.card)}
        </Banner>
      ) : null}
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
      {review === undefined ? (
        <form
          className="import-card import-choose"
          aria-labelledby="import-choose-title"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            setFolderTouched(true);
            if (!folderMissing) {
              void read(firstChoices(folder, timeLapse));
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
  return (
    <>
      <ReadCard preview={preview} />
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
        onInterval={(intervalSeconds) => {
          onRead({ ...choices, intervalSeconds });
        }}
      />
      <section className="import-card" aria-labelledby="import-confirm-title">
        <h2 id="import-confirm-title" className="import-card__title">
          {CONFIRM.title}
        </h2>
        <p className="import-card__subtitle">
          {choices.timeLapse
            ? CONFIRM.summaryTimeLapse(preview.file_count)
            : CONFIRM.summary(preview.file_count, preview.sequence_count)}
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
            disabled={busy || stopping.length > 0}
            aria-describedby={
              stopping.map((blocker) => `import-blocker-${blocker}`).join(' ') || undefined
            }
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
