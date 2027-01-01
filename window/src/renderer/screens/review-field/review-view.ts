/**
 * The rules of the review screen that need no screen: what the canvas draws of a sequence under
 * review, how the field's values are named, why the field waits, what the answers still needed
 * say, how the rule stands and what her answer is (UC-16 steps 2 to 4).
 *
 * The queries of the review give identifiers: a value, a model and a field are identifiers, and a
 * person is a display name. The screen reads the observation field once and names every value
 * from it, so no rule here asks the core anything.
 */

import type { components } from '../../../shared/api/schema.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { BadgeTone } from '../../components/Badge.tsx';
import { type ChoiceView, spanishText } from '../annotate-sequence/answer-draft.ts';
import {
  COUNT_ABOVE_TRACKS_RULE,
  type SecondLookTexts,
} from '../annotate-sequence/answer-checks.ts';
import type { CanvasSequence, FileState } from '../annotate-sequence/sequence-view.ts';
import { CHECK_TEXTS } from '../annotate-sequence/texts.ts';
import { countLabel } from '../import-card/format.ts';
import { ANSWER_FAILURE_TEXTS, CARD_TEXTS } from './review-texts.ts';

type Schemas = components['schemas'];

/** The sequence that get_next_doubtful_field and get_adjacent_doubtful_field return. */
export type SequenceUnderReview = Schemas['SequenceUnderReview'];

/** One doubtful field of the sequence, with why it waits and what would make it Final. */
export type DoubtfulField = Schemas['DoubtfulField'];

/** What get_answered_field returns: the outcome, the proposals, the earlier answers and the talk. */
export type AnsweredFieldView = Schemas['AnsweredFieldView'];

/** What her answer did to the field, as get_field_outcome gives it. */
export type FieldOutcome = Schemas['FieldOutcome'];

/** The field's definition and values, as get_observation_field gives them. */
export type ObservationFieldView = Schemas['ObservationFieldView'];

/** One answer that someone gave on the field. */
export type AnswerView = Schemas['AnswerView'];

/** The standing of each value under the consensus rule. */
export type RuleStanding = Schemas['RuleStanding'];

/** One mix of answers that would make the field Final. */
export type AnswerMix = Schemas['AnswerMix'];

/** One consistency rule that her answer would break. */
export type BrokenRule = Schemas['BrokenRule'];

/** One message of the field's conversation. */
export type MessageView = Schemas['MessageView'];

/** The answer that record_answer receives. */
export type Answer = Schemas['Answer'];

/** The reason that put a field in the review queue. */
export type ReviewReason = Schemas['ReviewReason'];

type MediaFileStatus = Schemas['MediaFileStatus'];

// The media of a sequence under review carry the status of their file, and the canvas reads the
// state. The canvas hides a file in the recycle bin or erased and asks for every other file, so
// the three other statuses only need a state that the canvas does not hide (UC-16 E10).
const FILE_STATES: Readonly<Record<MediaFileStatus, FileState>> = {
  NotOnThisComputer: 'unverified',
  Missing: 'lost',
  Damaged: 'unreadable',
  InRecycleBin: 'in the recycle bin',
  Erased: 'erased',
};

/**
 * Gives the canvas the media and the place of a sequence under review.
 *
 * @param under - What the core gave for the field.
 * @returns The two parts that the canvas draws; a medium with no status is available, and one
 *   with no time of taking keeps null, which the line above the stage leaves out.
 */
export function canvasOf(under: Pick<SequenceUnderReview, 'media' | 'place'>): CanvasSequence {
  return {
    media: under.media.map((medium) => ({
      medium: medium.medium,
      kind: medium.kind,
      state: medium.status === null ? 'available' : FILE_STATES[medium.status],
      taken_at: medium.taken_at,
    })),
    deployment: {
      station_code: under.place.station,
      date: under.place.date,
      time: under.place.time,
      height_band: under.place.height_band,
    },
  };
}

/** One value that she may choose, with the names that the screen writes. */
export interface ValueInfo {
  /** The value's identifier. */
  readonly value: string;
  /** Its Spanish name, such as «margay». */
  readonly name: string;
  /** The scientific name of a species, or null. */
  readonly scientific: string | null;
}

