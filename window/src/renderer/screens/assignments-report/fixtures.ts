/**
 * The fake core of «Seguimiento del trabajo», with invented people and batch codes (D-1082). It
 * filters the assignments as the core does, so a filter that the screen forgets to send shows.
 */

import type { OperationInput, OperationPath, OperationResult } from '../../api/local-api.ts';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { batchOf } from '../batches/follow-fixtures.ts';
import { COORDINATOR, done, uuid } from '../batches/fixtures.ts';

type Schemas = components['schemas'];

export const TODAY = new Date(2025, 9, 28, 9, 0);
export const ALBA = uuid(60, 1);
export const HUGO = uuid(60, 2);
export const SARA = uuid(60, 3);
export const IRENE = uuid(60, 4);
export const NOA = uuid(60, 5);
export const IKER = uuid(60, 6);
export const CELIA = 'Celia Mora';

const NAMES: Readonly<Record<string, readonly [string, Schemas['Role'][]]>> = {
  [COORDINATOR]: [CELIA, ['coordinator']],
  [ALBA]: ['Alba Ríos', ['annotator']],
  [HUGO]: ['Hugo Paz', ['annotator']],
  [SARA]: ['Sara Lim', ['specialist']],
  [IRENE]: ['Irene Soto', ['annotator', 'expert']],
  [NOA]: ['Noa Vidal', ['coordinator', 'annotator']],
  [IKER]: ['Iker Luna', ['annotator']],
};

export const PERSON: SignedInPerson = {
  person: COORDINATOR,
  organisation: uuid(1, 9),
  organisationName: 'la organización',
  displayName: CELIA,
  roles: ['coordinator'],
  thisComputer: 'computer-1',
};

const summaryOf = (number: number, code: string, holders: string[]): Schemas['BatchSummary'] =>
  batchOf(number, { code, holders });

/** The batches of the report, by the number of their identifier. */
export const BATCH_A = summaryOf(71, 'RIO26-0518-3c9e', [ALBA]);
export const BATCH_B = summaryOf(72, 'RIO26-0625-a71f', [HUGO]);
export const BATCH_C = summaryOf(73, 'RIO25-0915-77e0', [IKER]);

/**
 * Builds one row of the report.
 *
 * @param number - Tells its identifier apart.
 * @param over - What differs from Alba's row.
 * @returns The row.
 */
export function rowOf(
  number: number,
  over: Partial<Schemas['AssignmentRow']> = {},
): Schemas['AssignmentRow'] {
  return {
    assignment: uuid(61, number),
    holder: ALBA,
    batch_id: BATCH_A.batch,
    batch: BATCH_A.code,
    person: 'Alba Ríos',
    kind: 'annotation',
    state: 'Being worked',
    progress: { answered: 31, total: 88 },
    issued_by: 'Alba Ríos',
    issued_on: '2025-10-03',
    last_answer_on: '2025-10-20',
    past_notice: false,
    time_left: null,
    escalated_from: null,
    ...over,
  };
}

export const ALBA_ROW = rowOf(1);
export const HUGO_ROW = rowOf(2, {
  holder: HUGO,
  person: 'Hugo Paz',
  batch_id: BATCH_B.batch,
  batch: BATCH_B.code,
  progress: { answered: 18, total: 40 },
  issued_by: CELIA,
  issued_on: '2025-10-02',
  last_answer_on: '2025-10-06',
  past_notice: true,
});
export const SARA_ROW = rowOf(3, {
  holder: SARA,
  person: 'Sara Lim',
  kind: 'review',
  batch_id: uuid(20, 74),
  batch: 'RIO25-0930-4e1b',
  progress: { answered: 5, total: 24 },
  issued_by: CELIA,
  time_left: 'P4D',
});
/** An escalation with the review batch that its fields left (UC-42 main.2, D-174). */
export const ESCALATION_ROW = rowOf(4, {
  holder: SARA,
  person: 'Sara Lim',
  kind: 'escalation',
  batch_id: uuid(20, 75),
  batch: 'RIO26-0410-9d2b',
  escalated_from: 'RIO26-0410-9d2b',
  progress: { answered: 1, total: 2 },
  issued_by: 'Irene Soto',
  issued_on: '2025-10-27',
  last_answer_on: '2025-10-28',
});
/** An escalation for whose fields this computer holds no review batch. */
export const LOOSE_ESCALATION_ROW: Schemas['AssignmentRow'] = {
  ...ESCALATION_ROW,
  batch_id: null,
  batch: '',
  escalated_from: null,
};
export const IKER_ROW = rowOf(5, {
  holder: IKER,
  person: 'Iker Luna',
  batch_id: BATCH_C.batch,
  batch: BATCH_C.code,
  state: 'Complete',
  progress: { answered: 28, total: 28 },
  issued_by: CELIA,
  issued_on: '2025-09-05',
  last_answer_on: '2025-09-30',
});

export const HISTORY_A: Schemas['BatchHistory'] = {
  batch: BATCH_A.code,
  hand_backs: [
    {
      person: 'Noa Vidal',
      handed_back_on: '2025-10-01',
      reason: 'too hard',
      note: 'me cuesta distinguir las especies de noche',
    },
  ],
  people_replaced: [],
  escalations: [],
};

/** The fake core of the report. */
export class ReportCore extends FakeLocalApi {
  rows: readonly Schemas['AssignmentRow'][] = [
    ALBA_ROW,
    HUGO_ROW,
    SARA_ROW,
    ESCALATION_ROW,
    IKER_ROW,
  ];
  histories: readonly Schemas['BatchHistory'][] = [HISTORY_A];
  /** The day each row reached its state, which only the core knows, as `YYYY-MM-DD`. */
  readonly reached = new Map<string, string>();

  constructor() {
    super();
    this.answer(
      '/synchronisation/get_people_listing',
      done({
        coordinators_folder_holders: 2,
        only_active_coordinator: false,
        people: Object.entries(NAMES).map(([person, [full_name, roles]]) => ({
          person,
          full_name,
          roles,
          specialist_access_end: null,
          status: 'active',
          has_key: true,
        })),
      }),
    );
  }

  // Whether the core would list the row under the filter.
  private fits(row: Schemas['AssignmentRow'], filter: Schemas['AssignmentFilter']): boolean {
    const day = this.reached.get(row.assignment) ?? row.issued_on;
    return (
      (filter.batch === null || row.batch_id === filter.batch) &&
      (filter.person === null || row.holder === filter.person) &&
      (filter.state === null || row.state === filter.state) &&
      (filter.period === null || (day >= filter.period.start && day <= filter.period.end))
    );
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/annotation/list_assignments') {
      const { filter } = input as OperationInput<'/annotation/list_assignments'>;
      const found = this.rows.filter((row) => this.fits(row, filter));
      void super.call(path, input);
      return Promise.resolve(done<P>(found));
    }
    if (path === '/annotation/list_batch_histories') {
      const { filter } = input as OperationInput<'/annotation/list_batch_histories'>;
      // The core lists the batches that fit the batch, person and state, whatever the period.
      const every = filter.batch === null && filter.person === null && filter.state === null;
      const codes = new Set(
        this.rows.filter((row) => this.fits(row, { ...filter, period: null })).map((r) => r.batch),
      );
      void super.call(path, input);
      return Promise.resolve(
        done<P>(this.histories.filter((each) => every || codes.has(each.batch))),
      );
    }
    return super.call(path, input);
  }
}
