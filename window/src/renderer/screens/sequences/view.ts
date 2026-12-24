/**
 * The pure rules of the screen «Secuencias» (UC-52): what the list asks the core for, what its
 * lines say, and what a partition or a person's answers take from them.
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  EMPTY_DRAFT,
  NO_FILTERS,
  type PartitionDraft,
  ScopeChoice,
} from '../batches/partition-view.ts';
import { REASONS } from '../batches/review-texts.ts';
import { BANDS, FIELDS, NOT_COUNTED, PERIOD, STATES, TABLE } from './texts.ts';

export type Schemas = components['schemas'];

/** What the list asks for: the scope, the filters and the order (UC-52 main.1). */
export interface Query {
  readonly survey: string | undefined;
  readonly stations: readonly string[];
  /** The deployments of the scope, which she names instead of stations. */
  readonly deployments: readonly string[];
  /** The first and last day of the period, or empty for the whole scope. */
  readonly from: string;
  readonly to: string;
  readonly code: string;
  readonly card: string | undefined;
  readonly batch: string | undefined;
  readonly where: Schemas['SequenceWhere'] | undefined;
  readonly answeredBy: string | undefined;
  /** The filters of the partition (UC-06 step 1). */
  readonly narrow: Schemas['PartitionFilters'];
  readonly order: Schemas['SequenceOrder'];
}

/** The list as it opens: the latest survey, nothing narrowed, in the camera's order. */
export const EMPTY_QUERY: Query = {
  survey: undefined,
  stations: [],
  deployments: [],
  from: '',
  to: '',
  code: '',
  card: undefined,
  batch: undefined,
  where: undefined,
  answeredBy: undefined,
  narrow: NO_FILTERS,
  order: 'CameraOrder',
};

/**
 * Gives the scope that the core reads a listing or a review queue over.
 *
 * @param query - What the list asks for.
 * @returns The survey, the stations or deployments, and the period.
 */
export function scopeOf(query: Query): Schemas['ConsultScope'] {
  return {
    surveys: query.survey === undefined ? [] : [query.survey],
    stations: [...query.stations],
    deployments: [...query.deployments],
    period_start: query.from === '' ? null : query.from,
    period_end: query.to === '' ? null : query.to,
    prioritised_set: null,
  };
}

/** Moves the list to another survey, whose cards, batches and deployments are other ones. */
export function ofSurvey(query: Query, survey: string): Query {
  return { ...query, survey, card: undefined, batch: undefined, deployments: [] };
}

// UC-52 main.1 takes stations or deployments, and the core would read both together as one larger
// set, so naming one kind lets go of the other.
/** Takes the stations of the scope, which replace the deployments. */
export function withStations(query: Query, stations: readonly string[]): Query {
  return { ...query, stations, deployments: [] };
}

/** Takes the deployments of the scope, which replace the stations. */
export function withDeployments(query: Query, deployments: readonly string[]): Query {
  return { ...query, deployments, stations: [] };
}

function scopeChoiceOf(query: Query): ScopeChoice {
  if (query.deployments.length > 0) {
    return ScopeChoice.Deployments;
  }
  return query.stations.length > 0 ? ScopeChoice.Stations : ScopeChoice.Survey;
}

/**
 * Gives the filters that the core narrows the scope by.
 *
 * @param query - What the list asks for.
 * @returns The filters, with null for each one she did not set.
 */
export function filtersOf(query: Query): Schemas['SequenceFilters'] {
  const code = query.code.trim();
  return {
    partition_filters: query.narrow,
    card: query.card ?? null,
    batch: query.batch ?? null,
    code: code === '' ? null : code,
    where: query.where ?? null,
    answered_by: query.answeredBy ?? null,
  };
}

/**
 * Takes one filter off, by the name the core gives it when it says which leaves out the most
 * (UC-52 E1.1).
 *
 * @param query - What the list asks for.
 * @param name - The core's name of the filter, such as `difficulty` or `answered_by`.
 * @returns The query without that filter.
 */
export function withoutFilter(query: Query, name: string): Query {
  switch (name) {
    case 'card':
      return { ...query, card: undefined };
    case 'batch':
      return { ...query, batch: undefined };
    case 'code':
      return { ...query, code: '' };
    case 'where':
      return { ...query, where: undefined };
    case 'answered_by':
      return { ...query, answeredBy: undefined };
    default:
      return { ...query, narrow: { ...query.narrow, [name]: null } };
  }
}

/** The band of a confidence, with the thresholds the core filters by (D-500). */
export function bandOf(confidence: number): keyof typeof BANDS {
  if (confidence >= 0.8) {
    return 'Sure';
  }
  return confidence >= 0.5 ? 'Unsure' : 'VeryUnsure';
}

/** Writes the reason of a doubt as the frames do in the middle of a sentence, in lower case. */
export function reasonInSentence(reason: Schemas['ReviewReason']): string {
  return REASONS[reason].toLocaleLowerCase('es');
}

