/**
 * The invented fields, people and fake core of the escalation's tests and stories (D-1082).
 */
import type { components } from '../../../shared/api/schema.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { fileOf, MEDIA } from '../annotate-sequence/fixtures.ts';
import {
  COUNT_FIELD,
  doubtfulField,
  EXPERT,
  ReviewCore,
  SECOND,
  SPECIES_FIELD,
  under,
} from '../review-field/fixtures.ts';

type Schemas = components['schemas'];

export const HENRIK = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0021';
export const WANDA = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0022';

export const CANDIDATES: readonly Schemas['EscalationCandidate'][] = [
  { person: HENRIK, display_name: 'Henrik', role: 'expert' },
  { person: WANDA, display_name: 'Wanda', role: 'specialist' },
];

export const SPECIES_ID = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0001';
export const COUNT_ID = '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6c0002';

// A sequence with two doubtful fields, so the dialog offers to escalate both (UC-19 V2).
export const TWO_FIELDS: Schemas['SequenceUnderReview'] = {
  ...under(1, 12, doubtfulField(SPECIES_ID, SPECIES_FIELD)),
  fields: [doubtfulField(SPECIES_ID, SPECIES_FIELD), doubtfulField(COUNT_ID, COUNT_FIELD)],
};

// A field that reached her by name has no batch.
export const ESCALATED_TO_HER: Schemas['SequenceUnderReview'] = {
  ...under(1, 1, doubtfulField(SPECIES_ID, SPECIES_FIELD)),
  batch: null,
  position: { position: 1, total: 2 },
};

export const HISTORY: readonly Schemas['EscalationRecord'][] = [
  {
    assigned_by: 'Henrik',
    holder: 'Greta',
    escalated_at: '2025-10-02T15:00:00Z',
    doubt: { reason: null, text: 'La cola está tapada.' },
  },
];

const OUTCOME: Schemas['EscalationOutcome'] = {
  assignment: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0031',
  holder: 'Henrik',
  escalated: [{ field: SPECIES_ID, waits_for: 'NamedPerson' }],
  escalated_count: 1,
  refused: [],
};

export const SIGNED_IN: Schemas['SignedInPerson'] = {
  person: EXPERT,
  organisation: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0041',
  organisation_name: 'La organización',
  display_name: 'Greta',
  roles: ['expert'],
  this_computer: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0042',
};

interface Refusal {
  readonly person: string;
  readonly field: string;
  readonly reason: Schemas['RefusalReason'];
}

type Answers = Partial<{
  [P in OperationPath]: OperationResult<P>;
}>;

export function done<T>(answer: T): { readonly outcome: 'done'; readonly answer: T } {
  return { outcome: CallOutcome.Done, answer };
}

export function refused<P extends OperationPath = '/annotation/escalate_fields'>(
  status: 403 | 409 | 500 | 503 | 507,
  exception = 'FieldNoLongerHeld',
): OperationResult<P> {
  return {
    outcome: CallOutcome.Refused,
    refusal: { status, body: { exception, message: 'refused' } },
  } as unknown as OperationResult<P>;
}

/**
 * The review's fake core, which also answers the calls of an escalation.
 *
 * As the core does, it lists only a candidate who can take every field asked about.
 */
export class EscalationCore extends ReviewCore {
  /** The inputs of the escalation's calls, oldest first. */
  readonly sent: { readonly path: OperationPath; readonly input: unknown }[] = [];
  readonly #refusals: Refusal[] = [];
  readonly #histories = new Map<string, readonly Schemas['EscalationRecord'][]>();
  readonly #stalled: ((path: OperationPath, input: unknown) => boolean)[] = [];
  readonly #answers: Answers = {
    '/synchronisation/get_signed_in_person': done(SIGNED_IN),
    '/annotation/escalate_fields': done(undefined),
    '/annotation/get_escalation_outcome': done(OUTCOME),
    '/annotation/get_field_holding': done({ holder: 'Henrik', reason: 'Replaced' }),
    '/annotation/give_back_field': done(undefined),
    '/annotation/list_review_assignments': done([
      {
        assignment: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0032',
        assigned_by: 'Henrik',
        batch: null,
        field: COUNT_ID,
        time_limit: '2025-12-24',
      },
      {
        assignment: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f6a0002',
        assigned_by: 'Greta',
        batch: null,
        field: SPECIES_ID,
        time_limit: '2025-11-30',
      },
    ]),
  };

  constructor(fields: readonly Schemas['SequenceUnderReview'][] = [TWO_FIELDS, SECOND]) {
    super(fields);
    for (const view of MEDIA.slice(0, 3)) {
      this.file(view.medium, done(fileOf(view, 'AAEC')));
    }
  }

  /** Sets what an operation answers from now on. */
  reply<P extends OperationPath>(path: P, result: OperationResult<P>): this {
    (this.#answers as Record<string, unknown>)[path] = result;
    return this;
  }

  /** Makes a person unable to receive a field. */
  refusing(person: string, field: string, reason: Refusal['reason']): this {
    this.#refusals.push({ person, field, reason });
    return this;
  }

  /** Gives a field its earlier escalations. */
  escalatedBy(field: string, history: readonly Schemas['EscalationRecord'][]): this {
    this.#histories.set(field, history);
    return this;
  }

  /** Leaves the matching calls of one operation without an answer from now on. */
  stall<P extends OperationPath>(path: P, when: (input: OperationInput<P>) => boolean): this {
    this.#stalled.push((called, input) => called === path && when(input as OperationInput<P>));
    return this;
  }

  /** The inputs of the calls of one operation. */
  inputs(path: OperationPath): unknown[] {
    return this.sent.filter((call) => call.path === path).map((call) => call.input);
  }

  override call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    this.sent.push({ path, input });
    if (this.#stalled.some((stalls) => stalls(path, input))) {
      return new Promise(() => undefined);
    }
    const mine: OperationResult<P> | undefined =
      this.#answers[path] ?? (this.#read(path, input) as OperationResult<P> | undefined);
    return mine === undefined ? super.call(path, input) : Promise.resolve(mine);
  }

  // The three reads whose answer depends on what is asked.
  #read(path: OperationPath, input: unknown): unknown {
    const asked = input as {
      readonly fields_of_a_sequence?: readonly string[];
      readonly field_of_a_sequence?: string;
      readonly holder?: string;
    };
    const among = this.#refusals.filter((one) => asked.fields_of_a_sequence?.includes(one.field));
    switch (path) {
      case '/annotation/list_escalation_candidates':
        return done(CANDIDATES.filter((who) => !among.some((one) => one.person === who.person)));
      case '/annotation/list_refused_fields':
        return done(
          among
            .filter((one) => one.person === asked.holder)
            .map(({ field, reason }) => ({ field, reason })),
        );
      case '/annotation/list_escalation_history':
        return done([...(this.#histories.get(asked.field_of_a_sequence ?? '') ?? [])]);
      default:
        return undefined;
    }
  }
}
