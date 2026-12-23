/**
 * The flow of UC-47: compute a calibration, accept or decline it, and follow an accepted one
 * until it counts.
 *
 * The page's rules of what counts stay in calibration-view.ts; this module only calls the core
 * and keeps where the flow stands (C15 of D-1066).
 */

import { useCallback, useEffect, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import type { FailedCall } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { failureText } from '../consensus-rule/calls.ts';
import { instantOf, standingOf } from './calibration-view.ts';
import { TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type Preview = Schemas['CalibrationPreview'];

/** Why the dialog shows the values that it shows. */
export type Cause =
  | { readonly kind: 'asked' }
  | { readonly kind: 'ruleChanged'; readonly change: Schemas['RuleChange'] }
  | {
      readonly kind: 'recalculated';
      readonly since: Schemas['ArrivalSummary'] | null;
      /** When the first values of this review were computed (D-712). */
      readonly from: string | null;
    };

/** What makes PACHA compute the values. A recalculation gets its figures from the answer. */
type Reason = Exclude<Cause, { readonly kind: 'recalculated' }> | { readonly kind: 'recalculated' };

/**
 * Brings the rule page up to a version that the calibration met, and gives the reason when the
 * rule cannot be read.
 */
export type CatchUp = (version: number) => Promise<string | undefined>;

/** Why an accepted calibration does not count. */
export type Uncounted =
  | { readonly kind: 'otherCounted'; readonly entry: Schemas['CalibrationEntry'] }
  | { readonly kind: 'ruleFirst'; readonly change: Schemas['RuleChange'] };

/** Where the calibration stands on the page. */
export type Flow =
  | { readonly kind: 'idle' }
  | { readonly kind: 'asking' }
  | { readonly kind: 'nothing' }
  | { readonly kind: 'failed'; readonly message: string }
  | {
      readonly kind: 'review';
      readonly preview: Preview;
      readonly cause: Cause;
      /** When the first values of this review were computed. */
      readonly first: string | null;
      readonly open: boolean;
      readonly sending: boolean;
      readonly error?: string;
    }
  | {
      readonly kind: 'arrived';
      readonly preview: Preview;
      readonly entry: Schemas['CalibrationEntry'];
    }
  | {
      readonly kind: 'waiting';
      readonly preview: Preview;
      /** Whether PACHA could not read what became of the calibration. */
      readonly unread: boolean;
    }
  | { readonly kind: 'uncounted'; readonly preview: Preview; readonly why: Uncounted }
  | { readonly kind: 'declined' }
  | { readonly kind: 'saved'; readonly result: Schemas['CalibrationResult'] };

/** The flow and the acts that move it. */
export interface Calibration {
  readonly flow: Flow;
  /** Counts the calibrations that became the counted one, so that the card reads it again. */
  readonly saves: number;
  readonly calibrate: () => void;
  readonly accept: () => void;
  readonly decline: () => void;
  /** Opens or closes the dialog of the values she reviews. */
  readonly setOpen: (open: boolean) => void;
  readonly readAgain: () => void;
  readonly dismiss: () => void;
}

/**
 * Keeps the flow of one coordinator's calibration.
 *
 * @param coordinator - The person who calibrates.
 * @param retryMs - How long the page waits before it asks again whether an accepted
 *   calibration counts, while the cloud has not registered it (UC-47 main.4).
 * @param catchUp - Brings the rule page up to a newer version, whose parameters the card and
 *   the dialogs show (UC-47 E3, E7).
 * @returns The flow and its acts.
 */
export function useCalibration(
  coordinator: PersonId,
  retryMs: number,
  catchUp: CatchUp,
): Calibration {
  const api = useLocalApi();
  const [flow, setFlow] = useState<Flow>({ kind: 'idle' });
  const [saves, setSaves] = useState(0);
  // The page's way to catch up changes with every edit of the rule, and the acts must not.
  const latestCatchUp = useRef(catchUp);
  useEffect(() => {
    latestCatchUp.current = catchUp;
  });

  const compute = useCallback(
    async (reason: Reason, first: string | null = null): Promise<void> => {
      const result = await api.call('/annotation/get_calibration_preview', {
        coordinator,
        first_computed_at: reason.kind === 'recalculated' ? first : null,
      });
      if (result.outcome === CallOutcome.Done) {
        const preview = result.answer;
        // Read before the values show, so that they never stand beside an older rule (D-729).
        const unread = await latestCatchUp.current(preview.rule_version);
        if (unread !== undefined) {
          setFlow({ kind: 'failed', message: unread });
          return;
        }
        setFlow({
          kind: 'review',
          preview,
          cause:
            reason.kind === 'recalculated'
              ? { kind: 'recalculated', since: preview.since_first_computed, from: first }
              : reason,
          first: first ?? instantOf(preview.calibration),
          open: true,
          sending: false,
        });
        return;
      }
      // The only refusal of this query says that no expert has confirmed an answer (UC-47 E1).
      setFlow(
        result.outcome === CallOutcome.Refused && result.refusal.status === 409
          ? { kind: 'nothing' }
          : { kind: 'failed', message: failureText(result) },
      );
    },
    [api, coordinator],
  );

  const settle = useCallback(
    async (preview: Preview): Promise<void> => {
      // The rule's change is read first. Records are handled in arrival order (D-694), so a
      // version that beat her calibration to the cloud can then never show without it.
      const latest = await api.call('/annotation/get_latest_rule_change', { coordinator });
      const counted = await api.call('/annotation/get_counted_calibration', { coordinator });
      const none = counted.outcome === CallOutcome.Refused && counted.refusal.status === 404;
      if ((counted.outcome !== CallOutcome.Done && !none) || latest.outcome !== CallOutcome.Done) {
        setFlow({ kind: 'waiting', preview, unread: true });
        return;
      }
      const entry = counted.outcome === CallOutcome.Done ? counted.answer : null;
      const standing = standingOf(preview, entry?.calibration ?? null, latest.answer.rule_version);
      if (standing === 'saved') {
        const result = await api.call('/annotation/get_calibration_result', { coordinator });
        if (result.outcome === CallOutcome.Done) {
          setFlow({ kind: 'saved', result: result.answer });
          setSaves((count) => count + 1);
          return;
        }
        setFlow({ kind: 'waiting', preview, unread: true });
        return;
      }
      if (standing === 'ruleChanged') {
        // The notice words the change without the parameters, so it shows even when this read
        // fails (UC-47 E7).
        await latestCatchUp.current(latest.answer.rule_version);
        setFlow({ kind: 'uncounted', preview, why: { kind: 'ruleFirst', change: latest.answer } });
        return;
      }
      if (standing === 'otherCounted' && entry !== null) {
        setFlow({ kind: 'uncounted', preview, why: { kind: 'otherCounted', entry } });
        setSaves((count) => count + 1);
        return;
      }
      setFlow({ kind: 'waiting', preview, unread: false });
    },
    [api, coordinator],
  );

  // The acts read the flow from a ref, so that each one sees the values she has on screen.
  const current = useRef(flow);
  useEffect(() => {
    current.current = flow;
  }, [flow]);

  useEffect(() => {
    if (flow.kind !== 'waiting') {
      return undefined;
    }
    const timer = setTimeout(() => {
      void settle(flow.preview);
    }, retryMs);
    return () => {
      clearTimeout(timer);
    };
  }, [flow, retryMs, settle]);

  const calibrate = useCallback((): void => {
    setFlow({ kind: 'asking' });
    void compute({ kind: 'asked' });
  }, [compute]);

  const accept = useCallback((): void => {
    const held = current.current;
    if (held.kind !== 'review') {
      return;
    }
    const sending = { ...held, sending: true };
    setFlow(sending);
    void (async () => {
      const result = await api.call('/annotation/accept_calibration', {
        coordinator,
        preview: held.preview,
      });
      if (result.outcome === CallOutcome.Done) {
        await settle(held.preview);
        return;
      }
      if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
        switch (result.refusal.body.exception) {
          case 'RuleChangedDuringReview': {
            const change = await api.call('/annotation/get_latest_rule_change', { coordinator });
            if (change.outcome === CallOutcome.Done) {
              await compute({ kind: 'ruleChanged', change: change.answer }, held.first);
            } else {
              setFlow({ kind: 'failed', message: failureText(change) });
            }
            return;
          }
          case 'AnswersChangedSincePreview':
            await compute({ kind: 'recalculated' }, held.first);
            return;
          case 'AnotherCalibrationArrived': {
            const entry = await api.call('/annotation/get_counted_calibration', { coordinator });
            if (entry.outcome === CallOutcome.Done) {
              setFlow({ kind: 'arrived', preview: held.preview, entry: entry.answer });
              setSaves((count) => count + 1);
            } else {
              setFlow({ kind: 'failed', message: failureText(entry) });
            }
            return;
          }
        }
      }
      const error = actFailure(result, TEXTS.failures.accept);
      setFlow({ ...held, sending: false, open: true, error });
    })();
  }, [api, compute, coordinator, settle]);

  const decline = useCallback((): void => {
    const held = current.current;
    if (held.kind !== 'review') {
      return;
    }
    setFlow({ ...held, sending: true });
    void (async () => {
      const result = await api.call('/annotation/decline_calibration', {
        coordinator,
        preview: held.preview,
      });
      setFlow(
        result.outcome === CallOutcome.Done
          ? { kind: 'declined' }
          : {
              ...held,
              sending: false,
              open: true,
              error: actFailure(result, TEXTS.failures.decline),
            },
      );
    })();
  }, [api, coordinator]);

  const setOpen = useCallback((open: boolean): void => {
    setFlow((held) => (held.kind === 'review' && !held.sending ? { ...held, open } : held));
  }, []);

  const readAgain = useCallback((): void => {
    const held = current.current;
    if (held.kind === 'waiting') {
      void settle(held.preview);
    }
  }, [settle]);

  const dismiss = useCallback((): void => {
    setFlow({ kind: 'idle' });
  }, []);

  return { flow, saves, calibrate, accept, decline, setOpen, readAgain, dismiss };
}

/**
 * Words the failure of an act that writes, in the words of that act: accepting saves a
 * calibration, and declining saves the audit and the flags only (UC-47 V3). A core that did
 * not answer may still have written, so the page claims neither.
 */
function actFailure(
  result: FailedCall,
  words: { readonly unconfirmed: string; readonly needsCloud: string },
): string {
  if (result.outcome === CallOutcome.CoreUnavailable) {
    return words.unconfirmed;
  }
  if (result.outcome === CallOutcome.Refused && result.refusal.status === 507) {
    return words.needsCloud;
  }
  return failureText(result);
}

/** Whether PACHA has recorded that she saw the fields whose values the audit shows. */
export type Opening = 'opening' | 'opened' | 'refused';

/**
 * Records that she saw the audit's fields before their values show, so that they never reach
 * her review batches or random checks (D-782).
 *
 * @param coordinator - The person who reads.
 * @param findings - The audit's findings on screen.
 * @returns Whether the record stands.
 */
export function useOpenedFields(
  coordinator: PersonId,
  findings: readonly Schemas['AuditFinding'][],
): Opening {
  const api = useLocalApi();
  // The core lists one finding for each field, so the fields need no second pass.
  const wanted = findings.map((finding) => finding.field).join(' ');
  const [done, setDone] = useState<{ readonly key: string; readonly opening: Opening }>();
  useEffect(() => {
    let current = true;
    if (wanted !== '') {
      void api
        .call('/annotation/open_field_answers', {
          coordinator,
          fields_of_a_sequence: wanted.split(' '),
        })
        .then((result) => {
          if (current) {
            setDone({
              key: wanted,
              opening: result.outcome === CallOutcome.Done ? 'opened' : 'refused',
            });
          }
        });
    }
    return () => {
      current = false;
    };
  }, [api, coordinator, wanted]);
  if (wanted === '') {
    return 'opened';
  }
  return done?.key === wanted ? done.opening : 'opening';
}
