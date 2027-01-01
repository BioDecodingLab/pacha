/**
 * The rules of the screen «Elige tu próximo lote» (UC-01) that need no React: how the core's
 * figures become the words and shares that a person reads, how the screen orders and filters the
 * offers, and how it words the recommendation.
 *
 * The rules stay apart from the components, so a test checks each one alone and a component only
 * draws what a rule gives (C15 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import {
  DIFFICULTY_LABELS,
  type DiskWords,
  MONTHS,
  REASONS,
  type ReasonText,
  type TermWords,
} from './texts.ts';

type Schemas = components['schemas'];

/** One batch on offer, as `list_offered_batches` gives it. */
export type BatchOffer = Schemas['BatchOffer'];

/** The values of the filter chips, as `list_offered_batches` takes them (UC-01 V3). */
export type BatchFilter = Schemas['BatchFilter'];

/** One review batch on offer, as `list_offered_review_batches` gives it (UC-01 V1.2). */
export type ReviewOffer = Schemas['ReviewBatchOffer'];

/**
 * The two kinds of batch that a person takes on this screen: an annotator takes an annotation
 * batch, and an expert takes a review batch (UC-01 main flow and V1). The kind decides which
 * list the screen reads and which unfinished assignment (E1) it looks for.
 */
export type TakeKind = Extract<Schemas['AssignmentKind'], 'annotation' | 'review'>;

/** What the take, the wait and the exceptions need of a batch, whichever kind it is. */
export interface TakeTarget {
  /** The batch's identifier, which `take_batch` and `get_take_result` take. */
  readonly batch: string;
  /** The batch's code, which each banner names. */
  readonly code: string;
}

/** How many characters of an identifier stand in for a code that the core left empty. */
const SHORT_ID_LENGTH = 8;

/**
 * Gives what the take needs of an annotation batch.
 *
 * @param offer - A batch of `list_offered_batches`.
 * @returns Its identifier and its code.
 */
export function targetOfAnnotation(offer: BatchOffer): TakeTarget {
  return { batch: offer.batch, code: offer.code };
}

/**
 * Gives what the take needs of a review batch.
 *
 * The contract allows a review offer without a code, although the core gives every batch one, so
 * the screen names such a batch by the first characters of its identifier and never writes
 * «null» into a banner.
 *
 * @param offer - A batch of `list_offered_review_batches`.
 * @returns Its identifier and its code, or the start of its identifier.
 */
export function targetOfReview(offer: ReviewOffer): TakeTarget {
  return { batch: offer.batch, code: offer.code ?? offer.batch.slice(0, SHORT_ID_LENGTH) };
}

/** The unit of the sizes: the core's floor of 2 GB counts in gibibytes (D-593). */
const GIB = 1024 ** 3;
const MIB = 1024 ** 2;

/** The core's three classes of difficulty split the share from 0 to 1 into thirds. */
const EASY_BELOW = 1 / 3;
const MEDIUM_BELOW = 2 / 3;

/** The criteria that the recommendation applies, in the order of UC-01 main flow, step 2. */
export type Criterion = NonNullable<BatchOffer['recommended_by']>;

/**
 * Reads the seconds of a duration that the core writes in ISO 8601, such as «PT1H5M».
 *
 * @param text - The duration, with days, hours, minutes and seconds in that order.
 * @returns The seconds, or undefined when the text is no duration.
 */
export function durationSeconds(text: string): number | undefined {
  const match = /^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$/u.exec(text);
  if (match === null || text === 'P' || text.endsWith('T')) {
    return undefined;
  }
  const [, days, hours, minutes, seconds] = match;
  return (
    Number(days ?? 0) * 86_400 +
    Number(hours ?? 0) * 3_600 +
    Number(minutes ?? 0) * 60 +
    Number(seconds ?? 0)
  );
}

/**
 * Writes a duration in the words of the Figma: «20 min», «1 h», «1 h 5 min».
 *
 * The estimate is an average over many sequences, so the figure rounds to the minute and never
 * shows seconds; no batch shows less than one minute.
 *
 * @param seconds - The duration, at least zero.
 * @returns The duration in hours and minutes.
 */
