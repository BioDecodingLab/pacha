/**
 * Invented exchanges for the tests and the stories, after the scenarios of UC-10 with invented
 * names (D-1082), and a fake core that moves from one exchange to the next when the window asks
 * for a synchronisation.
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { personId } from '../../api/current-person.tsx';
import type { Role } from '../../api/sign-in.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { ShellList } from '../../../shared/api/shell-lists.ts';
import type {
  ExchangeReport,
  ExchangeStatus,
  FirstSynchronisationPlan,
  SynchronisationScope,
} from './sync-view.ts';

/** The person of every fixture. */
export const MEMBER = personId('0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182');

/**
 * The key of the computer in the plan of a first exchange. It is invented and opens no computer,
 * since the repository holds no real data (C32 of D-1070, D-1107). The generic rule of the
 * secret scanner reads a run of hex digits beside the word «key» as a secret, so the marker on
 * the line below names that one finding for the scanner and for the next reviewer (C22 of
 * D-1066).
 */
export const COMPUTER_KEY = '56bf1927a0c4e3d1'; // gitleaks:allow, invented, opens no computer

/** The roles of a person whom the outbox summary admits: an annotator. */
export const ANNOTATOR_ROLES: readonly Role[] = ['annotator'];

/** The roles of a person whom the outbox summary refuses: a coordinator (D-190). */
export const COORDINATOR_ROLES: readonly Role[] = ['coordinator'];

const PHOTO = '00000000-0000-4000-8000-0000000000a1';
const SEQUENCE = '00000000-0000-4000-8000-0000000000b1';
const FIELD = '00000000-0000-4000-8000-0000000000c1';

/**
 * The present of the tests and the stories: noon of the day of `LAST_SUCCESS`, so every success
 * of the fixtures happened today. A test that needs another day gives its own present.
 */
export const NOW = new Date(2026, 10, 16, 12, 0);

/** When the last exchange of most fixtures succeeded: 10:42 in the person's time (UC-10 main). */
export const LAST_SUCCESS = new Date(2026, 10, 16, 10, 42);

/** When the last exchange of the offline fixtures succeeded: 8:12 (UC-10 E1). */
export const EARLIER_SUCCESS = new Date(2026, 10, 16, 8, 12);

/** When the last exchange of the full-store fixtures succeeded: 10:35:22 (UC-10 E3). */
export const BEFORE_FULL = new Date(2026, 10, 16, 10, 35, 22);

/**
 * What the core says at one moment: each query's answer, or none for the 404 that means that
 * nothing happened yet.
 */
export interface Scenario {
  /** How the last exchange ended, or undefined while no exchange has ended. */
  readonly status: ExchangeStatus | undefined;
  /** When the last exchange that succeeded ended. */
  readonly last: Date | undefined;
  /** The time offline, or undefined for a person whom the outbox summary does not admit. */
  readonly offline: string | undefined;
  /** The report of the last completed exchange. */
  readonly report: ExchangeReport | undefined;
  /** The plan of a first exchange. */
  readonly plan: FirstSynchronisationPlan | undefined;
}

/**
 * Makes a report: three records up, forty-one down and two fields at Final, as the Figma's
 * frame 51:2790 draws, unless the case changes a field.
 *
 * @param fields - The fields that the case sets.
 * @returns The report as the core gives it.
 */
export function aReport(fields: Partial<ExchangeReport> = {}): ExchangeReport {
  const final = {
    sequence: SEQUENCE,
    observation_field: FIELD,
    state: 'Final',
    final_value: null,
    still_needed: null,
  } as const;
  return {
    synchronised_at: LAST_SUCCESS.toISOString(),
    records_sent: 3,
    records_received: 41,
    media_sent: 0,
    media_received: 12,
    fields_changed: [final, { ...final, sequence: '00000000-0000-4000-8000-0000000000b2' }],
    media_waiting: [],
    records_not_counted: 0,
    media_not_fitted: [],
    files_missing: [],
    ...fields,
  };
}

/**
 * Makes a status.
 *
 * @param outcome - How the last exchange ended.
 * @param waiting - The records in the outbox.
 * @returns The status as the core gives it.
 */
export function aStatus(outcome: ExchangeStatus['outcome'], waiting: number): ExchangeStatus {
  return { outcome, last_exchange_succeeded_at: null, records_waiting: waiting };
}

const BASE: Scenario = {
  status: aStatus('Succeeded', 0),
  last: LAST_SUCCESS,
  offline: 'PT0S',
  report: aReport(),
  plan: undefined,
};

/** The main flow of UC-10: a success at 10:42, three records up, forty-one down, nothing waits. */
export const SYNCHRONISED: Scenario = { ...BASE, status: aStatus('Succeeded', 0) };

