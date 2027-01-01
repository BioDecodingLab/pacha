/**
 * Invented batches, people and a fake core for the stories and the tests of the screen «Elige tu
 * próximo lote».
 *
 * Every code, camera, survey and person is invented (D-1082). The figures follow UC-01: a batch of
 * 24 sequences that takes about 20 minutes, a night batch, one with proposals, and a disk with 1.1
 * GB of room above the floor. `BatchesCore` answers the operations of the screen as the real
 * core does: a list refused while an assignment is open, a take refused by one of four
 * exceptions, a result that the cloud store confirms after some reads, and the media of the new
 * assignment that still wait. The review batches of UC-01 V1 are three, one that nobody holds
 * and two that other experts hold. The first sequence of the new assignment holds one photo, which
 * the large photo of «Lote tomado» shows.
 */

import type { components } from '../../../shared/api/schema.ts';
import { personId } from '../../api/current-person.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { durationSeconds } from './take-flow.ts';
import type { RecordedCall } from '../../api/fake-local-api.ts';
import type { ShellList } from '../../../shared/api/shell-lists.ts';
import dayAddress from '../annotate-sequence/fixtures/day.png?inline';
import { contentOfDataAddress } from '../annotate-sequence/fixtures.ts';

type Schemas = components['schemas'];

/** The invented annotator who takes the batches. */
export const ANNOTATOR = personId('4d2c9a71-6b3e-4f08-a5d1-7c8e0b2f9a63');

/** The same invented person when she holds the expert role and takes review batches (UC-01 V1). */
export const EXPERT = ANNOTATOR;

/** The invented experts who hold review batches. */
export const HOLDERS = [
  '5e3dab82-7c4f-4a19-b6e2-8d9f1c3a0b74',
  '6f4ebc93-8d50-4b2a-87f3-9ea02d4b1c85',
] as const;

const GIB = 1024 ** 3;

/** The invented survey that every batch belongs to. */
export const SURVEY_ID = 'a3b4c5d6-1e2f-4a8b-9c0d-1e2f3a4b5c6d';

/** The invented survey's name. */
export const SURVEY_NAME = 'Monitoreo 2025';

/** The invented cameras, by their code. */
export const CAMERA_IDS = {
  RIV03: '11111111-2222-4333-8444-555555555503',
  RIV04: '11111111-2222-4333-8444-555555555504',
  RIV07: '11111111-2222-4333-8444-555555555507',
  RIV20: '11111111-2222-4333-8444-555555555520',
} as const;

/** The code of an invented camera, by its identifier. */
const CAMERA_CODES: ReadonlyMap<string, string> = new Map(
  Object.entries(CAMERA_IDS).map(([code, id]) => [id, code]),
);

/** The names of the fields that the batches ask, as frame 48:1817 writes them. */
const ASKED_NAMES: readonly string[] = ['Especie', 'Cuántos', 'Qué hace'];

/** The fields of the new assignment, as `list_fields_to_answer` gives them. */
export const ASKED_FIELDS: readonly Schemas['FieldToAnswer'][] = ASKED_NAMES.map((name, index) => ({
  field: `f1e1d000-0000-4000-8000-00000000000${String(index + 1)}`,
  name,
  kind: 'list of values',
  answer_granularity: 'one answer per animal',
  choices: [],
  depends_on: [],
  name_translations: [],
  range: null,
  several_values: false,
  unit: null,
}));

/** The photo of the first sequence, as get_medium writes a medium's content. */
export const PHOTO_CONTENT = contentOfDataAddress(dayAddress);

/** A medium of the next sequence of an assignment, invented. */
export function mediumOf(
  number: number,
  kind: Schemas['MediaView']['kind'] = 'still',
): Schemas['MediaView'] {
  return {
    medium: `0190f2a4-7c3e-7d1a-9b2c-3d4e5f7000${String(number).padStart(2, '0')}`,
    kind,
    state: 'available',
    taken_at: `2025-06-20T10:00:0${String(number)}`,
  };
}