/** What the screen knows of the field that she answers. */
export interface FieldInfo {
  /** The field's identifier. */
  readonly field: string;
  /** Its Spanish name, such as «Especie». */
  readonly name: string;
  /** What the field holds: a list of values, a number, a species or an individual. */
  readonly kind: ObservationFieldView['kind'];
  /** The unit of a number field, or null. */
  readonly unit: string | null;
  /** The bounds of a number field, or null. */
  readonly range: ObservationFieldView['range'];
  /** The values that she may choose now, in the order of the list. */
  readonly values: readonly ValueInfo[];
  /** The same values in the shape that the species search reads. */
  readonly choices: readonly ChoiceView[];
}

/**
 * Reads the names of a field and the values that she may choose.
 *
 * @param view - What get_observation_field returned.
 * @returns The field with its Current values; a Retired value stays out of the choices but still
 *   names the old answers that carry it, through `labelOf`.
 */
export function fieldInfoOf(view: ObservationFieldView): FieldInfo {
  const current = view.values.filter((value) => value.status === 'Current');
  return {
    field: view.field,
    name: spanishText(view.name, view.name_translations),
    kind: view.kind,
    unit: view.unit,
    range: view.range,
    values: current.map((value) => ({
      value: value.value,
      name: spanishText(value.name, value.name_translations),
      scientific: value.scientific_name,
    })),
    choices: current.map((value): ChoiceView => ({
      value: value.value,
      name: value.name,
      name_translations: value.name_translations,
      scientific_name: value.scientific_name,
      shown_first: value.shown_first,
      rank: null,
      definition: null,
      definition_translations: [],
      last_answered_at: null,
    })),
  };
}

/** The values of a field by identifier, so a retired value still has its name. */
export function allValuesOf(view: ObservationFieldView): ReadonlyMap<string, ValueInfo> {
  return new Map(
    view.values.map((value) => [
      value.value,
      {
        value: value.value,
        name: spanishText(value.name, value.name_translations),
        scientific: value.scientific_name,
      },
    ]),
  );
}

/**
 * Writes a value as the frames do: the scientific name, then the common name.
 *
 * @param value - The value.
 * @returns Text such as «Leopardus wiedii · margay», or the common name alone.
 */
export function valueLabel(value: ValueInfo): string {
  return value.scientific === null || value.scientific === '' || value.scientific === value.name
    ? value.name
    : `${value.scientific} · ${value.name}`;
}

/** What the screen needs to name values and a field. */
export interface Names {
  /** The field's Spanish name. */
  readonly field: string;
  /** Names a value by its identifier, or gives the identifier when the field does not list it. */
  readonly labelOf: (value: string) => string;
}

// A standing names an unknown and a «not visible» by the kind of the answer, since neither is a
// value of the field's list.
const OPTION_NAMES: ReadonlyMap<string, string> = new Map([
  ['unknown', CARD_TEXTS.optionUnknown],
  ['not visible', CARD_TEXTS.optionNotVisible],
]);

/**
 * Builds the names of a field from what the core gave.
 *
 * @param view - What get_observation_field returned.
 * @returns The field's name and the way to name a value.
 */
export function namesOf(view: ObservationFieldView): Names {
  const values = allValuesOf(view);
  return {
    field: spanishText(view.name, view.name_translations),
    labelOf: (value) => {
      const known = values.get(value);
      return known === undefined ? (OPTION_NAMES.get(value) ?? value) : valueLabel(known);
    },
  };
}

function lowerFirst(text: string): string {
  return text === '' ? text : `${text.charAt(0).toLowerCase()}${text.slice(1)}`;
}

/**
 * Writes why the field waits for her, one line for each reason (UC-16 step 2, D-749).
 *
 * @param field - The doubtful field.
 * @param fieldName - The field's Spanish name.
 * @param doubt - The doubt's own words, once she answered; the line of a flag then quotes them.
 * @returns The lines of «Por qué llegó aquí»; a field with no reason gives none.
 */
