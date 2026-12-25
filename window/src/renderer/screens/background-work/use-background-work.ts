/**
 * Reads the person's background work from the core and acts on its tasks (UC-50).
 *
 * The hook reads the list through `list_background_tasks` once, then again each time the core's
 * socket announces that the list changed, so a task appears within a second of its start
 * (QA-9, D-1059). Each act calls its operation and reads the list again, because the core
 * alone decides the new state of a task.
 */

import { useCallback, useEffect, useRef, useState } from 'react';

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
  /** The person whose list this is; undefined before the first answer. */
  readonly member: string | undefined;
  readonly state: ListState;
  readonly tasks: readonly BackgroundTask[];
}

// What the window knows before the person's first answer. It also stands while another person's
// list is the last one read, so no pill shows her the tasks of that person (UC-50 main.2).
const UNREAD: Listing = { member: undefined, state: ListState.Loading, tasks: [] };

// A restart is waited for only while the list still shows its task cancelled. A task that moved
// on and was cancelled again offers the restart again (UC-50 V5.1).
function stillCancelled(
  accepted: ReadonlySet<string>,
  tasks: readonly BackgroundTask[],
): ReadonlySet<string> {
  return new Set(
    tasks
      .filter((task) => task.state === 'Cancelled' && accepted.has(task.task))
      .map((task) => task.task),
  );
}

/** The four acts on a task that this screen offers (UC-50 V1, V2, V4, V5). */
export const TaskAct = {
  Cancel: '/desktop_shell/cancel_task',
  Retry: '/desktop_shell/retry_task',
  Dismiss: '/desktop_shell/dismiss_task',
  StartAgain: '/media/restart_photo_transfer',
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
  /** The cancelled transfers whose restart the core accepted and the list does not show yet. */
  readonly restarted: ReadonlySet<string>;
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
  const [listing, setListing] = useState<Listing>(UNREAD);
  const [restarted, setRestarted] = useState<ReadonlySet<string>>(new Set());
  // The read of the list in force, which every announcement and every act asks for again.
  const readAgain = useRef<() => void>(() => undefined);
  const reread = useCallback(() => {
    readAgain.current();
  }, []);

  useEffect(() => {
    if (member === undefined) {
      return undefined;
    }
    // One read runs at a time, and a change heard during it asks for one more read after it. A
    // run that reports unit by unit announces faster than a read returns, so dropping each
    // overtaken answer would leave the list unchanged until the run ended (QA-9, D-1059). An
    // answer that arrives after the screen left, or for another person, is dropped.
    let current = true;
    let reading = false;
    let asked = 0;
    const read = async (): Promise<void> => {
      asked += 1;
      if (reading) {
        return;
      }
      reading = true;
      let answered = 0;
      while (answered < asked) {
        answered = asked;
        const result = await api.call('/desktop_shell/list_background_tasks', { member });
        // The screen left, or another person entered, so no later read of this one counts.
        if (!current) {
          return;
        }
        if (result.outcome === CallOutcome.Done) {
          setListing({ member, state: ListState.Ready, tasks: result.answer });
          setRestarted((accepted) => stillCancelled(accepted, result.answer));
        } else {
          setListing({ member, state: ListState.Unavailable, tasks: [] });
        }
      }
      reading = false;
    };
    readAgain.current = () => {
      void read();
    };
    readAgain.current();
    return () => {
      current = false;
      // Once the person leaves, a change of the list must not read it in her name.
      readAgain.current = () => undefined;
    };
  }, [api, member]);
  useListChanges(ShellList.BackgroundTasks, reread);

  const act = useCallback(
    async (path: TaskAct, task: string): Promise<CallEnd> => {
      if (member === undefined) {
        return CallOutcome.NotSent;
      }
      const result = await api.call(path, { member, task });
      if (path === TaskAct.StartAgain && result.outcome === CallOutcome.Done) {
        setRestarted((accepted) => new Set(accepted).add(task));
      }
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

  const { state, tasks } = listing.member === member ? listing : UNREAD;
  return member === undefined
    ? { state: ListState.NoPerson, tasks: [], restarted, act, cancelWarning }
    : { state, tasks, restarted, act, cancelWarning };
}
