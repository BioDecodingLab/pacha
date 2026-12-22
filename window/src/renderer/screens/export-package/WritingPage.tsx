/**
 * The page that stands while the core writes the package (UC-11 main step 4).
 *
 * The export runs as background work, so the page follows its task and hands the task over when it
 * ends, whichever way it ends. The page offers no act on the export itself, only a new read after
 * one that failed: the work list of the Desktop shell cancels a task, and a cancel there ends
 * this page with the task's state (UC-50 V1).
 */

import { type ReactNode, useEffect, useEffectEvent } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { ProgressBar } from '../../components/ProgressBar.tsx';
import { type BackgroundTask, useExportTask } from './use-export-task.ts';
import { TEXTS, WRITING_TEXTS } from './texts.ts';

import './export-package.css';

/** The states in which the core no longer works on the task. */
const ENDED: ReadonlySet<BackgroundTask['state']> = new Set([
  'Finished',
  'Failed',
  'Interrupted',
  'Cancelled',
]);

/**
 * Tells whether the core stopped working on a task.
 *
 * @param task - A task of the background work.
 * @returns True for a task that finished, failed, was interrupted or was cancelled.
 */
export function hasEnded(task: BackgroundTask): boolean {
  return ENDED.has(task.state);
}

function stateLine(state: BackgroundTask['state']): string {
  switch (state) {
    case 'Queued':
      return WRITING_TEXTS.queued;
    case 'Stopping':
      return WRITING_TEXTS.stopping;
    default:
      return WRITING_TEXTS.running;
  }
}

/** What the page needs: whose task it follows and what it tells the screen. */
export interface WritingPageProps {
  /** The coordinator, whose background work the page reads. */
  readonly member: PersonId;
  /** The export tasks that the list held before the call, which the page ignores. */
  readonly known: ReadonlySet<string>;
  /** Called once with the task when the core stops working on it. */
  readonly onEnded: (task: BackgroundTask) => void;
  /** Called when the page shows no failed read and the focus is on the document's body. */
  readonly onFocusLost: () => void;
}

/**
 * Draws the page and watches the task.
 *
 * @param props - The coordinator, the tasks to ignore, the handler of the task's end and the
 * handler of a lost focus.
 * @returns The page.
 */
export function WritingPage({ member, known, onEnded, onFocusLost }: WritingPageProps): ReactNode {
  const { task, failure, reread } = useExportTask(member, known);
  const settle = useEffectEvent(() => {
    if (task !== undefined && hasEnded(task)) {
      onEnded(task);
    }
  });
  // The effect runs when the task's identity or state changes, so a list that repeats the same
  // finished task calls the handler once.
  useEffect(() => {
    settle();
  }, [task?.task, task?.state]);
  const failed = failure !== undefined;
  const keepPlace = useEffectEvent(() => {
    if (document.activeElement === document.body) {
      onFocusLost();
    }
  });
  // «Volver a intentarlo» goes once a read answers, and a focus that it held falls to the page's
  // body, where a keyboard loses its place (WCAG 2.2, 2.4.3, D-1106).
  useEffect(() => {
    if (!failed) {
      keepPlace();
    }
  }, [failed]);
  const total = task?.units_total ?? 0;
  return (
    <>
      <PageHeader title={WRITING_TEXTS.title} description={WRITING_TEXTS.description} />
      {failure === undefined ? null : (
        // The core announces no change after its last one, so a read that failed then needs
        // her own retry, or the page would wait for ever.
        <div className="export__failure">
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
            {WRITING_TEXTS.readFailed}
          </Banner>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="arrows-clockwise" />}
            onClick={reread}
          >
            {TEXTS.retry}
          </Button>
        </div>
      )}
      <section className="export__card export__writing" aria-label={WRITING_TEXTS.title}>
        <p className="export__writing-state" role="status">
          {task === undefined ? WRITING_TEXTS.waiting : stateLine(task.state)}
        </p>
        {total > 0 ? (
          <ProgressBar label={WRITING_TEXTS.progress} done={task?.units_done ?? 0} total={total} />
        ) : null}
      </section>
    </>
  );
}