/**
 * Builds an offer from the few fields that a scene changes.
 *
 * @param code - The batch's code.
 * @param fields - The fields that differ from a day batch of 24 sequences without a recommendation.
 * @returns The offer.
 */
export function offerOf(
  code: string,
  fields: Partial<Schemas['BatchOffer']> = {},
): Schemas['BatchOffer'] {
  const suffix = code.slice(-4);
  const { sequences_left: left = 24, carries_proposals: proposed = true } = fields;
  const seconds = (durationSeconds(fields.expected_duration ?? 'PT20M') ?? 0) / left;
  // Her own median of the batch's kind, so the line under the time multiplies to the time above.
  const timed = {
    sequences: left,
    median_time: `PT${String(Math.round(seconds))}S`,
    own_median: true,
  };
  const none = { sequences: 0, median_time: null, own_median: false };
  return {
    batch: `00000000-0000-4000-8000-${suffix.padStart(4, '0').padEnd(12, '0')}`,
    code,
    survey: SURVEY_ID,
    deployments: ['22222222-3333-4444-8555-666666666601'],
    deployment_codes: ['RIV03 CAM 031 2025-06-20'],
    cameras: [CAMERA_IDS.RIV03],
    period: { start: '2025-06-20', end: '2025-06-25' },
    sequences_left: 24,
    people_count: 0,
    carries_proposals: true,
    night_share: 0.04,
    difficulty: 1 / 6,
    expected_duration: 'PT20M',
    recommended_by: null,
    asked_fields: ASKED_NAMES.slice(),
    duration_terms: {
      with_proposals: proposed ? timed : none,
      without_proposals: proposed ? none : timed,
    },
    ...fields,
  };
}

/** The batch that PACHA recommends: the shortest of the day batches. */
export const RECOMMENDED = offerOf('RIV25-1003-a71f', { recommended_by: 'ShortestTime' });

/** The batches on offer, as the core gives them when no filter is chosen. */
export const OFFERS: readonly Schemas['BatchOffer'][] = [
  RECOMMENDED,
  offerOf('RIV25-1003-0d4e', {
    sequences_left: 12,
    night_share: 0,
    carries_proposals: false,
    difficulty: 0.5,
    expected_duration: 'PT25M',
    people_count: 1,
  }),
  offerOf('RIV25-1007-b3f0', {
    sequences_left: 40,
    night_share: 0.18,
    expected_duration: 'PT30M',
    cameras: [CAMERA_IDS.RIV04],
    period: { start: '2025-06-28', end: '2025-07-03' },
    deployments: ['22222222-3333-4444-8555-666666666602'],
    deployment_codes: ['RIV04 CAM 044 2025-06-28'],
  }),
  offerOf('RIV25-1008-d21c', {
    sequences_left: 52,
    night_share: 0.66,
    difficulty: 5 / 6,
    expected_duration: 'PT1H5M',
    cameras: [CAMERA_IDS.RIV20],
    deployments: ['22222222-3333-4444-8555-666666666603'],
    deployment_codes: ['RIV20 CAM 052 2025-06-20'],
    people_count: 2,
  }),
  offerOf('RIV25-1009-e60a', {
    sequences_left: 64,
    night_share: 0.78,
    carries_proposals: false,
    difficulty: 5 / 6,
    expected_duration: 'PT45M',
    cameras: [CAMERA_IDS.RIV07],
    deployments: ['22222222-3333-4444-8555-666666666604'],
    deployment_codes: ['RIV07 CAM 017 2025-06-20'],
  }),
];

/**
 * The recommended batch when its media come from two deployments, one on each of two cameras,
 * so a story and a test can name both (UC-01 main.2).
 */
