/**
 * The reads of the core behind the screen «Secuencias» (UC-52). Nothing here writes: the one act,
 * showing hidden answers, is a call of the field card's own.
 */

import type { PersonId } from '../../api/current-person.tsx';
import type { Loaded } from '../../api/loaded.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { failureText } from '../batches/calls.ts';
import {
  differingFirst,
  EMPTY_QUERY,
  filtersOf,
  type Query,
  type Schemas,
  scopeOf,
} from './view.ts';

type Answer<P extends OperationPath> = Extract<OperationResult<P>, { outcome: 'done' }>['answer'];

class ReadFailed extends Error {}

function take<P extends OperationPath>(result: OperationResult<P>): Answer<P> {
  if (result.outcome !== CallOutcome.Done) {
    throw new ReadFailed(failureText(result));
  }
  return (result as { readonly answer: Answer<P> }).answer;
}

// One failed read fails the page, which then says what happened and what she can do.
async function loading<T>(read: () => Promise<T>): Promise<Loaded<T>> {
  try {
    return { kind: 'ready', value: await read() };
  } catch (error) {
    if (error instanceof ReadFailed) {
      return { kind: 'failed', message: error.message };
    }
    throw error;
  }
}

/** The names that the screen writes in place of identifiers. */
export interface Names {
  readonly surveys: readonly Schemas['SurveyListItem'][];
  readonly stations: ReadonlyMap<string, string>;
  /** The code of each deployment, which also names the card that came from it. */
  readonly deployments: ReadonlyMap<string, string>;
  /** The station and locality of each deployment, which the list of cards shows. */
  readonly places: ReadonlyMap<string, string>;
  readonly cameras: ReadonlyMap<string, string>;
  readonly people: ReadonlyMap<string, Schemas['PersonListItem']>;
  readonly fields: ReadonlyMap<string, string>;
}

/**
 * Reads the names of the surveys, stations, deployments, cameras, people and fields.
 *
 * @param api - The local API.
 * @param coordinator - Who reads.
 * @returns The names, or what stopped the read.
 */
export function readNames(api: LocalApi, coordinator: PersonId): Promise<Loaded<Names>> {
  return loading(async () => {
    const member = coordinator;
    const every = { camera: null, period: null, purposes: [], state: null, survey: null };
    const [surveys, deployments, cameras, people, fields] = await Promise.all([
      api.call('/field_register/list_surveys', { member }),
      api.call('/field_register/list_deployments', { member, filter: every }),
      api.call('/field_register/list_cameras', { member, owner: null, state: null }),
      api.call('/synchronisation/get_people_listing', { coordinator, role: null, status: null }),
      api.call('/annotation/list_observation_fields', { member }),
    ]);
    const all = take(deployments);
    return {
      surveys: take(surveys),
      stations: new Map(all.map((each) => [each.station, each.place?.code ?? each.code ?? ''])),
      deployments: new Map(all.map((each) => [each.deployment, each.code ?? ''])),
      places: new Map(
        all.map((each) => [
          each.deployment,
          [each.place?.code, each.place?.location_name].filter(Boolean).join(' · '),
        ]),
      ),
      cameras: new Map(
        take(cameras).map((each) => [
          each.camera,
          [each.camera_make, each.identifier].filter((part) => part !== null).join(' '),
        ]),
      ),
      people: new Map(take(people).people.map((each) => [each.person, each])),
      fields: new Map(take(fields).map((each) => [each.field, each.name])),
    };
  });
}

// A batch that could not be read keeps no code, and the screen says so where it matters.
async function readBatches(
  api: LocalApi,
  coordinator: PersonId,
  batches: Iterable<string>,
): Promise<ReadonlyMap<string, Schemas['BatchSummary']>> {
  const read = await Promise.all(
    [...new Set(batches)].map(async (batch) => {
      // The core has no read of one batch's summary but this one, which answers for any batch.
      const result = await api.call('/annotation/get_batch_change_result', { coordinator, batch });
      return result.outcome === CallOutcome.Done
        ? result.answer.batches.find((each) => each.batch === batch)
        : undefined;
    }),
  );
  return new Map(read.filter((each) => each !== undefined).map((each) => [each.batch, each]));
}

/** The list of sequences with the summaries of the batches it names. */
export interface Listing {
  readonly list: Schemas['SequenceList'];
  readonly batches: ReadonlyMap<string, Schemas['BatchSummary']>;
}

/**
 * Reads the sequences that match (UC-52 main.2).
 *
 * @param api - The local API.
 * @param coordinator - Who reads.
 * @param query - What the list asks for.
 * @returns The lines with their figures, or what stopped the read.
 */
