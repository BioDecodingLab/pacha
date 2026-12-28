/**
 * The state of the dialog that escalates a field: who can receive it, what she chose and wrote,
 * and what the core said of it (UC-19).
 */
import { useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type FailedCall, type Loaded, useLoaded } from '../../api/loaded.ts';
import { failure } from '../review-field/review-failure.ts';
import { lostLines, NOBODY, outcomeLines, senderOf } from './escalation-view.ts';
import { ESCALATE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** A field that the dialog can escalate, with the observation field that names it. */
export interface EscalatingField {
  readonly field: string;
  readonly observationField: string;
}

export interface EscalationArgs {
  readonly member: string;
  readonly field: EscalatingField;
  /** The other doubtful fields of the sequence, which she may escalate at once (UC-19 V2). */
  readonly others: readonly EscalatingField[];
  /** Whether she saved her answer on the field on screen, which is then locked (UC-16 V12). */
  readonly answered: boolean;
}

/** A field that would go back to the person who sent it to her, with its history (E3). */
export interface ReturningField {
  readonly field: string;
  /** The field's name as a sentence writes it. */
  readonly label: string;
  readonly history: readonly Schemas['EscalationRecord'][];
}

export type EscalationStep =
  | { readonly kind: 'form' }
  | {
      readonly kind: 'sender';
      readonly name: string;
      readonly returning: readonly ReturningField[];
    }
  | { readonly kind: 'done'; readonly lines: readonly string[] }
  | { readonly kind: 'lost'; readonly lines: readonly string[] };

export interface Holder {
  readonly value: string;
  readonly name: string;
}

export interface Escalation {
  readonly candidates: Loaded<readonly Schemas['EscalationCandidate'][]>;
  readonly holder: Holder | undefined;
  readonly choose: (value: string) => void;
  readonly words: string;
  readonly write: (words: string) => void;
  readonly all: boolean;
  readonly chooseAll: (all: boolean) => void;
  readonly fields: readonly EscalatingField[];
  readonly refused: readonly Schemas['RefusedField'][];
  /** Why PACHA does not know which fields the chosen person cannot receive. */
  readonly refusalsProblem: string | undefined;
  readonly fieldName: (field: string) => string | undefined;
  readonly step: EscalationStep;
  readonly problem: string | undefined;
  readonly busy: boolean;
  readonly retry: () => void;
  readonly send: () => void;
  readonly sendAnyway: () => void;
  readonly back: () => void;
}

// `useLoaded` keeps its last answer while it reads again. The question travels with each answer,
// so an answer about other fields or another person reads as still loading.
function useAnswerTo<T>(question: string, load: () => Promise<Loaded<T>>): Loaded<T> {
  const last = useLoaded<{ readonly question: string; readonly read: Loaded<T> }>(
    async () => ({ kind: 'ready', value: { question, read: await load() } }),
    question,
  );
  return last.kind === 'ready' && last.value.question === question
    ? last.value.read
    : { kind: 'loading' };
}

/**
 * Runs the dialog of an escalation.
 *
 * Nothing reaches the core's command until she sends, so closing the dialog records nothing
 * (UC-19 V3).
 *
 * @param args - The expert, the field on screen and the sequence's other doubtful fields.
 * @returns The state of the dialog and its acts.
 */
export function useEscalation({ member, field, others }: EscalationArgs): Escalation {
  const api = useLocalApi();
  const [all, setAll] = useState(false);
  const [holder, setHolder] = useState<Holder | undefined>(undefined);
  const [words, setWords] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [step, setStep] = useState<EscalationStep>({ kind: 'form' });
  const [problem, setProblem] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const fields = all ? [field, ...others] : [field];
  const ids = fields.map((one) => one.field);
  const key = `${ids.join()}/${String(attempt)}`;

  const candidates = useAnswerTo<readonly Schemas['EscalationCandidate'][]>(key, async () => {
    // The core lists only a person who can take every field of a call, and V2 lets her hand on
    // the fields that the person can take, so each field is asked about on its own.
    const found: Schemas['EscalationCandidate'][] = [];
    for (const id of ids) {
      const result = await api.call('/annotation/list_escalation_candidates', {
        member,
        fields_of_a_sequence: [id],
      });
      if (result.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failure(result) };
      }
      found.push(...result.answer);
    }
    return { kind: 'ready', value: found };
  });

  const chosen = holder === undefined || holder.value === NOBODY ? undefined : holder.value;
  const question = `${chosen ?? ''}/${key}`;
  const refusals = useAnswerTo<readonly Schemas['RefusedField'][]>(question, async () => {
    if (chosen === undefined) {
      return { kind: 'ready', value: [] };
    }
    const result = await api.call('/annotation/list_refused_fields', {
      member,
      holder: chosen,
      fields_of_a_sequence: ids,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: `${ESCALATE_TEXTS.refusalsUnread} ${failure(result)}` };
  });
  const refused = refusals.kind === 'ready' ? refusals.value : [];

  const names = useLoaded<ReadonlyMap<string, string>>(async () => {
    const found = new Map<string, string>();
    for (const one of [field, ...others]) {
      const result = await api.call('/annotation/get_observation_field', {
        member,
        field: one.observationField,
      });
      if (result.outcome === CallOutcome.Done) {
        found.set(one.field, result.answer.name);
      }
    }
    return { kind: 'ready', value: found };
  }, field.field);
  const fieldName = (id: string): string | undefined =>
    names.kind === 'ready' ? names.value.get(id) : undefined;

  const run = (work: () => Promise<void>): void => {
    if (running.current) {
      return;
    }
    running.current = true;
    setBusy(true);
    setProblem(undefined);
    void work().finally(() => {
      running.current = false;
      setBusy(false);
    });
  };

  // The person can no longer receive the field (E1, E6): she returns to the choice, with the
  // candidates and the refusals read again.
  const chooseAgain = (): void => {
    setStep({ kind: 'form' });
    setAttempt((count) => count + 1);
  };

  // She no longer holds the field (E4). The read gives a reason even to a person who still holds
  // it, so it is asked only after the core said that she does not.
  const explainLoss = async (): Promise<void> => {
    const holding = await api.call('/annotation/get_field_holding', {
      member,
      field_of_a_sequence: field.field,
    });
    if (holding.outcome === CallOutcome.Done) {
      setStep({ kind: 'lost', lines: lostLines(holding.answer) });
    } else {
      setStep({ kind: 'form' });
      setProblem(`${ESCALATE_TEXTS.failed} ${failure(holding)}`);
    }
  };

  // The fields that would go back to the named person, who is the one that sent them to her. Any
  // field of the sequence may have reached her by an escalation, each from its own sender, so the
  // history of every field that the person can receive is read (UC-19 E3 and V2).
  const goingBack = async (name: string): Promise<readonly ReturningField[] | FailedCall> => {
    const me = await api.call('/synchronisation/get_signed_in_person', {});
    if (me.outcome !== CallOutcome.Done) {
      return me;
    }
    const returning: ReturningField[] = [];
    for (const id of ids.filter((each) => !refused.some((one) => one.field === each))) {
      const history = await api.call('/annotation/list_escalation_history', {
        member,
        field_of_a_sequence: id,
      });
      if (history.outcome !== CallOutcome.Done) {
        return history;
      }
      // The history gives names only, so a namesake of the sender is warned too.
      if (senderOf(history.answer, me.answer?.display_name) === name) {
        returning.push({
          field: id,
          label: ESCALATE_TEXTS.fieldLabel(fieldName(id)),
          history: history.answer,
        });
      }
    }
    return returning;
  };

  const transmit = async (): Promise<void> => {
    const sent = await api.call('/annotation/escalate_fields', {
      member,
      fields_of_a_sequence: ids,
      doubt: { reason: null, text: words.trim() },
      holder: chosen ?? null,
    });
    if (sent.outcome === CallOutcome.Done) {
      const outcome = await api.call('/annotation/get_escalation_outcome', {
        member,
        fields_of_a_sequence: ids,
      });
      setStep({
        kind: 'done',
        lines:
          outcome.outcome === CallOutcome.Done
            ? outcomeLines(outcome.answer, fieldName)
            : [ESCALATE_TEXTS.doneUnread],
      });
      return;
    }
    const status = sent.outcome === CallOutcome.Refused ? sent.refusal.status : undefined;
    const exception =
      sent.outcome === CallOutcome.Refused && sent.refusal.status === 409
        ? sent.refusal.body.exception
        : undefined;
    if (exception === 'RecipientCannotReceive') {
      chooseAgain();
      return;
    }
    if (exception === 'FieldNoLongerHeld') {
      await explainLoss();
      return;
    }
    setStep({ kind: 'form' });
    setProblem(
      status === 503 || status === 507
        ? ESCALATE_TEXTS.offline
        : `${ESCALATE_TEXTS.failed} ${failure(sent)}`,
    );
  };

  return {
    candidates,
    holder,
    choose: (value) => {
      const option =
        candidates.kind === 'ready'
          ? candidates.value.find((one) => one.person === value)
          : undefined;
      setHolder({ value, name: option?.display_name ?? ESCALATE_TEXTS.nobody });
      setProblem(undefined);
    },
    words,
    write: setWords,
    all,
    chooseAll: setAll,
    fields,
    refused,
    refusalsProblem: refusals.kind === 'failed' ? refusals.message : undefined,
    fieldName,
    step,
    problem,
    busy,
    retry: () => {
      setAttempt((count) => count + 1);
    },
    send: () => {
      run(async () => {
        if (chosen !== undefined && holder !== undefined) {
          const returning = await goingBack(holder.name);
          // Without the histories she would not be warned, so nothing is sent.
          if ('outcome' in returning) {
            setProblem(`${ESCALATE_TEXTS.failed} ${failure(returning)}`);
            return;
          }
          if (returning.length > 0) {
            setStep({ kind: 'sender', name: holder.name, returning });
            return;
          }
        }
        await transmit();
      });
    },
    sendAnyway: () => {
      run(transmit);
    },
    back: () => {
      setStep({ kind: 'form' });
      setHolder(undefined);
    },
  };
}