/** A success with four records in the outbox, as the pill «Por enviar: 4» draws. */
export const WAITING: Scenario = { ...BASE, status: aStatus('Succeeded', 4) };

/** UC-10 V3: the records went up and 2 412 photos wait for a better connection. */
export const PHOTOS_WAITING: Scenario = {
  ...BASE,
  report: aReport({
    media_waiting: Array.from({ length: 2412 }, () => PHOTO),
    media_received: 0,
    records_received: 0,
    fields_changed: [],
  }),
};

/** UC-10 V1: a success that sent nothing and received nothing. */
export const NOTHING_NEW: Scenario = {
  ...BASE,
  report: aReport({ records_sent: 0, records_received: 0, media_received: 0, fields_changed: [] }),
};

/** A success that reopened one field and sent one photo: the singular forms and a second state. */
export const MIXED: Scenario = {
  ...BASE,
  report: aReport({
    records_sent: 1,
    records_received: 1,
    media_sent: 1,
    media_received: 1,
    fields_changed: [
      {
        sequence: SEQUENCE,
        observation_field: FIELD,
        state: 'Final',
        final_value: null,
        still_needed: null,
      },
      {
        sequence: SEQUENCE,
        observation_field: '00000000-0000-4000-8000-0000000000c2',
        state: 'Open',
        final_value: null,
        still_needed: null,
      },
    ],
  }),
};

/** UC-10 V2: a computer that never synchronised, with the plan of its first exchange. */
export const NEVER: Scenario = {
  status: undefined,
  last: undefined,
  offline: 'PT0S',
  report: undefined,
  plan: {
    computer_key: COMPUTER_KEY,
    volume_to_receive: { amount: 1.2, unit: 'Gigabyte' },
    time_to_receive: 'PT3M',
  },
};

/** UC-10 V2 when the core cannot read the sizes in the store. */
export const NEVER_UNPLANNED: Scenario = { ...NEVER, plan: undefined };

/** UC-10 E1: the store cannot be reached; the last success was at 8:12 and 23 answers wait. */
export const OFFLINE: Scenario = {
  ...BASE,
  status: aStatus('NotConnected', 23),
  last: EARLIER_SUCCESS,
  offline: 'PT4H',
};

/** UC-10 E1 for a coordinator, whom the outbox summary does not admit, so no time offline. */
export const OFFLINE_COORDINATOR: Scenario = { ...OFFLINE, offline: undefined };

/** UC-10 E1 after an hour, as the Figma's pill «Sin conexión · 1 h · 2 por enviar» draws. */
export const OFFLINE_AN_HOUR: Scenario = {
  ...OFFLINE,
  status: aStatus('NotConnected', 2),
  last: new Date(2026, 10, 16, 9, 40),
  offline: 'PT1H5M',
};

/** UC-10 E3: the store is full; the last success was at 10:35:22 and four records wait. */
export const FULL: Scenario = {
  ...BASE,
  status: aStatus('StoreFull', 4),
  last: BEFORE_FULL,
};

/** UC-10 E3 for a computer with nothing in its outbox. */
export const FULL_NOTHING_WAITING: Scenario = { ...FULL, status: aStatus('StoreFull', 0) };

/** UC-10 E3: the store refuses this computer. */
export const REFUSED: Scenario = { ...FULL, status: aStatus('StoreRefused', 4) };

/** UC-10 E2: the last exchange stopped halfway. */
export const STOPPED: Scenario = { ...BASE, status: aStatus('StoppedHalfway', 3) };

/** UC-10 E12: the core asks for a new key. */
export const NEW_KEY: Scenario = { ...BASE, status: aStatus('NewKeyNeeded', 3) };

const UNKNOWN_IDENTIFIER = {
  outcome: CallOutcome.Refused,
  refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
} as const;

/** What the fake core does with a request. */
export interface RequestStep {
  /** The scenario that the core moves to once the request ends. */
  readonly then: Scenario;
  /** How the request ends. */
  readonly result: OperationResult<'/synchronisation/synchronise'>;
}

/** A request that works and moves the core to the scenario. */
export function succeedsInto(then: Scenario): RequestStep {
  return { then, result: { outcome: CallOutcome.Done, answer: undefined } };
}

/** A request that the core refuses with the status of the contract and leaves the core as it is. */
export function refusedWith(
  then: Scenario,
  refusal: Extract<
    OperationResult<'/synchronisation/synchronise'>,
    { outcome: typeof CallOutcome.Refused }
  >['refusal'],
): RequestStep {
  return { then, result: { outcome: CallOutcome.Refused, refusal } };
}