export function readListing(
  api: LocalApi,
  coordinator: PersonId,
  query: Query,
): Promise<Loaded<Listing>> {
  return loading(async () => {
    const list = take(
      await api.call('/annotation/get_sequence_listing', {
        coordinator,
        scope: scopeOf(query),
        filters: filtersOf(query),
        order: query.order,
      }),
    );
    const open = list.lines.flatMap((line) => (line.open_batch === null ? [] : [line.open_batch]));
    const chosen = query.batch === undefined ? [] : [query.batch];
    return { list, batches: await readBatches(api, coordinator, [...open, ...chosen]) };
  });
}

/** The sequence that a field of a sequence belongs to, and which field it is. */
export interface FieldPlace {
  readonly sequence: string;
  readonly code: string;
  readonly field: string;
}

// A season can hold a thousand doubtful sequences, and one core on one computer serves them, so
// the screen asks for a few views at a time.
const VIEWS_AT_ONCE = 8;

async function inGroups<T, R>(
  items: readonly T[],
  read: (item: T) => Promise<R>,
): Promise<readonly R[]> {
  const results: R[] = [];
  for (let start = 0; start < items.length; start += VIEWS_AT_ONCE) {
    results.push(...(await Promise.all(items.slice(start, start + VIEWS_AT_ONCE).map(read))));
  }
  return results;
}

// The review queue and a person's answers name a field of a sequence by its own identifier, and
// only the view of the sequence says which field of which sequence that is.
async function placesOf(
  api: LocalApi,
  coordinator: PersonId,
  sequences: readonly string[],
): Promise<ReadonlyMap<string, FieldPlace>> {
  const views = await inGroups(sequences, async (sequence) =>
    take(await api.call('/annotation/get_sequence_view', { coordinator, sequence })),
  );
  return new Map(
    views.flatMap((view) =>
      view.fields.flatMap((field) =>
        field.fields_of_a_sequence.map(
          (row) => [row, { sequence: view.sequence, code: view.code, field: field.field }] as const,
        ),
      ),
    ),
  );
}

/** The doubtful fields that match, where each one is and the batches that hold them. */
export interface Queue {
  readonly queue: Schemas['ReviewQueue'];
  readonly places: ReadonlyMap<string, FieldPlace>;
  readonly batches: ReadonlyMap<string, Schemas['BatchSummary']>;
}

/**
 * Reads the review queue of the scope (UC-52 V2).
 *
 * @param api - The local API.
 * @param coordinator - Who reads.
 * @param query - The scope she reads it over.
 * @param doubt - The reason and field she narrows it to, if any.
 * @returns The queue, or what stopped the read.
 */
export function readQueue(
  api: LocalApi,
  coordinator: PersonId,
  query: Query,
  doubt: {
    readonly reason: Schemas['ReviewReason'] | undefined;
    readonly field: string | undefined;
  },
): Promise<Loaded<Queue>> {
  return loading(async () => {
    const scope = scopeOf(query);
    const queue = take(
      await api.call('/annotation/get_review_queue', {
        coordinator,
        scope,
        reason: doubt.reason ?? null,
        field: doubt.field ?? null,
      }),
    );
    if (queue.lines.length === 0) {
      return { queue, places: new Map(), batches: new Map() };
    }
    const doubtful = take(
      await api.call('/annotation/get_sequence_listing', {
        coordinator,
        scope,
        // The queue is narrowed by the scope alone, so the list's own filters stay out.
        filters: filtersOf({ ...EMPTY_QUERY, where: 'WithDoubtfulFields' }),
        order: 'CameraOrder',
      }),
    );
    const held = queue.lines.flatMap((each) =>
      each.review_batch === null ? [] : [each.review_batch],
    );
    const [places, batches] = await Promise.all([
      placesOf(
        api,
        coordinator,
        doubtful.lines.map((line) => line.sequence),
      ),
      readBatches(api, coordinator, held),
    ]);
    return { queue, places, batches };
  });
}

/**
 * Reads the cards imported for a survey (UC-52 V1).
 *
 * @param api - The local API.
 * @param coordinator - Who reads.
 * @param survey - The survey.
 * @returns The cards, or what stopped the read.
 */
export function readImports(
  api: LocalApi,
  coordinator: PersonId,
  survey: string | undefined,
): Promise<Loaded<readonly Schemas['ImportedCard'][]>> {
  return loading(async () =>
    survey === undefined
      ? []
      : take(await api.call('/media/list_imports', { coordinator, survey })),
  );
}

/** Everything that the page of one sequence draws. */
export interface Sequence {
  readonly view: Schemas['SequenceView'];
  readonly summaries: ReadonlyMap<string, Schemas['MediaSummary']>;
  readonly files: ReadonlyMap<string, Schemas['MediaFile']>;
  /** Media whose file the core could not get from the cloud store (UC-52 E3). */
  readonly away: ReadonlySet<string>;
  readonly batches: ReadonlyMap<string, Schemas['BatchSummary']>;
}

