/**
 * The fake core of the screen «Lotes», with invented codes and people (D-1082), which the
 * stories, the tests and the journeys share.
 */

import { personId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { EMPTY_DRAFT, type PartitionDraft } from './partition-view.ts';
import type { LockTiming } from './use-partition.ts';

type Schemas = components['schemas'];

/**
 * Builds an identifier of the fake core.
 *
 * @param group - The kind of thing, which fills the second block.
 * @param index - Which one of its kind.
 * @returns A version 4 identifier.
 */
export function uuid(group: number, index: number): string {
  const tail = String(index).padStart(12, '0');
  return `00000000-${String(group).padStart(4, '0')}-4000-8000-${tail}`;
}

export const COORDINATOR = personId(uuid(1, 1));
export const HOLDER = uuid(1, 2);
export const SURVEY = uuid(2, 1);
export const STATION_3 = uuid(3, 3);
export const STATION_4 = uuid(3, 4);
export const STATION_5 = uuid(3, 5);
export const SPECIES = uuid(4, 1);
export const COUNT = uuid(4, 2);
export const BEHAVIOUR = uuid(4, 3);
export const NEST = uuid(4, 4);
const CAMERA_3 = uuid(5, 3);
const CAMERA_4 = uuid(5, 4);

const sequences = (batch: number, count: number): string[] =>
  Array.from({ length: count }, (_, index) => uuid(100 + batch, index));

function proposed(
  batch: number,
  card: string,
  camera: string,
  month: string,
  count: number,
  night: number,
  difficulty: number,
  blind = false,
): Schemas['ProposedBatch'] {
  return {
    key: `b${String(batch)}`,
    kind: 'Annotation',
    survey: SURVEY,
    card_or_station: card,
    species_group: null,
    cameras: [camera],
    period: { start: `2025-${month}-01`, end: `2025-${month}-28` },
    sequences: sequences(batch, count),
    doubtful_fields: [],
    fields: [SPECIES, COUNT, BEHAVIOUR],
    carries_proposals: true,
    blind,
    night_share: night,
    difficulty,
    difficulty_reasons: difficulty > 0.66 ? ['uncertain models'] : [],
    priority: null,
  };
}

/** Four batches of one survey's two stations, as frame 52:3183 draws them. */
export const BATCHES: readonly Schemas['ProposedBatch'][] = [
  proposed(1, 'RIV03_R1', CAMERA_3, '05', 40, 0.12, 0.2),
  proposed(2, 'RIV03_R2', CAMERA_3, '06', 36, 0.18, 0.5),
  proposed(3, 'RIV04_R1', CAMERA_4, '05', 40, 0.91, 0.8, true),
  proposed(4, 'RIV04_R2', CAMERA_4, '06', 36, 0.88, 0.8),
];

/** The proposal of the four batches. */
export const PROPOSAL: Schemas['PartitionProposal'] = {
  batches: [...BATCHES],
  sequences_entering: 152,
  left_out: [
    { reason: 'FiltersLeaveOut', count: 56 },
    { reason: 'MediumUnverifiedOrUnreadable', count: 3 },
    { reason: 'EveryFieldFinalOrWaitingForExperts', count: 3 },
  ],
  model_unproven: false,
};

/** The open batch that holds sequences of the request. */
export const HELD: Schemas['HeldSequences'] = {
  count: 6,
  batches: [
    {
      batch: uuid(6, 1),
      code: 'MON25-0930-a1c2',
      kind: 'Annotation',
      state: 'Open',
      survey: SURVEY,
      card_or_station: 'RIV03_R1',
      cameras: [CAMERA_3],
      holders: [HOLDER],
      sequences: 40,
      share_complete: 0.35,
      fields: [SPECIES],
      progress: [],
      doubtful_fields: [],
      carries_proposals: true,
      answers_still_needed: 30,
      difficulty: 0.4,
      difficulty_reasons: [],
      expected_minutes: 'PT20M',
      night_share: 0.1,
      period: { start: '2025-05-01', end: '2025-05-20' },
      priority: null,
      species_group: null,
    },
  ],
};

/**
 * Gives a value that a fixture or a test knows to be there.
 *
 * @param value - The value.
 * @returns The value.
 * @throws Error when it is missing, which means the fixture changed.
 */
export function must<T>(value: T | null | undefined): T {
  if (value === null || value === undefined) {
    throw new Error('the fixture lacks a value that a test expects');
  }
  return value;
}

/** The batches that the acceptance creates. */
export const CREATED: Schemas['BatchSummary'][] = BATCHES.map((batch, index) => ({
  ...must(HELD.batches[0]),
  batch: uuid(7, index),
  code: `MON25-1002-7f3${String(index)}`,
  card_or_station: batch.card_or_station,
  cameras: batch.cameras,
  holders: [],
  period: batch.period,
  sequences: batch.sequences.length,
  share_complete: 0,
}));

/** A sentence whole enough to propose. */
export const DRAFT: PartitionDraft = {
  ...EMPTY_DRAFT,
  survey: SURVEY,
  choice: 'Stations',
  stations: [STATION_3, STATION_4],
  size: '40',
  fields: [SPECIES, COUNT, BEHAVIOUR],
};

/** A clock that stands still, so the countdown of the lock never changes in a picture. */
export const STILL: LockTiming = { heartbeatMs: 60_000, clock: () => Date.UTC(2026, 10, 2, 15) };

/**
 * An answer of the core to an operation that succeeded.
 *
 * @param answer - The answer.
 * @returns The result of the call.
 */
export function done<P extends OperationPath>(answer: unknown): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer } as OperationResult<P>;
}

