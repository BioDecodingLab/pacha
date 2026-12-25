/** A fake core for the list of batches: six batches of one survey, all with invented codes. */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { COUNT, done, HOLDER, must, partitionApi, SPECIES, SURVEY, uuid } from './fixtures.ts';

type Schemas = components['schemas'];

/** The cameras of the fixture's batches, as `partitionApi` lists them. */
const CAMERA = uuid(5, 3);

/** A second person who holds batches. */
const SECOND_HOLDER = uuid(1, 3);

/**
 * Builds the summary of a batch.
 *
 * @param number - Which batch, from which its identifier comes.
 * @param over - The fields that differ from a batch nobody holds and nothing answered.
 * @returns The summary.
 */
export function batchOf(
  number: number,
  over: Partial<Schemas['BatchSummary']> = {},
): Schemas['BatchSummary'] {
  return {
    batch: uuid(20, number),
    code: `MON25-1002-${String(number).padStart(4, '0')}`,
    kind: 'Annotation',
    state: 'Open',
    survey: SURVEY,
    card_or_station: 'RIV03_R1',
    cameras: [CAMERA],
    holders: [],
    sequences: 4,
    share_complete: 0,
    fields: [SPECIES],
    progress: [{ field: SPECIES, asked: 4, final: 0 }],
    doubtful_fields: [],
    carries_proposals: true,
    answers_still_needed: 8,
    difficulty: 0.2,
    difficulty_reasons: [],
    expected_minutes: 'PT12M',
    night_share: 0.25,
    period: { start: '2025-05-01', end: '2025-05-31' },
    priority: null,
    species_group: null,
    ...over,
  };
}

/**
 * Builds the figures that the list of waiting batches gives for a batch.
 *
 * @param summary - The batch.
 * @param over - The figures that differ.
 * @returns The figures.
 */
export function figuresOf(
  summary: Schemas['BatchSummary'],
  over: Partial<Schemas['BatchToDistribute']> = {},
): Schemas['BatchToDistribute'] {
  return {
    batch: summary.batch,
    answers_needed: summary.answers_still_needed,
    asked_fields: summary.fields,
    cameras: summary.cameras,
    carries_proposals: summary.carries_proposals,
    deployments: [],
    difficulty: summary.difficulty,
    difficulty_reasons: [],
    expected_minutes: summary.expected_minutes,
    field_progress: summary.progress,
    held_off: null,
    holders: summary.holders,
    kind: summary.kind,
    night_share: summary.night_share,
    open_fields: [],
    period_start: summary.period.start,
    period_end: summary.period.end,
    priority: summary.priority,
    sequence_count: summary.sequences,
    share_complete: summary.share_complete,
    short_fields: [],
    silent_assignments: [],
    surveys: [summary.survey],
    was_handed_back: false,
    ...over,
  };
}

/**
 * Builds one assignment of a batch, as the list of assignments gives it.
 *
 * @param summary - The batch.
 * @param over - The fields that differ from an assignment at work with nothing answered.
 * @returns The assignment.
 */
export function assignmentOf(
  summary: Schemas['BatchSummary'],
  over: Partial<Schemas['AssignmentRow']> = {},
): Schemas['AssignmentRow'] {
  return {
    assignment: uuid(34, 1),
    holder: HOLDER,
    batch_id: summary.batch,
    batch: summary.code,
    person: 'Pilar Rivas',
    kind: 'annotation',
    state: 'Being worked',
    progress: { answered: 0, total: summary.sequences },
    issued_by: 'Sara Ponce',
    issued_on: '2025-06-01',
    last_answer_on: null,
    past_notice: false,
    time_left: null,
    escalated_from: null,
    ...over,
  };
}

