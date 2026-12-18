/**
 * How the screen reads the core: the offers with their counts, the unfinished assignment and the
 * names of the surveys and cameras, and how a failed call becomes one of the screen's problems.
 *
 * Reading, retrying and wording a failure stay apart from the screen's rules and from the
 * components, so each part only says what it needs (C15 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome, type LocalApi, type OperationResult } from '../../api/local-api.ts';
import {
  type BatchFilter,
  type BatchOffer,
  chipCounts,
  type ChipCounts,
  type ReviewOffer,
  reviewOrder,
  type TakeKind,
} from './take-flow.ts';

type Schemas = components['schemas'];

/** The failures that stop the screen, each with its own text (UC-01 E4, E6). */
export const Problem = {
  /** The person's roles do not allow taking a batch (E4). */
  Role: 'role',
  /** The cloud store does not answer (E6). */
  Cloud: 'cloud',
  /** No core answers yet. */
  NoCore: 'no-core',
  /** The window could not send the call. */
  NotSent: 'not-sent',
  /** The core answered with a fault or with a refusal that no exception of the use case names. */
  Fault: 'fault',
} as const;

/** One of the failures that stop the screen. */
export type Problem = (typeof Problem)[keyof typeof Problem];

/** A call that did not succeed, whatever the operation. */
type FailedCall =
  | { readonly outcome: typeof CallOutcome.CoreUnavailable }
  | { readonly outcome: typeof CallOutcome.NotSent }
  | {
      readonly outcome: typeof CallOutcome.Refused;
      readonly refusal: { readonly status: number; readonly body?: unknown };
    };

/**
 * Names the problem that a failed call means.
 *
 * A 403 is an act outside the person's roles (E4). A 503 whose reason is the cloud store is E6;
 * its other reasons mean that no core or no time source is ready, which the person cannot fix.
 *
 * @param result - The failed call.
 * @returns The problem that the screen shows.
 */
export function problemOf(result: FailedCall): Problem {
  switch (result.outcome) {
    case CallOutcome.CoreUnavailable:
      return Problem.NoCore;
    case CallOutcome.NotSent:
      return Problem.NotSent;
    case CallOutcome.Refused: {
      const { status, body } = result.refusal;
      if (status === 403) {
        return Problem.Role;
      }
      if (status === 503) {
        const reason = (body as { readonly exception?: unknown } | undefined)?.exception;
        if (reason === 'CloudStoreUnavailable') {
          return Problem.Cloud;
        }
        return reason === 'CoreNotStarted' ? Problem.NoCore : Problem.Fault;
      }
      return Problem.Fault;
    }
  }
}

/** The names of the surveys and cameras that the offers carry as identifiers. */
export interface Names {
  /** A survey's name by its identifier. */
  readonly surveys: ReadonlyMap<string, string>;
  /** A camera's code by its identifier. */
  readonly cameras: ReadonlyMap<string, string>;
}

/** No name is known. */
export const NO_NAMES: Names = { surveys: new Map(), cameras: new Map() };

/** What the first reading of the screen found. */
export type Reading =
  | {
      readonly kind: 'offers';
      readonly offers: readonly BatchOffer[];
      /** The chips' counts, or undefined when the core could not count them. */
      readonly counts: ChipCounts | undefined;
    }
  | {
      readonly kind: 'review-offers';
      /** The review batches, those that nobody holds first (UC-01 V1.2). */
      readonly offers: readonly ReviewOffer[];
    }
  | {
      readonly kind: 'open';
      /** The unfinished assignment, or undefined when the core could not read it. */
      readonly assignment: Schemas['AssignmentSummary'] | undefined;
    }
  | { readonly kind: 'problem'; readonly problem: Problem };

/**
 * Reads the batches that the person can take under a filter, with the count of each chip.
 *
 * A refusal that names an unfinished assignment (E1) reads that assignment, so the screen can say
 * which batch is still open. A failed count leaves the chips without numbers: the list is what
 * the person needs to choose.
 *
 * @param api - The core.
 * @param person - The person who takes the batch.
 * @param filter - The chip that the person chose.
 * @returns The offers, the open assignment or the problem.
 */
export async function readOffers(
  api: LocalApi,
  person: PersonId,
  filter: BatchFilter,
): Promise<Reading> {
  const list = await api.call('/annotation/list_offered_batches', { annotator: person, filter });
  if (list.outcome === CallOutcome.Done) {
    const counted = await api.call('/annotation/get_offer_counts', { annotator: person });
    return {
      kind: 'offers',
      offers: list.answer,
      counts: counted.outcome === CallOutcome.Done ? chipCounts(counted.answer) : undefined,
    };
  }
  if (list.outcome === CallOutcome.Refused && list.refusal.status === 409) {
    const open = await readOpenAssignment(api, person, 'annotation');
    return { kind: 'open', assignment: open };
  }
  return { kind: 'problem', problem: problemOf(list) };
}

/**
 * Reads the review batches that an expert can take (UC-01 V1.1).
 *
 * The list asks for batches whose media this computer does not hold yet, because taking a batch
 * is what brings its media (V1.4). A refusal that names an unfinished review assignment (E1) reads
 * that assignment, so the screen can say which batch is still open.
 *
 * @param api - The core.
 * @param person - The expert who takes the batch.
 * @returns The review batches, the open assignment or the problem.
 */