export const SPANNING = offerOf(RECOMMENDED.code, {
  recommended_by: 'ShortestTime',
  deployments: ['22222222-3333-4444-8555-666666666601', '22222222-3333-4444-8555-666666666602'],
  deployment_codes: ['RIV03 CAM 031 2025-06-20', 'RIV04 CAM 044 2025-06-28'],
  cameras: [CAMERA_IDS.RIV03, CAMERA_IDS.RIV04],
  period: { start: '2025-06-20', end: '2025-07-03' },
});

/**
 * Builds the doubtful fields of a review batch: one field for each number in the list, which is
 * the answers that the field still needs.
 *
 * @param seed - Tells the batches apart in the identifiers.
 * @param needs - The answers that each field still needs.
 * @returns The fields, each on a sequence of its own.
 */
function doubtfulOf(seed: number, needs: readonly number[]): Schemas['DoubtfulFieldNeed'][] {
  const tail = (index: number): string =>
    `${String(seed)}${String(index).padStart(3, '0')}`.padStart(12, '0');
  return needs.map((answers, index) => ({
    sequence: `00000000-0000-4000-8000-${tail(index)}`,
    field: `ffffffff-0000-4000-8000-${tail(index)}`,
    answers_still_needed: answers,
  }));
}

/**
 * Builds a review offer from the few fields that a scene changes.
 *
 * @param code - The batch's code.
 * @param seed - Tells the batches apart in their identifiers.
 * @param needs - The answers that each doubtful field still needs.
 * @param holders - The experts who hold the batch.
 * @returns The offer.
 */
export function reviewOfferOf(
  code: string,
  seed: number,
  needs: readonly number[],
  holders: readonly string[] = [],
): Schemas['ReviewBatchOffer'] {
  const doubtful = doubtfulOf(seed, needs);
  return {
    batch: `dddddddd-0000-4000-8000-${String(seed).padStart(12, '0')}`,
    code,
    survey: SURVEY_ID,
    period: { start: '2025-07-01', end: '2025-07-20' },
    doubtful_fields: doubtful,
    holders: [...holders],
    assignment:
      holders.length === 0 ? null : `eeeeeeee-1111-4000-8000-${String(seed).padStart(12, '0')}`,
    fields_left: doubtful.length,
  };
}

/** The review batch that nobody holds: 62 doubtful fields, 40 needing one answer and 22 two. */
export const REVIEW_NOBODY = reviewOfferOf('RIV25-2001-c4d1', 1, [
  ...Array.from({ length: 40 }, () => 1),
  ...Array.from({ length: 22 }, () => 2),
]);

/** A review batch that one other expert holds. */
export const REVIEW_HELD = reviewOfferOf('RIV25-2002-9e0a', 2, [1, 1, 2], [HOLDERS[0]]);

/** A review batch that two other experts hold, with one doubtful field that needs no answer. */
export const REVIEW_TWO = reviewOfferOf('RIV25-2003-77b2', 3, [0], HOLDERS);

/** The review batches as the core gives them, with the held ones first: the screen sorts them. */
export const REVIEW_OFFERS: readonly Schemas['ReviewBatchOffer'][] = [
  REVIEW_HELD,
  REVIEW_TWO,
  REVIEW_NOBODY,
];

/**
 * Counts the offers of each chip as the core does: a night batch has more than half of its media
 * at night, and every other batch is a day batch.
 *
 * @param offers - The offers.
 * @returns The counts of get_offer_counts.
 */
export function countsOf(offers: readonly Schemas['BatchOffer'][]): Schemas['OfferCounts'] {
  const night = offers.filter((offer) => offer.night_share > 0.5).length;
  const proposals = offers.filter((offer) => offer.carries_proposals).length;
  return {
    day: offers.length - night,
    night,
    with_proposals: proposals,
    without_proposals: offers.length - proposals,
  };
}

function matches(offer: Schemas['BatchOffer'], filter: Schemas['BatchFilter']): boolean {
  switch (filter) {
    case 'All':
      return true;
    case 'Day':
      return offer.night_share <= 0.5;
    case 'Night':
      return offer.night_share > 0.5;
    case 'WithProposals':
      return offer.carries_proposals;
    case 'WithoutProposals':
      return !offer.carries_proposals;
  }
}