export function durationWords(seconds: number): string {
  const minutes = Math.max(1, Math.round(seconds / 60));
  if (minutes < 60) {
    return `${String(minutes)} min`;
  }
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest === 0 ? `${String(hours)} h` : `${String(hours)} h ${String(rest)} min`;
}

/**
 * Words the time a batch should take her, from the core's duration.
 *
 * @param duration - The ISO 8601 duration that `expected_duration` carries.
 * @returns The words, or undefined when the core's text is no duration.
 */
export function expectedWords(duration: string): string | undefined {
  const seconds = durationSeconds(duration);
  return seconds === undefined ? undefined : durationWords(seconds);
}

// A time of one sequence, to the second, as frame 48:1817 writes «44 s»; a longer one adds the
// minutes. No time reads as zero, since a sequence that took under a second still took time.
function medianWords(seconds: number): string {
  const whole = Math.max(1, Math.round(seconds));
  const minutes = Math.floor(whole / 60);
  const rest = whole % 60;
  if (minutes === 0) {
    return `${String(rest)} s`;
  }
  return rest === 0 ? `${String(minutes)} min` : `${String(minutes)} min ${String(rest)} s`;
}

/**
 * Gives the products of a batch's time estimate that the screen writes, the kind with proposals
 * first. A kind with no sequences left is left out, since it adds no time.
 *
 * @param terms - What `list_offered_batches` gives in `duration_terms`.
 * @returns One product for each kind that has sequences.
 */
export function termsOf(terms: Schemas['DurationTerms']): readonly TermWords[] {
  return [
    { term: terms.with_proposals, withProposals: true },
    { term: terms.without_proposals, withProposals: false },
  ]
    .filter(({ term }) => term.sequences > 0)
    .map(({ term, withProposals }) => {
      const seconds = term.median_time === null ? undefined : durationSeconds(term.median_time);
      return {
        sequences: term.sequences,
        median: seconds === undefined ? undefined : medianWords(seconds),
        own: term.own_median,
        withProposals,
      };
    });
}

/**
 * Words the time a batch should take her, only when some median stands behind it.
 *
 * The core's duration counts nothing for a kind that nobody has timed, so with no median at all
 * it is zero, and «1 min» would promise a time that no figure supports.
 *
 * @param offer - A batch of `list_offered_batches`.
 * @returns The words, or undefined when no kind with sequences has a median.
 */
export function estimateOf(
  offer: Pick<BatchOffer, 'expected_duration' | 'duration_terms'>,
): string | undefined {
  return termsOf(offer.duration_terms).some((term) => term.median !== undefined)
    ? expectedWords(offer.expected_duration)
    : undefined;
}

/**
 * Writes a size in bytes in the unit of the core's floor, with a decimal comma.
 *
 * A size under a tenth of a gigabyte reads in megabytes, so a small batch never shows «0,0 GB».
 *
 * @param bytes - The size, at least zero.
 * @returns For example «1,8 GB» or «30 MB».
 */
export function sizeWords(bytes: number): string {
  if (bytes < GIB / 10) {
    return `${String(Math.round(bytes / MIB))} MB`;
  }
  return `${(bytes / GIB).toFixed(1).replace('.', ',')} GB`;
}

/**
 * Writes a figure of free room, cut down to the unit that it reads in and never rounded up, so
 * «de hasta 1,0 GB» names a size that fits.
 *
 * @param bytes - The room, at least zero.
 * @returns For example «1,0 GB» for 1.06 GB of room.
 */
export function roomWords(bytes: number): string {
  // The step of the unit: a megabyte, or a tenth of a gigabyte where `sizeWords` changes to it.
  const step = bytes < GIB / 10 ? MIB : GIB / 10;
  return sizeWords(Math.floor(bytes / step) * step);
}

// A count of tenths of a gigabyte, with a decimal comma and no «,0», as frame 51:2767 writes
// «254,9 de 256 GB».
function tenthsWords(tenths: number): string {
  return String(tenths / 10).replace('.', ',');
}

