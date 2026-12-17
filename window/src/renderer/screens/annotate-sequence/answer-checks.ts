/**
 * The rules that turn the consistency rules broken by her answer into what the screen tells her
 * before it saves (UC-02 E5 and E8).
 *
 * The core's list_rule_violations names each rule, the track and the field that break it, and
 * whether the rule blocks the save or asks for a second look. The screen words them: an error
 * blocks the save and names the fields still without an answer, and a warning asks for a second
 * look at a raised count. Each rule returns a new value and reads no screen.
 */

import type { components } from '../../../shared/api/schema.ts';
import { countLabel } from '../import-card/format.ts';
import { choiceName, fieldName, type FieldToAnswer, SPECIES_KIND } from './answer-draft.ts';
import type { RaisedCount } from './raised-counts.ts';
import { CHECK_TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** One consistency rule that the answer breaks, as list_rule_violations gives it. */
export type RuleViolation = Schemas['RuleViolation'];

/**
 * The rule that each field the batch asks takes a value, «No se ve» or a flag. The core writes
 * this text, in `MISSING_FIELD` of `answering.py`, and the schema types the rule as a plain
 * string, so a change of the core's text must change this one too.
 */
export const MISSING_FIELD_RULE = 'asked field without an answer';

/**
 * The rule that a count above the tracks of its species asks for a second look, as `answering.py`
 * of the core words it. Only the fixtures and the tests read it: the dialog follows the raised
 * counts that she holds, whatever rule warns, and words a warning without a raised count as one
 * without a count.
 */
export const COUNT_ABOVE_TRACKS_RULE = 'count above its tracks';

/**
 * Picks the violations that block the save.
 *
 * @param violations - What list_rule_violations gave.
 * @returns The violations of severity Error.
 */
export function errorsOf(violations: readonly RuleViolation[]): readonly RuleViolation[] {
  return violations.filter((violation) => violation.severity === 'Error');
}

/**
 * Picks the violations that ask for a second look.
 *
 * @param violations - What list_rule_violations gave.
 * @returns The violations of severity Warning.
 */
export function warningsOf(violations: readonly RuleViolation[]): readonly RuleViolation[] {
  return violations.filter((violation) => violation.severity === 'Warning');
}

/**
 * Writes names as a list in Spanish, each between guillemets, such as «A», «B» y «C».
 *
 * @param names - The names, at least one.
 * @returns The list, with «y» before the last name.
 */
export function listOfNames(names: readonly string[]): string {
  const quoted = names.map((name) => `«${name}»`);
  const last = quoted.at(-1) ?? '';
  return quoted.length < 2 ? last : `${quoted.slice(0, -1).join(', ')} y ${last}`;
}

/**
 * Finds the fields that the violations of the missing-field rule point at, in the order of the
 * batch, each once however many animals miss it.
 *
 * @param violations - The violations of the answer.
 * @param fields - The fields of the batch, in the order of list_fields_to_answer.
 * @returns The fields; a violation of a field that the batch does not list adds none.
 */
export function missingFields(
  violations: readonly RuleViolation[],
  fields: readonly FieldToAnswer[],
): readonly FieldToAnswer[] {
  const named = new Set(
    violations
      .filter((violation) => violation.rule === MISSING_FIELD_RULE)
      .map((violation) => violation.field),
  );
  return fields.filter((field) => named.has(field.field));
}

/**
 * Words what blocks the save, so that she knows which fields to answer and that nothing saved.
 *
 * A field without an answer is named, and the sentence offers the flag only when every field it
 * names is one that she can flag now, so the band never offers a flag that a field lacks. A
 * broken rule that the screen does not know says so without a name.
 *
 * @param errors - The violations of severity Error.
 * @param fields - The fields of the batch.
 * @param flaggable - The fields that she can flag now.
 * @returns The text of the notice.
 */
export function blockedNotice(
  errors: readonly RuleViolation[],
  fields: readonly FieldToAnswer[],
  flaggable: readonly FieldToAnswer[],
): string {
  const sentences: string[] = [];
  if (errors.some((error) => error.rule === MISSING_FIELD_RULE)) {
    const missing = missingFields(errors, fields);
    const offersDoubt =
      missing.length > 0 &&
      missing.every((field) => flaggable.some((one) => one.field === field.field));
    sentences.push(
      CHECK_TEXTS.missing(
        missing.length === 0 ? CHECK_TEXTS.aField : listOfNames(missing.map(fieldName)),
        offersDoubt,
      ),
    );
  }
  if (errors.some((error) => error.rule !== MISSING_FIELD_RULE)) {
    sentences.push(CHECK_TEXTS.otherRule);
  }
  return sentences.join(' ');
}

/** The count that she raised, with the species' name and how many tracks it passes. */
export interface RaisedLine {
  /** The species' name, as its list writes it. */
  readonly species: string;
  /** The count she gave. */
  readonly count: number;
  /** How many animals she answered with the species. */
  readonly tracks: number;
}

/**
 * Names each raised count after its species and counts the tracks it passes.
 *
 * @param raised - The counts she raised.
 * @param tracksOf - How many animals she answered with each species value.
 * @param species - The field that holds the species.
 * @returns One line for each raised count of a species that the field lists.
 */
export function raisedLines(
  raised: readonly RaisedCount[],
  tracksOf: (species: string) => number,
  species: FieldToAnswer | undefined,
): readonly RaisedLine[] {
  if (species?.kind !== SPECIES_KIND) {
    return [];
  }
  return raised.flatMap(({ species: value, count }) => {
    const choice = species.choices.find((candidate) => candidate.value === value);
    return choice === undefined
      ? []
      : [{ species: choiceName(choice), count, tracks: tracksOf(value) }];
  });
}

/** What the dialog of the second look says. */
export interface SecondLookTexts {
  /** The title. */
  readonly title: string;
  /** What the answer holds and what each button does. */
  readonly description: string;
  /** The button that saves the answer as it is. */
  readonly keep: string;
  /** The button that goes back to the answer. */
  readonly review: string;
}

/**
 * Words the dialog that asks for a second look at the answer.
 *
 * One raised count follows frame 51:2537. Several counts say the same in the plural, and a
 * warning with no raised count to name, such as a rule that a later version adds, asks for the
 * same look without naming one.
 *
 * @param lines - The counts she raised, each with its species and tracks.
 * @returns The texts of the dialog.
 */
export function secondLookTexts(lines: readonly RaisedLine[]): SecondLookTexts {
  const [only] = lines;
  if (only === undefined) {
    return {
      title: CHECK_TEXTS.ruleTitle,
      description: CHECK_TEXTS.ruleDescription,
      keep: CHECK_TEXTS.keepRule,
      review: CHECK_TEXTS.reviewRule,
    };
  }
  const sentences = lines.map((line) =>
    CHECK_TEXTS.raisedSentence(
      line.species,
      countLabel(line.count),
      CHECK_TEXTS.tracks(countLabel(line.tracks), line.tracks === 1),
    ),
  );
  if (lines.length === 1) {
    return {
      title: CHECK_TEXTS.raisedTitle,
      description: `${sentences.join(' ')} ${CHECK_TEXTS.raisedAdvice(countLabel(only.count))}`,
      keep: CHECK_TEXTS.keep(countLabel(only.count)),
      review: CHECK_TEXTS.review,
    };
  }
  return {
    title: CHECK_TEXTS.raisedTitleMany,
    description: `${sentences.join(' ')} ${CHECK_TEXTS.raisedAdviceMany}`,
    keep: CHECK_TEXTS.keepMany,
    review: CHECK_TEXTS.reviewMany,
  };
}