/**
 * Reads one sequence with its media and batches (UC-52 main.3).
 *
 * @param api - The local API.
 * @param coordinator - Who reads.
 * @param sequence - The sequence.
 * @returns The sequence, or what stopped the read.
 */
export function readSequence(
  api: LocalApi,
  coordinator: PersonId,
  sequence: string,
): Promise<Loaded<Sequence>> {
  return loading(async () => {
    const [seen, listed] = await Promise.all([
      api.call('/annotation/get_sequence_view', { coordinator, sequence }),
      api.call('/media/list_sequence_media', { member: coordinator, sequence }),
    ]);
    const view = take(seen);
    const summaries = new Map(take(listed).map((each) => [each.medium, each]));
    const files = new Map<string, Schemas['MediaFile']>();
    const away = new Set<string>();
    await Promise.all(
      view.media
        // An erased medium has no file to ask for.
        .filter((record) => record.file_state !== 'erased')
        .map(async ({ media }) => {
          // Asking for the file makes the core fetch a failing one again (UC-52 E2.1).
          const result = await api.call('/media/get_medium', {
            member: coordinator,
            medium: media,
          });
          if (result.outcome === CallOutcome.Done) {
            files.set(media, result.answer);
          }
          // With the cloud store silent, get_medium answers without content, and only the view and
          // the summary say that this computer lacks the file (UC-52 E3).
          const absent = summaries.get(media)?.status === 'NotOnThisComputer';
          if (view.media_unavailable && absent) {
            away.add(media);
          }
        }),
    );
    const batches = await readBatches(
      api,
      coordinator,
      view.batches.map((each) => each.batch),
    );
    return { view, summaries, files, away, batches };
  });
}

/** A person's answers one by one: the sequences in reading order. */
export interface PersonAnswers {
  readonly order: readonly string[];
  /** How many of the first sequences differ from the others' leading answer. */
  readonly differing: number;
}

/**
 * Reads how each answer of a person compares with the others', for those she may read.
 *
 * @param api - The local API.
 * @param coordinator - Who reads.
 * @param person - Whose answers, or undefined while she reads nobody's.
 * @returns The comparisons, or what stopped the read.
 */
export function readComparisons(
  api: LocalApi,
  coordinator: PersonId,
  person: string | undefined,
): Promise<Loaded<readonly Schemas['AnswerComparison'][]>> {
  return loading(async () =>
    person === undefined
      ? []
      : take(
          await api.call('/annotation/list_person_answers', {
            coordinator,
            person,
            assignment: null,
          }),
        ),
  );
}

/**
 * Reads the order in which to go through a person's answers, over the scope (UC-52 V8).
 *
 * @param api - The local API.
 * @param coordinator - Who reads.
 * @param person - Whose answers.
 * @param query - The scope she reads them over.
 * @returns The answers, or what stopped the read.
 */
export function readPersonAnswers(
  api: LocalApi,
  coordinator: PersonId,
  person: string,
  query: Query,
): Promise<Loaded<PersonAnswers>> {
  return loading(async () => {
    const [compared, answered] = await Promise.all([
      api.call('/annotation/list_person_answers', { coordinator, person, assignment: null }),
      api.call('/annotation/get_sequence_listing', {
        coordinator,
        scope: scopeOf(query),
        filters: filtersOf({ ...query, answeredBy: person }),
        order: query.order,
      }),
    ]);
    const comparisons = take(compared);
    const listed = take(answered).lines.map((line) => line.sequence);
    const places = await placesOf(api, coordinator, listed);
    const read = differingFirst(comparisons, (row) => places.get(row)?.sequence, listed);
    return read;
  });
}

/**
 * Reads the messages about the rows of a doubtful field, oldest first (UC-52 V7).
 *
 * @param api - The local API.
 * @param coordinator - Who reads.
 * @param rows - The fields of the sequence, one for each animal of a field answered per animal.
 * @returns The messages, or what stopped the read.
 */
export function readConversation(
  api: LocalApi,
  coordinator: PersonId,
  rows: readonly string[],
): Promise<Loaded<readonly Schemas['ConversationMessage'][]>> {
  return loading(async () => {
    const threads = await Promise.all(
      rows.map(async (row) =>
        take(
          await api.call('/annotation/list_conversation_messages', {
            coordinator,
            field_of_a_sequence: row,
          }),
        ),
      ),
    );
    return threads.flat().sort((a, b) => Date.parse(a.sent_at) - Date.parse(b.sent_at));
  });
}