/**
 * Writes the figures of the disk that holds the local store.
 *
 * The bytes in use are the difference of the two figures that the line shows, so the used and
 * the free space add up to the size as a person reads them.
 *
 * @param room - What `get_room_check` answered.
 * @returns The disk's name, the space in use, its size and its free space.
 */
export function diskWords(room: Schemas['RoomCheck']): DiskWords {
  const tenth = GIB / 10;
  const size = Math.round(room.disk_size / tenth);
  return {
    name: room.disk_name,
    used: tenthsWords(size - Math.floor(room.free_room / tenth)),
    size: tenthsWords(size),
    free: roomWords(room.free_room),
  };
}

/** How much of an assignment's media has reached this computer, in bytes. */
export interface MediaArrival {
  /** The size of the batch's media. */
  readonly total: number;
  /** The bytes already on this computer. */
  readonly arrived: number;
  /** The bytes still on their way; `arrived` and `toCome` add up to `total`. */
  readonly toCome: number;
  /** Whether every medium is on this computer. */
  readonly complete: boolean;
}

/**
 * Tells how much of the media of an assignment has arrived.
 *
 * `get_media_wait` gives the bytes that the missing media need (`room_needed`), so the bytes that
 * arrived are the batch's media size minus that room. A room above the size, which two reads
 * taken at different moments could give, counts as the whole size, so neither figure ever leaves
 * the range from zero to the size and the bar keeps to its track. The batch counts as arrived
 * only when no sequence and no byte waits, so a core whose two figures disagree never claims it.
 *
 * @param mediaSize - The size of the assignment's media, from `get_open_assignment`.
 * @param wait - What `get_media_wait` answered for the same assignment.
 * @returns The bytes that arrived and the bytes that are still to come.
 */
export function arrivalOf(mediaSize: number, wait: Schemas['MediaWait']): MediaArrival {
  const total = Math.max(0, mediaSize);
  const toCome = Math.min(Math.max(0, wait.room_needed), total);
  return {
    total,
    arrived: total - toCome,
    toCome,
    complete: wait.sequences_waiting === 0 && toCome === 0,
  };
}

/**
 * Writes the two figures of a download under one unit, as the Figma does: «0,4 de 0,6 GB».
 *
 * @param arrival - The bytes that arrived and the size of the whole.
 * @returns The figures; the first keeps its own unit when it differs from the second's.
 */
export function arrivalWords(arrival: Pick<MediaArrival, 'arrived' | 'total'>): string {
  const arrived = sizeWords(arrival.arrived);
  const total = sizeWords(arrival.total);
  const unit = total.slice(total.lastIndexOf(' '));
  return `${arrived.endsWith(unit) ? arrived.slice(0, -unit.length) : arrived} de ${total}`;
}

/**
 * Turns the share of night media into a percentage for a row.
 *
 * @param share - The share from 0 to 1.
 * @returns A whole percentage from 0 to 100.
 */
export function nightPercent(share: number): number {
  return Math.min(100, Math.max(0, Math.round(share * 100)));
}

/**
 * What the computer lacks for a batch's media (UC-01 E5). With no room above the floor she must
 * free room first, and with some room she may also take a smaller batch that fits.
 */
export type Shortage =
  | {
      readonly kind: 'no-room';
      /** The size of the batch's media. */
      readonly needs: number;
      /** The check of the room, whose disk figures the dialog shows. */
      readonly room: Schemas['RoomCheck'];
    }
  | {
      readonly kind: 'some-room';
      /** The size of the batch's media. */
      readonly needs: number;
      /** The room above the floor, which is the largest batch that fits. */
      readonly above: number;
      /** The free space of the computer. */
      readonly free: number;
      /** The bytes of the media that would not arrive. */
      readonly short: number;
    };

/**
 * Tells what the computer lacks for a batch's media, from the core's room check.
 *
 * Room above the floor under one megabyte counts as none, and a shortfall under one megabyte
 * counts as one, so the dialog never states a figure of 0 MB.
 *
 * @param room - What `get_room_check` answered for the batch.
 * @returns The shortage, or undefined when the media fit; media equal to the room fit, as
 *   `take_batch` rules.
 */