/** The six batches: two held, two that nobody holds, one of review and one complete. */
export const FOLLOWED: readonly Schemas['BatchSummary'][] = [
  batchOf(1, {
    holders: [HOLDER, SECOND_HOLDER],
    share_complete: 0.5,
    progress: [{ field: SPECIES, asked: 4, final: 2 }],
    sequences: 4,
  }),
  batchOf(2, { holders: [HOLDER], difficulty: 0.5 }),
  batchOf(3),
  batchOf(4),
  batchOf(5, {
    kind: 'Review',
    progress: [],
    doubtful_fields: [
      { sequence: uuid(101, 0), field: SPECIES, reason: 'flag' },
      { sequence: uuid(101, 1), field: SPECIES, reason: 'sensitive species' },
    ],
    sequences: 2,
  }),
  batchOf(6, {
    state: 'Complete',
    share_complete: 1,
    answers_still_needed: 0,
    progress: [{ field: SPECIES, asked: 4, final: 4 }],
  }),
];

// The four sequences that every listed batch holds, the last one by day.
const batchLines = (): Schemas['SequenceLine'][] =>
  [1, 2, 3, 4].map((number) => ({
    sequence: uuid(120, number),
    code: `RIV03_R1-00${String(number)}`,
    captured_at: `2025-05-0${String(number)}T03:00:00Z`,
    camera: CAMERA,
    station: uuid(3, 3),
    media: [],
    field_states: [],
    doubtful_fields: [],
    open_batch: null,
    best_proposal:
      number % 2 === 0 ? { value: 'oso andino', confidence: 0.91, model: uuid(9, 1) } : null,
  }));

/** What the core says of the change that follows an act; the tests replace any part. */
type Result = Partial<Schemas['BatchChangeResult']>;

/** The acts on a batch, each with the input it takes. */
const ACT_PATHS = [
  '/annotation/delete_batch',
  '/annotation/cancel_batch',
  '/annotation/free_unanswered_sequences',
  '/annotation/discard_batch_answers',
  '/annotation/change_batch',
] as const;

type ActPath = (typeof ACT_PATHS)[number];

/** An act that reached the fake core. */
interface Arrived {
  readonly path: ActPath;
  readonly input: OperationInput<ActPath>;
}

// What the core shows of a batch once an act of the coordinator on it counted.
function effectOf({ path, input }: Arrived, batches: readonly Schemas['BatchSummary'][]): Result {
  const inState = (state: Schemas['BatchState']): Result => ({
    batches: batches.map((batch) => ({ ...batch, state })),
  });
  switch (path) {
    case '/annotation/delete_batch':
      return inState('Deleted');
    case '/annotation/cancel_batch':
      return inState('Cancelled');
    case '/annotation/free_unanswered_sequences':
      return { sequences_freed: batches[0]?.sequences ?? 0 };
    case '/annotation/discard_batch_answers':
      return { answers_discarded: 1 };
    case '/annotation/change_batch': {
      const { change } = input as OperationInput<'/annotation/change_batch'>;
      // A split puts two new batches in the place of hers, and a merge puts one.
      const made = [batchOf(30, { code: 'LOTE-1' }), batchOf(31, { code: 'LOTE-2' })];
      switch (change.kind) {
        case 'Split':
          return { batches: made };
        case 'Merge':
          return { batches: made.slice(0, 1) };
        default:
          return { sequences_freed: change.sequences.length };
      }
    }
  }
}

/**
 * The fake core of the list. The list and the summaries come from `batches`; everything else
 * comes from the fake of the partition, whose answers a test replaces through `inner`.
 */
export class FollowCore extends FakeLocalApi {
  readonly inner: FakeLocalApi;
  batches: readonly Schemas['BatchSummary'][];
  /** The figures that differ from a batch's summary, by its identifier. */
  readonly figures = new Map<string, Partial<Schemas['BatchToDistribute']>>();
  /** The computed operations that answer what `inner` answers, so that a test can fail them. */
  readonly failing = new Set<OperationPath>();
  /** The operations whose answer never arrives, so that a test sees the screen while it waits. */
  readonly stalled = new Set<OperationPath>();
  /** The days of the two batches after a move, when a test changes them. */
  movedPeriods: readonly Schemas['Period'][] = [];
  /** Whether the core cannot list the sequences by night. */
  nightsUnknown = false;
  /** What the core says of a batch until an act on it arrives. */
  before: Result = {};
  /** What it says once an act on the batch arrived, over what the act alone would show. */
  result: Result = {};
  /** The same for one batch, by its identifier. */
  readonly results = new Map<string, Result>();
  /** The operations that fail once an act arrived. */
  readonly failingOnceActed = new Set<OperationPath>();
  /** The last act that reached the core on each batch, by the batch's identifier. */
  readonly #arrived = new Map<string, Arrived>();
  /** The assignments that the core lists, of which the held batches have one for each holder. */
  assignments: readonly Schemas['AssignmentRow'][];