/** Writes a number from 0 to 1 with two decimals and a Spanish comma. */
export function decimal(value: number): string {
  return value.toFixed(2).replace('.', ',');
}

/** Writes a proposal's confidence with its band, such as «Muy insegura · 0,44». */
export function confidenceWords(confidence: number): string {
  return `${BANDS[bandOf(confidence)]} · ${decimal(confidence)}`;
}

/**
 * Words the state of each field of a line. Fields without answers are gathered in one sentence,
 * so that a line stays short while nobody has answered (frame 975:186454).
 *
 * @param states - The state of each field of the sequence.
 * @param nameOf - The name of a field.
 * @returns One sentence a field that has answers, then one for the rest.
 */
export function fieldStateLines(
  states: readonly Schemas['FieldStateLine'][],
  nameOf: (field: string) => string,
): readonly string[] {
  const answered = states.filter((each) => each.state !== 'Unannotated');
  if (answered.length === 0) {
    return [TABLE.allUnanswered];
  }
  const lines = answered.map((each) => `${nameOf(each.field)}: ${STATES[each.state]}`);
  return answered.length < states.length ? [...lines, TABLE.others] : lines;
}

/**
 * Gives the sentence that a partition starts with from the list or from the review queue
 * (UC-52 V3). The filters that a partition cannot carry stay behind; the dialog names them.
 *
 * @param query - What the list asks for.
 * @param review - The reason and field of the doubt, when she cuts doubtful fields.
 * @returns The draft that «Lotes» opens its partition with.
 */
export function partitionDraft(
  query: Query,
  review?: {
    readonly reason: Schemas['ReviewReason'] | undefined;
    readonly field: string | undefined;
  },
): PartitionDraft {
  return {
    ...EMPTY_DRAFT,
    survey: query.survey,
    choice: scopeChoiceOf(query),
    stations: query.stations,
    deployments: query.deployments,
    from: query.from,
    to: query.to,
    kind: review === undefined ? 'Annotation' : 'Review',
    reasons: review?.reason === undefined ? [] : [review.reason],
    fields: review?.field === undefined ? [] : [review.field],
    // A review partition cuts doubtful fields, which the filters of sequences do not describe.
    filters: review === undefined ? query.narrow : NO_FILTERS,
  };
}

/**
 * Orders the sequences a person answered: first those in which her answer differs from the
 * others' leading answer, in the core's order, then the rest in the list's order (D-549).
 *
 * @param comparisons - Her answers that the coordinator may read.
 * @param sequenceOf - The sequence of a field of a sequence.
 * @param listed - The sequences she answered, in the list's order.
 * @returns The sequences in reading order, and how many of them differ.
 */
export function differingFirst(
  comparisons: readonly Schemas['AnswerComparison'][],
  sequenceOf: (row: string) => string | undefined,
  listed: readonly string[],
): { readonly order: readonly string[]; readonly differing: number } {
  const differing = new Set<string>();
  for (const each of comparisons) {
    const sequence = sequenceOf(each.sequence_field);
    if (each.differs && sequence !== undefined) {
      differing.add(sequence);
    }
  }
  const rest = listed.filter((sequence) => !differing.has(sequence));
  return { order: [...differing, ...rest], differing: differing.size };
}

const PEOPLE = new Intl.ListFormat('es', { type: 'conjunction' });

/** Joins the names of several people as a Spanish sentence does, as the frames write holders. */
export function peopleWords(names: readonly string[]): string {
  return PEOPLE.format(names);
}

/**
 * Tells whether the coordinator may still have to answer the sequence. Only an annotation batch
 * that holds it now and that she holds leaves it hers to answer (D-1018). A batch that the screen
 * could not read counts too, since opening one field alone could leave her answers open.
 *
 * @param holdings - The batches that hold or held the sequence.
 * @param batches - The summary of each batch that the screen could read.
 * @param coordinator - Who reads.
 * @returns Whether to treat the sequence as hers to answer.
 */
export function mayStillAnswer(
  holdings: readonly Schemas['BatchHolding'][],
  batches: ReadonlyMap<string, Schemas['BatchSummary']>,
  coordinator: string,
): boolean {
  return holdings.some(({ batch, holds_now }) => {
    const summary = batches.get(batch);
    const hers = summary?.kind === 'Annotation' && summary.holders.includes(coordinator);
    return holds_now && (summary === undefined || hers);
  });
}

/**
 * Chooses the act that shows a field's hidden answers. A coordinator who still has the sequence
 * to answer closes her answers on it (D-1018); one who reviews as an expert opens the field
 * alone (D-744).
 *
 * @param isExpert - Whether she holds the expert role.
 * @param holdsNow - Whether the sequence may still be hers to answer.
 * @returns The sequence's act or the field's act.
 */
export function openingAct(isExpert: boolean, holdsNow: boolean): 'sequence' | 'field' {
  return holdsNow || !isExpert ? 'sequence' : 'field';
}