export function shortageOf(room: Schemas['RoomCheck']): Shortage | undefined {
  const { media_size: needs, free_above_floor: above } = room;
  if (needs <= above) {
    return undefined;
  }
  if (above < MIB) {
    return { kind: 'no-room', needs, room };
  }
  return {
    kind: 'some-room',
    needs,
    above,
    free: room.free_room,
    short: Math.max(needs - above, MIB),
  };
}

/** The three classes of difficulty that the core's share maps to. */
export type Difficulty = keyof typeof DIFFICULTY_LABELS;

/**
 * Gives the class of a batch's difficulty.
 *
 * The core keeps the class as the middle of its third (1/6, 1/2 or 5/6), so the thirds map each
 * share back to its class.
 *
 * @param share - The difficulty from 0 for the easiest to 1 for the hardest.
 * @returns Easy below one third, Medium below two thirds, otherwise Hard.
 */
export function difficultyClass(share: number): Difficulty {
  if (share < EASY_BELOW) {
    return 'Easy';
  }
  return share < MEDIUM_BELOW ? 'Medium' : 'Hard';
}

/** How many batches each filter chip matches (UC-01 V3.1). */
export type ChipCounts = Readonly<Record<BatchFilter, number>>;

/**
 * Gives the count of each chip from the core's offer counts.
 *
 * Every batch is a day batch or a night batch, so «Todos» counts both.
 *
 * @param counts - What `get_offer_counts` returned.
 * @returns The count of «Todos» and of each filter.
 */
export function chipCounts(counts: Schemas['OfferCounts']): ChipCounts {
  return {
    All: counts.day + counts.night,
    Day: counts.day,
    Night: counts.night,
    WithProposals: counts.with_proposals,
    WithoutProposals: counts.without_proposals,
  };
}

/** The offers in the two groups of the list. */
export interface Grouped {
  /** The batch that PACHA recommends, when one of the offers carries the criterion. */
  readonly recommended: BatchOffer | undefined;
  /** The other batches, in the order that the core gave them. */
  readonly others: readonly BatchOffer[];
}

/**
 * Splits the offers into the recommended batch and the others.
 *
 * The core marks at most one batch with the criterion that decided (UC-01 V3.2), and gives
 * no other order than its own, so the others keep it.
 *
 * @param offers - What `list_offered_batches` returned.
 * @returns The recommended batch, if any, and the rest.
 */
export function grouped(offers: readonly BatchOffer[]): Grouped {
  const recommended = offers.find((offer) => offer.recommended_by !== null);
  return {
    recommended,
    others: offers.filter((offer) => offer !== recommended),
  };
}

/**
 * Chooses the batch that the detail pane shows.
 *
 * @param offers - The offers now on the list.
 * @param chosen - The batch the person chose, which may have left the list with a new filter.
 * @returns The chosen batch while it is listed, otherwise the recommended one, otherwise the first.
 */
export function selectedOf(
  offers: readonly BatchOffer[],
  chosen: string | undefined,
): BatchOffer | undefined {
  return (
    offers.find((offer) => offer.batch === chosen) ??
    offers.find((offer) => offer.recommended_by !== null) ??
    offers[0]
  );
}

/** One line of the reasons of the recommendation: its label, the rest, and whether it decided. */
export interface Reason extends ReasonText {
  /** Whether this criterion decided, which the pane marks with a star in place of a tick. */
  readonly decides: boolean;
}

/**
 * Words why PACHA recommends a batch, one line per criterion that it consulted.
 *
 * PACHA applies three criteria in order: the priority that the experts set, the kind of batch she
 * answers best, and the shortest time. The core reports only the criterion that decided, so an
 * earlier line says that its criterion did not decide and names no cause, and the later criteria
 * get no line, since PACHA never consulted them.
 *
 * @param criterion - The criterion that decided, from `recommended_by`.
 * @param nightShare - The batch's share of night media, which tells its kind for the second criterion.
 * @returns The lines, the last of which decides.
 */