  constructor(batches: readonly Schemas['BatchSummary'][] = FOLLOWED) {
    super();
    this.batches = batches;
    this.assignments = batches.flatMap((batch, place) =>
      batch.holders.map((holder, index) =>
        assignmentOf(batch, {
          assignment: uuid(34, place * 10 + index),
          holder,
          person: holder === HOLDER ? 'Pilar Rivas' : 'Teo Lara',
          state: index === 0 ? 'Being worked' : 'Issued',
          progress: { answered: index === 0 ? 2 : 0, total: batch.sequences },
        }),
      ),
    );
    this.inner = partitionApi()
      .answer('/annotation/delete_batch', done(null))
      .answer('/annotation/cancel_batch', done(null))
      .answer('/annotation/free_unanswered_sequences', done(null))
      .answer('/annotation/discard_batch_answers', done(null))
      .answer('/annotation/change_batch', done(null))
      .answer('/annotation/get_review_reminder', done(null))
      .answer('/annotation/get_reopened_fields_reminder', done(null))
      .answer(
        '/synchronisation/get_people_listing',
        done({
          coordinators_folder_holders: 2,
          only_active_coordinator: false,
          people: [HOLDER, SECOND_HOLDER].map((person, index) => ({
            person,
            full_name: ['Pilar Rivas', 'Teo Lara'][index] ?? '',
            roles: ['annotator'],
            status: 'Active',
            open_load: 0,
          })),
        }),
      );
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const recorded = await this.inner.call(path, input);
    if (this.stalled.has(path)) {
      return new Promise(() => undefined);
    }
    const act = ACT_PATHS.find((candidate) => candidate === path);
    if (act !== undefined && recorded.outcome === CallOutcome.Done) {
      this.#arrive({ path: act, input: input as OperationInput<ActPath> });
    }
    const own = this.#own(path, input);
    return own === undefined ? recorded : (own as OperationResult<P>);
  }