/**
 * Builds a refusal of the core.
 *
 * @param status - The status of the reply.
 * @param exception - The name of the domain exception, when the refusal carries one.
 * @returns The result.
 */
export function refused<P extends OperationPath>(
  status: number,
  exception?: string,
): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body: exception === undefined ? {} : { exception } },
  } as unknown as OperationResult<P>;
}

const deployment = (station: string, code: string): Schemas['DeploymentSummary'] => ({
  deployment: uuid(8, Number(code.slice(-1))),
  station,
  code: `${code}-D1`,
  camera: null,
  place: {
    code,
    location_name: null,
    habitat: null,
    height: null,
    height_band: null,
    exact_coordinates: null,
    generalised_position: null,
  },
  start: '2025-05-01T12:00:00Z',
  end: null,
  state: 'Ingested',
  trap_nights: 30,
});

const line = (batch: number, index: number, day: string): Schemas['SequenceLine'] => ({
  sequence: uuid(100 + batch, index),
  code: `${batch < 3 ? 'RIV03' : 'RIV04'}_R${String(2 - (batch % 2))}-${String(index + 1).padStart(3, '0')}`,
  captured_at: `${day}T03:00:00Z`,
  camera: CAMERA_3,
  station: STATION_3,
  media: [],
  field_states: [],
  doubtful_fields: [],
  open_batch: null,
  best_proposal:
    index % 2 === 0 ? { value: 'oso andino', confidence: 0.48, model: uuid(9, 1) } : null,
});

const LINES: Schemas['SequenceLine'][] = BATCHES.flatMap((batch, number) =>
  batch.sequences.map((_, index) =>
    line(
      number + 1,
      index,
      `2025-${batch.period.start.slice(5, 7)}-${String((index % 20) + 1).padStart(2, '0')}`,
    ),
  ),
);

// The listing of this core answers the filter of day or night: every sixth sequence is of the
// night, as frame 603:92891 counts 6 of 36.
class NarrowingApi extends FakeLocalApi {
  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const result = await super.call(path, input);
    if (path !== '/annotation/get_sequence_listing' || result.outcome !== CallOutcome.Done) {
      return result;
    }
    const time = (input as OperationInput<'/annotation/get_sequence_listing'>).filters
      .partition_filters.day_or_night;
    if (time === null) {
      return result;
    }
    const listing = result.answer as unknown as Schemas['SequenceList'];
    const lines = listing.lines.filter((_, index) => (index % 6 === 0) === (time === 'Night'));
    return done({ ...listing, lines });
  }
}

/**
 * Builds the fake core of the partition, which answers every operation that the screen calls.
 *
 * @returns The fake, whose answers a test or a story may replace.
 */
