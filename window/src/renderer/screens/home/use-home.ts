/**
 * The reads of the home: the pending work, the unread notices, the last synchronisation, the
 * assignment that an annotator holds and, for an annotator or an expert whom nothing awaits,
 * what they may start (UC-51 main.1, V4 and E1).
 *
 * Opening the home only reads, so nothing is recorded (UC-51, rule «Opening PACHA records
 * nothing»).
 */

import { useCallback, useState } from 'react';

import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import type { PersonId } from '../../api/current-person.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { readOpenAssignment } from '../take-a-batch/reading.ts';
import { HOME } from './texts.ts';

type PendingWork = components['schemas']['PendingWork'];
type Notice = components['schemas']['Notice'];
type SynchronisationState = components['schemas']['SynchronisationState'];
type WhatToStart = components['schemas']['WhatToStart'];

/** An annotator's open assignment, as the core sends it. */
export type HeldAssignment = components['schemas']['AssignmentSummary'];

/** What the home knows of the core. */
export interface HomeReads {
  /** The pending work of each role, or why the home cannot show it. */
  readonly work: Loaded<PendingWork>;
  /** The unread notices, newest first; undefined while the core does not list them. */
  readonly unread: readonly Notice[] | undefined;
  /** The last synchronisation; undefined while unread or when none has ended. */
  readonly synchronisation: SynchronisationState | undefined;
  /** Reads everything again, as after an act. */
  readonly reread: () => void;
}

/**
 * Reads what the home shows, again when the core announces a change of its lists.
 *
 * @param member - The person who uses PACHA.
 * @returns The reads and the way to run them again.
 */
export function useHomeReads(member: PersonId): HomeReads {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const reread = useCallback(() => {
    setRevision((count) => count + 1);
  }, []);
  // A new notice or an ended task may change what waits for the person.
  useListChanges(ShellList.Notices, reread);
  useListChanges(ShellList.BackgroundTasks, reread);
  const key = `${member}:${String(revision)}`;

  const work = useLoaded<PendingWork>(async () => {
    const result = await api.call('/desktop_shell/get_pending_work', { member });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: HOME.unavailable };
  }, key);
  const notices = useLoaded<readonly Notice[]>(async () => {
    const result = await api.call('/desktop_shell/list_notices', { member, filter: 'Unread' });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: HOME.noticesUnavailable };
  }, key);
  const last = useLoaded<SynchronisationState | undefined>(async () => {
    const result = await api.call('/synchronisation/get_last_synchronisation', { member });
    // A computer that never synchronised answers 404, which warns of nothing.
    return {
      kind: 'ready',
      value: result.outcome === CallOutcome.Done ? result.answer : undefined,
    };
  }, key);

  return {
    work,
    unread: notices.kind === 'ready' ? notices.value : undefined,
    synchronisation: last.kind === 'ready' ? last.value : undefined,
    reread,
  };
}

/**
 * Reads how many batches a person may take, for the home of someone with nothing to do
 * (UC-51 V4; D-414).
 *
 * @param member - The person who uses PACHA.
 * @param wanted - Whether the home needs the answer: the person may take a batch, an
 *     annotator to annotate it or an expert to review it (UC-01 V1).
 * @returns The answer, or undefined while unread or not wanted.
 */
export function useWhatToStart(member: PersonId, wanted: boolean): WhatToStart | undefined {
  const api = useLocalApi();
  const read = useLoaded<WhatToStart | undefined>(
    async () => {
      if (!wanted) {
        return { kind: 'ready', value: undefined };
      }
      const result = await api.call('/annotation/get_what_to_start', { member });
      return {
        kind: 'ready',
        value: result.outcome === CallOutcome.Done ? result.answer : undefined,
      };
    },
    `${member}:${String(wanted)}`,
  );
  return wanted && read.kind === 'ready' ? read.value : undefined;
}

/**
 * Reads the assignment that «Seguir anotando» opens and «Devolver el lote» closes (UC-05
 * step 1).
 *
 * The pending work names a batch by its code alone, so the home asks for the assignment. The
 * home reads again when the held batches change, and it gives no assignment until the answer
 * for them arrives, so the card never offers to hand back a former batch.
 *
 * @param holder - The person who uses PACHA.
 * @param batches - What the pending work says of the held batches, empty without one.
 * @returns The assignment, or undefined until the core names one.
 */
export function useHeldAssignment(holder: PersonId, batches: string): HeldAssignment | undefined {
  const api = useLocalApi();
  const key = `${holder}:${batches}`;
  const read = useLoaded<{ readonly key: string; readonly held: HeldAssignment | undefined }>(
    async () => ({
      kind: 'ready',
      value: {
        key,
        held: batches === '' ? undefined : await readOpenAssignment(api, holder, 'annotation'),
      },
    }),
    key,
  );
  return read.kind === 'ready' && read.value.key === key ? read.value.held : undefined;
}