  // A change names its batches, and every other act its one batch.
  #arrive(arrived: Arrived): void {
    const { input } = arrived;
    const batches = 'change' in input ? input.change.batches : [input.batch];
    for (const batch of batches) {
      this.#arrived.set(batch, arrived);
    }
  }

  // The answers that depend on the input, which a table of answers cannot give.
  #own(path: OperationPath, input: unknown): unknown {
    if (this.failing.has(path) || (this.#arrived.size > 0 && this.failingOnceActed.has(path))) {
      return undefined;
    }
    if (path === '/annotation/list_batches_to_distribute') {
      return done(
        this.batches.map((batch) => figuresOf(batch, this.figures.get(batch.batch) ?? {})),
      );
    }
    if (path === '/annotation/get_batch_change_result') {
      const { batch } = input as OperationInput<'/annotation/get_batch_change_result'>;
      const batches = this.batches.filter((item) => item.batch === batch);
      const arrived = this.#arrived.get(batch);
      // An act that waits or lost changes nothing, so the core shows no effect of it (D-370).
      const counted = this.results.get(batch)?.counted ?? this.result.counted ?? true;
      return done({
        batches,
        counted: true,
        earlier_act: null,
        answers_discarded: 0,
        assignments_closed: [],
        fields_reopened: 0,
        sequences_freed: 0,
        ...(arrived === undefined
          ? this.before
          : {
              ...(counted ? effectOf(arrived, batches) : this.before),
              ...this.result,
              ...this.results.get(batch),
            }),
      });
    }
    if (path === '/annotation/list_assignments') {
      const { filter } = input as OperationInput<'/annotation/list_assignments'>;
      return done(
        this.assignments.filter(
          (row) =>
            (filter.batch === null || row.batch_id === filter.batch) &&
            (filter.person === null || row.holder === filter.person) &&
            (filter.state === null || row.state === filter.state),
        ),
      );
    }
    if (path === '/annotation/get_last_batch_size') {
      const { kind } = input as OperationInput<'/annotation/get_last_batch_size'>;
      return done(kind === 'Review' ? 30 : 40);
    }
    if (path === '/annotation/get_sequence_listing') {
      const { filters } = input as OperationInput<'/annotation/get_sequence_listing'>;
      // A test that asks for another batch keeps the listing of the partition's fake.
      if (filters.batch === null) {
        return undefined;
      }
      const time = filters.partition_filters.day_or_night;
      if (time === 'Night' && this.nightsUnknown) {
        return { outcome: CallOutcome.CoreUnavailable };
      }
      const lines = batchLines().filter(
        (_, index) => time === null || index < 3 === (time === 'Night'),
      );
      return done({
        lines,
        match_count: lines.length,
        current_model_untested: false,
        in_open_batch: lines.length,
        with_doubtful_fields: 0,
        with_proposals: 2,
        nothing_matches: null,
      });
    }
    if (path === '/annotation/list_batches_after_change') {
      const { change } = input as OperationInput<'/annotation/list_batches_after_change'>;
      const source = this.batches.find((item) => item.batch === change.batches[0]);
      if (source === undefined) {
        return { outcome: CallOutcome.CoreUnavailable };
      }
      if (change.kind === 'Move') {
        const moved = change.sequences.length;
        return done(
          change.batches.map((id, index) => {
            const before = must(this.batches.find((item) => item.batch === id));
            return {
              ...before,
              sequences: before.sequences + (index === 0 ? -moved : moved),
              period: this.movedPeriods[index] ?? before.period,
            };
          }),
        );
      }
      const counts =
        change.kind === 'Split'
          ? change.parts.map((part) => part.sequences.length)
          : change.kind === 'Merge'
            ? [change.batches.length * source.sequences]
            : [source.sequences - change.sequences.length];
      return done(
        counts.map((sequences, index) =>
          batchOf(30 + index, {
            sequences,
            code: `LOTE-${String(index + 1)}`,
          }),
        ),
      );
    }
    return undefined;
  }
}

// A doubt of a proposed review batch.
const doubt = (
  index: number,
  field: string,
  reason: Schemas['ReviewReason'],
): Schemas['DoubtfulFieldView'] => ({ sequence: uuid(101, index), field, reason });

// One proposed review batch of a species group.
const reviewBatch = (
  number: number,
  species_group: string | null,
  doubts: Schemas['DoubtfulFieldView'][],
): Schemas['ProposedBatch'] => ({
  key: `review-${String(number)}`,
  kind: 'Review',
  blind: false,
  cameras: [],
  card_or_station: null,
  carries_proposals: false,
  difficulty: 0.5,
  difficulty_reasons: [],
  doubtful_fields: doubts,
  fields: [],
  night_share: 0,
  period: { start: '2025-05-01', end: '2025-05-31' },
  priority: null,
  sequences: [...new Set(doubts.map((item) => item.sequence))],
  species_group,
  survey: SURVEY,
});

/** A proposal of three review batches, the last one of no single group (UC-06 V5). */
export const REVIEW_PROPOSAL: Schemas['PartitionProposal'] = {
  batches: [
    reviewBatch(1, 'Aves', [
      doubt(0, SPECIES, 'answers disagree'),
      doubt(1, SPECIES, 'flag'),
      doubt(2, COUNT, 'flag'),
    ]),
    reviewBatch(2, 'Mamíferos grandes', [
      doubt(3, SPECIES, 'sensitive species'),
      doubt(4, COUNT, 'answers disagree'),
    ]),
    reviewBatch(3, null, [doubt(5, SPECIES, 'random check')]),
  ],
  left_out: [{ reason: 'OnCoordinatorsList', count: 2 }],
  model_unproven: false,
  sequences_entering: 6,
};
