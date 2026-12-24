/**
 * The rules of the partition screen that need no screen: the request that the sentence makes,
 * the figures of the proposal, and which moves and merges the coordinator may ask (UC-06).
 *
 * The core cuts the proposal and applies her changes (UC-06 main.2 and V1). The window only tells
 * apart what it may offer from what the core would refuse, so that she cannot ask for the
 * impossible.
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  DAY_NIGHT,
  DIFFICULTY_NAMES,
  LEFT_OUT_LABELS,
  LONG_MONTHS,
  MONTHS,
  REASON_WORDS,
  SENTENCE_PERIOD,
  sizeMessage,
} from './texts.ts';
import { REVIEW } from './review-texts.ts';

type Schemas = components['schemas'];

/** A batch of the proposal, as the core cuts it. */
export type ProposedBatch = Schemas['ProposedBatch'];
/** What the core proposes for one request. */
export type PartitionProposal = Schemas['PartitionProposal'];
/** What the coordinator asks, as the core takes it. */
export type PartitionRequest = Schemas['PartitionRequest'];
/** The level that the request locks. */
export type PartitionScope = Schemas['PartitionScope'];
/** The filters that narrow the scope. */
export type PartitionFilters = Schemas['PartitionFilters'];
/** A first and a last day. */
export type Period = Schemas['Period'];
/** The criterion that cuts the batches: annotation batches take three of them, review two. */
export type Criterion = Schemas['PartitionCriterion'];

/** The level of the scope that the sentence names. */
export const ScopeChoice = {
  Survey: 'Survey',
  Stations: 'Stations',
  Deployments: 'Deployments',
  Set: 'PrioritisedSet',
} as const;
export type ScopeChoice = (typeof ScopeChoice)[keyof typeof ScopeChoice];

/** The sentence as the coordinator has built it so far. */
export interface PartitionDraft {
  readonly survey: string | undefined;
  readonly choice: ScopeChoice;
  readonly stations: readonly string[];
  readonly deployments: readonly string[];
  /** The released prioritised set, when the scope is one (UC-06 V3). */
  readonly set: string | undefined;
  /** The first and the last day of the period, or empty for the whole scope. */
  readonly from: string;
  readonly to: string;
  readonly criterion: Criterion;
  /** Whether she cuts sequences, or doubtful fields of the review queue (UC-06 V5). */
  readonly kind: Schemas['BatchKind'];
  /** The reasons of the doubt that a review batch takes, none taking every one. */
  readonly reasons: readonly Schemas['ReviewReason'][];
  readonly size: string;
  readonly fields: readonly string[];
  readonly filters: PartitionFilters;
}

/** The filters of a sentence that narrows nothing. */
export const NO_FILTERS: PartitionFilters = {
  camera: null,
  species: null,
  observation_type: null,
  species_basis: null,
  field_state: null,
  day_or_night: null,
  difficulty: null,
  confidence_band: null,
  individually_identified: null,
};

/** The sentence that the screen starts with. */
export const EMPTY_DRAFT: PartitionDraft = {
  survey: undefined,
  choice: ScopeChoice.Survey,
  stations: [],
  deployments: [],
  set: undefined,
  from: '',
  to: '',
  criterion: 'ByCard',
  kind: 'Annotation',
  reasons: [],
  size: '',
  fields: [],
  filters: NO_FILTERS,
};

/**
 * Gives the level that the sentence asks for, or none while the sentence names no whole one.
 *
 * @param draft - The sentence.
 * @returns The scope, or undefined until the survey, the stations or the deployments are named.
 */
export function scopeOf(draft: PartitionDraft): PartitionScope | undefined {
  const { choice, survey, set } = draft;
  const stations = choice === ScopeChoice.Stations ? [...draft.stations].sort() : [];
  const deployments = choice === ScopeChoice.Deployments ? [...draft.deployments].sort() : [];
  const complete =
    choice === ScopeChoice.Set
      ? set !== undefined
      : survey !== undefined &&
        (choice === ScopeChoice.Survey || stations.length + deployments.length > 0);
  if (!complete) {
    return undefined;
  }
  return {
    kind: draft.kind,
    level: choice,
    survey: choice === ScopeChoice.Set ? null : (survey ?? null),
    stations,
    deployments,
    prioritised_set: choice === ScopeChoice.Set ? (set ?? null) : null,
    batches: [],
  };
}