export function whyLines(
  field: DoubtfulField,
  fieldName: string,
  doubt?: DoubtWords,
): readonly string[] {
  return field.reasons.map((reason) => {
    switch (reason) {
      case 'flag':
        if (doubt !== undefined) {
          return CARD_TEXTS.doubtBy(doubt.who, fieldName, doubt.text);
        }
        return field.flagged_by === null
          ? CARD_TEXTS.flagged(fieldName)
          : CARD_TEXTS.flaggedBy(field.flagged_by, fieldName);
      case 'answers disagree':
        return CARD_TEXTS.answersDisagree(fieldName);
      case 'disputed blank':
        return CARD_TEXTS.disputedBlank;
      case 'blank drawn for the audit':
        return CARD_TEXTS.blankForAudit;
      case 'disagreement of the audit':
        return CARD_TEXTS.auditDisagreement(fieldName);
      case 'individual to confirm':
        return CARD_TEXTS.individualToConfirm(fieldName);
      case 'sensitive species':
        return CARD_TEXTS.sensitiveSpecies;
      case 'random check':
        return CARD_TEXTS.randomCheck;
      case 'doubted in an analysis':
        return CARD_TEXTS.doubtedInAnalysis(fieldName);
    }
  });
}

/**
 * Writes the title of the field's card: «Campo con duda: especie».
 *
 * @param fieldName - The field's Spanish name.
 * @returns The title.
 */
export function fieldTitle(fieldName: string): string {
  return CARD_TEXTS.fieldTitle(lowerFirst(fieldName));
}

const NUMBER_WORDS: readonly string[] = [
  'cero',
  'una',
  'dos',
  'tres',
  'cuatro',
  'cinco',
  'seis',
  'siete',
  'ocho',
  'nueve',
  'diez',
];

function numberWord(count: number): string {
  return NUMBER_WORDS[count] ?? countLabel(count);
}

function mixPhrase(mix: AnswerMix): string {
  const parts: string[] = [];
  const experts = mix.experts_or_specialists;
  if (experts > 0) {
    parts.push(
      `${numberWord(experts)} de ${experts === 1 ? 'experta o especialista' : 'expertas o especialistas'}`,
    );
  }
  if (mix.annotators > 0) {
    parts.push(
      `${numberWord(mix.annotators)} de ${mix.annotators === 1 ? 'anotadora' : 'anotadoras'}`,
    );
  }
  return parts.join(' y ');
}

/**
 * Says how many more agreeing answers would make the field Final and from whom, without naming
 * the value that they would agree on (UC-16 step 2, D-746).
 *
 * @param mixes - The mixes of answers that make the field Final; a Final field has none.
 * @param leader - The value that the answers would agree on, or undefined while it stays unnamed.
 * @returns A sentence such as «Con 2 respuestas más que coincidan, el campo queda Final: una de
 *   experta o especialista y una de anotadora, o dos de expertas o especialistas.».
 */
export function answersNeeded(mixes: readonly AnswerMix[], leader?: string): string {
  if (mixes.length === 0) {
    return CARD_TEXTS.alreadyFinal;
  }
  const totals = mixes.map((mix) => mix.annotators + mix.experts_or_specialists);
  const fewest = Math.min(...totals);
  const same = totals.every((total) => total === fewest);
  const withLeader = leader === undefined ? '' : ` con ${leader}`;
  const lead = same
    ? `Con ${countLabel(fewest)} ${fewest === 1 ? `respuesta más que coincida${withLeader}` : `respuestas más que coincidan${withLeader}`}`
    : `Con al menos ${countLabel(fewest)} ${fewest === 1 ? 'respuesta' : 'respuestas'} más que coincidan${withLeader}`;
  return `${lead}, el campo queda Final: ${mixes.map(mixPhrase).join(', o ')}.`;
}

/**
 * Writes points as the screen shows them, with two decimals at most and a decimal comma.
 *
 * @param millionths - Points in millionths, as the rule's standing gives them (D-1046).
 * @returns Text such as «3,48».
 */
export function pointsLabel(millionths: number): string {
  return new Intl.NumberFormat('es', { maximumFractionDigits: 2 }).format(millionths / 1_000_000);
}

/**
 * Words how the consensus rule stands: the value ahead with its points, the next one and the lead
 * that the rule asks (CODING_RULES, section 3, methods and figures).
 *
 * @param standing - What the core gave for the field.
 * @param names - The names of the field's values.
 * @returns One sentence for each fact, the value ahead first.
 */
