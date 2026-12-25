/**
 * What reaches her screen from outside her answer: the notice of a changed assignment
 * (get_assignment_notice), the answers that wait to be sent (get_outbox_summary), whether the
 * computer is connected (get_exchange_status) and the media that have not arrived
 * (get_media_wait). Each is read when the canvas opens, at each new
 * sequence and at each change of the notices list, which is how the core says that records
 * arrived (UC-02 V19, E3, E4, E9, E10, E11, E13 and E15).
 */

import { useEffect, useEffectEvent, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';

type Notice = components['schemas']['AssignmentNotice'];
type Outbox = components['schemas']['OutboxSummary'];
type MediaWait = components['schemas']['MediaWait'];
type NoticeKind = components['schemas']['NoticeKind'];
type AssignmentState = components['schemas']['AssignmentState'];

/** A notice with what its words need besides. */
export interface ChangeNotice {
  /** The notice that the core gave. */
  readonly notice: Notice;
  /** Whether the assignment can no longer be worked, so the canvas must go. */
  readonly closes: boolean;
  /** Her counts, for the notice of V19, or undefined when the read failed. */
  readonly counts: components['schemas']['AnswerCounts'] | undefined;
  /** The bytes that PACHA freed, or undefined when unknown or none. */
  readonly freed: number | undefined;
  /** Her answers that wait to be sent. */
  readonly waiting: number;
}

/** What the canvas knows of changes and waits. */
export interface Changes {
  /** The notice to show, until she has seen it; a restriction has its own, `restriction`. */
  readonly notice: ChangeNotice | undefined;
  /** Takes the notice off the screen. */
  readonly seen: () => void;
  /**
   * The fields that became restricted while she has not seen that notice, or undefined while
   * none shows. The names are empty when only the core told the restriction, which it does
   * without naming a field (UC-02 E15).
   */
  readonly restriction: readonly string[] | undefined;
  /** Takes the names of the fields that a new read of the fields no longer holds. */
  readonly restrict: (names: readonly string[]) => void;
  /** Takes the restriction's notice off the screen, whichever source told it. */
  readonly restrictionSeen: () => void;
  /** The closing notice that she saw, whose assignment she can no longer work. */
  readonly closed: ChangeNotice | undefined;
  /** Her answers that wait for the connection, once read. */
  readonly outbox: Outbox | undefined;
  /** Whether the last exchange could not reach the cloud store (UC-10 E1). */
  readonly offline: boolean;
  /** Whether the line that reminds her of an hour offline shows (UC-02 E3 step 1). */
  readonly reminder: boolean;
  /** Takes that line off the screen, which it never comes back to. */
  readonly dismissReminder: () => void;
  /** The sequences whose media are not here yet, once read and while any wait. */
  readonly wait: MediaWait | undefined;
  /** Raised at each change of the notices list, so that other reads run again. */
  readonly version: number;
  /** Reads the waits again. */
  readonly again: () => void;
  /** Says that she ended her batch herself, so its completion is no notice. */
  readonly ended: () => void;
}

const OPEN_STATES: ReadonlySet<AssignmentState> = new Set(['Issued', 'Being worked']);

const SHOWN_KINDS: ReadonlySet<NoticeKind> = new Set([
  'Completed',
  'Replaced',
  'BatchCancelled',
  'AssignmentCancelled',
  'HandedBackElsewhere',
  'SequencesFreed',
  'FieldRestricted',
]);

/** What one read of the waits and of the notice found. */
interface Read {
  readonly outbox: Outbox | undefined;
  readonly offline: boolean;
  readonly wait: MediaWait | undefined;
  readonly notice: ChangeNotice | undefined;
}

/**
 * Gives the key of a notice, which carries no identifier: a notice of the same kind and reason is
 * the one that she saw already.
 */
export const noticeKey = (notice: Notice): string => `${notice.kind}/${notice.reason ?? ''}`;

// The core gives a restriction no reason, so one key stands for each restriction that it tells.
const RESTRICTION_KEY = 'FieldRestricted/';

const isRestriction = (change: ChangeNotice | undefined): boolean =>
  change?.notice.kind === 'FieldRestricted';

// The names that the screen read win over the core's notice, which names no field.
function restrictionOf(
  names: readonly string[],
  change: ChangeNotice | undefined,
): readonly string[] | undefined {
  return names.length > 0 || isRestriction(change) ? names : undefined;
}

/**
 * Reads the changes of her assignment and the waits of its answers and media.
 *
 * @param annotator - The person who annotates.
 * @param assignment - Her assignment on the batch.
 * @param sequence - The key of the sequence on the canvas, which changes with each new one.
 * @returns The notice, the waits and the way to act on them.
 */
export function useChanges(annotator: string, assignment: string, sequence: string): Changes {
  const api = useLocalApi();
  const [version, setVersion] = useState(0);
  const [asked, setAsked] = useState(0);
  const [notice, setNotice] = useState<ChangeNotice>();
  const [closed, setClosed] = useState<ChangeNotice>();
  const [restricted, setRestricted] = useState<readonly string[]>([]);
  const [outbox, setOutbox] = useState<Outbox>();
  const [offline, setOffline] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const [wait, setWait] = useState<MediaWait>();
  const seenKeys = useRef(new Set<string>());
  const endedByHer = useRef(false);
  const key = `${annotator}/${assignment}/${sequence}/${String(version)}/${String(asked)}`;

  useEffect(
    () =>
      api.onListChanged((list) => {
        if (list === ShellList.Notices) {
          setVersion((count) => count + 1);
        }
      }),
    [api],
  );

  // The notice of her assignment, unless she has seen it or it calls for no word.
  const readNotice = async (waiting: number): Promise<ChangeNotice | undefined> => {
    // The core refuses the read with 422 while nothing changed the open assignment.
    const found = await api.call('/annotation/get_assignment_notice', { annotator, assignment });
    if (found.outcome !== CallOutcome.Done || !SHOWN_KINDS.has(found.answer.kind)) {
      return undefined;
    }
    const given = found.answer;
    if (seenKeys.current.has(noticeKey(given))) {
      return undefined;
    }
    // A restriction takes one field away and leaves the assignment workable, so its dialog asks
    // for nothing more (UC-02 E15).
    if (given.kind === 'FieldRestricted') {
      return { notice: given, closes: false, counts: undefined, freed: undefined, waiting };
    }
    const completed = given.kind === 'Completed';
    // Her own end of the batch needs no notice.
    if (completed && endedByHer.current) {
      return undefined;
    }
    const held = await api.call('/annotation/get_assignment', { holder: annotator, assignment });
    const open = held.outcome === CallOutcome.Done && OPEN_STATES.has(held.answer.state);
    // The core also answers «Completed» for an open assignment that she answered in full, whose
    // end is her own choice (UC-02 V12).
    if (completed && (held.outcome !== CallOutcome.Done || open)) {
      return undefined;
    }
    // Freed sequences leave an open assignment workable, also with none left, since she may
    // still have the batch to end (UC-02 V12 and E10).
    const closes = given.kind !== 'SequencesFreed' || !open;
    if (!completed) {
      return { notice: given, closes, counts: undefined, freed: undefined, waiting };
    }
    const [counts, space] = await Promise.all([
      api.call('/annotation/get_answer_counts', { annotator, assignment }),
      api.call('/annotation/get_space_freed', { annotator, assignment }),
    ]);
    return {
      notice: given,
      closes,
      counts: counts.outcome === CallOutcome.Done ? counts.answer : undefined,
      freed: space.outcome === CallOutcome.Done && space.answer > 0 ? space.answer : undefined,
      waiting,
    };
  };

  const read = useEffectEvent(async (): Promise<Read> => {
    const [summary, status, media] = await Promise.all([
      api.call('/synchronisation/get_outbox_summary', { member: annotator }),
      api.call('/synchronisation/get_exchange_status', { member: annotator }),
      api.call('/media/get_media_wait', { annotator, assignment }),
    ]);
    const waiting = summary.outcome === CallOutcome.Done ? summary.answer : undefined;
    return {
      outbox: waiting,
      // The time since the last exchange says nothing of the connection, since a connected
      // computer exchanges only every few minutes, so the end of the last exchange decides.
      offline: status.outcome === CallOutcome.Done && status.answer.outcome === 'NotConnected',
      wait:
        media.outcome === CallOutcome.Done && media.answer.sequences_waiting > 0
          ? media.answer
          : undefined,
      notice: await readNotice(waiting?.answers_waiting ?? 0),
    };
  });

  useEffect(() => {
    let current = true;
    void read().then((found) => {
      if (!current) {
        return;
      }
      setOutbox(found.outbox);
      setOffline(found.offline);
      setWait(found.wait);
      // A read that finds no notice leaves the one that she has not seen yet.
      if (found.notice !== undefined) {
        setNotice(found.notice);
      }
    });
    return () => {
      current = false;
    };
  }, [key]);

  return {
    notice: isRestriction(notice) ? undefined : notice,
    restriction: restrictionOf(restricted, notice),
    restrict: setRestricted,
    restrictionSeen: () => {
      // The screen may name the fields before the core's notice arrives, which then counts as
      // seen, so one restriction opens one dialog.
      seenKeys.current.add(RESTRICTION_KEY);
      setRestricted([]);
      setNotice((pending) => (isRestriction(pending) ? undefined : pending));
    },
    seen: () => {
      if (notice !== undefined) {
        seenKeys.current.add(noticeKey(notice.notice));
        if (notice.closes) {
          setClosed(notice);
        }
      }
      setNotice(undefined);
    },
    closed,
    outbox,
    offline,
    // With no answer to send, the line would tell her of nothing that can be lost.
    reminder: !dismissed && offline && outbox?.reminder_due === true && outbox.answers_waiting > 0,
    dismissReminder: () => {
      setDismissed(true);
    },
    wait,
    version,
    again: () => {
      setAsked((count) => count + 1);
    },
    ended: () => {
      endedByHer.current = true;
    },
  };
}