/**
 * Says why a batch size is no whole number from 1 to the size of the scope (UC-06 E4, D-508).
 *
 * @param size - What she typed.
 * @param scope - The sequences of the scope, or undefined before the first proposal counts them.
 * @param kind - The kind of batch, which words the range in sequences or in doubts.
 * @returns The range that fits, or undefined when the size fits.
 */
export function sizeProblem(
  size: string,
  scope: number | undefined,
  kind: Schemas['BatchKind'] = 'Annotation',
): string | undefined {
  const value = Number(size);
  const fits = /^\d+$/.test(size.trim()) && value >= 1 && value <= (scope ?? value);
  if (fits) {
    return undefined;
  }
  return kind === 'Review' ? REVIEW.sizeProblem(scope) : sizeMessage(scope);
}

/**
 * Gives the request of a complete sentence, which the core takes as it is.
 *
 * @param draft - The sentence.
 * @returns The request, or undefined while the sentence lacks a level, a field or a size, or
 *   names one day of its period only.
 */
export function requestOf(draft: PartitionDraft): PartitionRequest | undefined {
  const scope = scopeOf(draft);
  const halfPeriod = draft.choice !== ScopeChoice.Set && (draft.from === '') !== (draft.to === '');
  if (
    scope === undefined ||
    halfPeriod ||
    // A review batch may take every field, since the fields are a filter of it (UC-06 V5).
    (draft.kind === 'Annotation' && draft.fields.length === 0) ||
    sizeProblem(draft.size, undefined) !== undefined
  ) {
    return undefined;
  }
  // A released set is cut in rank order, whatever its card or period (UC-06 V3).
  const set = draft.choice === ScopeChoice.Set;
  return {
    scope,
    period: set || draft.from === '' ? null : { start: draft.from, end: draft.to },
    criterion: set ? 'ByCard' : draft.criterion,
    fields: [...draft.fields].sort(),
    batch_size: Number(draft.size),
    filters: Object.values(draft.filters).every((value) => value === null) ? null : draft.filters,
    blind: false,
    doubt_reasons: [...draft.reasons].sort(),
  };
}

/** One line of the count of sequences that stay out, with its cause in words. */
export interface LeftOutLine {
  readonly label: string;
  readonly count: number;
}

// The order in which the Figma lists the causes (frame 52:3183). The last two show only when
// they keep a sequence out, because most organisations hold no restricted field.
const LEFT_OUT_ORDER: readonly (readonly [Schemas['LeftOutReason'], boolean])[] = [
  ['FiltersLeaveOut', true],
  ['MediumUnverifiedOrUnreadable', true],
  ['EveryMediumInPapeleraOrErased', true],
  ['Withdrawn', true],
  ['HeldByOpenBatch', true],
  ['EveryFieldFinalOrWaitingForExperts', true],
  ['RestrictedFieldKeptToCoordinators', false],
  ['ScopeHoldsNone', false],
  ['OnCoordinatorsList', false],
];

/**
 * Counts the sequences of the scope: those that enter and those that stay out (UC-06 main.2).
 *
 * @param proposal - What the core proposes.
 * @returns The whole scope.
 */
export function sequencesInScope(proposal: PartitionProposal): number {
  return proposal.left_out.reduce(
    (total, group) => total + group.count,
    proposal.sequences_entering,
  );
}

/**
 * Lists the causes that keep sequences out, in the Figma's order.
 *
 * @param proposal - What the core proposes.
 * @returns A line per cause, with 0 for the causes the frame always shows.
 */
export function leftOutLines(proposal: PartitionProposal): readonly LeftOutLine[] {
  const counts = new Map(proposal.left_out.map((group) => [group.reason, group.count]));
  return LEFT_OUT_ORDER.flatMap(([reason, always]) => {
    const count = counts.get(reason) ?? 0;
    return always || count > 0 ? [{ label: LEFT_OUT_LABELS[reason], count }] : [];
  });
}

