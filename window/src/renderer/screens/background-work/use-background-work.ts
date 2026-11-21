/**
 * Reads the person's background work from the core and acts on its tasks (UC-50).
 *
 * The hook reads the list through `list_background_tasks` once, then again each time the core's
 * socket announces that the list changed, so a task appears within a second of its start
 * (QA-9, D-1059). Each act calls its operation and reads the list again, because the core
 * alone decides the new state of a task.
 */

import { useCallback, useEffect, useState } from 'react';

import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useCurrentPerson } from '../../api/current-person.tsx';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import type { BackgroundTask } from './task-view.ts';

/** What the window knows of the list. */
export const ListState = {
  /** The first answer has not come yet. */
  Loading: 'loading',
  /** The list is known. */
  Ready: 'ready',
  /** No core answers, or the core refused the read. */
  Unavailable: 'unavailable',
  /** No person has entered with her account, so no list exists to read. */
  NoPerson: 'no-person',
} as const;

/** One of the states of the list. */
export type ListState = (typeof ListState)[keyof typeof ListState];

interface Listing {
  readonly state: ListState;
  readonly tasks: readonly BackgroundTask[];
}

/** The three acts on a task that this screen offers (UC-50 V1, V2, V4). */
export const TaskAct = {
  Cancel: '/desktop_shell/cancel_task',
  Retry: '/desktop_shell/retry_task',
  Dismiss: '/desktop_shell/dismiss_task',
} as const;

/** One of the acts on a task. */
export type TaskAct = (typeof TaskAct)[keyof typeof TaskAct];

/** One of the ways a call to the core ends. */
export type CallEnd = (typeof CallOutcome)[keyof typeof CallOutcome];

/**
 * What the core said before a cancel: the hours of finished work that the cancel throws away,
 * null when it throws nothing away, or how the read failed. A failed read is no «nothing to
 * warn about», since the window then cannot tell (UC-50 V1.1).
 */
export type CancelWarning =
  | { readonly outcome: typeof CallOutcome.Done; readonly hours: string | null }
  | { readonly outcome: Exclude<CallEnd, typeof CallOutcome.Done> };

/** The list and the acts on it. */
export interface BackgroundWork {
  /** What the window knows of the list. */
  readonly state: ListState;
  /** The tasks, in the core's order; empty until the list is ready. */
  readonly tasks: readonly BackgroundTask[];
  /**
   * Runs one act on a task, then reads the list again.
   *
   * @returns How the call ended; «not-sent» also before a person has entered.
   */
  readonly act: (act: TaskAct, task: string) => Promise<CallEnd>;
  /**
   * Asks how many hours of finished work cancelling the task throws away. A failed read also
   * reads the list again, since the task may have changed.
   *
   * @returns The hours, or null when the cancel throws nothing away, or the failure.
   */
  readonly cancelWarning: (task: string) => Promise<CancelWarning>;
}

/**
 * Follows the person's background work.
 *
 * @returns The list, its state and the acts on it.
 */
export function useBackgroundWork(): BackgroundWork {
  const api = useLocalApi();
  const member = useCurrentPerson();
  const [listing, setListing] = useState<Listing>({ state: ListState.Loading, tasks: [] });
  // Each announcement of the core raises the revision, and the effect reads the list again.
  const [revision, setRevision] = useState(0);
  const reread = useCallback(() => {
    setRevision((count) => count + 1);
  }, []);

  useEffect(() => {
    if (member === undefined) {
      return undefined;
    }
    // An answer that arrives after a newer read started, or after the screen left, is dropped,
    // so a slow answer never replaces a fresher list.
    let current = true;
    void api.call('/desktop_shell/list_background_tasks', { member }).then((result) => {
      if (current) {
        setListing(
          result.outcome === CallOutcome.Done
            ? { state: ListState.Ready, tasks: result.answer }
            : { state: ListState.Unavailable, tasks: [] },
        );
      }
    });
    return () => {
      current = false;
    };
  }, [api, member, revision]);
  useListChanges(ShellList.BackgroundTasks, reread);

  const act = useCallback(
    async (path: TaskAct, task: string): Promise<CallEnd> => {
      if (member === undefined) {
        return CallOutcome.NotSent;
      }
      const result = await api.call(path, { member, task });
      reread();
      return result.outcome;
    },
    [api, member, reread],
  );

  const cancelWarning = useCallback(
    async (task: string): Promise<CancelWarning> => {
      if (member === undefined) {
        return { outcome: CallOutcome.NotSent };
      }
      const result = await api.call('/desktop_shell/get_cancel_warning', { member, task });
      if (result.outcome !== CallOutcome.Done) {
        reread();
        return { outcome: result.outcome };
      }
      return { outcome: CallOutcome.Done, hours: result.answer?.hours_thrown_away ?? null };
    },
    [api, member, reread],
  );

  return member === undefined
    ? { state: ListState.NoPerson, tasks: [], act, cancelWarning }
    : { state: listing.state, tasks: listing.tasks, act, cancelWarning };
}