/**
 * Gives each filter's recommendation as the core does: one batch of the filtered list, the one
 * that takes the shortest time, carries the criterion that decided.
 *
 * @param offers - The offers that the filter keeps.
 * @returns The same offers, with the criterion on one of them.
 */
function recommended(offers: readonly Schemas['BatchOffer'][]): Schemas['BatchOffer'][] {
  const seconds = (offer: Schemas['BatchOffer']): number => {
    const match = /^PT(?:(\d+)H)?(?:(\d+)M)?$/u.exec(offer.expected_duration);
    return Number(match?.[1] ?? 0) * 3600 + Number(match?.[2] ?? 0) * 60;
  };
  const shortest = offers.toSorted((a, b) => seconds(a) - seconds(b))[0];
  return offers.map((offer) => ({
    ...offer,
    recommended_by: offer === shortest ? 'ShortestTime' : null,
  }));
}

/** A medium that each batch's media take: 0.6 GB unless a scene says otherwise. */
const DEFAULT_MEDIA = Math.round(0.6 * GIB);

/** What the fake core does; a test changes the fields between the calls. */
export interface CoreSetup {
  /** The batches on offer, with no filter. */
  offers: readonly Schemas['BatchOffer'][];
  /** The review batches on offer (UC-01 V1). */
  reviewOffers: readonly Schemas['ReviewBatchOffer'][];
  /** The unfinished annotation assignment of the person, which refuses the list (E1). */
  open: Schemas['AssignmentSummary'] | undefined;
  /** The unfinished review assignment of the person, which refuses the review list (E1). */
  openReview: Schemas['AssignmentSummary'] | undefined;
  /** Whether every call is an act outside the person's roles (E4 at the list). */
  refuseRole: boolean;
  /** Whether the cloud store does not answer, which refuses the list and the take (E6). */
  cloudDown: boolean;
  /** The exception that `take_batch` refuses with, if any (E2, E4, E5, E7). */
  takeRefusal: Schemas['TakeBatchRefusal']['exception'] | undefined;
  /** What `get_take_result` answers at each read; the last answer repeats. */
  takeResults: readonly Schemas['TakeResult'][];
  /** The room above the 2 GB floor, in bytes; `take_batch` refuses media that exceed it. */
  freeAboveFloor: number;
  /** The size of one batch's media, by identifier; others take 0.6 GB. */
  mediaSizes: Readonly<Record<string, number>>;
  /** Whether `get_offer_counts` fails, so the screen knows only the batches on its list. */
  countsUnknown: boolean;
  /** Whether the names of the surveys and cameras cannot be read, so rows show what they have. */
  namesUnknown: boolean;
  /** The media of the new assignment that have not arrived: their sequences and their bytes. */
  mediaToCome: { sequences: number; bytes: number };
  /** Whether `get_media_wait` fails, as it does while the core cannot read the media's store. */
  mediaWaitFails: boolean;
  /** The disk that holds the local store. */
  disk: { name: string; size: number };
  /** The disk's free space in bytes, or undefined for the room above the floor plus the 2 GB. */
  freeRoom: number | undefined;
  /** Whether `get_next_sequence` fails, as it does while the core cannot read the sequences. */
  nextSequenceFails: boolean;
  /** The fields that `list_fields_to_answer` gives. */
  askedFields: readonly Schemas['FieldToAnswer'][];
  /** The media of the next sequence of the assignment. */
  sequenceMedia: readonly Schemas['MediaView'][];
  /** The bytes of a photo, or null while the photo has not arrived on this computer. */
  photo: string | null;
  /** Whether a reader decodes the bytes of a photo, as `get_medium` says (UC-02 E1.1). */
  photoOpens: boolean;
}

