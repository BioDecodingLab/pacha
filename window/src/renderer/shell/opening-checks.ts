/**
 * What PACHA does once for each opening, before any screen asks the core anything: it checks the
 * lock of this computer's disk and recovers the person's background work (UC-50 V3.1).
 *
 * The check comes first, so she learns that the disk is open before PACHA resumes work that
 * copies records onto it (D-959). The recovery then marks the tasks that the last launch left
 * under way (D-571, D-577). The frame holds its screens and the pill until both calls have
 * ended. A core that does not answer is asked again, as the sign-in asks it (S9 of D-1061), and
 * a call that the core answered is never made again.
 */

import { useEffect, useState } from 'react';

import type { components } from '../../shared/api/schema.ts';
import { CallOutcome, type LocalApi, type OperationResult } from '../api/local-api.ts';
import { RETRY_AFTER_MS, type SignedInPerson } from '../api/sign-in.tsx';

/** The lock that the operating system offers for the disk. */
export type DiskLockAdvice = components['schemas']['DiskLockAdvice'];

/** What PACHA learnt of this computer's disk. */
export type DiskCheck =
  | { readonly kind: 'locked' }
  | { readonly kind: 'unlocked'; readonly lock: DiskLockAdvice }
  | { readonly kind: 'unread' };

/** Where the checks of the opening stand. */
export type Opening =
  /** The calls run. */
  | { readonly kind: 'checking' }
  /** The core gave no answer; PACHA asks again. */
  | { readonly kind: 'no-answer' }
  /** Both calls ended; `recovered` is false when the core refused the recovery. */
  | { readonly kind: 'done'; readonly recovered: boolean };

/** The checks of the opening and what she has seen of them. */
export interface OpeningChecks {
  /** Where the checks stand. */
  readonly opening: Opening;
  /** What PACHA learnt of the disk; none until the core answers about it. */
  readonly disk: DiskCheck | undefined;
  /** The lines of the warning that she closed in this opening. */
  readonly closed: ReadonlySet<string>;
  /** Closes lines of the warning until PACHA opens again. */
  readonly close: (lines: readonly string[]) => void;
}

const CHECKING: Opening = { kind: 'checking' };
const ADVICE_PATH = '/synchronisation/get_disk_lock_advice';

/**
 * Reads the answer about the disk.
 *
 * @param result - How the query ended, which the core answered.
 * @returns A locked disk for no advice, the lock to turn on, or a disk PACHA could not read.
 */
export function diskOf(result: OperationResult<typeof ADVICE_PATH>): DiskCheck {
  if (result.outcome !== CallOutcome.Done) {
    return { kind: 'unread' };
  }
  return result.answer === null ? { kind: 'locked' } : { kind: 'unlocked', lock: result.answer };
}

/**
 * Runs the checks of the opening once for the window.
 *
 * @param api - The client of the local API, or a fake of it.
 * @param person - The person whom the window knows, once a screen of hers may show; none while
 *   no screen of hers can.
 * @returns Where the checks stand, what they learnt of the disk and the act that closes their
 *   warning.
 */
export function useOpeningChecks(api: LocalApi, person: SignedInPerson | undefined): OpeningChecks {
  const [opening, setOpening] = useState<Opening>(CHECKING);
  const [disk, setDisk] = useState<DiskCheck | undefined>(undefined);
  const [attempt, setAttempt] = useState(0);
  const [closed, setClosed] = useState<ReadonlySet<string>>(new Set());
  const member = person?.person;
  const computer = person?.thisComputer;
  const done = opening.kind === 'done';

  // The disk is asked first and its answer is kept at once, so she reads that the disk is open
  // before PACHA resumes any work (UC-50 V3.1, D-959).
  useEffect(() => {
    if (computer === undefined || disk !== undefined) {
      return;
    }
    const checkDisk = async (): Promise<void> => {
      const advice = await api.call(ADVICE_PATH, { this_computer: computer });
      if (advice.outcome === CallOutcome.CoreUnavailable) {
        // A new object at each failure starts a new wait, while the same state would not.
        setOpening({ kind: 'no-answer' });
        return;
      }
      setDisk(diskOf(advice));
    };
    void checkDisk();
  }, [api, computer, disk, attempt]);

  useEffect(() => {
    if (member === undefined || disk === undefined || done) {
      return;
    }
    const recover = async (): Promise<void> => {
      const recovery = await api.call('/desktop_shell/recover_background_work', { member });
      setOpening(
        recovery.outcome === CallOutcome.CoreUnavailable
          ? { kind: 'no-answer' }
          : { kind: 'done', recovered: recovery.outcome === CallOutcome.Done },
      );
    };
    void recover();
  }, [api, member, disk, done, attempt]);

  useEffect(() => {
    if (opening.kind !== 'no-answer') {
      return undefined;
    }
    const timer = setTimeout(() => {
      setAttempt((count) => count + 1);
    }, RETRY_AFTER_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [opening]);

  const close = (lines: readonly string[]): void => {
    setClosed((before) => new Set([...before, ...lines]));
  };
  return { opening, disk, closed, close };
}