/** What the screen can show of one medium (UC-52 E2 and E3). */
export type MediumFace = 'shown' | 'erased' | 'lost' | 'binned' | 'away' | 'unreadable';

/**
 * Tells what to show of a medium: its file, its record alone, or why it is missing.
 *
 * @param record - The medium as the sequence view lists it.
 * @param file - What get_medium answered, or undefined while the screen did not ask.
 * @param cloudAway - Whether the core could not fetch the file from the cloud store.
 * @returns The face of the medium.
 */
export function mediumFace(
  record: Schemas['MediumRecord'],
  file: Schemas['MediaFile'] | undefined,
  cloudAway: boolean,
): MediumFace {
  // A lost or erased medium has no file to fail a check, whatever the read of it answered.
  if (record.file_state === 'erased' || record.file_state === 'lost') {
    return record.file_state;
  }
  if (file !== undefined && file.opens && file.content !== null) {
    return 'shown';
  }
  // A medium in «Papelera» shows the copy of this computer or none, and blocks no batch
  // (UC-52 E2, D-968).
  if (record.file_state === 'in the recycle bin') {
    return 'binned';
  }
  return cloudAway ? 'away' : 'unreadable';
}

/**
 * Words why an answer does not count.
 *
 * @param reason - The core's value of the reason, or null when it gives none.
 * @returns A Spanish sentence, without a reason when the screen has no words for it.
 */
export function notCountedWords(reason: string | null): string {
  const words = reason === null ? undefined : NOT_COUNTED[reason];
  return words === undefined ? FIELDS.notCountedWithoutReason : FIELDS.notCounted(words);
}

/**
 * Tells whether the screen keeps a field's answers closed although the core sent them. An expert
 * who reads the answers of a Final field leaves it out of her random checks, so they wait until
 * she opens the field (D-782). Answers that do not count still tell what a person answered.
 *
 * @param field - The field as the sequence view lists it.
 * @param isExpert - Whether the reader holds the expert role.
 * @param opened - The fields that she opened on this page.
 * @returns Whether to keep the answers closed.
 */
export function keptClosed(
  field: Schemas['FieldView'],
  isExpert: boolean,
  opened: ReadonlySet<string>,
): boolean {
  const answered = (field.answers ?? []).length > 0;
  return isExpert && field.state === 'Final' && answered && !opened.has(field.field);
}

const DURATION = /^P(?:(\d+)Y)?(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?)?$/u;
const DAY = 86_400_000;

/**
 * Reads an ISO 8601 duration in milliseconds. The core writes years as 365 days.
 *
 * @param duration - Such as `P3DT2H`.
 * @returns The milliseconds, or 0 for a text the core never writes.
 */
export function millisecondsOf(duration: string): number {
  const parts = DURATION.exec(duration);
  if (parts === null) {
    return 0;
  }
  // A group that the text lacks is undefined, which counts as none of that unit.
  const [years = 0, weeks = 0, days = 0, hours = 0, minutes = 0, seconds = 0] = parts
    .slice(1)
    .map((part: string | undefined) => (part === undefined ? 0 : Number(part)));
  const clock = (hours * 3600 + minutes * 60 + seconds) * 1000;
  return (years * 365 + weeks * 7 + days) * DAY + clock;
}

const DAY_PARTS = { day: 'numeric', month: 'short', year: 'numeric' } as const;

/**
 * Writes the day of an act, such as an import or an answer's arrival, in this computer's time.
 *
 * @param moment - An instant with its offset.
 * @returns Text such as «19 feb 2026».
 */
export function dayOf(moment: string): string {
  return new Date(moment).toLocaleDateString('es', DAY_PARTS);
}

// The core stores a camera's time with the offset of its deployment (QA-7), so the clock that the
// string shows is the station's, and converting it would move an evening photo to the next day.
/**
 * Writes the day on a camera's clock, or a date without a clock.
 *
 * @param moment - Such as `2026-02-19T23:16:00-05:00` or `2026-02-19`.
 * @returns Text such as «19 feb 2026».
 */
export function cameraDay(moment: string): string {
  return new Date(moment.slice(0, 10)).toLocaleDateString('es', { ...DAY_PARTS, timeZone: 'UTC' });
}

/** Writes the hour and minute on a camera's clock, such as «23:16». */
export function cameraTime(moment: string): string {
  return moment.slice(11, 16);
}

/**
 * Words the period of the scope.
 *
 * @param from - The first day, or empty when the period has no start.
 * @param to - The last day, or empty when the period has no end.
 * @returns Such as «del 1 feb 2026 al 10 feb 2026», or empty without a period.
 */
export function periodWords(from: string, to: string): string {
  if (from !== '' && to !== '') {
    return PERIOD.between(cameraDay(from), cameraDay(to));
  }
  if (from !== '') {
    return PERIOD.since(cameraDay(from));
  }
  return to === '' ? '' : PERIOD.until(cameraDay(to));
}