function month(day: string): string {
  return MONTHS[Number(day.slice(5, 7)) - 1] ?? '';
}

/**
 * Words a period by its months, such as «may 2025» or «may – jun 2025».
 *
 * @param period - The first and the last day.
 * @returns The months, with each year once.
 */
export function periodLabel(period: Period): string {
  const [first, last] = [period.start.slice(0, 4), period.end.slice(0, 4)];
  const end = `${month(period.end)} ${last}`;
  if (first !== last) {
    return `${month(period.start)} ${first} – ${end}`;
  }
  return month(period.start) === month(period.end) ? end : `${month(period.start)} – ${end}`;
}

function isLastDay(day: string): boolean {
  const next = new Date(`${day}T00:00:00Z`);
  next.setUTCDate(next.getUTCDate() + 1);
  return next.getUTCDate() === 1;
}

/**
 * Words the period of the sentence: by its months when it covers whole ones, else by its days,
 * with the years only when the period crosses one.
 *
 * @param period - The first and the last day.
 * @returns Such as «mayo y junio» or «3 de mayo a 12 de junio».
 */
export function sentencePeriod(period: Period): string {
  const [first, last] = [period.start, period.end];
  const years = first.slice(0, 4) !== last.slice(0, 4);
  const whole = first.endsWith('-01') && isLastDay(last);
  const word = (day: string): string => {
    const name = LONG_MONTHS[Number(day.slice(5, 7)) - 1] ?? '';
    const dated = whole ? name : SENTENCE_PERIOD.day(Number(day.slice(8, 10)), name);
    return years ? `${dated} ${day.slice(0, 4)}` : dated;
  };
  if (word(first) === word(last)) {
    return word(first);
  }
  const next = Number(last.slice(5, 7)) === Number(first.slice(5, 7)) + 1;
  return SENTENCE_PERIOD.range(word(first), word(last), whole && next && !years);
}

/**
 * Words a share from 0 to 1 as a whole percentage.
 *
 * @param share - The share.
 * @returns Such as «12 %».
 */
export function percent(share: number): string {
  return `${String(Math.round(share * 100))} %`;
}

/**
 * Gives the minutes of a duration of the core, such as «PT1H5M».
 *
 * @param duration - A duration in the ISO 8601 form.
 * @returns The minutes, rounded up.
 */
export function minutesOf(duration: string): number {
  const parts = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?)?$/.exec(duration);
  // A part that the duration leaves out is not in the match.
  const part = (text: string | undefined): number => Number(text ?? 0);
  return Math.ceil(
    part(parts?.[1]) * 1440 + part(parts?.[2]) * 60 + part(parts?.[3]) + part(parts?.[4]) / 60,
  );
}

/** The classes of difficulty that a proposal shows and a coordinator may set (UC-06 V1.1). */
export const DIFFICULTIES = [
  // The core splits 0 to 1 into three equal bands (D-328), so each class is set at its middle.
  { name: DIFFICULTY_NAMES.easy, share: 1 / 6, below: 1 / 3 },
  { name: DIFFICULTY_NAMES.medium, share: 1 / 2, below: 2 / 3 },
  { name: DIFFICULTY_NAMES.hard, share: 5 / 6, below: Number.POSITIVE_INFINITY },
] as const;
export type Difficulty = (typeof DIFFICULTIES)[number];

/**
 * Gives the class of a difficulty share.
 *
 * @param share - The difficulty from 0, the easiest, to 1.
 * @returns The class.
 */
export function difficultyOf(share: number): Difficulty {
  return DIFFICULTIES.find((difficulty) => share < difficulty.below) ?? DIFFICULTIES[2];
}

/**
 * Says in words what makes a batch easy or hard: the share of day for an easy batch and of
 * night for the others, then the reasons that the core gives (UC-06 main.2, D-328).
 *
 * @param batch - The proposed batch.
 * @returns Such as «91 % de noche · modelos inseguros».
 */
