/**
 * The dialog «Lo que PACHA está haciendo» of the Figma frame «Trabajo en segundo plano (UC-50)»
 * [51:2836] and its case screens [398:88275]: the person's tasks on this computer, filtered by
 * state, each with its progress and the acts that the core offers (UC-50 main, V1 to V5, E1, E2).
 *
 * The dialog is a Radix Primitives dialog, so the focus stays inside it while it is open, Escape
 * closes it, and the focus goes back to the pill that opened it (D-1106).
 */

import { Dialog, ToggleGroup } from 'radix-ui';
import { type ReactNode, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { ProgressBar, ProgressTone } from '../../components/ProgressBar.tsx';
import '../../components/choice-chips.css';
import '../../components/dialog.css';
import { WorkGlyph } from './glyphs.tsx';
import {
  type BackgroundTask,
  countsOf,
  hasProgress,
  hoursText,
  isCancelledRun,
  metaLineOf,
  progressWarns,
  restartedLineOf,
  stateLabelOf,
  TaskFilter,
  tasksOf,
} from './task-view.ts';
import { cancelWarningText, TASK_TITLE, WARNING_BUTTONS, WORK } from './texts.ts';
import { type BackgroundWork, type CallEnd, ListState, TaskAct } from './use-background-work.ts';
import './background-work.css';

/** What the dialog shows and does. */
export interface BackgroundWorkDialogProps {
  /** Whether the dialog is open. */
  readonly open: boolean;
  /** Called when the dialog asks to close: «Cerrar», the cross, Escape or a click outside. */
  readonly onOpenChange: (open: boolean) => void;
  /** The list and the acts on it, which the top bar's pill shares with the dialog. */
  readonly work: BackgroundWork;
  /** The present, which tells how long a finished task stays listed; tests fix it. */
  readonly now?: Date | undefined;
}

const FILTERS: readonly { readonly value: TaskFilter; readonly label: string }[] = [
  { value: TaskFilter.All, label: WORK.filterAll },
  { value: TaskFilter.Active, label: WORK.filterActive },
  { value: TaskFilter.Finished, label: WORK.filterFinished },
  { value: TaskFilter.Failed, label: WORK.filterFailed },
];

function isTaskFilter(value: string): value is TaskFilter {
  return FILTERS.some((filter) => filter.value === value);
}

// The band after an act says only what the window knows: the core refused it, or no answer came
// from the core or from the main process. A refusal may mean that the task changed meanwhile,
// or that the core could not write, so the band names no cause.
const ACT_BAND: Readonly<Record<CallEnd, string | undefined>> = {
  [CallOutcome.Done]: undefined,
  [CallOutcome.Refused]: WORK.actionRefused,
  [CallOutcome.CoreUnavailable]: WORK.actionUnanswered,
  [CallOutcome.NotSent]: WORK.actionUnanswered,
};

// The badge's colour repeats what its text says: amber for work under way or a failure that
// waits for the person, green for a finished task, grey for a cancelled one (D-1106).
function badgeToneOf(task: BackgroundTask): BadgeTone {
  if (task.state === 'Finished') {
    return BadgeTone.Success;
  }
  return task.state === 'Cancelled' || isCancelledRun(task) ? BadgeTone.Neutral : BadgeTone.Warning;
}

/**
 * Draws the dialog over a veil.
 *
 * @param props - The state, the list and the handler of closing.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function BackgroundWorkDialog({
  open,
  onOpenChange,
  work,
  now,
}: BackgroundWorkDialogProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog work-dialog"
            // The pill of the top bar opens the dialog from outside Radix's trigger, so the
            // dialog notes the control that held the focus and returns the focus to it when it
            // closes, as ConfirmDialog does (WCAG 2.2, criterion 2.4.3).
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            {/* Radix removes the content whenever the dialog closes, so each opening starts on
                «Todas» with no warning left open from the last one. */}
            <WorkPanel work={work} now={now ?? new Date()} />
            <Dialog.Close className="dialog__close" aria-label="Cerrar el diálogo">
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/**
 * Draws the head, the filter, the list, the footnote and «Cerrar» of one opening.
 *
 * @param props - The list and the present.
 * @param props.work - The list and the acts on it.
 * @param props.now - The present.
 * @returns The dialog's content.
 */