/** The setup of the main flow: five offers, a disk with 1.1 GB of room, a take that counts. */
export function mainFlowSetup(): CoreSetup {
  return {
    offers: OFFERS,
    reviewOffers: REVIEW_OFFERS,
    open: undefined,
    openReview: undefined,
    refuseRole: false,
    cloudDown: false,
    takeRefusal: undefined,
    takeResults: ['Counted'],
    // Rounded up to a whole byte, because the screen cuts a room figure down and would read 1,0 GB.
    freeAboveFloor: Math.ceil(1.1 * GIB),
    mediaSizes: {},
    countsUnknown: false,
    namesUnknown: false,
    // A third of the 0.6 GB has not arrived, as frame 48:2109 draws «0,4 de 0,6 GB».
    mediaToCome: { sequences: 8, bytes: Math.round(0.2 * GIB) },
    mediaWaitFails: false,
    disk: { name: 'C:', size: 256 * GIB },
    freeRoom: undefined,
    nextSequenceFails: false,
    askedFields: ASKED_FIELDS,
    sequenceMedia: [mediumOf(1), mediumOf(2)],
    photo: PHOTO_CONTENT,
    photoOpens: true,
  };
}

/** The identifier of the assignment that a take issues, which `get_media_wait` asks about. */
export const ASSIGNMENT_ID = 'eeeeeeee-0000-4000-8000-000000000001';

/** The assignment that a take of the recommended batch issues. */
export function assignmentOf(
  offer: Schemas['BatchOffer'],
  mediaSize: number = DEFAULT_MEDIA,
): Schemas['AssignmentSummary'] {
  return {
    assignment: ASSIGNMENT_ID,
    batch: offer.batch,
    code: offer.code,
    holder: ANNOTATOR,
    kind: 'annotation',
    media_size: mediaSize,
    sequence_count: offer.sequences_left,
    sequences_left: offer.sequences_left,
    state: 'Issued',
  };
}

/** The assignment that a take of a review batch issues. */
export function reviewAssignmentOf(
  offer: Schemas['ReviewBatchOffer'],
  mediaSize: number = DEFAULT_MEDIA,
): Schemas['AssignmentSummary'] {
  const sequences = new Set(offer.doubtful_fields.map((field) => field.sequence)).size;
  return {
    assignment: ASSIGNMENT_ID,
    batch: offer.batch,
    code: offer.code,
    holder: EXPERT,
    kind: 'review',
    media_size: mediaSize,
    sequence_count: sequences,
    sequences_left: sequences,
    state: 'Issued',
  };
}

function done<P extends OperationPath>(answer: unknown): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer } as OperationResult<P>;
}

function refused<P extends OperationPath>(status: number, body: unknown): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body },
  } as unknown as OperationResult<P>;
}

/**
 * A fake core that answers the operations of the screen from a setup that a test may change.
 *
 * The core keeps what the real one keeps: the batch the person took, which later reads of her
 * open assignment return, and the number of reads of the take's result.
 */
export class BatchesCore implements LocalApi {
  /** What the core does now. */
  readonly setup: CoreSetup;
  readonly #calls: RecordedCall[] = [];
  readonly #listeners = new Set<(list: ShellList) => void>();
  #taken: Schemas['BatchOffer'] | undefined;
  #takenReview: Schemas['ReviewBatchOffer'] | undefined;
  #results = 0;
  #confirmation: Promise<void> | undefined;
  readonly #held = new Map<OperationPath, Promise<void>>();

  /**
   * Starts the core with a setup.
   *
   * @param setup - What the core does; the default is the main flow.
   */
  constructor(setup: CoreSetup = mainFlowSetup()) {
    this.setup = setup;
  }

  /** The calls received so far, oldest first. */
  get calls(): readonly RecordedCall[] {
    return this.#calls;
  }

  /**
   * Counts the calls that one operation received.
   *
   * @param path - The operation's address.
   * @returns How many calls came.
   */
  callsTo(path: OperationPath): number {
    return this.#calls.filter((call) => call.path === path).length;
  }

