/**
 * Reads where the computer stands with the cloud store and asks for an exchange (UC-10).
 *
 * The hook reads four queries together: the status of the last exchange, the time of the last
 * success, the outbox summary and the report of the last completed exchange. It reads them
 * again when the core's socket announces that the background work changed, since an exchange is
 * a task of that list, after each request, and when the dialog opens. A computer with no
 * exchange yet reads the plan of its first one (UC-10 V2.1). The outbox summary is read only for
 * the roles that the core admits to it, since every refusal lands in the log of refused acts.
 */

import { useCallback, useEffect, useState } from 'react';

import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { type LocalApi, CallOutcome } from '../../api/local-api.ts';
import type { Role } from '../../api/sign-in.tsx';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import type { ExchangeFacts } from './dialog-content.ts';
import {
  type ExchangeReport,
  type ExchangeStatus,
  type FirstSynchronisationPlan,
  mayReadOutbox,
  secondsOf,
  type SynchronisationScope,
  standingOf,
} from './sync-view.ts';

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
  readonly report: ExchangeReport | undefined;
  readonly plan: FirstSynchronisationPlan | undefined;
}

const NOT_KNOWN: Snapshot = {
  known: false,
  status: undefined,
  lastSucceededAt: undefined,
  offlineSeconds: undefined,
  report: undefined,
  plan: undefined,
};

async function read(api: LocalApi, member: PersonId, readsOutbox: boolean): Promise<Snapshot> {
  const input = { member };
  // A person whom the core does not admit to the outbox summary, such as a coordinator, gets no
  // time offline, and the window never asks, so its routine reads leave no refused attempt in
  // the log of refused acts (D-190, QA-5).
  const [status, last, outbox, report] = await Promise.all([
    api.call('/synchronisation/get_exchange_status', input),
    api.call('/synchronisation/get_last_synchronisation', input),
    readsOutbox ? api.call('/synchronisation/get_outbox_summary', input) : undefined,
    api.call('/synchronisation/get_exchange_report', input),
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
  return {
    known: true,
    status: status.outcome === CallOutcome.Done ? status.answer : undefined,
    lastSucceededAt:
      last.outcome === CallOutcome.Done ? new Date(last.answer.last_synchronised_at) : undefined,
    offlineSeconds:
      outbox?.outcome === CallOutcome.Done ? secondsOf(outbox.answer.offline_for) : undefined,
    report: report.outcome === CallOutcome.Done ? report.answer : undefined,
    plan: plan?.outcome === CallOutcome.Done ? plan.answer : undefined,
  };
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
  /** Reads again, as when the dialog opens. */
  readonly refresh: () => void;
}

/**
 * Follows the computer's exchanges.
 *
 * @param roles - The roles of the person's grants in force now, which tell whether she may read
 *     the outbox summary.
 * @returns The phase, the facts, the request and the way to read again.
 */
export function useExchange(roles: readonly Role[]): Exchange {
  const api = useLocalApi();
  const member = useCurrentPerson();
  // The flag, not the list, goes into the effect's dependencies, so a new list with the same
  // roles never makes the window read again.
  const readsOutbox = mayReadOutbox(roles);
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
    void read(api, member, readsOutbox).then((next) => {
      if (current) {
        setSnapshot(next);
      }
    });
    return () => {
      current = false;
    };
  }, [api, member, readsOutbox, revision]);
  useListChanges(ShellList.BackgroundTasks, refresh);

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
    },
    working,
    request,
    refresh,
  };
}