export function difficultyWords(
  batch: Pick<ProposedBatch, 'difficulty' | 'night_share' | 'difficulty_reasons'>,
): string {
  const night = difficultyOf(batch.difficulty) !== DIFFICULTIES[0];
  const parts = [
    night
      ? DAY_NIGHT.night(percent(batch.night_share))
      : DAY_NIGHT.day(percent(1 - batch.night_share)),
  ];
  for (const reason of batch.difficulty_reasons) {
    const words = REASON_WORDS[reason];
    if (words !== undefined) {
      parts.push(words);
    }
  }
  return parts.join(' · ');
}

function sameSet(first: readonly string[], second: readonly string[]): boolean {
  return first.length === second.length && first.every((value) => second.includes(value));
}

// The core keeps the fields, cameras and reasons of a batch as sets, whose order changes between
// two replies, so they are compared without it.
function canonical(batch: ProposedBatch): string {
  return JSON.stringify({
    ...batch,
    cameras: [...batch.cameras].sort(),
    difficulty_reasons: [...batch.difficulty_reasons].sort(),
    fields: [...batch.fields].sort(),
  });
}

/**
 * Says whether two replies of the core hold the same batches.
 *
 * @param first - The batches of one reply.
 * @param second - Those of the other.
 * @returns Whether nothing but the order of their sets differs.
 */
export function sameBatches(
  first: readonly ProposedBatch[],
  second: readonly ProposedBatch[],
): boolean {
  return (
    first.length === second.length &&
    first.every((batch, index) => {
      const other = second[index];
      return other !== undefined && canonical(batch) === canonical(other);
    })
  );
}

/** The figures of one proposal, which the notice of a lapsed lock compares. */
export interface ProposalFigures {
  readonly sequences: number;
  readonly batches: number;
}

/** What differs between a proposal and the one that PACHA made again (UC-06 E6.2). */
export interface ProposalChange {
  /** Whether both cut the same sequences into the same batches, asking the same fields. */
  readonly same: boolean;
  readonly before: ProposalFigures;
  readonly after: ProposalFigures;
}

/**
 * Compares the sequences and fields of two proposals, whatever the keys of their batches.
 *
 * @param before - The proposal as she had it.
 * @param after - The one made again.
 * @returns What changed.
 */
export function proposalChange(
  before: PartitionProposal,
  after: PartitionProposal,
): ProposalChange {
  const shape = (proposal: PartitionProposal): string =>
    JSON.stringify(
      proposal.batches
        .map((batch) => JSON.stringify([[...batch.sequences].sort(), [...batch.fields].sort()]))
        .sort(),
    );
  const figures = (proposal: PartitionProposal): ProposalFigures => ({
    sequences: proposal.sequences_entering,
    batches: proposal.batches.length,
  });
  return {
    same: shape(before) === shape(after),
    before: figures(before),
    after: figures(after),
  };
}

/**
 * Says whether two batches may merge or exchange sequences: they ask the same fields and are
 * both blind or both not (D-513).
 *
 * @param first - One batch.
 * @param second - The other.
 * @returns Whether the core would accept the move or the merge.
 */
export function mayExchange(first: ProposedBatch, second: ProposedBatch): boolean {
  return first.blind === second.blind && sameSet(first.fields, second.fields);
}

/**
 * Lists the batches that may receive the sequences of one batch.
 *
 * @param batches - The proposal's batches.
 * @param source - The batch that gives the sequences.
 * @returns The other batches that ask the same work.
 */
export function targetsFor(
  batches: readonly ProposedBatch[],
  source: ProposedBatch,
): readonly ProposedBatch[] {
  return batches.filter((batch) => batch.key !== source.key && mayExchange(source, batch));
}

/**
 * Says whether the marked batches may merge.
 *
 * @param marked - The batches she marked.
 * @returns Whether there are two or more that ask the same work.
 */
export function mayMerge(marked: readonly ProposedBatch[]): boolean {
  const [first, ...rest] = marked;
  return first !== undefined && rest.length > 0 && rest.every((other) => mayExchange(first, other));
}

/**
 * Says whether the days of two batches cross.
 *
 * Two batches cut in the camera's order may share the day where one ends and the next starts,
 * which is no crossing; the core applies the same rule.
 *
 * @param first - The days of one batch.
 * @param second - The days of the other.
 * @returns Whether they cross.
 */