export async function readReviewOffers(api: LocalApi, person: PersonId): Promise<Reading> {
  const list = await api.call('/annotation/list_offered_review_batches', {
    expert: person,
    local_media_only: false,
  });
  if (list.outcome === CallOutcome.Done) {
    return { kind: 'review-offers', offers: reviewOrder(list.answer) };
  }
  if (list.outcome === CallOutcome.Refused && list.refusal.status === 409) {
    return { kind: 'open', assignment: await readOpenAssignment(api, person, 'review') };
  }
  return { kind: 'problem', problem: problemOf(list) };
}

/**
 * Reads the unfinished assignment of one kind that the person holds. An annotation batch and a
 * review batch count apart (UC-01 E1).
 *
 * @param api - The core.
 * @param person - The person who holds it.
 * @param kind - The kind of batch that she took.
 * @returns The assignment, or undefined when she holds none or the core could not read it.
 */
export async function readOpenAssignment(
  api: LocalApi,
  person: PersonId,
  kind: TakeKind,
): Promise<Schemas['AssignmentSummary'] | undefined> {
  const open = await api.call('/annotation/get_open_assignment', { holder: person, kind });
  return open.outcome === CallOutcome.Done ? (open.answer ?? undefined) : undefined;
}

/**
 * Reads which media of the assignment have not arrived on this computer (UC-02 E3.2, E11.1).
 *
 * A failed read says nothing of the media, so the page shows no figure for them.
 *
 * @param api - The core.
 * @param person - The person who holds the assignment.
 * @param assignment - The assignment that the take issued.
 * @returns What still waits, or undefined when the core could not read it.
 */
export async function readMediaWait(
  api: LocalApi,
  person: PersonId,
  assignment: string,
): Promise<Schemas['MediaWait'] | undefined> {
  const wait = await api.call('/media/get_media_wait', { annotator: person, assignment });
  return wait.outcome === CallOutcome.Done ? wait.answer : undefined;
}

/** What an offer says of its survey and cameras, whichever kind of batch it offers. */
export interface Nameable {
  /** The survey's identifier; a review offer may carry none. */
  readonly survey: string | null;
  /** The cameras' identifiers; a review offer carries none. */
  readonly cameras?: readonly string[];
}

/**
 * Reads the names that the offers need and the screen does not know yet.
 *
 * A name that cannot be read stays out, and the row shows what it has. The reads run together,
 * since each survey and camera is a different address.
 *
 * @param api - The core.
 * @param person - The person who reads.
 * @param offers - The offers that the list shows.
 * @param known - The names read before.
 * @returns The known names and the new ones.
 */
export async function readNames(
  api: LocalApi,
  person: PersonId,
  offers: readonly Nameable[],
  known: Names,
): Promise<Names> {
  const surveyIds = new Set(
    offers.map((offer) => offer.survey).filter((survey): survey is string => survey !== null),
  );
  const cameraIds = new Set(offers.flatMap((offer) => offer.cameras ?? []));
  const surveys = new Map(known.surveys);
  const cameras = new Map(known.cameras);
  await Promise.all([
    ...[...surveyIds]
      .filter((survey) => !surveys.has(survey))
      .map(async (survey) => {
        const read = await api.call('/field_register/get_survey', { member: person, survey });
        if (read.outcome === CallOutcome.Done) {
          surveys.set(survey, read.answer.name);
        }
      }),
    ...[...cameraIds]
      .filter((camera) => !cameras.has(camera))
      .map(async (camera) => {
        const read = await api.call('/field_register/get_camera', { member: person, camera });
        if (read.outcome === CallOutcome.Done) {
          cameras.set(camera, read.answer.identifier);
        }
      }),
  ]);
  return { surveys, cameras };
}

/** The result of the take that `take_batch` made, as the screen reads it. */
export type TakeRead =
  | { readonly kind: 'counted'; readonly assignment: Schemas['AssignmentSummary'] | undefined }
  | { readonly kind: 'another' }
  | { readonly kind: 'waiting' };

/**
 * Reads whether the person's take counted (UC-01 main flow, step 4; E8, E9).
 *
 * The take counts only when its record is among the first that the batch's limit allows. While
 * the cloud store does not confirm it, or the read fails, the screen cannot tell, so it waits.
 *
 * @param api - The core.
 * @param person - The person who took the batch.
 * @param batch - The batch she took.
 * @param kind - The kind of batch, which tells the unfinished assignment to read when it counted.
 * @returns Counted with her new assignment, another person's take that came first, or waiting.
 */
export async function readTake(
  api: LocalApi,
  person: PersonId,
  batch: string,
  kind: TakeKind,
): Promise<TakeRead> {
  const result: OperationResult<'/annotation/get_take_result'> = await api.call(
    '/annotation/get_take_result',
    { holder: person, batch },
  );
  if (result.outcome !== CallOutcome.Done) {
    return { kind: 'waiting' };
  }
  switch (result.answer) {
    case 'Counted':
      return { kind: 'counted', assignment: await readOpenAssignment(api, person, kind) };
    case 'AnotherTakeCameFirst':
      return { kind: 'another' };
    case 'NeverReachedCloudStore':
      return { kind: 'waiting' };
  }
}
