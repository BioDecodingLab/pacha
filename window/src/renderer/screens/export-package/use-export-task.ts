/**
 * Follows the background task of the export that this screen started (UC-11 main step 4).
 *
 * `export_package` returns once the core lists the work, so the screen learns that the package
 * is written, or why it is not, from the task that the Desktop shell lists (D-1059). The core runs
 * one export at a time, so the task is the one of kind Export that the list did not hold before
 * the call.
 */

import { useCallback, useEffect, useState } from 'react';

import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { failureText } from './calls.ts';

/** One background task, as the Desktop shell lists it. */
export type BackgroundTask = components['schemas']['BackgroundTask'];

/** What the page knows of the export's task. */
export interface ExportTask {
  /** The task, or none while the core has not listed it. */
  readonly task: BackgroundTask | undefined;
  /** The words of the last read that failed; empty while the reads answer. */
  readonly failure: string | undefined;
  /** Reads the list again, as a person asks after a read that failed. */
  readonly reread: () => void;
}

/**
 * Finds the task of the export among the listed tasks.
 *
 * @param tasks - What `list_background_tasks` gave.
 * @param known - The identifiers of the export tasks that the list held before the call.
 * @returns The first export task that is new, or none.
 */
export function newExportTask(
  tasks: readonly BackgroundTask[],
  known: ReadonlySet<string>,
): BackgroundTask | undefined {
  return tasks.find(({ kind, task }) => kind === 'Export' && !known.has(task));
}

/**
 * Lists the identifiers of the export tasks of the background work.
 *
 * @param tasks - What `list_background_tasks` gave.
 * @returns The identifiers, which `newExportTask` takes as the tasks to ignore.
 */
export function exportTasksOf(tasks: readonly BackgroundTask[]): ReadonlySet<string> {
  return new Set(tasks.filter(({ kind }) => kind === 'Export').map(({ task }) => task));
}

/**
 * Follows the export's task, reading the list once and again each time the core announces it.
 *
 * @param member - The coordinator.
 * @param known - The export tasks that existed before the call, which the hook ignores.
 * @returns The task, the failure of the last read and the way to read again.
 */
export function useExportTask(member: PersonId, known: ReadonlySet<string>): ExportTask {
  const api = useLocalApi();
  const [state, setState] = useState<Omit<ExportTask, 'reread'>>({
    task: undefined,
    failure: undefined,
  });
  const [revision, setRevision] = useState(0);
  const reread = useCallback(() => {
    setRevision((count) => count + 1);
  }, []);

  useEffect(() => {
    // An answer that arrives after a newer read started, or after the page left, is dropped, so
    // a slow answer never replaces a fresher list.
    let current = true;
    void api.call('/desktop_shell/list_background_tasks', { member }).then((result) => {
      if (!current) {
        return;
      }
      if (result.outcome === CallOutcome.Done) {
        setState({ task: newExportTask(result.answer, known), failure: undefined });
      } else {
        setState((now) => ({ task: now.task, failure: failureText(result) }));
      }
    });
    return () => {
      current = false;
    };
  }, [api, member, known, revision]);
  useListChanges(ShellList.BackgroundTasks, reread);
  return { ...state, reread };
}
