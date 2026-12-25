/**
 * Invented people and work for the home's stories and tests (D-1082).
 *
 * `homeCore` fakes the core for one person: each story or test then replaces the answers that
 * its flow needs.
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import {
  done,
  MARIO,
  NORA,
  type SignedInAnswer,
  SIGNED_IN_PATH,
  openedCore,
} from '../../api/sign-in-fixtures.ts';
import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** A Monday morning, which fixes the greeting and the dates. */
export const NOW = new Date(2026, 9, 5, 9, 30);

export { MARIO, NORA };

export const EXPERT: SignedInAnswer = { ...NORA, display_name: 'Celia Roca', roles: ['expert'] };
export const SPECIALIST: SignedInAnswer = {
  ...NORA,
  display_name: 'Elisa Vargas',
  roles: ['specialist'],
};
export const PRACTITIONER: SignedInAnswer = {
  ...NORA,
  display_name: 'Teo Mena',
  roles: ['ML practitioner'],
};
export const WAITING: SignedInAnswer = { ...MARIO, display_name: 'Darío Paz', roles: [] };

/**
 * Makes one pending item with the fields that a test does not care about left empty.
 *
 * @param kind - The kind of the item.
 * @param fields - The fields to set.
 * @returns The item.
 */
export function item(
  kind: Schemas['PendingItemKind'],
  fields: Partial<Schemas['PendingItem']> = {},
): Schemas['PendingItem'] {
  return {
    kind,
    count: 1,
    subject: null,
    time_limit: null,
    waited_days: null,
    warning: null,
    ...fields,
  };
}

/**
 * Makes the next thing of a role.
 *
 * @param kind - The kind of its item.
 * @param subject - What the item names.
 * @param remaining - The count of the item.
 * @returns The next thing.
 */
export function nextThing(
  kind: Schemas['PendingItemKind'],
  subject: string,
  remaining: number | null = 1,
): Schemas['NextThing'] {
  return { kind, subject, remaining, estimated_time: null };
}

/**
 * Makes the pending work of some roles.
 *
 * @param roles - The work of each role.
 * @param extra - The week's figures and the activity, empty by default as the core sends them.
 * @returns The answer of get_pending_work.
 */
export function pendingWork(
  roles: readonly Schemas['RoleWork'][],
  extra: Partial<Schemas['PendingWork']> = {},
): Schemas['PendingWork'] {
  return { roles: [...roles], week_figures: [], recent_activity: [], notices: [], ...extra };
}

const IDLE = 'Mario, EST26-0601-b2d4';
const ALSO_IDLE = 'Sara, EST26-0603-7a10';
const DOUBTS = 'EST25-0930-rev1';
const HELD_BATCH = 'EST25-1002-c4d2';
const EXPERT_DOUBTS = 'EST25-0930-9d1c';
const RUN = 'Ejecución 18 · 62 %';
const NAMED_BATCH = 'EST25-1010-rev2';

/**
 * The work of a coordinator who is also an expert (frame 52:2415).
 *
 * The items of Annotation's kinds take the shape that docs/design/desktop-shell.md lists: one
 * item per assignment and per sequence, each with the days of its wait.
 */
export const COORDINATOR_WORK = pendingWork([
  {
    role: 'coordinator',
    next_thing: nextThing('IdleAssignment', IDLE),
    items: [
      item('WorkByStage', { subject: 'OpenBatches', count: 5 }),
      item('WorkByStage', { subject: 'DoubtsInReview', count: 62 }),
      item('WorkByStage', { subject: 'FinalFields', count: 1284 }),
      item('FoundingStepsLeft', { subject: 'ConnectEpicollect' }),
      item('FoundingStepsLeft', { subject: 'ReviewConsensusRule' }),
      item('IdleAssignment', { subject: ALSO_IDLE, waited_days: 15 }),
      item('IdleAssignment', { subject: IDLE, waited_days: 19 }),
      item('LateActsGroup', { subject: 'Hugo Paz, EST25-0915-77e0, assignment closed', count: 4 }),
      item('FieldNeedingAnotherExpert', { count: 3, waited_days: 4 }),
      item('ClientPlacesUsed', { count: 82, warning: 'ClientPlacesNearLimit' }),
      item('ClientSecretRenewal', { time_limit: '2026-12-04T00:00:00Z' }),
      item('MemberAwaitingRole', { subject: 'Darío' }),
      item('RegisterNotesYearlyLine'),
    ],
  },
  {
    role: 'expert',
    next_thing: nextThing('ReviewBatchDoubts', DOUBTS, 62),
    items: [
      item('ReviewBatchDoubts', { subject: DOUBTS, count: 62, waited_days: 1 }),
      item('UntestedModelReminder', { subject: 'Detector público v4', count: 3 }),
    ],
  },
]);

/**
 * Makes the answer of get_open_assignment for MARIO, who holds a batch.
 *
 * @param assignment - The identifier of the assignment.
 * @param code - The batch's code.
 * @returns The result of the call.
 */
export function heldAssignment(assignment: string, code: string = HELD_BATCH) {
  const answer: Schemas['AssignmentSummary'] = {
    assignment,
    batch: 'b0000000-0000-4000-8000-000000000001',
    code,
    holder: MARIO.person,
    kind: 'annotation',
    media_size: 1,
    sequence_count: 60,
    sequences_left: 57,
    state: 'Issued',
  };
  return { outcome: CallOutcome.Done, answer };
}

