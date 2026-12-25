/** The reads behind the dialogs that give batches to people (UC-07). */

import type { PersonId } from '../../api/current-person.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { Loaded } from '../../api/loaded.ts';
import type { components } from '../../../shared/api/schema.ts';
import { failureText } from '../batches/calls.ts';
import { ACT_REFUSALS } from './texts.ts';
import { pairKey } from './view.ts';

type Schemas = components['schemas'];

/**
 * Reads the exception name of a refusal.
 *
 * @param result - The result of a call that did not succeed.
 * @returns The name the core gave, or undefined.
 */
export function exceptionOf(result: object): string | undefined {
  const body = (result as { refusal?: { body?: { exception?: unknown } } }).refusal?.body;
  return typeof body?.exception === 'string' ? body.exception : undefined;
}

/**
 * Words the failure of an act: the refusal's own sentence, or the general one.
 *
 * @param result - The result of the act.
 * @returns What happened, in Spanish.
 */
export function actFailureText<P extends OperationPath>(
  result: Exclude<OperationResult<P>, { outcome: typeof CallOutcome.Done }>,
): string {
  const name = exceptionOf(result);
  return (name === undefined ? undefined : ACT_REFUSALS[name]) ?? failureText(result);
}

/** A person of the organisation as the dialogs name her. */
export type Person = Schemas['PersonListItem'];

/**
 * Reads the people of the organisation, whose names and roles the dialogs show.
 *
 * A read that fails leaves no names, since the dialogs then fall back on the identifiers.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @returns The people by their identifier.
 */
export async function readPeople(
  api: LocalApi,
  coordinator: PersonId,
): Promise<ReadonlyMap<string, Person>> {
  const listed = await api.call('/synchronisation/get_people_listing', {
    coordinator,
    role: null,
    status: null,
  });
  return new Map(
    listed.outcome === CallOutcome.Done
      ? listed.answer.people.map((person) => [person.person, person])
      : [],
  );
}

type Assignable = Schemas['AssignablePerson'];

/** What the dialog «Asignar personas» shows before she names anybody. */
export interface Distribution {
  /** The people who can take each kind of chosen batch, or null when nobody can (UC-07 E1). */
  readonly assignable: ReadonlyMap<Schemas['BatchKind'], readonly Assignable[] | null>;
  readonly needs: ReadonlyMap<string, Schemas['BatchNeed']>;
  readonly excluded: ReadonlyMap<string, Schemas['ExcludedBatch']>;
  /** The fields of each review batch with the agreeing answers they need. */
  readonly fieldNeeds: ReadonlyMap<string, readonly Schemas['BatchFieldNeed'][]>;
  readonly openFields: ReadonlyMap<string, Schemas['OpenFieldsNotice']>;
  /** The state of each holder's assignment, by the key of the batch and the person. */
  readonly holderStates: ReadonlyMap<string, Schemas['AssignmentState']>;
}

/** One chosen batch, with what the reads need of it. */
export interface ChosenBatch {
  readonly batch: string;
  readonly kind: Schemas['BatchKind'];
  readonly holders: readonly string[];
}

/**
 * Reads the assignments at work of each holder, which a coordinator may ask for.
 *
 * `list_issued_assignments` would leave out an assignment that its holder began to work.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param holders - The people who hold a batch.
 * @returns Every assignment at work of those people, on any batch, or the first failed read.
 */
export async function readAtWork(
  api: LocalApi,
  coordinator: PersonId,
  holders: readonly string[],
): Promise<Loaded<readonly Schemas['AssignmentSummary'][]>> {
  const results = await Promise.all(
    [...new Set(holders)].map((holder) =>
      api.call('/annotation/list_open_assignments', { member: coordinator, holder }),
    ),
  );
  const assignments: Schemas['AssignmentSummary'][] = [];
  for (const result of results) {
    if (result.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(result) };
    }
    assignments.push(...result.answer);
  }
  return { kind: 'ready', value: assignments };
}

// The core keeps only the people who hold a role for every batch of a call, so a call that mixes
// annotation and review batches would offer nobody (UC-07 main.1).
async function readAssignable(
  api: LocalApi,
  coordinator: PersonId,
  batches: readonly ChosenBatch[],
): Promise<Loaded<Distribution['assignable']>> {
  const kinds = [...new Set(batches.map((each) => each.kind))];
  const results = await Promise.all(
    kinds.map((kind) =>
      api.call('/annotation/list_assignable_people', {
        coordinator,
        batches: batches.filter((each) => each.kind === kind).map((each) => each.batch),
      }),
    ),
  );
  const assignable = new Map<Schemas['BatchKind'], readonly Assignable[] | null>();
  for (const [index, result] of results.entries()) {
    const kind = kinds[index] ?? 'Annotation';
    if (result.outcome === CallOutcome.Done) {
      assignable.set(kind, result.answer);
    } else if (exceptionOf(result) === 'NobodyCanTakeBatches') {
      assignable.set(kind, null);
    } else {
      return { kind: 'failed', message: failureText(result) };
    }
  }
  return { kind: 'ready', value: assignable };
}