export function standingLines(standing: RuleStanding, names: Names): readonly string[] {
  const [ahead, next] = standing.options;
  if (ahead === undefined) {
    return [CARD_TEXTS.standingNone];
  }
  const asked = pointsLabel(standing.retirement_threshold);
  const lead = CARD_TEXTS.standingLead(names.labelOf(ahead.value), pointsLabel(ahead.points));
  if (next === undefined) {
    return [lead, CARD_TEXTS.standingAlone(asked)];
  }
  return [
    lead,
    CARD_TEXTS.standingNext(names.labelOf(next.value), pointsLabel(next.points)),
    CARD_TEXTS.standingGap(pointsLabel(ahead.points - next.points), asked),
  ];
}

/**
 * Writes the state of the field after her answer: the rule decides or it does not yet.
 *
 * @param outcome - What get_field_outcome gives.
 * @returns One sentence about the field's state.
 */
export function stateLine(outcome: FieldOutcome): string {
  return outcome.state === 'Final' ? CARD_TEXTS.stateFinal : CARD_TEXTS.stateOpen;
}

/**
 * Writes the facts that follow from her answer besides the state: the field was Final when she
 * answered (UC-16 E6), it stays in the queue, it waits for another expert.
 *
 * @param outcome - What get_field_outcome gives.
 * @returns One sentence for each fact that applies.
 */
export function outcomeFacts(outcome: FieldOutcome): readonly string[] {
  const facts: string[] = [];
  if (outcome.was_final_when_answered) {
    facts.push(CARD_TEXTS.becameFinalBefore);
  }
  if (outcome.in_review_queue && outcome.state !== 'Final') {
    facts.push(CARD_TEXTS.inQueue);
  }
  if (outcome.waits_for_another_expert) {
    facts.push(CARD_TEXTS.waitsForAnother);
  }
  return facts;
}

/**
 * Writes what an answer says: a value, a count, «No sabe» or «No se ve».
 *
 * @param answer - The answer.
 * @param names - The names of the field's values.
 * @returns Text such as «Leopardus wiedii · margay», or «2» for a count.
 */
export function answerText(answer: AnswerView, names: Names): string {
  if (answer.kind === 'unknown') {
    return CARD_TEXTS.unknownAnswer;
  }
  if (answer.kind === 'not visible') {
    return CARD_TEXTS.notVisibleAnswer;
  }
  const value =
    answer.value === null
      ? undefined
      : answer.value
          .split(',')
          .map((one) => names.labelOf(one.trim()))
          .join(', ');
  const count = answer.count === null ? undefined : countLabel(answer.count);
  return [value, count].filter((part) => part !== undefined).join(' · ');
}

/**
 * Writes her own saved answer, whose unknown reads in the first person (frame 237:39499).
 *
 * @param answer - Her answer.
 * @param names - The names of the field's values.
 * @returns Text such as «No sé», or what the answer says.
 */
export function ownAnswerText(answer: AnswerView, names: Names): string {
  return answer.kind === 'unknown' ? CARD_TEXTS.ownUnknown : answerText(answer, names);
}

/** The tone and the word of the mark at the end of a row. */
export interface RowBadge {
  /** The word. */
  readonly label: string;
  /** The colouring. */
  readonly tone: BadgeTone;
}

/** One row of «Respuestas anteriores»: a person's answer or a model's proposal. */
export interface EarlierRow {
  /** A key that stays the same for the row. */
  readonly key: string;
  /** Whose answer it is: a display name, or «Modelo». */
  readonly who: string;
  /** The fill of the avatar, or undefined for a model. */
  readonly tone: AvatarTone | undefined;
  /** What the answer says. */
  readonly detail: string;
  /** The words that went with the answer, or null. */
  readonly comment: string | null;
  /** The marks at the end of the row: the first says what the row counts as. */
  readonly badges: readonly RowBadge[];
}

const ROLE_TONES: Readonly<Record<AnswerView['author_role'], AvatarTone>> = {
  annotator: AvatarTone.Amber,
  expert: AvatarTone.Violet,
  specialist: AvatarTone.Violet,
  coordinator: AvatarTone.Leaf,
  'ML practitioner': AvatarTone.Blue,
};

/**
 * Words a probability as a percentage.
 *
 * @param probability - A number from 0 to 1.
 * @returns Text such as «54 %».
 */
export function percentLabel(probability: number): string {
  return `${String(Math.round(probability * 100))} %`;
}

/**
 * Words the detector's threshold with a decimal comma.
 *
 * @param threshold - The threshold, such as 0.2.
 * @returns Text such as «0,2».
 */