export function partitionApi(): FakeLocalApi {
  return new NarrowingApi()
    .answer(
      '/field_register/list_surveys',
      done([
        {
          survey: SURVEY,
          name: 'Monitoreo 2025',
          code: 'MON25',
          period: { start: '2025-05-01', end: '2025-06-30' },
          deployments_count: 3,
        },
      ]),
    )
    .answer(
      '/field_register/list_deployments',
      done([
        deployment(STATION_3, 'RIV03'),
        deployment(STATION_4, 'RIV04'),
        deployment(STATION_5, 'RIV05'),
      ]),
    )
    .answer(
      '/field_register/list_cameras',
      done([
        {
          camera: CAMERA_3,
          identifier: 'RIV03',
          camera_make: null,
          camera_model: null,
          deleted: false,
          owner: null,
          state: 'Deployed',
          station: 'RIV03',
        },
        {
          camera: CAMERA_4,
          identifier: 'RIV04',
          camera_make: null,
          camera_model: null,
          deleted: false,
          owner: null,
          state: 'Deployed',
          station: 'RIV04',
        },
      ]),
    )
    .answer(
      '/annotation/list_observation_fields',
      done([
        { field: SPECIES, name: 'Especie', hidden: false, current_values: 12, retired_values: 0 },
        { field: COUNT, name: 'Conteo', hidden: false, current_values: 0, retired_values: 0 },
        {
          field: BEHAVIOUR,
          name: 'Comportamiento',
          hidden: false,
          current_values: 5,
          retired_values: 0,
        },
        { field: NEST, name: 'Nido', hidden: false, current_values: 2, retired_values: 0 },
      ]),
    )
    .answer(
      '/annotation/list_askable_fields',
      done([
        { field: SPECIES, final_in: 15, refusal: null },
        { field: COUNT, final_in: 0, refusal: null },
        { field: BEHAVIOUR, final_in: 3, refusal: null },
        { field: NEST, final_in: 0, refusal: 'Restricted' },
      ]),
    )
    .answer('/annotation/get_last_batch_size', done(40))
    .answer(
      '/synchronisation/get_people_listing',
      done({
        coordinators_folder_holders: 2,
        only_active_coordinator: false,
        people: [
          {
            person: HOLDER,
            full_name: 'Pilar Rivas',
            roles: ['coordinator'],
            status: 'Active',
            open_load: 0,
          },
        ],
      }),
    )
    .answer('/annotation/get_latest_prioritised_set', refused(403))
    .answer('/annotation/list_scope_locks', done([]))
    .answer('/annotation/lock_partition', done(null))
    .answer('/annotation/abandon_partition', done(null))
    .answer('/annotation/get_batch_size_range', done({ min: 1, max: 214 }))
    .answer('/annotation/get_partition_proposal', done(PROPOSAL))
    .answer('/annotation/list_left_out_groups', done(PROPOSAL.left_out))
    .answer('/annotation/get_held_sequences', done({ count: 0, batches: [] }))
    .answer(
      '/media/list_unverified_sequences',
      done([{ sequence: uuid(103, 0), medium: uuid(10, 1), problem: 'Unverified' }]),
    )
    .answer(
      '/annotation/get_sequence_listing',
      done({
        lines: LINES,
        match_count: LINES.length,
        with_proposals: LINES.length,
        with_doubtful_fields: 0,
        in_open_batch: 0,
        current_model_untested: false,
        nothing_matches: null,
      }),
    )
    .answer(
      '/annotation/get_adjusted_proposal',
      done({ ...PROPOSAL, batches: BATCHES.slice(0, 3) }),
    )
    .answer('/annotation/accept_partition', done(null))
    .answer(
      '/annotation/get_partition_result',
      done({
        batches: CREATED,
        counted: true,
        earlier_act: null,
        answers_discarded: 0,
        assignments_closed: [],
        fields_reopened: 0,
        sequences_freed: 0,
      }),
    )
    .answer('/annotation/list_created_batches', done(CREATED))
    .answer(
      '/annotation/list_waiting_sequences',
      done([
        { sequence: uuid(101, 0), waiting_fields: [SPECIES] },
        { sequence: uuid(101, 1), waiting_fields: [SPECIES] },
      ]),
    )
    .answer('/annotation/list_batches_to_distribute', done([]))
    .answer('/annotation/get_review_reminder', done(null))
    .answer('/annotation/get_reopened_fields_reminder', done(null));
}

/**
 * A core where Pilar Rivas took the station RIV04 while her lock lapsed: it refuses the
 * acceptance under that lock, and gives her no new one (UC-06 E6).
 */
export class TakenLevelApi extends FakeLocalApi {
  readonly inner: FakeLocalApi;
  #first: string | undefined;

  constructor() {
    super();
    const level: Schemas['PartitionScope'] = {
      kind: 'Annotation',
      level: 'Stations',
      survey: SURVEY,
      stations: [STATION_4],
      deployments: [],
      prioritised_set: null,
      batches: [],
    };
    this.inner = partitionApi()
      .answer('/annotation/accept_partition', refused(409, 'PartitionLockLapsed'))
      .answer(
        '/annotation/get_lock_conflict',
        done({
          holder: HOLDER,
          since: '2026-11-02T15:11:00Z',
          asked_fields: [],
          asked_for: level,
          shared_levels: [level],
        }),
      );
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const recorded = await this.inner.call(path, input);
    if (path !== '/annotation/lock_partition') {
      return recorded;
    }
    const { lock } = input as OperationInput<'/annotation/lock_partition'>;
    this.#first ??= lock;
    return lock === this.#first ? recorded : refused<P>(409, 'LevelLockedByAnotherCoordinator');
  }
}

/** A core whose chosen operations never answer, as a slow store would. */
export class HoldingApi extends FakeLocalApi {
  readonly #held: ReadonlySet<OperationPath>;

  /**
   * @param held - The operations that never answer.
   */
  constructor(held: readonly OperationPath[]) {
    super();
    this.#held = new Set(held);
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    return this.#held.has(path) ? new Promise(() => undefined) : super.call(path, input);
  }
}
