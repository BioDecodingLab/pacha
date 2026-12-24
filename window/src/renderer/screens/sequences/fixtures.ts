/**
 * A fake core for the screen «Secuencias», with invented people, stations and codes (D-1082).
 * Its two sequences cover what the flows of UC-52 show: an open species that two answers disagree
 * on, held by one open batch, and a sequence that no model has run on.
 */

import type { PersonId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { Schemas } from './view.ts';

/** Gives the identifier of an invented record. */
export function idOf(n: number): string {
  return `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
}

export const SURVEY = idOf(1);
export const STATION = idOf(10);
export const DEPLOYMENT = idOf(20);
export const CAMERA = idOf(30);
export const COORDINATOR = idOf(40) as PersonId;
export const ANNOTATOR = idOf(41);
export const OTHER_ANNOTATOR = idOf(42);
export const EXPERT = idOf(43);
export const SPECIES = idOf(50);
export const COUNT = idOf(51);
export const FIRST = idOf(60);
export const SECOND = idOf(61);
export const SPECIES_ROW = idOf(70);
export const COUNT_ROW = idOf(71);
export const BATCH = idOf(90);
export const CARD = idOf(95);
export const PHOTOS = [idOf(80), idOf(81), idOf(82)] as const;

export const FIRST_CODE = 'EST03_R1-0415';
export const SECOND_CODE = 'EST03_R1-0420';
export const BATCH_CODE = 'EST26-0518-3c9e';

/** A flat grey picture of 2 by 2 pixels, which stands for a camera's photo. */
export const PHOTO =
  'iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEElEQVR4nGNoaGj4//8/AwAO+gL/nwcw2wAAAABJRU5ErkJggg==';

/** Gives a successful answer of the core. */
export function done<T>(answer: T): { readonly outcome: 'done'; readonly answer: T } {
  return { outcome: CallOutcome.Done, answer };
}

/** Gives a refusal of the core with its status, for whichever operation the test names. */
export function refused<P extends OperationPath>(status: number): OperationResult<P> {
  return { outcome: CallOutcome.Refused, refusal: { status, body: {} } } as OperationResult<P>;
}

type Handler<P extends OperationPath> = (input: OperationInput<P>) => OperationResult<P>;

/** A fake core whose answers may depend on what the screen asks. */
export class SequencesCore extends FakeLocalApi {
  readonly #handlers = new Map<OperationPath, unknown>();

  on<P extends OperationPath>(path: P, handler: Handler<P>): this {
    this.#handlers.set(path, handler);
    return this;
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const fixed = super.call(path, input);
    const handler = this.#handlers.get(path) as Handler<P> | undefined;
    return handler === undefined ? fixed : Promise.resolve(handler(input));
  }

  /** Gives the inputs of the calls to one address, in order. */
  inputsOf(path: OperationPath): readonly unknown[] {
    return this.calls.filter((call) => call.path === path).map((call) => call.input);
  }
}

function person(
  identifier: string,
  name: string,
  roles: Schemas['Role'][],
): Schemas['PersonListItem'] {
  return { person: identifier, full_name: name, roles, status: 'Active', open_load: 0 };
}

/** One line of the list. */
export function lineOf(
  sequence: string,
  code: string,
  over: Partial<Schemas['SequenceLine']> = {},
): Schemas['SequenceLine'] {
  return {
    sequence,
    code,
    station: STATION,
    camera: CAMERA,
    captured_at: '2026-02-19T03:16:00-05:00',
    media: [...PHOTOS],
    best_proposal: { model: idOf(99), value: 'Tigrillo', confidence: 0.38 },
    field_states: [
      { field: SPECIES, state: 'Open' },
      { field: COUNT, state: 'Unannotated' },
    ],
    open_batch: BATCH,
    doubtful_fields: [SPECIES],
    ...over,
  };
}

/** The listing of the two sequences. */
export function listingOf(over: Partial<Schemas['SequenceList']> = {}): Schemas['SequenceList'] {
  return {
    match_count: 2,
    with_proposals: 1,
    in_open_batch: 1,
    with_doubtful_fields: 1,
    current_model_untested: false,
    nothing_matches: null,
    lines: [
      lineOf(FIRST, FIRST_CODE),
      lineOf(SECOND, SECOND_CODE, {
        // An evening shot, whose day in UTC is the next one.
        captured_at: '2026-02-20T21:12:00-05:00',
        best_proposal: null,
        field_states: [
          { field: SPECIES, state: 'Unannotated' },
          { field: COUNT, state: 'Unannotated' },
        ],
        open_batch: null,
        doubtful_fields: [],
      }),
    ],
    ...over,
  };
}

function answerOf(author: string, value: string, day: string): Schemas['AnswerLine'] {
  return {
    author,
    value,
    arrived_at: `2026-05-${day}T10:00:00Z`,
    counted: true,
    not_counted_reason: null,
    not_blind: false,
  };
}

/** The species field of the first sequence, open with two answers that disagree. */
export function speciesView(over: Partial<Schemas['FieldView']> = {}): Schemas['FieldView'] {
  return {
    field: SPECIES,
    fields_of_a_sequence: [SPECIES_ROW],
    state: 'Open',
    answer_count: 2,
    answers_agree: false,
    answers: [answerOf(ANNOTATOR, 'Tigrillo', '20'), answerOf(OTHER_ANNOTATOR, 'Margay', '21')],
    reasons: ['answers disagree'],
    restricted: false,
    ...over,
  };
}

/** The view of the first sequence. */
export function viewOf(over: Partial<Schemas['SequenceView']> = {}): Schemas['SequenceView'] {
  return {
    sequence: FIRST,
    code: FIRST_CODE,
    media: PHOTOS.map((media) => ({
      media,
      file_state: 'available',
      boxes: [idOf(200)],
      tracks: [idOf(201)],
      erase_reason: null,
    })),
    deployment: {
      deployment: DEPLOYMENT,
      station: STATION,
      camera: CAMERA,
      locality_name: 'sendero norte',
      habitat_name: 'Bosque montano',
      height: 3400,
      coordinates: { latitude: -0.3203, longitude: -78.1945 },
    },
    proposals: [{ model: idOf(99), value: 'Tigrillo', confidence: 0.38 }],
    fields: [speciesView(), unansweredView(COUNT, COUNT_ROW)],
    batches: [{ batch: BATCH, holds_now: true }],
    doubtful_fields: [{ field: SPECIES, reason: 'answers disagree' }],
    history: [
      {
        at: '2026-02-19T03:16:00-05:00',
        event: 'CameraTookIt',
        person: null,
        batch: null,
        not_counted_reason: null,
      },
      {
        at: '2026-03-08T12:00:00Z',
        event: 'CardImported',
        person: COORDINATOR,
        batch: null,
        not_counted_reason: null,
      },
      {
        at: '2026-05-18T12:00:00Z',
        event: 'EnteredBatch',
        person: null,
        batch: BATCH,
        not_counted_reason: null,
      },
    ],
    no_proposals_reason: null,
    media_unavailable: false,
    current_model_untested: false,
    ...over,
  };
}

/** A field of a sequence that nobody has answered. */
export function unansweredView(field: string, row: string): Schemas['FieldView'] {
  return {
    field,
    fields_of_a_sequence: [row],
    state: 'Unannotated',
    answer_count: 0,
    answers_agree: null,
    answers: [],
    reasons: [],
    restricted: false,
  };
}

/** The view of the second sequence, which no model has run on (UC-52 V9). */
export function secondView(): Schemas['SequenceView'] {
  const first = viewOf();
  return viewOf({
    sequence: SECOND,
    code: SECOND_CODE,
    media: first.media.map((each) => ({ ...each, boxes: [], tracks: [] })),
    proposals: [],
    no_proposals_reason: 'ImportedBeforeAutomaticRun',
    fields: [unansweredView(SPECIES, idOf(72)), unansweredView(COUNT, idOf(73))],
    batches: [],
    doubtful_fields: [],
    history: first.history
      .slice(0, 2)
      .map((entry) =>
        entry.event === 'CameraTookIt' ? { ...entry, at: '2026-02-20T21:12:00-05:00' } : entry,
      ),
  });
}

/** The summary of the batch that holds the first sequence. */
export function batchOf(over: Partial<Schemas['BatchSummary']> = {}): Schemas['BatchSummary'] {
  return {
    batch: BATCH,
    code: BATCH_CODE,
    kind: 'Annotation',
    state: 'Open',
    holders: [ANNOTATOR, OTHER_ANNOTATOR],
    share_complete: 0.4,
    sequences: 40,
    fields: [SPECIES, COUNT],
    survey: SURVEY,
    cameras: [CAMERA],
    card_or_station: null,
    species_group: null,
    period: { start: '2026-01-10', end: '2026-03-06' },
    difficulty: 0.5,
    difficulty_reasons: [],
    night_share: 0.9,
    priority: null,
    expected_minutes: 'PT40M',
    answers_still_needed: 3,
    carries_proposals: true,
    doubtful_fields: [],
    progress: [],
    ...over,
  };
}

/** Who reads, and the two sequences she reads. */
export interface World {
  /** The roles of the coordinator who reads. */
  readonly roles?: Schemas['Role'][];
}

/**
 * Builds the fake core of the screen.
 *
 * @param world - What the test changes.
 * @returns The core, whose answers a test may replace with `answer` or `on`.
 */
export function sequencesCore(world: World = {}): SequencesCore {
  const core = new SequencesCore();
  core
    .answer(
      '/field_register/list_surveys',
      done([
        {
          survey: idOf(2),
          name: 'Muestreo 2025',
          code: 'M25',
          period: { start: '2025-01-01', end: '2025-12-31' },
          deployments_count: 0,
        },
        {
          survey: SURVEY,
          name: 'Muestreo 2026',
          code: 'M26',
          period: { start: '2026-01-01', end: '2026-12-31' },
          deployments_count: 1,
        },
      ]),
    )
    .answer(
      '/field_register/list_deployments',
      done([
        {
          deployment: DEPLOYMENT,
          code: 'EST03_R1',
          station: STATION,
          camera: CAMERA,
          start: '2026-01-10T12:00:00Z',
          end: '2026-03-06T12:00:00Z',
          state: 'Ingested',
          trap_nights: 55,
          place: {
            code: 'EST03',
            location_name: 'sendero norte',
            habitat: 'Bosque montano',
            height: 3400,
            exact_coordinates: null,
            generalised_position: null,
            height_band: null,
          },
        },
      ]),
    )
    .answer(
      '/field_register/list_cameras',
      done([
        {
          camera: CAMERA,
          identifier: '000112',
          camera_make: 'Trailcam',
          camera_model: null,
          state: 'Deployed',
          station: 'EST03',
          owner: null,
          deleted: false,
        },
      ]),
    )
    .answer(
      '/synchronisation/get_people_listing',
      done({
        people: [
          person(COORDINATOR, 'Valeria Montes', world.roles ?? ['coordinator']),
          person(ANNOTATOR, 'Lorena Castillo', ['annotator']),
          person(OTHER_ANNOTATOR, 'Martín Paredes', ['annotator']),
          person(EXPERT, 'Irene Vásquez', ['expert']),
        ],
        coordinators_folder_holders: 1,
        only_active_coordinator: true,
      }),
    )
    .answer(
      '/annotation/list_observation_fields',
      done([
        { field: SPECIES, name: 'Especie', hidden: false, current_values: 3, retired_values: 0 },
        { field: COUNT, name: 'Cuántos', hidden: false, current_values: null, retired_values: 0 },
      ]),
    )
    .answer('/annotation/get_sequence_listing', done(listingOf()))
    .on('/annotation/get_batch_change_result', () =>
      done({
        batches: [batchOf()],
        assignments_closed: [],
        sequences_freed: 0,
        answers_discarded: 0,
        fields_reopened: 0,
        counted: false,
        earlier_act: null,
      }),
    )
    .on('/annotation/get_sequence_view', ({ sequence }) =>
      done(sequence === FIRST ? viewOf() : secondView()),
    )
    .on('/media/list_sequence_media', ({ sequence }) =>
      done(
        PHOTOS.map((medium) => ({
          medium,
          kind: 'still',
          status: null,
          duration: null,
          taken_at: sequence === FIRST ? '2026-02-19T03:16:14-05:00' : '2026-02-20T21:12:05-05:00',
        })),
      ),
    )
    .on('/media/get_medium', ({ medium }) =>
      done({ medium, kind: 'still', content: PHOTO, opens: true }),
    )
    .answer(
      '/media/list_imports',
      done([
        {
          card: CARD,
          deployment: DEPLOYMENT,
          period_start: '2026-01-10',
          period_end: '2026-03-06',
          imported_at: '2026-03-08T12:00:00Z',
          imported_by: COORDINATOR,
          computer: 'la computadora del campamento',
          sequences: 212,
          media_unverified: 7,
          model_run: 'Finished',
        },
      ]),
    )
    .answer(
      '/annotation/get_review_queue',
      done({
        lines: [
          {
            sequence_field: SPECIES_ROW,
            reason: 'answers disagree',
            waiting_for: 'P3DT2H',
            holding: 'WaitingOutsideBatch',
            review_batch: null,
          },
        ],
        nothing_matches: null,
      }),
    )
    .answer(
      '/annotation/list_conversation_messages',
      done([
        {
          author: EXPERT,
          role: 'expert',
          sent_at: '2026-05-26T10:00:00Z',
          field: SPECIES,
          instant: 'PT3S',
          text: 'Parece el mismo animal.',
          erased: false,
          escalated_from: null,
          holder: null,
        },
        {
          author: ANNOTATOR,
          role: 'annotator',
          sent_at: '2026-05-24T10:00:00Z',
          field: SPECIES,
          instant: null,
          text: 'No distingo si son dos animales.',
          erased: false,
          escalated_from: null,
          holder: null,
        },
      ]),
    )
    .answer('/annotation/list_uncarried_filters', done([]))
    .answer('/annotation/open_field_answers', done(undefined))
    .answer('/annotation/open_sequence_answers', done(undefined));
  return core;
}
