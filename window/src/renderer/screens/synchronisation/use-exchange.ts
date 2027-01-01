/**
 * Reads where the computer stands with the cloud store and asks for an exchange (UC-10).
 *
 * The hook reads together the status of the last exchange, the time of the last success, the
 * outbox summary, the report of the last completed exchange and, for a coordinator, her unread
 * notices, which name the files that went a day without their stamps (UC-10 E11). It reads them
 * again when the core's socket names the exchange, which the core does when records enter the
 * outbox and when an exchange starts or ends (D-1114). It also reads them when the background
 * work changes, since an exchange is a task of that list, after each request, and when the
 * dialog opens. A computer with no exchange yet reads the plan of its first one (UC-10 V2.1).
 * The outbox summary is read only for the roles that the core admits to it, since every refusal
 * lands in the log of refused acts. A report of photos that did not fit also reads her open
 * assignments, which give the codes of her batches (UC-10 E7.1). A computer that asks for a new
 * key gets one from the person, then an exchange (UC-10 E12).
 */

import { useCallback, useEffect, useState } from 'react';

import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { type LocalApi, type OperationResult, CallOutcome } from '../../api/local-api.ts';
import type { Role } from '../../api/sign-in.tsx';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import type { ExchangeFacts } from './dialog-content.ts';
import {
  batchCodesOf,
  type ExchangeReport,
  type ExchangeStatus,
  type FirstSynchronisationPlan,
  mayListAssignments,
  mayReadOutbox,
  secondsOf,
  type SynchronisationScope,
  standingOf,
} from './sync-view.ts';
import { type UnstampedFile, unstampedFilesOf } from './unstamped-files.ts';

/** What the window knows of the core's answers. */
export const Phase = {
  /** The first answer has not come yet. */
  Loading: 'loading',
  /** The core answered, even if no exchange has ended. */
  Ready: 'ready',
  /** No core answers, or the core refused the read of the status. */
  Unavailable: 'unavailable',
  /** No person has entered with her account, so nothing can be read. */
  NoPerson: 'no-person',
} as const;

/** One of the four phases of the window's knowledge. */
export type Phase = (typeof Phase)[keyof typeof Phase];

/** One of the ways a call to the core ends. */
export type CallEnd = (typeof CallOutcome)[keyof typeof CallOutcome];

interface Snapshot {
  readonly known: boolean;
  readonly status: ExchangeStatus | undefined;
  readonly lastSucceededAt: Date | undefined;
  readonly offlineSeconds: number | undefined;
  readonly answersWaiting: number | undefined;
  readonly report: ExchangeReport | undefined;
  readonly plan: FirstSynchronisationPlan | undefined;
  readonly unstamped: readonly UnstampedFile[];
  readonly batchCodes: ReadonlyMap<string, string>;
}

const NOT_KNOWN: Snapshot = {
  known: false,
  status: undefined,
  lastSucceededAt: undefined,
  offlineSeconds: undefined,
  answersWaiting: undefined,
  report: undefined,
  plan: undefined,
  unstamped: [],
  batchCodes: new Map(),
};

interface Readers {
  /** Whether the core admits her to the outbox summary. */
  readonly outbox: boolean;
  /** Whether she is a coordinator, the only one whom the core tells of files without stamps. */
  readonly notices: boolean;
  /** Whether the core admits her to the list of her open assignments. */
  readonly assignments: boolean;
}

async function read(api: LocalApi, member: PersonId, readers: Readers): Promise<Snapshot> {
  const input = { member };
  // A person whom the core does not admit to the outbox summary, such as a coordinator, gets no
  // time offline, and the window never asks, so its routine reads leave no refused attempt in
  // the log of refused acts (D-190, QA-5).
  const [status, last, outbox, report, notices] = await Promise.all([
    api.call('/synchronisation/get_exchange_status', input),
    api.call('/synchronisation/get_last_synchronisation', input),
    readers.outbox ? api.call('/synchronisation/get_outbox_summary', input) : undefined,
    api.call('/synchronisation/get_exchange_report', input),
    readers.notices
      ? api.call('/desktop_shell/list_notices', { member, filter: 'Unread' })
      : undefined,
  ]);
  // A 404 says that no exchange has ended yet, which is an answer; any other failure leaves
  // the window knowing nothing, so the pill never claims a state that it did not read.
  const neverExchanged = status.outcome === CallOutcome.Refused && status.refusal.status === 404;
  if (status.outcome !== CallOutcome.Done && !neverExchanged) {
    return NOT_KNOWN;
  }
  const plan = neverExchanged
    ? await api.call('/synchronisation/get_first_synchronisation_plan', input)
    : undefined;
  // The report names a batch by its identifier only, so her assignments give its code (D-348).
  const held =
    readers.assignments &&
    report.outcome === CallOutcome.Done &&
    report.answer.media_not_fitted.length > 0
      ? await api.call('/annotation/list_open_assignments', { member, holder: member })
      : undefined;
  return {
    known: true,
    status: status.outcome === CallOutcome.Done ? status.answer : undefined,
    lastSucceededAt:
      last.outcome === CallOutcome.Done ? new Date(last.answer.last_synchronised_at) : undefined,
    offlineSeconds:
      outbox?.outcome === CallOutcome.Done ? secondsOf(outbox.answer.offline_for) : undefined,
    answersWaiting:
      outbox?.outcome === CallOutcome.Done ? outbox.answer.answers_waiting : undefined,
    report: report.outcome === CallOutcome.Done ? report.answer : undefined,
    plan: plan?.outcome === CallOutcome.Done ? plan.answer : undefined,
    unstamped: notices?.outcome === CallOutcome.Done ? unstampedFilesOf(notices.answer) : [],
    batchCodes: batchCodesOf(held?.outcome === CallOutcome.Done ? held.answer : []),
  };
}