export function reasonsFor(criterion: Criterion, nightShare: number): readonly Reason[] {
  switch (criterion) {
    case 'HighestPriority':
      return [{ ...REASONS.priorityDecides, decides: true }];
    case 'BestKind':
      return [
        { ...REASONS.priorityPasses, decides: false },
        {
          ...(nightShare > 0.5 ? REASONS.kindDecidesNight : REASONS.kindDecidesDay),
          decides: true,
        },
      ];
    case 'ShortestTime':
      return [
        { ...REASONS.priorityPasses, decides: false },
        { ...REASONS.kindPasses, decides: false },
        { ...REASONS.timeDecides, decides: true },
      ];
  }
}

interface Day {
  readonly year: number;
  readonly month: number;
  readonly day: number;
}

function dayOf(date: string): Day | undefined {
  const match = /^(\d{4})-(\d{2})-(\d{2})/u.exec(date);
  if (match === null) {
    return undefined;
  }
  return { year: Number(match[1]), month: Number(match[2]), day: Number(match[3]) };
}

/**
 * Writes the period that a batch's media cover, as the Figma writes «20–25 jun».
 *
 * @param period - The first and the last day, as dates of the core.
 * @returns «20–25 jun» inside one month, «28 may – 3 jun» across months and «28 dic 2025 – 3
 *   ene 2026» across years; undefined when a date does not read.
 */
export function periodWords(period: Schemas['Period']): string | undefined {
  const start = dayOf(period.start);
  const end = dayOf(period.end);
  const startMonth = start === undefined ? undefined : MONTHS[start.month - 1];
  const endMonth = end === undefined ? undefined : MONTHS[end.month - 1];
  if (
    start === undefined ||
    end === undefined ||
    startMonth === undefined ||
    endMonth === undefined
  ) {
    return undefined;
  }
  if (start.year !== end.year) {
    return `${String(start.day)} ${startMonth} ${String(start.year)} – ${String(end.day)} ${endMonth} ${String(end.year)}`;
  }
  if (start.month !== end.month) {
    return `${String(start.day)} ${startMonth} – ${String(end.day)} ${endMonth}`;
  }
  return start.day === end.day
    ? `${String(start.day)} ${startMonth}`
    : `${String(start.day)}–${String(end.day)} ${startMonth}`;
}

/**
 * Puts the review batches that nobody holds first, as UC-01 V1.2 asks (D-503).
 *
 * The core already sorts the list so; the screen applies the rule itself, so a core that changed
 * its order would not change what the expert sees first. The sort is stable, so each group keeps
 * the core's order.
 *
 * @param offers - What `list_offered_review_batches` returned.
 * @returns The batches nobody holds, then the batches that someone holds.
 */
export function reviewOrder(offers: readonly ReviewOffer[]): readonly ReviewOffer[] {
  return [
    ...offers.filter((offer) => offer.holders.length === 0),
    ...offers.filter((offer) => offer.holders.length > 0),
  ];
}

/**
 * Chooses the review batch that the detail pane shows.
 *
 * @param offers - The review batches on the list.
 * @param chosen - The batch the person chose, which may have left the list.
 * @returns The chosen batch while it is listed, otherwise the first.
 */
export function selectedReview(
  offers: readonly ReviewOffer[],
  chosen: string | undefined,
): ReviewOffer | undefined {
  return offers.find((offer) => offer.batch === chosen) ?? offers[0];
}

/** How many doubtful fields of a review batch still need the same number of answers. */
export interface NeedGroup {
  /** The answers that each field of the group still needs. */
  readonly answers: number;
  /** The fields of the group. */
  readonly fields: number;
}

/**
 * Groups the doubtful fields of a review batch by the answers that each still needs.
 *
 * A field needs the answers that its consensus rule still lacks (UC-01 V1.2), and the core names
 * each field by identifier only, so the screen tells how many fields need how many answers.
 *
 * @param fields - The `doubtful_fields` of one offer.
 * @returns One group for each number of answers, the fewest answers first.
 */
export function needGroups(fields: readonly Schemas['DoubtfulFieldNeed'][]): readonly NeedGroup[] {
  const counts = new Map<number, number>();
  for (const field of fields) {
    counts.set(field.answers_still_needed, (counts.get(field.answers_still_needed) ?? 0) + 1);
  }
  return [...counts]
    .map(([answers, count]) => ({ answers, fields: count }))
    .toSorted((a, b) => a.answers - b.answers);
}
