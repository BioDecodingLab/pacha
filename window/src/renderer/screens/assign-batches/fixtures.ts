/**
 * The fake core of the dialogs that give batches to people, over the fake core of the list of
 * batches, with invented people and figures (D-1082).
 *
 * The operations whose answer depends on their input answer as their contracts say, so that a
 * screen that asks the wrong one, or asks for too much at once, shows what the core would give.
 */

import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { batchOf, figuresOf, FollowCore, FOLLOWED } from '../batches/follow-fixtures.ts';
import { done, HOLDER, refused, SPECIES, uuid } from '../batches/fixtures.ts';

type Schemas = components['schemas'];

export const PILAR = HOLDER;
export const TEO = uuid(1, 3);
export const NINA = uuid(1, 4);
export const SARA = uuid(1, 5);
export const IRIS = uuid(1, 6);

/** The people of the organisation, with their roles. */
export const PEOPLE_LIST: readonly Schemas['PersonListItem'][] = [
  { person: PILAR, full_name: 'Pilar Rivas', roles: ['annotator'], status: 'Active', open_load: 1 },
  { person: TEO, full_name: 'Teo Lara', roles: ['annotator'], status: 'Active', open_load: 0 },
  { person: IRIS, full_name: 'Iris Mora', roles: ['annotator'], status: 'Active', open_load: 2 },
  { person: NINA, full_name: 'Nina Vidal', roles: ['expert'], status: 'Active', open_load: 0 },
  {
    person: SARA,
    full_name: 'Sara Soto',
    roles: ['specialist'],
    status: 'Active',
    open_load: 0,
  },
];

export const ASSIGNABLE: readonly Schemas['AssignablePerson'][] = PEOPLE_LIST.map((person) => ({
  person: person.person,
  roles: person.roles,
  open_load: person.open_load,
  specialties: person.person === NINA ? ['mamíferos'] : [],
  access_end: person.person === SARA ? '2025-10-31' : null,
  time_limit: person.person === SARA ? 'P3D' : null,
}));

/** The batch that takes people, and the review batch of the variant V3. */
export const BATCH = batchOf(3).batch;
export const HELD = batchOf(1).batch;
export const REVIEW = batchOf(5).batch;

export function assignmentSummary(
  number: number,
  over: Partial<Schemas['AssignmentSummary']> = {},
): Schemas['AssignmentSummary'] {
  return {
    assignment: uuid(30, number),
    batch: HELD,
    code: batchOf(1).code,
    holder: PILAR,
    kind: 'annotation',
    media_size: 1_932_735_283,
    sequence_count: 4,
    sequences_left: 2,
    state: 'Being worked',
    ...over,
  };
}

export const SUMMARY: Schemas['AnswerSummary'] = {
  answer_count: 3,
  fields: [
    { field: SPECIES, person_match: 0.88, others_match: 0.91, suggestion: 'Keep' },
    { field: uuid(4, 2), person_match: 0.58, others_match: null, suggestion: 'CannotJudgeYet' },
  ],
};

export const ANSWERS: readonly Schemas['AnswerComparison'][] = [1, 2, 3].map((number) => ({
  answer: uuid(31, number),
  sequence_field: uuid(32, number),
  answer_value: number === 1 ? 'oso andino' : 'tapir',
  leading_answer: 'tapir',
  final_value: null,
  differs: number === 1,
}));

// The roles that may hold each kind of batch (D-504, D-511).
const HOLDING_ROLES: Readonly<Record<Schemas['BatchKind'], readonly Schemas['Role'][]>> = {
  Annotation: ['annotator'],
  Review: ['expert', 'specialist'],
};

/** The fake core with everything the dialogs read; a test replaces any answer. */
export class AssignCore extends FollowCore {
  /** Every assignment that is Issued or Being worked, by any person. */
  atWork: readonly Schemas['AssignmentSummary'][] = [
    assignmentSummary(1),
    assignmentSummary(2, { holder: TEO, state: 'Issued' }),
  ];
  /** Whether the record of a confirmation arrives at once, so that its assignments are listed. */
  arrives = true;
  /** The fields already Final for the people of a naming, by its batch. */
  readonly finality = new Map<string, readonly Schemas['FinalityWarning'][]>();