export function thresholdLabel(threshold: number): string {
  return String(threshold).replace('.', ',');
}

/**
 * Lists the earlier answers and the models' proposals, the people first.
 *
 * A flagged answer is no vote and shows the mark «duda»; a counted answer shows «voto»; an answer
 * that the rule does not count shows «sin voto». A proposal is no vote either, and the mark «sin
 * probar» follows it when the model was never tested (D-851).
 *
 * @param view - What get_answered_field gave.
 * @param names - The names of the field's values.
 * @returns The rows, in the order of the core.
 */
export function earlierRows(view: AnsweredFieldView, names: Names): readonly EarlierRow[] {
  const people = view.earlier_answers.map((answer, index): EarlierRow => {
    let badge: RowBadge = { label: CARD_TEXTS.rowNoVote, tone: BadgeTone.Neutral };
    if (answer.flagged) {
      badge = { label: CARD_TEXTS.rowDoubt, tone: BadgeTone.Warning };
    } else if (answer.counted_as_vote) {
      badge = { label: CARD_TEXTS.rowVote, tone: BadgeTone.Neutral };
    }
    return {
      key: `answer-${String(index)}`,
      who: answer.author,
      tone: ROLE_TONES[answer.author_role],
      detail: answer.flagged ? CARD_TEXTS.doubtIn(names.field) : answerText(answer, names),
      comment: answer.comment,
      badges: [badge],
    };
  });
  const models = view.proposals.map((proposal, index): EarlierRow => ({
    key: `proposal-${String(index)}`,
    who: CARD_TEXTS.model,
    tone: undefined,
    detail: CARD_TEXTS.proposalDetail(
      names.labelOf(proposal.value),
      percentLabel(proposal.probability),
      proposal.detection_threshold === null ? null : thresholdLabel(proposal.detection_threshold),
    ),
    comment: null,
    badges: [
      { label: CARD_TEXTS.rowProposal, tone: BadgeTone.Violet },
      ...(proposal.untested ? [{ label: CARD_TEXTS.rowUntested, tone: BadgeTone.Warning }] : []),
    ],
  }));
  return [...people, ...models];
}

/** Who flagged the field and the words of the doubt, which the core shows once she answered. */
export interface DoubtWords {
  /** The display name of the person who flagged. */
  readonly who: string;
  /** What she wrote, or null when she flagged with no words. */
  readonly text: string | null;
}

/**
 * Finds the doubt that the flagged answer carries, which the card of the field quotes once she
 * has answered (UC-16 step 4).
 *
 * @param view - What get_answered_field gave.
 * @returns The person who flagged and the words of the doubt, or undefined when no earlier answer
 *   is a flag.
 */
export function doubtOf(view: AnsweredFieldView): DoubtWords | undefined {
  const flagged = view.earlier_answers.find((answer) => answer.flagged);
  return flagged === undefined
    ? undefined
    : { who: flagged.author, text: flagged.doubt?.text ?? null };
}

/** What she chose and has not saved yet. */
export type Choice =
  | { readonly kind: 'value'; readonly value: string }
  | { readonly kind: 'number'; readonly count: number }
  | { readonly kind: 'unknown' };

/**
 * Builds the answer that record_answer receives from what she chose.
 *
 * A list or species field takes the value, a number field takes the count, and «Tampoco sé» is an
 * unknown with no value. The core derives the rank from the value. The caller adds her comment
 * and her boxes (UC-16 main.3, V1 and V2).
 *
 * @param choice - What she chose.
 * @returns The answer.
 */
export function answerOf(choice: Choice): Answer {
  switch (choice.kind) {
    case 'value':
      return {
        kind: 'value',
        value: choice.value,
        count: null,
        rank: null,
        comment: null,
        tracks: [],
      };
    case 'number':
      return {
        kind: 'value',
        value: null,
        count: choice.count,
        rank: null,
        comment: null,
        tracks: [],
      };
    case 'unknown':
      return { kind: 'unknown', value: null, count: null, rank: null, comment: null, tracks: [] };
  }
}

/**
 * Words what she chose, for the card and the line of fields.
 *
 * @param choice - What she chose.
 * @param names - The names of the field's values.
 * @returns The value's label, the number, or «Tampoco sé».
 */
