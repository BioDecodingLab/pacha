/**
 * What the screen says about each kind of answer in a review, worked out from what the core gave
 * (UC-16 V2, V3, V4, V10 and E9). The rules are pure, so each is tested without a screen.
 */

import { FLOW_TEXTS } from './flow-texts.ts';
import { type FieldOutcome, type Names, pointsLabel } from './review-view.ts';

/** How she may answer a field: blind, marked not blind, or not at all (UC-16 E9, D-744). */
export const Blindness = {
  Blind: 'blind',
  MarkedNotBlind: 'marked-not-blind',
  Refused: 'refused',
} as const;

export type Blindness = (typeof Blindness)[keyof typeof Blindness];

/**
 * Tells how she may answer a field.
 *
 * The core gives a field whose answers she showed as its next field only when she is the only
 * active expert, and it marks that field not blind (D-744). The arrows of the pager also reach a
 * shown field that waits for another expert, so only an offered field takes her answer.
 *
 * @param notBlind - Whether the core marks the field as shown to her.
 * @param offered - Set when the core gave the field as the next one of her work, or once such an
 *   offer showed in this visit that she is the only active expert.
 * @returns How she may answer.
 */
export function blindnessOf(notBlind: boolean, offered: boolean): Blindness {
  if (!notBlind) {
    return Blindness.Blind;
  }
  return offered ? Blindness.MarkedNotBlind : Blindness.Refused;
}

/**
 * Writes what follows from an unknown or from a coarser rank, beside the saved note.
 *
 * @param outcome - What the core says her answer did.
 * @returns The sentences, none for a value at the rank of species or for a field without ranks.
 */
export function savedNotes(outcome: FieldOutcome): readonly string[] {
  const { answer, state } = outcome;
  if (answer.kind === 'unknown') {
    return [FLOW_TEXTS.unknownCounts, ...followsOf(outcome, FLOW_TEXTS.unknownOpen)];
  }
  if (answer.rank === null || answer.rank === 'species') {
    return [];
  }
  const counts = FLOW_TEXTS.coarserCounts(FLOW_TEXTS.ranks[answer.rank]);
  return state === 'Final' ? [counts] : [counts, ...followsOf(outcome, FLOW_TEXTS.coarserOpen)];
}

// Whether her answer took a Final field back to Open (UC-16 V10 and E6).
function isReopened(outcome: FieldOutcome): boolean {
  return outcome.was_final_when_answered && outcome.state === 'Open';
}

// What follows for the field after an unknown or a coarser rank. The note of a reopened field
// says it in full, so nothing is said here then. A Final field is Final as unknown only when the
// option «unknown» leads: a field drawn for the random check can stay Final with its species.
function followsOf(outcome: FieldOutcome, open: string): readonly string[] {
  if (isReopened(outcome)) {
    return [];
  }
  if (outcome.waits_for_another_expert) {
    return [FLOW_TEXTS.onlyExpert];
  }
  if (outcome.state !== 'Final') {
    return [open];
  }
  return outcome.standing.options[0]?.value === 'unknown' ? [FLOW_TEXTS.unknownFinal] : [];
}

/**
 * Words the reopening of a field that was Final when she answered (UC-16 V10 and E6, D-943).
 *
 * @param outcome - What the core says her answer did.
 * @param fieldName - The field's Spanish name.
 * @param names - The names of the field's values.
 * @returns The sentences, or undefined when her answer reopened nothing.
 */
export function reopenedLines(
  outcome: FieldOutcome,
  fieldName: string,
  names: Names,
): readonly string[] | undefined {
  if (!isReopened(outcome)) {
    return undefined;
  }
  const [ahead, next] = outcome.standing.options;
  const asked = outcome.standing.retirement_threshold;
  const lead = (ahead?.points ?? 0) - (next?.points ?? 0);
  // The rule also asks for people, such as two experts for a sensitive species (D-741), so a
  // field can reopen although its value leads by enough. No sentence then names the lead.
  const why =
    ahead === undefined || lead >= asked
      ? FLOW_TEXTS.reopenedPlain
      : FLOW_TEXTS.reopenedLead(
          names.labelOf(ahead.value),
          pointsLabel(lead),
          FLOW_TEXTS.against(pointsLabel(ahead.points), pointsLabel(next?.points ?? 0)),
          pointsLabel(asked),
        );
  return [
    FLOW_TEXTS.reopened(fieldName),
    why,
    outcome.waits_for_another_expert ? FLOW_TEXTS.reopenedAlone : FLOW_TEXTS.reopenedTold,
  ];
}

/**
 * Finds the first other field of the sequence that waits for her.
 *
 * @param fields - The doubtful fields of the sequence, in the core's order.
 * @param answered - The fields that she answered.
 * @param current - The field on screen.
 * @returns The first other field without her answer, or undefined when none waits.
 */
export function nextUnanswered(
  fields: readonly { readonly field: string }[],
  answered: ReadonlySet<string>,
  current: string,
): string | undefined {
  return fields.find((one) => one.field !== current && !answered.has(one.field))?.field;
}