  constructor(batches: readonly Schemas['BatchSummary'][] = FOLLOWED) {
    super(batches);
    this.inner
      .answer(
        '/synchronisation/get_people_listing',
        done({
          coordinators_folder_holders: 2,
          only_active_coordinator: false,
          people: PEOPLE_LIST,
        }),
      )
      .answer('/annotation/list_assignable_people', done(ASSIGNABLE))
      .answer(
        '/annotation/list_batch_needs',
        done(
          batches.map((batch) => ({
            batch: batch.batch,
            answers_needed: 8,
            more_people_allowed: 3 - batch.holders.length,
          })),
        ),
      )
      .answer('/annotation/list_excluded_batches', done([]))
      .answer('/annotation/list_batches_with_open_fields', done([]))
      .answer(
        '/annotation/list_batch_field_needs',
        done([{ sequence_field: uuid(32, 9), agreeing_answers_needed: 2 }]),
      )
      .answer('/annotation/list_refused_people', done([]))
      .answer('/annotation/list_room_warnings', done([]))
      .answer('/annotation/list_finality_warnings', done([]))
      .answer('/annotation/assign_batch', done(null))
      .answer('/annotation/list_issued_assignments', done([]))
      .answer('/annotation/list_open_assignments', done([]))
      .answer('/media/list_media_shortfalls', done([]))
      .answer('/annotation/get_batch_to_distribute', done(figuresOf(batchOf(1))))
      .answer('/annotation/release_batch', done(null))
      .answer('/annotation/get_answer_summary', done(SUMMARY))
      .answer('/annotation/list_person_answers', done(ANSWERS))
      .answer(
        '/annotation/get_last_answer',
        done({ answered_at: '2025-09-28T12:00:00Z', within_notice_days: true }),
      )
      .answer('/annotation/list_waiting_sequences', done([]))
      .answer('/annotation/open_sequence_answers', done(null))
      .answer('/annotation/open_field_answers', done(null))
      .answer('/annotation/reassign_assignment', done(null))
      .answer('/annotation/cancel_assignment', done(null))
      .answer('/annotation/discard_assignment_answers', done(null))
      .answer('/annotation/set_assignment_idle_days', done(null));
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const answered = await super.call(path, input);
    // A test that sets a failure reads that failure.
    if (answered.outcome !== CallOutcome.Done) {
      return answered;
    }
    const own = this.#contract(path, input, answered.answer);
    return own === undefined ? answered : (own as OperationResult<P>);
  }

  #contract(path: OperationPath, input: unknown, answer: unknown): unknown {
    switch (path) {
      case '/annotation/list_open_assignments': {
        const { holder } = input as OperationInput<'/annotation/list_open_assignments'>;
        return done(this.atWork.filter((each) => each.holder === holder));
      }
      // The holders are those of the batch, whatever else a test sets of its figures.
      case '/annotation/get_batch_to_distribute': {
        const { batch } = input as OperationInput<'/annotation/get_batch_to_distribute'>;
        const holders = this.batches.find((each) => each.batch === batch)?.holders ?? [];
        return done({ ...(answer as Schemas['BatchToDistribute']), holders });
      }
      case '/annotation/list_issued_assignments': {
        const { batches } = input as OperationInput<'/annotation/list_issued_assignments'>;
        return done(
          this.atWork.filter((each) => each.state === 'Issued' && batches.includes(each.batch)),
        );
      }
      case '/annotation/list_assignable_people': {
        const { batches } = input as OperationInput<'/annotation/list_assignable_people'>;
        const people = answer as readonly Schemas['AssignablePerson'][];
        // A person must hold a role of every batch of the call, and the call fails only when
        // nobody holds any of them.
        const wanted = batches.map((batch) => HOLDING_ROLES[this.#kindOf(batch)]);
        const holds = (roles: readonly Schemas['Role'][], needed: readonly Schemas['Role'][]) =>
          needed.some((role) => roles.includes(role));
        return people.every((each) => !holds(each.roles, wanted.flat()))
          ? refused(409, 'NobodyCanTakeBatches')
          : done(people.filter((each) => wanted.every((needed) => holds(each.roles, needed))));
      }
      // The waiting sequences are those of an annotation batch's asked fields.
      case '/annotation/list_waiting_sequences': {
        const { batch } = input as OperationInput<'/annotation/list_waiting_sequences'>;
        return this.#kindOf(batch) === 'Review' ? done([]) : undefined;
      }
      case '/annotation/list_finality_warnings': {
        const { naming } = input as OperationInput<'/annotation/list_finality_warnings'>;
        const warnings = this.finality.get(naming.batch);
        return warnings === undefined ? undefined : done(warnings);
      }
      case '/annotation/assign_batch': {
        const { namings } = input as OperationInput<'/annotation/assign_batch'>;
        const issued = namings.flatMap((naming) =>
          naming.people.map((each) =>
            assignmentSummary(this.atWork.length + 1, {
              assignment: uuid(33, Number(each.person.slice(-2))),
              batch: naming.batch,
              holder: each.person,
              state: 'Issued',
              sequences_left: 4,
            }),
          ),
        );
        this.atWork = this.arrives ? [...this.atWork, ...issued] : this.atWork;
        return undefined;
      }
      default:
        return undefined;
    }
  }

  #kindOf(batch: string): Schemas['BatchKind'] {
    return this.batches.find((each) => each.batch === batch)?.kind ?? 'Annotation';
  }
}