  /**
   * Holds the last answer of `takeResults`, so a test reads what the screen shows while the cloud
   * store has not confirmed the take (UC-01 E9). The screen reads the result again by itself, so
   * on a loaded computer an answer that nobody holds ends that state before the test has read it
   * (D-1119).
   *
   * @returns A function that lets the answer through.
   */
  holdLastTakeResult(): () => void {
    let release: () => void = () => undefined;
    this.#confirmation = new Promise((resolve) => {
      release = resolve;
    });
    return release;
  }

  /**
   * Holds the answer of the first call to one operation, so a test reads what the page shows when
   * an earlier read ends after a later one.
   *
   * @param path - The operation whose first call waits.
   * @returns A function that lets the held answer through, with what the core holds by then.
   */
  holdFirst(path: OperationPath): () => void {
    let release: () => void = () => undefined;
    const answered = new Promise<void>((resolve) => {
      release = resolve;
    });
    this.#held.set(path, answered);
    return release;
  }

  /**
   * Answers one call as the real core does, or once the test releases a held answer.
   *
   * @param path - The operation's address.
   * @param input - The operation's input.
   * @returns The answer or the refusal.
   */
  call<P extends OperationPath>(path: P, input: OperationInput<P>): Promise<OperationResult<P>> {
    this.#calls.push({ path, input });
    const answer = (): OperationResult<P> => this.#answer(path, input);
    const isLastTakeResult =
      path === '/annotation/get_take_result' && this.#results >= this.setup.takeResults.length - 1;
    const held = this.#held.get(path);
    if (held !== undefined && this.callsTo(path) === 1) {
      return held.then(answer);
    }
    return isLastTakeResult && this.#confirmation !== undefined
      ? this.#confirmation.then(answer)
      : Promise.resolve(answer());
  }

  #answer<P extends OperationPath>(path: P, input: Record<string, unknown>): OperationResult<P> {
    const { setup } = this;
    switch (path) {
      case '/annotation/list_offered_batches': {
        if (setup.refuseRole) {
          return refused(403, { exception: 'ActOutsideRole' });
        }
        if (setup.cloudDown) {
          return refused(503, { exception: 'CloudStoreUnavailable' });
        }
        if (setup.open !== undefined || this.#taken !== undefined) {
          return refused(409, { exception: 'AssignmentStillOpen' });
        }
        const filter = input['filter'] as Schemas['BatchFilter'];
        return done(recommended(setup.offers.filter((offer) => matches(offer, filter))));
      }
      case '/annotation/list_offered_review_batches': {
        if (setup.refuseRole) {
          return refused(403, { exception: 'ActOutsideRole' });
        }
        if (setup.cloudDown) {
          return refused(503, { exception: 'CloudStoreUnavailable' });
        }
        if (setup.openReview !== undefined || this.#takenReview !== undefined) {
          return refused(409, { exception: 'AssignmentStillOpen' });
        }
        return done(setup.reviewOffers);
      }
      case '/annotation/get_offer_counts':
        return setup.countsUnknown
          ? refused(503, { exception: 'CloudStoreUnavailable' })
          : done(countsOf(setup.offers));
      case '/annotation/get_room_check': {
        const batch = String(input['batch']);
        return done({
          media_size: setup.mediaSizes[batch] ?? DEFAULT_MEDIA,
          free_above_floor: setup.freeAboveFloor,
          disk_name: setup.disk.name,
          disk_size: setup.disk.size,
          free_room: setup.freeRoom ?? setup.freeAboveFloor + 2 * GIB,
        });
      }
      case '/annotation/take_batch': {
        if (setup.cloudDown) {
          return refused(503, { exception: 'CloudStoreUnavailable' });
        }
        if (setup.takeRefusal !== undefined) {
          return refused(409, { exception: setup.takeRefusal });
        }
        // The real core refuses media that exceed the room above the floor, and takes media
        // that fill it exactly (UC-01 E5).
        if ((setup.mediaSizes[String(input['batch'])] ?? DEFAULT_MEDIA) > setup.freeAboveFloor) {
          return refused(409, { exception: 'NoRoomForBatchMedia' });
        }
        this.#taken = setup.offers.find((offer) => offer.batch === input['batch']);
        this.#takenReview = setup.reviewOffers.find((offer) => offer.batch === input['batch']);
        return done(undefined);
      }
      case '/annotation/get_take_result': {
        const results = setup.takeResults;
        const index = Math.min(this.#results, results.length - 1);
        this.#results += 1;
        // The rows of a take that another computer's take beat leave the author's computer, so
        // she holds no assignment (UC-01 E8).
        if (results[index] === 'AnotherTakeCameFirst') {
          this.#taken = undefined;
          this.#takenReview = undefined;
        }
        return done(results[index]);
      }
      case '/annotation/get_open_assignment': {
        if (input['kind'] === 'review') {
          if (setup.openReview !== undefined) {
            return done(setup.openReview);
          }
          return done(
            this.#takenReview === undefined ? null : reviewAssignmentOf(this.#takenReview),
          );
        }
        if (setup.open !== undefined) {
          return done(setup.open);
        }
        return done(
          this.#taken === undefined
            ? null
            : assignmentOf(this.#taken, setup.mediaSizes[this.#taken.batch] ?? DEFAULT_MEDIA),
        );
      }
      case '/field_register/get_survey':
        if (setup.namesUnknown) {
          return refused(404, { exception: 'UnknownIdentifier' });
        }
        return done({ survey: SURVEY_ID, name: SURVEY_NAME });
      case '/field_register/get_camera':
        if (setup.namesUnknown) {
          return refused(404, { exception: 'UnknownIdentifier' });
        }
        return done({ identifier: CAMERA_CODES.get(String(input['camera'])) ?? 'RIV99' });
      case '/media/get_media_wait': {
        if (setup.mediaWaitFails) {
          return refused(500, { exception: 'CoreFault' });
        }
        // The real core answers only for an assignment that the annotator holds.
        if (input['assignment'] !== ASSIGNMENT_ID) {
          return refused(404, { exception: 'UnknownIdentifier' });
        }
        return done({
          sequences_waiting: setup.mediaToCome.sequences,
          room_needed: setup.mediaToCome.bytes,
          free_above_floor: setup.freeAboveFloor,
        });
      }
      case '/annotation/list_fields_to_answer':
        return done(setup.askedFields);
      case '/annotation/get_next_sequence':
        if (setup.nextSequenceFails) {
          return refused(500, { exception: 'CoreFault' });
        }
        return done({
          sequence: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f700010',
          blind: false,
          deployment: {
            station_code: 'RIV03',
            date: '2025-06-20',
            time: '10:00:00',
            height_band: { from_metres: 3000, to_metres: 3500 },
          },
          media: setup.sequenceMedia,
          tracks: [],
          proposals: [],
          fields: [],
          sequences_left: 24,
        });
      case '/media/get_medium': {
        const view = setup.sequenceMedia.find((medium) => medium.medium === input['medium']);
        return done({
          medium: input['medium'],
          kind: setup.photo === null ? null : (view?.kind ?? 'still'),
          content: setup.photo,
          opens: setup.photoOpens,
        });
      }
      default:
        return { outcome: CallOutcome.CoreUnavailable };
    }
  }

  /**
   * Adds a listener of the changed lists.
   *
   * @param listener - Receives each list that a test announces.
   * @returns A function that stops the listening.
   */
  onListChanged(listener: (list: ShellList) => void): () => void {
    this.#listeners.add(listener);
    return () => {
      this.#listeners.delete(listener);
    };
  }

  /**
   * Announces that a list changed, as the core's socket does when the background work moves.
   *
   * @param list - The list that changed.
   */
  announce(list: ShellList): void {
    for (const listener of this.#listeners) {
      listener(list);
    }
  }

  /** How many listeners follow the changed lists now. */
  get listenerCount(): number {
    return this.#listeners.size;
  }
}