/**
 * A fake core that answers the five queries from a scenario and moves to the next scenario when
 * the window asks for a synchronisation. A test holds the request open with `hold` to see the
 * dialog while the exchange runs.
 */
export class ExchangeCore implements LocalApi {
  readonly #fake = new FakeLocalApi();
  #step: RequestStep | undefined;
  #silent = false;
  #release: (() => void) | undefined;
  #held: Promise<void> | undefined;

  /**
   * Makes the core.
   *
   * @param scenario - What the core says first.
   * @param step - What a request does, or undefined for a core that answers no request.
   * @param holds - Whether a request waits for `release` before it ends.
   */
  constructor(scenario: Scenario, step?: RequestStep, holds = false) {
    this.#step = step;
    this.moveTo(scenario);
    if (holds) {
      this.holdRequests();
    }
  }

  /** Makes the next requests wait for `release`, even after an earlier request ended. */
  holdRequests(): void {
    this.#held = new Promise((resolve) => {
      this.#release = resolve;
    });
  }

  /** The calls received so far, oldest first. */
  get calls(): FakeLocalApi['calls'] {
    return this.#fake.calls;
  }

  /**
   * Changes what the next requests do, as when the store fills or empties between two requests.
   *
   * @param step - What a request does from now on.
   */
  answerRequestsWith(step: RequestStep): void {
    this.#step = step;
  }

  /** Makes the core answer nothing from now on, as when it stops while the window stays open. */
  fallSilent(): void {
    this.#silent = true;
  }

  /**
   * Makes the core refuse the read of the status from now on, as when the person's role lapses or
   * the core fails; only a 404 means that no exchange has ended.
   *
   * @param refusal - The status and the body that the contract gives the refusal.
   */
  refuseStatusWith(
    refusal: Extract<
      OperationResult<'/synchronisation/get_exchange_status'>,
      { outcome: typeof CallOutcome.Refused }
    >['refusal'],
  ): void {
    this.#fake.answer('/synchronisation/get_exchange_status', {
      outcome: CallOutcome.Refused,
      refusal,
    });
  }

  /** Lets a held request end. */
  release(): void {
    this.#release?.();
  }

  /**
   * Makes the core say what the scenario says from now on, as when time passes and an exchange
   * ends by itself.
   *
   * @param scenario - What the core says from now on.
   */
  moveTo(scenario: Scenario): void {
    const done = CallOutcome.Done;
    this.#fake
      .answer(
        '/synchronisation/get_exchange_status',
        scenario.status === undefined
          ? UNKNOWN_IDENTIFIER
          : { outcome: done, answer: scenario.status },
      )
      .answer(
        '/synchronisation/get_last_synchronisation',
        scenario.last === undefined
          ? UNKNOWN_IDENTIFIER
          : {
              outcome: done,
              answer: {
                last_synchronised_at: scenario.last.toISOString(),
                figures_may_be_out_of_date: scenario.status?.outcome !== 'Succeeded',
              },
            },
      )
      .answer(
        '/synchronisation/get_outbox_summary',
        scenario.offline === undefined
          ? {
              outcome: CallOutcome.Refused,
              refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
            }
          : {
              outcome: done,
              answer: {
                answers_waiting: scenario.status?.records_waiting ?? 0,
                offline_for: scenario.offline,
                reminder_due: false,
              },
            },
      )
      .answer(
        '/synchronisation/get_exchange_report',
        scenario.report === undefined
          ? UNKNOWN_IDENTIFIER
          : { outcome: done, answer: scenario.report },
      )
      .answer(
        '/synchronisation/get_first_synchronisation_plan',
        scenario.plan === undefined ? UNKNOWN_IDENTIFIER : { outcome: done, answer: scenario.plan },
      );
  }

  /** The scopes of the requests received, oldest first. */
  get requestedScopes(): readonly SynchronisationScope[] {
    return this.#fake.calls
      .filter(({ path }) => path === '/synchronisation/synchronise')
      .map(({ input }) => (input as { scope: SynchronisationScope }).scope);
  }

  async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (this.#silent) {
      return { outcome: CallOutcome.CoreUnavailable };
    }
    if (path !== '/synchronisation/synchronise') {
      return this.#fake.call(path, input);
    }
    await this.#fake.call(path, input);
    await this.#held;
    if (this.#step === undefined) {
      return { outcome: CallOutcome.CoreUnavailable };
    }
    this.moveTo(this.#step.then);
    return this.#step.result as OperationResult<P>;
  }

  onListChanged(listener: (list: ShellList) => void): () => void {
    return this.#fake.onListChanged(listener);
  }

  /** Announces a changed list, as the core's socket does. */
  announce(list: ShellList): void {
    this.#fake.announce(list);
  }
}