function WorkPanel({
  work,
  now,
}: {
  readonly work: BackgroundWork;
  readonly now: Date;
}): ReactNode {
  const [filter, setFilter] = useState<TaskFilter>(TaskFilter.All);
  const [band, setBand] = useState<string | undefined>(undefined);
  const counts = countsOf(work.tasks);
  const shown = tasksOf(work.tasks, filter);

  const act = async (path: TaskAct, task: string): Promise<void> => {
    setBand(ACT_BAND[await work.act(path, task)]);
  };

  return (
    <div className="work-dialog__body">
      <div className="dialog__head">
        <span className="dialog__icon work-dialog__icon" aria-hidden="true">
          <WorkGlyph name="arrows-clockwise" />
        </span>
        <div className="dialog__texts">
          <Dialog.Title className="dialog__title">{WORK.title}</Dialog.Title>
          <Dialog.Description className="dialog__description">
            {WORK.description}
          </Dialog.Description>
        </div>
      </div>
      <ToggleGroup.Root
        type="single"
        className="choice-chips work-filter"
        aria-label={WORK.filterLabel}
        value={filter}
        onValueChange={(value) => {
          // A click on the chosen chip would leave no chip chosen, so the filter stays.
          if (isTaskFilter(value)) {
            setFilter(value);
          }
        }}
      >
        {FILTERS.map(({ value, label }) => (
          <ToggleGroup.Item key={value} value={value} className="choice-chip work-filter__chip">
            {/* The space keeps the chip's name «Terminadas 2» for a screen reader; the flex
                layout drops it from the drawing, where the gap sets the space. */}
            {label} <span className="work-filter__count">{counts[value]}</span>
          </ToggleGroup.Item>
        ))}
      </ToggleGroup.Root>
      {band === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {band}
        </Banner>
      )}
      <ListBody work={work} shown={shown} now={now} onAct={act} onBand={setBand} />
      <p className="work-dialog__footnote">{WORK.footnote}</p>
      <ActionBar placement={ActionBarPlacement.Screen}>
        <Dialog.Close asChild>
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="close" />}>
            {WORK.close}
          </Button>
        </Dialog.Close>
      </ActionBar>
    </div>
  );
}

interface ListBodyProps {
  readonly work: BackgroundWork;
  readonly shown: readonly BackgroundTask[];
  readonly now: Date;
  readonly onAct: (path: TaskAct, task: string) => Promise<void>;
  /** Shows a band above the list, or removes it with undefined. */
  readonly onBand: (text: string | undefined) => void;
}

/**
 * Draws the list, or what the window knows instead of it.
 *
 * @param props - The list's state, the tasks of the filter, the present and the act.
 * @returns The list, a waiting line or the reason no list shows.
 */
function ListBody({ work, shown, now, onAct, onBand }: ListBodyProps): ReactNode {
  switch (work.state) {
    case ListState.Loading:
      return (
        <p className="work-dialog__status" role="status">
          {WORK.loading}
        </p>
      );
    case ListState.Unavailable:
    case ListState.NoPerson:
      return (
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {WORK.coreUnavailable}
        </Banner>
      );
    case ListState.Ready:
      return shown.length === 0 ? (
        <p className="work-dialog__status">{WORK.emptyList}</p>
      ) : (
        <ul className="work-list" aria-label={WORK.title}>
          {shown.map((task) => (
            <TaskRow
              key={task.task}
              task={task}
              now={now}
              work={work}
              onAct={onAct}
              onBand={onBand}
            />
          ))}
        </ul>
      );
  }
}

interface TaskRowProps {
  readonly task: BackgroundTask;
  readonly now: Date;
  readonly work: BackgroundWork;
  readonly onAct: (path: TaskAct, task: string) => Promise<void>;
  readonly onBand: (text: string | undefined) => void;
}

/**
 * Draws one task: its title, state, acts, grey line, progress and, after «Cancelar» on an
 * evaluation, the warning of the hours that the cancel throws away (UC-50 V1.1).
 *
 * @param props - The task, the present and the acts.
 * @returns One item of the list.
 */
