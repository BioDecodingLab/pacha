/**
 * The files that do not count, read with `list_refused_acts`, which only a coordinator may call
 * (D-190; UC-10 E18.1, E23.1).
 *
 * A revoked key's file or an act outside a role raises no notice on a coordinator's computer, so
 * the list is read again when an exchange changes the background work as well as the notices.
 */

import { useCallback, useEffect, useState } from 'react';

import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { type RefusedFile, refusedFiles } from './refused-acts.ts';

/** What the screen knows of the files that do not count. */
export type Refusals =
  | { readonly state: 'loading' }
  | { readonly state: 'unavailable' }
  | { readonly state: 'ready'; readonly files: readonly RefusedFile[] };

/**
 * Reads the files that do not count.
 *
 * @param coordinator - The coordinator, or undefined, when the window asks nothing.
 * @returns What the core says, or «loading» before its first answer.
 */
export function useRefusedActs(coordinator: string | undefined): Refusals {
  const api = useLocalApi();
  const [refusals, setRefusals] = useState<Refusals>({ state: 'loading' });
  const [revision, setRevision] = useState(0);
  const reread = useCallback(() => {
    setRevision((count) => count + 1);
  }, []);

  useEffect(() => {
    if (coordinator === undefined) {
      return undefined;
    }
    let current = true;
    void api.call('/synchronisation/list_refused_acts', { coordinator }).then((result) => {
      if (current) {
        setRefusals(
          result.outcome === CallOutcome.Done
            ? { state: 'ready', files: refusedFiles(result.answer) }
            : { state: 'unavailable' },
        );
      }
    });
    return () => {
      current = false;
    };
  }, [api, coordinator, revision]);
  useListChanges(ShellList.Notices, reread);
  useListChanges(ShellList.BackgroundTasks, reread);

  return refusals;
}