/**
 * Reads what she needs to name people on the chosen batches (UC-07 main.2, V3).
 *
 * A review batch whose field needs the core refuses has nothing left to review (E4), so it
 * leaves the distribution like a batch that the core excludes.
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param batches - The chosen batches.
 * @returns The distribution, or the words of the read that failed.
 */
export async function readDistribution(
  api: LocalApi,
  coordinator: PersonId,
  batches: readonly ChosenBatch[],
): Promise<Loaded<Distribution>> {
  const ids = batches.map((each) => each.batch);
  const reviews = batches.filter((each) => each.kind === 'Review');
  const [assignable, needs, excluded, open, atWork, fields] = await Promise.all([
    readAssignable(api, coordinator, batches),
    api.call('/annotation/list_batch_needs', { coordinator, batches: ids }),
    api.call('/annotation/list_excluded_batches', { coordinator, batches: ids }),
    api.call('/annotation/list_batches_with_open_fields', { coordinator }),
    readAtWork(
      api,
      coordinator,
      batches.flatMap((each) => each.holders),
    ),
    Promise.all(
      reviews.map((each) =>
        api.call('/annotation/list_batch_field_needs', {
          coordinator,
          batch: each.batch,
        }),
      ),
    ),
  ]);
  if (assignable.kind !== 'ready') {
    return assignable;
  }
  if (needs.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(needs) };
  }
  if (excluded.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(excluded) };
  }
  const out = new Map(excluded.answer.map((each) => [each.batch, each]));
  const fieldNeeds = new Map<string, readonly Schemas['BatchFieldNeed'][]>();
  for (const [index, result] of fields.entries()) {
    const batch = reviews[index]?.batch ?? '';
    if (result.outcome === CallOutcome.Done) {
      fieldNeeds.set(batch, result.answer);
    } else if (exceptionOf(result) === 'ReviewBatchNothingLeft') {
      out.set(batch, {
        batch,
        reason: 'NothingLeftToReview',
        changed_by: null,
        since: null,
      });
    } else {
      return { kind: 'failed', message: failureText(result) };
    }
  }
  return {
    kind: 'ready',
    value: {
      assignable: assignable.value,
      needs: new Map(needs.answer.map((each) => [each.batch, each])),
      excluded: out,
      fieldNeeds,
      openFields: new Map(
        open.outcome === CallOutcome.Done ? open.answer.map((each) => [each.batch, each]) : [],
      ),
      // The states only word who holds a batch, so a failed read leaves them out.
      holderStates: new Map(
        atWork.kind === 'ready'
          ? atWork.value.map((each) => [pairKey(each.batch, each.holder ?? ''), each.state])
          : [],
      ),
    },
  };
}

/** What the core says of the people named: who it refuses, and what it warns of. */
export interface Checks {
  /** The namings that the checks read, so that a screen never trusts older ones. */
  readonly key: string;
  readonly refused: readonly Schemas['RefusedPerson'][];
  readonly room: readonly Schemas['RoomWarning'][];
  /** The warnings of each review batch, by its identifier. */
  readonly finality: ReadonlyMap<string, readonly Schemas['FinalityWarning'][]>;
}

/** The checks of nobody named. */
export const NO_CHECKS: Checks = {
  key: '[]',
  refused: [],
  room: [],
  finality: new Map(),
};

/**
 * Checks the people named before she confirms (UC-07 main.3, V3.3).
 *
 * @param api - The local API.
 * @param coordinator - The person who uses PACHA.
 * @param namings - The batches and the people named on each.
 * @param reviews - The identifiers of the review batches.
 * @returns The refusals and warnings, or the words of the read that failed.
 */
export async function readChecks(
  api: LocalApi,
  coordinator: PersonId,
  namings: readonly Schemas['BatchNaming'][],
  reviews: ReadonlySet<string>,
): Promise<Loaded<Checks>> {
  const key = JSON.stringify(namings);
  if (namings.length === 0) {
    return { kind: 'ready', value: NO_CHECKS };
  }
  const reviewNamings = namings.filter((naming) => reviews.has(naming.batch));
  const [refused, room, finality] = await Promise.all([
    api.call('/annotation/list_refused_people', {
      coordinator,
      namings: [...namings],
      replaced_assignment: null,
    }),
    api.call('/annotation/list_room_warnings', {
      coordinator,
      namings: [...namings],
    }),
    Promise.all(
      reviewNamings.map((naming) =>
        api.call('/annotation/list_finality_warnings', { coordinator, naming }),
      ),
    ),
  ]);
  if (refused.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(refused) };
  }
  const warnings = new Map<string, readonly Schemas['FinalityWarning'][]>();
  for (const [index, result] of finality.entries()) {
    if (result.outcome === CallOutcome.Done) {
      warnings.set(reviewNamings[index]?.batch ?? '', result.answer);
    }
  }
  return {
    kind: 'ready',
    value: {
      key,
      refused: refused.answer,
      // A warning never blocks, so a read of rooms that fails only leaves it out (UC-07 main.3).
      room: room.outcome === CallOutcome.Done ? room.answer : [],
      finality: warnings,
    },
  };
}