function TaskRow({ task, now, work, onAct, onBand }: TaskRowProps): ReactNode {
  const [warning, setWarning] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const title = TASK_TITLE[task.kind];
  // The list may show a restarted transfer cancelled for minutes, so the row says that the core
  // accepted the restart and offers it no second time (UC-50 V5.1).
  const restartAccepted = work.restarted.has(task.task);
  const offersRestart = task.offered.includes('StartAgain');

  const run = async (path: TaskAct): Promise<void> => {
    setBusy(true);
    await onAct(path, task.task);
    setBusy(false);
  };

  const cancel = async (): Promise<void> => {
    setBusy(true);
    const answer = await work.cancelWarning(task.task);
    setBusy(false);
    if (answer.outcome !== CallOutcome.Done) {
      // Without the core's answer the window cannot tell whether the cancel throws finished
      // runs away, so it cancels nothing rather than skip the warning of UC-50 V1.1.
      onBand(WORK.cancelUnchecked);
    } else if (answer.hours === null) {
      await run(TaskAct.Cancel);
    } else {
      onBand(undefined);
      setWarning(answer.hours);
    }
  };

  const evaluation = task.kind === 'Evaluation';
  return (
    <li className="work-task">
      <div className="work-task__head">
        <h3 className="work-task__title">{title}</h3>
        <Badge tone={badgeToneOf(task)} dot={badgeToneOf(task) !== BadgeTone.Neutral}>
          {stateLabelOf(task)}
        </Badge>
        <div className="work-task__acts">
          {task.offered.includes('Cancel') && warning === undefined ? (
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="close" />}
              busy={busy}
              aria-label={`${WORK.cancel}: ${title}`}
              onClick={() => void cancel()}
            >
              {WORK.cancel}
            </Button>
          ) : null}
          {offersRestart && !restartAccepted ? (
            <Button
              variant={ButtonVariant.Text}
              busy={busy}
              aria-label={`${WORK.startAgain}: ${title}`}
              onClick={() => void run(TaskAct.StartAgain)}
            >
              {WORK.startAgain}
            </Button>
          ) : null}
          {task.offered.includes('Retry') ? (
            <Button
              variant={ButtonVariant.Text}
              busy={busy}
              aria-label={`${WORK.retry}: ${title}`}
              onClick={() => void run(TaskAct.Retry)}
            >
              {WORK.retry}
            </Button>
          ) : null}
          {task.offered.includes('Dismiss') ? (
            <Button
              variant={ButtonVariant.Text}
              busy={busy}
              aria-label={`${WORK.dismiss}: ${title}`}
              onClick={() => void run(TaskAct.Dismiss)}
            >
              {WORK.dismiss}
            </Button>
          ) : null}
        </div>
      </div>
      {/* The line of a transfer that can start again is a status, so a screen reader hears
          what changed after the button went (WCAG 2.2, criterion 4.1.3). */}
      <p className="work-task__meta" role={offersRestart ? 'status' : undefined}>
        {restartAccepted ? restartedLineOf(task) : metaLineOf(task, now)}
      </p>
      {hasProgress(task) && task.units_done !== null && task.units_total !== null ? (
        <ProgressBar
          label={title}
          done={task.units_done}
          total={task.units_total}
          tone={progressWarns(task) ? ProgressTone.Error : ProgressTone.Success}
        />
      ) : null}
      {warning === undefined ? null : (
        <div className="work-task__warning">
          <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />} role="alert">
            {cancelWarningText(hoursText(warning))}
          </Banner>
          <div className="work-task__warning-acts">
            <Button
              variant={ButtonVariant.Soft}
              onClick={() => {
                setWarning(undefined);
              }}
            >
              {evaluation ? WARNING_BUTTONS.keepEvaluation : WARNING_BUTTONS.keep}
            </Button>
            <Button
              variant={ButtonVariant.Text}
              busy={busy}
              onClick={() => {
                setWarning(undefined);
                void run(TaskAct.Cancel);
              }}
            >
              {evaluation ? WARNING_BUTTONS.cancelEvaluation : WARNING_BUTTONS.cancel}
            </Button>
          </div>
        </div>
      )}
    </li>
  );
}
