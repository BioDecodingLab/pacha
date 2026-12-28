/**
 * The pure rules of escalating a field (UC-19): who sent a field, which fields a person can
 * receive, the words of each refusal, outcome and notice.
 */
import type { components } from '../../../shared/api/schema.ts';
import {
  ESCALATION_NOTICES,
  FIELD_WORD,
  LOST_TEXTS,
  LOST_WORDS,
  OUTCOME_WORDS,
  REFUSAL_TEXTS,
  REFUSAL_WORDS,
  ROLE_WORDS,
} from './texts.ts';

type Schemas = components['schemas'];

type Candidate = Schemas['EscalationCandidate'];
type EscalationRecord = Schemas['EscalationRecord'];
type RefusedField = Schemas['RefusedField'];

/** The choice of the select that names nobody (UC-19 V1 and V4). */
export const NOBODY = 'nobody';

export interface HolderOption {
  readonly value: string;
  readonly label: string;
}

/**
 * Lists each candidate once, since the core gives a row for each role that admits a person.
 *
 * @param candidates - The core's candidates.
 * @returns One option for each person, with her roles.
 */
export function holderOptions(candidates: readonly Candidate[]): readonly HolderOption[] {
  const people = new Map<string, { name: string; roles: Set<string> }>();
  for (const { person, display_name: name, role } of candidates) {
    // A person who can receive several fields comes once for each, with the same roles.
    const known = people.get(person) ?? { name, roles: new Set<string>() };
    known.roles.add(ROLE_WORDS[role]);
    people.set(person, known);
  }
  return [...people].map(([value, { name, roles }]) => ({
    value,
    label: `${name} · ${[...roles].join(', ')}`,
  }));
}

/**
 * Names the person whose escalation brought a field to her, which is the latest one.
 *
 * A field of her review batch may carry an older escalation to somebody else, so the latest one
 * counts only when it names her as its holder.
 *
 * @param history - The escalations of the field, in any order.
 * @param holder - Her display name, since the history gives no identifiers.
 * @returns The sender's name, or nothing for a field that did not reach her by an escalation.
 */
export function senderOf(
  history: readonly EscalationRecord[],
  holder: string | undefined,
): string | undefined {
  const [latest] = [...history].sort(
    (one, other) => Date.parse(other.escalated_at) - Date.parse(one.escalated_at),
  );
  return latest?.holder === holder ? latest?.assigned_by : undefined;
}

/**
 * Says why the chosen person cannot take the single field, and who can (UC-19 E1 and E6).
 *
 * With several fields, each refused field stays with her and is named on its own (UC-19 V2).
 *
 * @param refused - The fields that the person cannot receive.
 * @param chosen - How many fields she is escalating.
 * @param holder - The chosen person's name.
 * @param others - The names of the other candidates.
 * @param fieldName - The name of a field, by its identifier.
 * @returns The lines to show, none when the person can receive every field.
 */
export function refusalLines(
  refused: readonly RefusedField[],
  chosen: number,
  holder: string,
  others: readonly string[],
  fieldName: (field: string) => string | undefined,
): readonly string[] {
  if (refused.length < chosen) {
    return refused.map((one) =>
      REFUSAL_TEXTS.stays(fieldName(one.field) ?? FIELD_WORD, REFUSAL_WORDS[one.reason](holder)),
    );
  }
  const [first] = refused;
  if (first === undefined) {
    return [];
  }
  return [
    REFUSAL_TEXTS.one(REFUSAL_WORDS[first.reason](holder)),
    ...(others.length === 0 ? [] : [REFUSAL_TEXTS.can(others.join(', '))]),
  ];
}

/**
 * Tells where each field of an escalation went and which fields stayed (UC-19 step 2, V1, V2
 * and V4).
 *
 * @param outcome - The core's outcome.
 * @param fieldName - The name of a field, by its identifier.
 * @returns One line for each field.
 */
export function outcomeLines(
  outcome: Schemas['EscalationOutcome'],
  fieldName: (field: string) => string | undefined,
): readonly string[] {
  const name = (field: string): string => fieldName(field) ?? FIELD_WORD;
  return [
    ...outcome.escalated.map((one) =>
      OUTCOME_WORDS[one.waits_for](name(one.field), outcome.holder),
    ),
    ...outcome.refused.map((one) =>
      REFUSAL_TEXTS.stays(
        name(one.field),
        REFUSAL_WORDS[one.reason](outcome.holder ?? 'la persona elegida'),
      ),
    ),
  ];
}

/**
 * Says why she lost a field and who holds it now (UC-19 E4).
 *
 * @param holding - The core's answer.
 * @returns The lines to show.
 */
export function lostLines(holding: Schemas['FieldHolding']): readonly string[] {
  return [
    LOST_TEXTS.why(LOST_WORDS[holding.reason]),
    ...(holding.holder === null ? [] : [LOST_TEXTS.holder(holding.holder)]),
  ];
}

/**
 * Words the notices that an escalation raises, because the core gives them no sentence
 * (UC-19 E5, E7, E8 and E10).
 *
 * A hand-back names a field only when a specialist gave that field back. A time limit names a
 * field for an escalation and none for a review batch (UC-05 V4). Only a replacement raises
 * `BatchAssigned` with a field, one for each escalated field that the new person gets (UC-19
 * E10). A completed assignment with a text keeps it, since other parts of PACHA raise that kind
 * with a sentence of their own.
 *
 * @param notice - A notice of the person's list.
 * @returns The sentence of its row, or nothing for a notice of another kind.
 */
export function escalationNotice(notice: Schemas['Notice']): string | undefined {
  switch (notice.kind) {
    case 'TimeLimitPassed':
      return notice.field === null
        ? ESCALATION_NOTICES.batchTimeLimit
        : ESCALATION_NOTICES.timeLimit;
    case 'BatchAssigned':
      return notice.field === null ? undefined : ESCALATION_NOTICES.assigned(notice.text);
    case 'Completed':
      return notice.text === null ? ESCALATION_NOTICES.completed : undefined;
    case 'Replaced':
      return ESCALATION_NOTICES.replaced(notice.text);
    case 'AssignmentCancelled':
      return ESCALATION_NOTICES.cancelled(notice.text);
    case 'HandedBackElsewhere':
      return notice.field === null ? undefined : ESCALATION_NOTICES.givenBack(notice.text);
    default:
      return undefined;
  }
}