type KeyResult = OperationResult<'/synchronisation/make_computer_key'>;

/** How the two calls of a new key ended. */
export interface KeyEnd {
  /** How `make_computer_key` ended. */
  readonly made: CallEnd;
  /** Why the core refused to make the key, when it did. */
  readonly refusal?:
    Extract<KeyResult, { outcome: typeof CallOutcome.Refused }>['refusal'] | undefined;
  /** How the exchange after it ended. */
  readonly exchanged: CallEnd | undefined;
}

/** What the hook gives. */
export interface Exchange {
  /** What the window knows of the core's answers. */
  readonly phase: Phase;
  /** The facts that the pill and the dialog are drawn from. */
  readonly facts: ExchangeFacts;
  /** Whether a request of this window runs now. */
  readonly working: boolean;
  /**
   * Asks for an exchange of the scope, then reads again.
   *
   * @returns How the call ended; «not-sent» before a person has entered.
   */
  readonly request: (scope: SynchronisationScope) => Promise<CallEnd>;
  /**
   * Makes a new key for this computer, then asks for the exchange that uses it (UC-10 E12.2).
   *
   * @returns How each call ended; the exchange is undefined when no key was made.
   */
  readonly makeKey: () => Promise<KeyEnd>;
  /** Reads again, as when the dialog opens. */
  readonly refresh: () => void;
}

/**
 * Follows the computer's exchanges.
 *
 * @param roles - The roles of the person's grants in force now, which tell whether she may read
 *     the outbox summary, her notices and her open assignments.
 * @returns The phase, the facts, the request and the way to read again.
 */
export function useExchange(roles: readonly Role[]): Exchange {
  const api = useLocalApi();
  const member = useCurrentPerson();
  // The flag, not the list, goes into the effect's dependencies, so a new list with the same
  // roles never makes the window read again.
  const readsOutbox = mayReadOutbox(roles);
  const readsNotices = roles.includes('coordinator');
  const readsAssignments = mayListAssignments(roles);
  // The status asks for a new key until the next exchange ends, so the window remembers that it
  // made one, and offers no second.
  const [keyMade, setKeyMade] = useState(false);
  const [snapshot, setSnapshot] = useState<Snapshot | undefined>(undefined);
  const [working, setWorking] = useState(false);
  // Each announcement of the core, each request and each opening raises the revision, and the
  // effect reads the answers again.
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => {
    setRevision((count) => count + 1);
  }, []);

  useEffect(() => {
    if (member === undefined) {
      return undefined;
    }
    // An answer that arrives after a newer read started, or after the screen left, is dropped,
    // so a slow answer never replaces a fresher one.
    let current = true;
    const readers = {
      outbox: readsOutbox,
      notices: readsNotices,
      assignments: readsAssignments,
    };
    void read(api, member, readers).then((next) => {
      if (current) {
        setSnapshot(next);
        // Once the core stops asking for a key, a later demand is a new restore or copy, which
        // needs a key of its own (UC-10 E12).
        if (next.known && next.status?.outcome !== 'NewKeyNeeded') {
          setKeyMade(false);
        }
      }
    });
    return () => {
      current = false;
    };
  }, [api, member, readsOutbox, readsNotices, readsAssignments, revision]);
  useListChanges(ShellList.BackgroundTasks, refresh);
  useListChanges(ShellList.Exchange, refresh);

  const request = useCallback(
    async (scope: SynchronisationScope): Promise<CallEnd> => {
      if (member === undefined) {
        return CallOutcome.NotSent;
      }
      setWorking(true);
      const result = await api.call('/synchronisation/synchronise', {
        member,
        trigger: 'Request',
        scope,
      });
      setWorking(false);
      refresh();
      return result.outcome;
    },
    [api, member, refresh],
  );

  const makeKey = useCallback(async (): Promise<KeyEnd> => {
    if (member === undefined) {
      return { made: CallOutcome.NotSent, exchanged: undefined };
    }
    setWorking(true);
    const result = await api.call('/synchronisation/make_computer_key', { member });
    const { outcome } = result;
    if (outcome !== CallOutcome.Done) {
      setWorking(false);
      refresh();
      const refusal = outcome === CallOutcome.Refused ? result.refusal : undefined;
      return { made: outcome, refusal, exchanged: undefined };
    }
    setKeyMade(true);
    // The exchange with the new key receives first, drops from the outbox what the store holds
    // and sends the rest (UC-10 E12.3, D-601).
    return { made: outcome, exchanged: await request('RecordsAndMedia') };
  }, [api, member, refresh, request]);

  const known = snapshot ?? NOT_KNOWN;
  const phase =
    member === undefined
      ? Phase.NoPerson
      : snapshot === undefined
        ? Phase.Loading
        : snapshot.known
          ? Phase.Ready
          : Phase.Unavailable;
  return {
    phase,
    facts: {
      standing: standingOf(phase === Phase.Ready, known.status),
      status: known.status,
      lastSucceededAt: known.lastSucceededAt,
      offlineSeconds: known.offlineSeconds,
      report: known.report,
      plan: known.plan,
      answersWaiting: known.answersWaiting,
      unstamped: known.unstamped,
      batchCodes: known.batchCodes,
      keyMade,
    },
    working,
    request,
    makeKey,
    refresh,
  };
}