export function choiceText(choice: Choice, names: Names): string {
  switch (choice.kind) {
    case 'value':
      return names.labelOf(choice.value);
    case 'number':
      return countLabel(choice.count);
    case 'unknown':
      return CARD_TEXTS.unknown;
  }
}

/** The rules that block the save and the rules that ask for a second look. */
export interface RuleCheck {
  /** The rules at the level Error: nothing saves until she changes the answer. */
  readonly errors: readonly BrokenRule[];
  /** The rules at the level Warning: she may keep the answer after a second look. */
  readonly warnings: readonly BrokenRule[];
}

/**
 * Splits the broken rules by their level (UC-16 E5).
 *
 * @param rules - What list_broken_consistency_rules gave.
 * @returns The errors and the warnings.
 */
export function checkOf(rules: readonly BrokenRule[]): RuleCheck {
  return {
    errors: rules.filter((rule) => rule.severity === 'Error'),
    warnings: rules.filter((rule) => rule.severity === 'Warning'),
  };
}

/**
 * The rule that an answer of zero animals breaks. The core writes this text, in `COUNT_OF_ZERO` of
 * `reviewing.py`, and the schema types the rule as a plain string, so a change of the core's text
 * must change this one too (UC-16 E5.1).
 */
export const COUNT_OF_ZERO_RULE = 'an animal with a count of zero';

/**
 * Words what blocks the save: each rule at the level Error by its name, the part that breaks it,
 * and that nothing saved (UC-16 E5.1).
 *
 * The core names the part as the observation field of the answer. The sentence names it when it
 * is the field on screen, whose name the screen read, and leaves it out otherwise. A rule that the
 * screen has no words for still gets a sentence, so the person always learns that a rule broke.
 *
 * @param errors - The rules at the level Error, at least one.
 * @param observationField - The observation field that she answers.
 * @param fieldName - The field's Spanish name, or undefined while the screen has not read it.
 * @returns The text of the band.
 */
export function blockedText(
  errors: readonly BrokenRule[],
  observationField: string,
  fieldName: string | undefined,
): string {
  const sentences = errors.map((error) => {
    const part = error.part === observationField ? fieldName : undefined;
    return error.rule === COUNT_OF_ZERO_RULE
      ? ANSWER_FAILURE_TEXTS.rules.countOfZero(part)
      : ANSWER_FAILURE_TEXTS.rules.other(part);
  });
  return [...new Set(sentences), ANSWER_FAILURE_TEXTS.nothingSaved].join(' ');
}

/**
 * Words the second look that a warning asks for (UC-16 E5, frame 926:137802).
 *
 * A count above the tracks of the sequence says so with the numbers, as the frame does. The frame
 * also names the species of the count, which the review's queries do not give, so the sentence
 * leaves it out. Any other warning asks for the same look without a number.
 *
 * @param warnings - The warnings of the answer.
 * @param answer - The answer that she would save.
 * @param tracks - How many tracks the sequence holds.
 * @returns The texts of the dialog.
 */
export function secondLookOf(
  warnings: readonly BrokenRule[],
  answer: Answer,
  tracks: number,
): SecondLookTexts {
  const count = answer.count;
  if (count !== null && warnings.some((warning) => warning.rule === COUNT_ABOVE_TRACKS_RULE)) {
    const shown = countLabel(count);
    return {
      title: CHECK_TEXTS.raisedTitle,
      description: `${ANSWER_FAILURE_TEXTS.raisedSentence(shown, CHECK_TEXTS.tracks(countLabel(tracks), tracks === 1))} ${CHECK_TEXTS.raisedAdvice(shown)}`,
      keep: CHECK_TEXTS.keep(shown),
      review: CHECK_TEXTS.review,
    };
  }
  return {
    title: CHECK_TEXTS.ruleTitle,
    description: CHECK_TEXTS.ruleDescription,
    keep: CHECK_TEXTS.keepRule,
    review: CHECK_TEXTS.reviewRule,
  };
}

/**
 * Counts the doubtful fields that she still has to answer.
 *
 * @param total - How many fields her review batch holds, answered ones included.
 * @param answered - How many she answered.
 * @param escalated - How many she handed on.
 * @returns What is left, never below zero.
 */
export function fieldsLeft(total: number, answered: number, escalated: number): number {
  return Math.max(0, total - answered - escalated);
}