/**
 * The work of an annotator with a batch (frame 48:1489). The core names the batch by its code
 * and copies it into the next thing.
 */
export const ANNOTATOR_WORK = pendingWork(
  [
    {
      role: 'annotator',
      next_thing: {
        ...nextThing('BatchSequencesLeft', HELD_BATCH, 57),
        estimated_time: 'PT4M40S',
      },
      items: [
        item('BatchSequencesLeft', { subject: HELD_BATCH, count: 57, waited_days: 1 }),
        item('AnswerToDoubt', { subject: 'EST03_R1-0412', waited_days: 2 }),
      ],
    },
  ],
  {
    week_figures: [{ measure: 'AnswersGiven', count: 96 }],
    recent_activity: [
      {
        at: new Date(2026, 9, 4, 17, 0).toISOString(),
        what: 'Se volvió Final la especie de',
        subject: 'EST03_R1-0412',
      },
    ],
  },
);

/** The work of an expert (frame 191:16621). */
export const EXPERT_WORK = pendingWork(
  [
    {
      role: 'expert',
      next_thing: {
        ...nextThing('ReviewBatchDoubts', EXPERT_DOUBTS, 62),
        estimated_time: 'PT45M',
      },
      items: [
        item('ReviewBatchDoubts', { subject: EXPERT_DOUBTS, count: 62, waited_days: 2 }),
        item('CorrectionAsked', { subject: 'EST25-1003-3c9e', count: 3, waited_days: 3 }),
        item('ModelAwaitingDecision', { subject: 'Detector propio v4' }),
        item('ConversationNamingHer', { subject: 'EST03_R1-0409', count: 3, waited_days: 1 }),
        item('UntestedModelReminder', { subject: 'Detector público v4', count: 3 }),
      ],
    },
  ],
  {
    week_figures: [{ measure: 'AnswersGiven', count: 48 }],
    recent_activity: [
      {
        at: new Date(2026, 9, 5, 9, 18).toISOString(),
        what: 'Mario Cevallos marcó una duda en',
        subject: 'EST25-1003-3c9e',
      },
    ],
  },
);

/**
 * The work of a specialist whose access ends (frame 191:16740). The batch with a time limit
 * comes before the escalated sequence, which has none (UC-51 main.2).
 */
export const SPECIALIST_WORK = pendingWork([
  {
    role: 'specialist',
    next_thing: nextThing('NamedReviewBatch', NAMED_BATCH, 12),
    items: [
      item('EscalatedSequence', { subject: 'EST03_R1-0377', waited_days: 0 }),
      item('NamedReviewBatch', {
        subject: NAMED_BATCH,
        count: 12,
        waited_days: 1,
        time_limit: new Date(2026, 9, 14, 12).toISOString(),
      }),
      item('AccessEnding', { time_limit: new Date(2026, 11, 31, 12).toISOString() }),
    ],
  },
]);

/** The work of an ML practitioner (frame 191:16815). */
export const PRACTITIONER_WORK = pendingWork([
  {
    role: 'ML practitioner',
    next_thing: nextThing('RunInProgress', RUN),
    items: [
      item('RunInProgress', { subject: RUN }),
      item('PendingRetrainingRequest', { subject: 'De Celia: 214 respuestas corregidas' }),
      item('InterruptedRunOrEvaluation', { subject: 'Un corte de luz la detuvo' }),
    ],
  },
]);

const UNREAD: readonly Schemas['Notice'][] = [
  'El conteo de la secuencia EST03_R1-0398 se reabrió',
  'Las fotos de tu lote están en tu computadora',
].map((text, index) => ({
  assignment: null,
  field: null,
  kind: index === 0 ? 'FieldReopened' : 'Completed',
  notice: `0190f2a4-7c3e-7d1a-9b2c-3d4e5f60718${String(index)}`,
  raised_at: NOW.toISOString(),
  read: false,
  reason: null,
  text,
}));

/**
 * Fakes the core for one person with their work.
 *
 * @param person - Who uses PACHA.
 * @param work - What get_pending_work answers; absent, the operation answers that it is not
 *     built, as the running core does while no view serves it.
 * @returns The fake, whose answers a story or a test replaces.
 */
export function homeCore(person: SignedInAnswer, work?: Schemas['PendingWork']): FakeLocalApi {
  const api = openedCore()
    .answer(SIGNED_IN_PATH, done(person))
    .answer('/desktop_shell/list_notices', { outcome: CallOutcome.Done, answer: [...UNREAD] })
    .answer('/desktop_shell/list_background_tasks', { outcome: CallOutcome.Done, answer: [] })
    .answer('/synchronisation/get_last_synchronisation', {
      outcome: CallOutcome.Done,
      answer: { figures_may_be_out_of_date: false, last_synchronised_at: NOW.toISOString() },
    });
  if (work === undefined) {
    api.answer('/desktop_shell/get_pending_work', {
      outcome: CallOutcome.Refused,
      refusal: { status: 501, body: { exception: 'OperationNotBuilt' } },
    });
  } else {
    api.answer('/desktop_shell/get_pending_work', { outcome: CallOutcome.Done, answer: work });
  }
  return api;
}