export function periodsCross(first: Period, second: Period): boolean {
  return first.start < second.end && second.start < first.end;
}

function periodOfDays(days: readonly string[]): Period | undefined {
  const sorted = [...days].sort();
  const [start, end] = [sorted[0], sorted.at(-1)];
  return start === undefined || end === undefined ? undefined : { start, end };
}

/**
 * Says whether a move would make the days of two batches cross, which the coordinator must
 * confirm (UC-06 V1.1).
 *
 * @param source - The batch that gives the sequences.
 * @param target - The batch that receives them.
 * @param moved - The sequences that move.
 * @param days - The day of each sequence.
 * @returns Whether the days would cross; false while a day is unknown, since the core then
 *   answers the question when she sends the move.
 */
export function moveCrosses(
  source: ProposedBatch,
  target: ProposedBatch,
  moved: ReadonlySet<string>,
  days: ReadonlyMap<string, string>,
): boolean {
  if (periodsCross(source.period, target.period)) {
    return false;
  }
  const known = (sequences: readonly string[]): string[] | undefined => {
    const found = sequences.map((sequence) => days.get(sequence));
    return found.every((day) => day !== undefined) ? found : undefined;
  };
  const left = known(source.sequences.filter((sequence) => !moved.has(sequence)));
  const joined = known([...target.sequences, ...moved]);
  if (left === undefined || joined === undefined) {
    return false;
  }
  const [kept, received] = [periodOfDays(left), periodOfDays(joined)];
  return kept !== undefined && received !== undefined && periodsCross(kept, received);
}

/**
 * Marks or unmarks one sequence, or the whole run from the last one marked with the shift key.
 *
 * @param marked - The sequences marked now.
 * @param order - The sequences as the list shows them.
 * @param sequence - The one she clicked.
 * @param anchor - The one she clicked before, when she holds the shift key.
 * @returns The sequences marked after the click.
 */
export function toggled(
  marked: ReadonlySet<string>,
  order: readonly string[],
  sequence: string,
  anchor: string | undefined,
): ReadonlySet<string> {
  const next = new Set(marked);
  const on = !marked.has(sequence);
  const [from, to] = [order.indexOf(anchor ?? sequence), order.indexOf(sequence)];
  const run = from < 0 ? [sequence] : order.slice(Math.min(from, to), Math.max(from, to) + 1);
  for (const item of run) {
    if (on) {
      next.add(item);
    } else {
      next.delete(item);
    }
  }
  return next;
}

/**
 * Sets whether a proposed batch is blind (UC-06 V7).
 *
 * @param proposal - The proposal.
 * @param key - The batch.
 * @param blind - Whether its annotators see no proposal of any program.
 * @returns The proposal with the batch changed.
 */
export function withBlind(
  proposal: PartitionProposal,
  key: string,
  blind: boolean,
): PartitionProposal {
  return {
    ...proposal,
    batches: proposal.batches.map((batch) => (batch.key === key ? { ...batch, blind } : batch)),
  };
}

/** How long a lock holds after her computer last marked it (D-904). */
export const LOCK_MS = 600_000;

/**
 * Says whether her lock has lapsed: her computer has not marked it for 10 minutes (D-904).
 *
 * @param markedAt - When the core last marked the lock alive, in milliseconds.
 * @param now - The present, in milliseconds.
 * @returns Whether it lapsed.
 */
export function hasLapsed(markedAt: number, now: number): boolean {
  return now - markedAt >= LOCK_MS;
}

/**
 * Words the time that her lock still holds without another mark from her computer.
 *
 * @param markedAt - When the core last marked the lock alive, in milliseconds.
 * @param now - The present, in milliseconds.
 * @returns Minutes and seconds, such as «9:12», never under «0:00».
 */
export function lockTimeLeft(markedAt: number, now: number): string {
  const left = Math.max(0, LOCK_MS / 1000 - Math.floor((now - markedAt) / 1000));
  return `${String(Math.floor(left / 60))}:${String(left % 60).padStart(2, '0')}`;
}
