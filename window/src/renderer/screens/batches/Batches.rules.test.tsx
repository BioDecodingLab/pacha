/**
 * The rules of UC-06 on the screen that the flows of `Batches.test.tsx` do not reach: the lock's
 * timing, the choices of the sentence, the changes of the proposal, the failed reads and the
 * page of the created batches.
 */

import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { Batches, type BatchesProps } from './Batches.tsx';
import {
  BATCHES,
  BEHAVIOUR,
  COORDINATOR,
  COUNT,
  CREATED,
  DRAFT,
  HELD,
  HOLDER,
  must,
  partitionApi,
  PROPOSAL,
  refused,
  SPECIES,
  STATION_3,
  STATION_4,
  uuid,
} from './fixtures.ts';
import { REVIEW_PROPOSAL } from './follow-fixtures.ts';
import { hourOf } from './locks.ts';
import { NO_FILTERS, type PartitionDraft } from './partition-view.ts';
import { type LockTiming, LOCK_TIMING } from './use-partition.ts';
import { REVIEW } from './review-texts.ts';
import { ENTERING, LEFT_OUT_LABELS } from './texts.ts';

type Schemas = components['schemas'];

// jsdom lacks the pointer and scroll methods that the Radix select calls.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
beforeAll(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
afterAll(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
});

const QUIET: LockTiming = { heartbeatMs: 600_000, clock: () => 0 };
const MINUTE = 60_000;
// The application's heartbeat (D-535). A test that waits for a heartbeat uses fake timers and moves
// the time on with `pass`, because a real heartbeat of 20 ms brings updates faster than a loaded
// machine renders them, and the opening then never ends (rule 12 of docs/testing.md).
const BEAT = 5000;

const done = <T,>(answer: T) => ({ outcome: CallOutcome.Done, answer }) as const;

type Script = (path: OperationPath, input: unknown) => unknown;

// The fake core of the partition, where a test may answer a call by what it asks. The calls are
// recorded in `inner`.
class Scripted extends FakeLocalApi {
  readonly inner = partitionApi();
  readonly #script: Script;

  constructor(script: Script = () => undefined) {
    super();
    this.#script = script;
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const answer = this.inner.call(path, input);
    const scripted = (await this.#script(path, input)) as OperationResult<P> | undefined;
    return scripted ?? (await answer);
  }
}

// A wait that the test ends.
function gate(): { readonly passed: Promise<void>; readonly open: () => void } {
  let open: () => void = () => undefined;
  const passed = new Promise<void>((resolve) => {
    open = resolve;
  });
  return { passed, open };
}

async function partition(
  api: FakeLocalApi,
  draft: Partial<PartitionDraft> = {},
  props: Partial<BatchesProps> = {},
): Promise<void> {
  await renderWithAnswers(() => {
    render(
      <LocalApiProvider api={api}>
        <Batches
          coordinator={COORDINATOR}
          timing={QUIET}
          page="partition"
          draft={{ ...DRAFT, ...draft }}
          {...props}
        />
      </LocalApiProvider>,
    );
  });
}

const inputsOf = <T,>(api: Scripted, path: OperationPath): T[] =>
  api.inner.calls.filter((call) => call.path === path).map((call) => call.input as T);

const lockIds = (api: Scripted): string[] =>
  inputsOf<{ lock: string }>(api, '/annotation/lock_partition').map((input) => input.lock);

const requests = (api: Scripted): Schemas['PartitionRequest'][] =>
  inputsOf<{ request: Schemas['PartitionRequest'] }>(api, '/annotation/get_partition_proposal').map(
    (input) => input.request,
  );

const accepted = (api: Scripted) =>
  inputsOf<{ batches: Schemas['ProposedBatch'][] }>(api, '/annotation/accept_partition');

const proposal = () => screen.findByRole('table', { name: /Propuesta/ });
const click = (name: string | RegExp, role = 'button') =>
  userEvent.click(screen.getByRole(role, { name }));
// Moves the virtual time on, so that the heartbeats of a span run and no test sleeps.
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
// The core sends new objects with every reply, which the fake copies here.
const copies = () => done(structuredClone(PROPOSAL));

const stationLock = (station: string): Schemas['LockConflict'] => {
  const level: Schemas['PartitionScope'] = {
    kind: 'Annotation',
    level: 'Stations',
    survey: null,
    stations: [station],
    deployments: [],
    prioritised_set: null,
    batches: [],
  };
  return {
    holder: HOLDER,
    since: '2026-11-02T15:00:00Z',
    asked_fields: [],
    asked_for: level,
    shared_levels: [level],
  };
};

describe('the timing of the lock (D-535, D-904)', () => {
  it('marks it every 5 seconds', () => {
    expect(LOCK_TIMING.heartbeatMs).toBe(5000);
  });

  it('reads the locks of the others again while the request is open', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const api = new Scripted();
    await partition(api, {}, { timing: { heartbeatMs: BEAT, clock: () => 0 } });
    // The first answers that this file reads: they show at once, or the opening ended too early.
    screen.getByRole('table', { name: /Propuesta/ });

    await pass(4 * BEAT);

    expect(inputsOf(api, '/annotation/list_scope_locks').length).toBeGreaterThan(3);
  });

  it('sends no mark while the acceptance is under way', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const held = gate();
    const api = new Scripted((path) =>
      path === '/annotation/accept_partition' ? held.passed : undefined,
    );
    await partition(api, {}, { timing: { heartbeatMs: BEAT, clock: () => 0 } });
    await proposal();
    await click('Aceptar la partición');
    const marks = lockIds(api).length;

    await pass(4 * BEAT);

    expect(lockIds(api)).toHaveLength(marks);
    held.open();
  });

  it('takes a new lock for the next request after an acceptance', async () => {
    const api = new Scripted();
    await partition(api);
    await proposal();
    await click('Aceptar la partición');
    await userEvent.click(await screen.findByRole('button', { name: 'Partir otras secuencias' }));
    await userEvent.click(await screen.findByRole('checkbox', { name: /Especie/ }));
    await proposal();

    expect(new Set(lockIds(api)).size).toBe(2);
  });

  it.each([
    ['nobody touched the level', PROPOSAL, /pero nadie tocó.*No cambió nada\.$/],
    [
      'fewer sequences enter',
      { ...PROPOSAL, sequences_entering: 112, batches: BATCHES.slice(1) },
      /la propuesta cambió.*antes 152 secuencias en 4 lotes, ahora 112 secuencias en 3 lotes\./,
    ],
    [
      'other sequences enter',
      {
        ...PROPOSAL,
        batches: [{ ...must(BATCHES[0]), sequences: [uuid(99, 1)] }, ...BATCHES.slice(1)],
      },
      /Cambiaron las secuencias o los campos de algún lote\./,
    ],
  ])('after the computer slept, takes a new lock and says that %s', async (_, again, words) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let now = 0;
    let proposals = 0;
    const api = new Scripted((path) =>
      path === '/annotation/get_partition_proposal' && ++proposals > 1 ? done(again) : undefined,
    );
    await partition(api, {}, { timing: { heartbeatMs: BEAT, clock: () => now } });
    await proposal();
    const first = lockIds(api)[0];

    now = 11 * MINUTE;
    await pass(BEAT);

    expect(screen.getByRole('alert')).toHaveTextContent(words);
    expect(lockIds(api).at(-1)).not.toBe(first);
    expect(screen.queryByText(/Tus cambios/)).not.toBeInTheDocument();
    expect(accepted(api)).toHaveLength(0);
  });

  it('proposes again rather than accept under a lapsed lock, and says her changes are lost', async () => {
    let now = 0;
    const api = new Scripted();
    await partition(api, {}, { timing: { heartbeatMs: 600_000, clock: () => now } });
    await proposal();
    await click('Lote 1 a ciegas', 'switch');

    now = 10 * MINUTE;
    await click('Aceptar la partición');

    expect(await screen.findByText(/Tus cambios a la propuesta se perdieron/)).toBeInTheDocument();
    expect(accepted(api)).toHaveLength(0);
    expect(new Set(lockIds(api)).size).toBe(2);
    expect(screen.getByRole('switch', { name: 'Lote 1 a ciegas' })).not.toBeChecked();
  });

  it('words a lock that the core refuses to give', async () => {
    await partition(partitionApi().answer('/annotation/lock_partition', refused(503)));

    expect(await screen.findByRole('alert')).toHaveTextContent(/no pudo escribir en el almacén/);
  });
});

describe('a level that another coordinator holds (UC-06 E3)', () => {
  const lockedOut = () =>
    new Scripted((path) => {
      if (path === '/annotation/get_lock_conflict') {
        return done(stationLock(STATION_4));
      }
      return path === '/annotation/lock_partition'
        ? refused(409, 'LevelLockedByAnotherCoordinator')
        : undefined;
    });

  it('offers to ask only the deployments that nobody holds', async () => {
    const api = lockedOut();
    await partition(api);

    await userEvent.click(await screen.findByRole('button', { name: 'Pedir solo RIV03-D1' }));

    await waitFor(() => {
      expect(
        inputsOf<{ scope: Schemas['PartitionScope'] }>(api, '/annotation/lock_partition').at(-1)
          ?.scope,
      ).toMatchObject({ level: 'Deployments', deployments: [uuid(8, 3)] });
    });
  });

  it('offers no narrower level once the locks of others cover the rest', async () => {
    const api = new Scripted((path) => {
      if (path === '/annotation/list_scope_locks') {
        return done([stationLock(STATION_3), stationLock(STATION_4)]);
      }
      if (path === '/annotation/get_lock_conflict') {
        return done(stationLock(STATION_4));
      }
      return path === '/annotation/lock_partition'
        ? refused(409, 'LevelLockedByAnotherCoordinator')
        : undefined;
    });
    await partition(api);

    await screen.findByRole('button', { name: 'Esperar' });

    await waitFor(() => {
      expect(screen.queryByRole('button', { name: /Pedir solo/ })).not.toBeInTheDocument();
    });
  });

  it('offers no narrower level for a prioritised set', async () => {
    const api = lockedOut();
    api.inner.answer(
      '/annotation/get_latest_prioritised_set',
      done({
        set: uuid(11, 1),
        count: 500,
        released_by: 'Iris',
        released_on: '2026-10-01',
      } as never),
    );
    await partition(api, { choice: 'PrioritisedSet', set: uuid(11, 1) });

    expect(await screen.findByRole('button', { name: 'Esperar' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Pedir solo/ })).not.toBeInTheDocument();
  });

  it('marks only the locked station and its deployment in the menus', async () => {
    const api = new Scripted((path) =>
      path === '/annotation/list_scope_locks' ? done([stationLock(STATION_4)]) : undefined,
    );
    await partition(api);
    await proposal();
    await click(/^Alcance/);

    expect(
      await screen.findByRole('checkbox', { name: /RIV04 ?reservada por Pilar Rivas/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'RIV03' })).toBeInTheDocument();
    await click('Despliegues', 'radio');
    expect(
      screen.getByRole('checkbox', { name: /RIV04-D1 ?reservada por Pilar Rivas/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'RIV05-D1' })).toBeInTheDocument();
  });
});

describe('what the sentence sends', () => {
  it('asks the deployments she chooses, without the field she unticks', async () => {
    const api = new Scripted();
    await partition(api);
    await proposal();

    await click(/Comportamiento/, 'checkbox');
    await click(/^Alcance/);
    await click('Despliegues', 'radio');
    await click('RIV05-D1', 'checkbox');

    await waitFor(() => {
      expect(requests(api).at(-1)?.scope.deployments).toEqual([uuid(8, 5)]);
    });
    expect(requests(api).at(-1)?.fields).not.toContain(uuid(4, 3));
  });

  it('lists the stations by their codes', async () => {
    const api = new Scripted();
    api.inner.answer(
      '/field_register/list_deployments',
      done(
        [STATION_4, STATION_3].map((station, index) => ({
          deployment: uuid(8, index),
          station,
          code: null,
          place: { code: station === STATION_3 ? 'RIV03' : 'RIV04' },
        })) as never,
      ),
    );
    await partition(api);
    await proposal();
    await click(/^Alcance/);

    await waitFor(() => {
      expect(screen.getAllByRole('checkbox', { name: /^RIV0\d$/ })[0]).toHaveAccessibleName(
        'RIV03',
      );
    });
  });

  it.each([
    ['only its first day', '2025-05-01', '', 'Escribe las dos fechas del periodo.'],
    ['only its last day', '', '2025-06-30', 'Escribe las dos fechas del periodo.'],
    ['its days backwards', '2025-06-30', '2025-05-01', 'empieza después de terminar'],
  ])('keeps a period out of the sentence with %s', async (_, from, to, words) => {
    const api = new Scripted();
    await partition(api);
    await proposal();
    await click(/^Periodo/);

    fireEvent.change(screen.getByLabelText('Desde'), { target: { value: from } });
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: to } });
    await click('Usar este periodo');

    expect(screen.getByRole('alert')).toHaveTextContent(words);
    expect(screen.getByRole('button', { name: 'Periodo: cualquier periodo' })).toBeInTheDocument();
    expect(requests(api)).toHaveLength(1);
  });

  it('words the period by its months and clears it', async () => {
    const api = new Scripted();
    await partition(api, { from: '2025-05-01', to: '2025-06-30' });
    await proposal();

    await click('Periodo: mayo y junio');
    await click('Cualquier periodo');

    await waitFor(() => {
      expect(requests(api).at(-1)?.period).toBeNull();
    });
    expect(screen.getByLabelText('Desde')).toHaveValue('');
    expect(screen.getByLabelText('Hasta')).toHaveValue('');
  });

  it.each([
    ['+ confianza', 'Segura (0,80 o más)', { confidence_band: 'Sure' }],
    ['+ confianza', 'Insegura (de 0,50 a menos de 0,80)', { confidence_band: 'Unsure' }],
    ['+ especies con individuos', 'Solo las demás especies', { individually_identified: false }],
    ['+ estado de los campos', 'Ya Final', { field_state: 'AlreadyFinal' }],
    ['+ estado de los campos', 'Aún falta', { field_state: 'StillMissing' }],
    ['+ dificultad', 'Difícil', { difficulty: 5 / 6 }],
  ])('sends %s «%s» as its value', async (chip, choice, sent) => {
    const api = new Scripted();
    await partition(api);
    await proposal();

    await click(new RegExp(chip.replace('+', '\\+')));
    await click(choice, 'radio');

    await waitFor(() => {
      expect(requests(api).at(-1)?.filters).toEqual({ ...NO_FILTERS, ...sent });
    });
  });

  it('says why a field is restricted, and apart from a field Final everywhere', async () => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/list_askable_fields',
      done([
        { field: SPECIES, final_in: 15, refusal: 'FinalEverywhere' },
        { field: uuid(4, 4), final_in: 0, refusal: 'Restricted' },
      ] as const) as never,
    );
    await partition(api);

    expect(
      await screen.findByRole('checkbox', { name: /Especie ?ya es Final en todas: no se pide/ }),
    ).toBeDisabled();
    expect(screen.getByRole('checkbox', { name: /Nido ?restringido/ })).toBeDisabled();
    // Anchored, so a field Final everywhere is not named beside the restricted one.
    expect(screen.getByText(/^«Nido»: un campo restringido solo lo ve/)).toBeInTheDocument();
  });

  it('words the sentence of a prioritised set by rank, and asks no period or criterion', async () => {
    const api = new Scripted();
    api.inner
      .answer(
        '/annotation/get_latest_prioritised_set',
        done({
          set: uuid(11, 1),
          count: 500,
          released_by: 'Iris',
          released_on: '2026-10-01',
        } as never),
      )
      .answer(
        '/annotation/get_partition_proposal',
        done({ ...PROPOSAL, batches: [{ ...must(BATCHES[0]), priority: 113 }] }),
      );
    await partition(api, { choice: 'PrioritisedSet', set: uuid(11, 1), from: '2025-05-01' });

    const table = await proposal();

    expect(within(table).getByText('rango 113')).toBeInTheDocument();
    expect(screen.getByText('por orden de rango, de')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^(Periodo|Criterio)/ })).not.toBeInTheDocument();
    expect(screen.getByText(/sean cuales sean los filtros/)).toBeInTheDocument();
    expect(requests(api)[0]).toMatchObject({ period: null, criterion: 'ByCard' });
    await click(/^Alcance/);
    expect(screen.getByText(/liberado por Iris el 1 de octubre de 2026/)).toBeInTheDocument();
  });

  it('works when her role may not read the people', async () => {
    const api = new Scripted();
    api.inner.answer('/synchronisation/get_people_listing', refused(403));

    await partition(api);

    expect(await proposal()).toBeInTheDocument();
  });

  it('words places that cannot be read', async () => {
    await partition(partitionApi().answer('/field_register/list_deployments', refused(503)));

    expect(await screen.findByRole('alert')).toHaveTextContent(/no pudo escribir en el almacén/);
  });

  it('reads the choices again after a failure', async () => {
    const api = partitionApi().answer('/field_register/list_surveys', refused(503));
    await partition(api);
    await screen.findByRole('alert');
    api.answer('/field_register/list_surveys', done([]));

    await click('Volver a intentar');

    expect(await screen.findByRole('button', { name: /^Campaña/ })).toBeInTheDocument();
  });
});

describe('what a review request offers and sends (UC-06 V5)', () => {
  const review = (api: Scripted, draft: Partial<PartitionDraft> = {}) =>
    partition(api, { kind: 'Review', fields: [], ...draft });

  it('offers no prioritised set, which holds sequences and no doubts', async () => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/get_latest_prioritised_set',
      done({
        set: uuid(11, 1),
        count: 500,
        released_by: 'Iris',
        released_on: '2026-10-01',
      } as never),
    );
    await review(api);

    await userEvent.click(await screen.findByRole('button', { name: /^Alcance/ }));

    expect(screen.getByRole('radio', { name: 'Despliegues' })).toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: /conjunto priorizado/ })).not.toBeInTheDocument();
  });

  it.each([
    ['an annotation', 'Annotation', [SPECIES]],
    ['a review', 'Review', [SPECIES, BEHAVIOUR]],
  ] as const)('drops from %s request the fields it cannot ask', async (_case, kind, kept) => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/list_askable_fields',
      done([
        { field: SPECIES, final_in: 0, refusal: null },
        { field: BEHAVIOUR, final_in: 40, refusal: 'FinalEverywhere' },
        { field: COUNT, final_in: 0, refusal: 'Restricted' },
      ] as const) as never,
    );
    await partition(api, { kind, fields: [SPECIES, COUNT, BEHAVIOUR] });

    await waitFor(() => {
      expect([...(requests(api).at(-1)?.fields ?? [])].sort()).toEqual([...kept].sort());
    });
  });

  it.each<[string, Partial<PartitionDraft>]>([
    ['a reason', { reasons: ['flag'] }],
    ['a field', { fields: [SPECIES] }],
  ])('offers to take off the filters when %s alone is chosen', async (_case, draft) => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/get_partition_proposal',
      done({
        ...PROPOSAL,
        batches: [],
        sequences_entering: 0,
        left_out: [{ reason: 'FiltersLeaveOut', count: 4 }],
      }),
    );

    await review(api, draft);

    expect(await screen.findByRole('button', { name: 'Quitar los filtros' })).toBeInTheDocument();
  });

  it('names the stations that the request reserves', async () => {
    const api = new Scripted();
    api.inner.answer('/annotation/get_partition_proposal', done(REVIEW_PROPOSAL));

    await review(api);

    expect(
      await screen.findByText('Las dudas de RIV03 y RIV04 quedan reservadas para ti'),
    ).toBeInTheDocument();
  });
});

describe('a request with no proposal (UC-06 E1, E4)', () => {
  it('shows the card of nothing entering and takes her filters off', async () => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/get_partition_proposal',
      done({
        ...PROPOSAL,
        batches: [],
        sequences_entering: 0,
        left_out: [{ reason: 'FiltersLeaveOut', count: 214 }],
      }),
    );
    await partition(api, { filters: { ...NO_FILTERS, day_or_night: 'Day' } });
    expect(
      await screen.findByRole('heading', { name: 'Ninguna secuencia entra' }),
    ).toBeInTheDocument();
    const applied = screen.getByText(/De día/);
    expect(applied.compareDocumentPosition(screen.getByRole('button', { name: /cámara/ }))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );

    await click('Quitar los filtros');

    await waitFor(() => {
      expect(requests(api).at(-1)?.filters).toBeNull();
    });
  });

  // In a review request the field is a filter, so a request without one means every field, and a
  // doubt that waits for a second expert must not read as left out by a filter (UC-06 E1).
  it.each([
    ['no field', [], [[]]],
    ['the chosen field', [SPECIES], [[SPECIES]]],
  ])('asks the counts of a shut level once, with %s', async (_case, fields, sent) => {
    const api = new Scripted((path, input) => {
      if (path === '/annotation/list_askable_fields') {
        return refused(409);
      }
      if (path !== '/annotation/list_left_out_groups') {
        return undefined;
      }
      const { request } = input as { request: Schemas['PartitionRequest'] };
      const reason = request.fields.length === 0 ? 'OnCoordinatorsList' : 'FiltersLeaveOut';
      return done([{ reason, count: 1 }]);
    });

    await partition(api, { kind: 'Review', fields });

    const panel = within(await screen.findByRole('region', { name: ENTERING.title }));
    const countOf = (label: string) => panel.getByText(label).nextSibling;
    const [onList, filtered] = fields.length === 0 ? [1, 0] : [0, 1];
    expect(countOf(REVIEW.onList)).toHaveTextContent(`− ${String(onList)}`);
    expect(countOf(LEFT_OUT_LABELS.FiltersLeaveOut)).toHaveTextContent(`− ${String(filtered)}`);
    expect(
      inputsOf<{ request: Schemas['PartitionRequest'] }>(
        api,
        '/annotation/list_left_out_groups',
      ).map((input) => input.request.fields),
    ).toEqual(sent);
  });

  it('shows the card with no filter to take off when the level offers no field', async () => {
    const api = new Scripted();
    api.inner.answer('/annotation/list_askable_fields', refused(409));
    await partition(api);

    expect(
      await screen.findByRole('heading', { name: 'Ninguna secuencia entra' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Quitar los filtros' })).not.toBeInTheDocument();
  });

  it('marks a size that does not fit and counts the scope without a proposal', async () => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/list_left_out_groups',
      done([{ reason: 'FiltersLeaveOut', count: 62 }]),
    );
    await partition(api, { size: '300' });

    expect(await screen.findByText(/· corrige el tamaño/)).toHaveTextContent(
      '152 secuencias entran · corrige el tamaño',
    );
    expect(screen.getByRole('button', { name: 'Tamaño: 300 secuencias' })).toHaveClass(
      'phrase-word--error',
    );
    expect(screen.getByText('Corrige el tamaño para ver la propuesta.')).toBeInTheDocument();
    expect(lockIds(api)).toHaveLength(0);
    // The causes do not depend on the size, which the core may not take out of range.
    const [asked] = inputsOf<{ request: Schemas['PartitionRequest'] }>(
      api,
      '/annotation/list_left_out_groups',
    );
    expect(asked?.request.batch_size).toBe(1);
  });
});

describe('the proposal and its changes (UC-06 main.2, V1)', () => {
  it('draws each figure of a batch', async () => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/get_partition_proposal',
      done({
        ...PROPOSAL,
        batches: [
          {
            ...must(BATCHES[0]),
            carries_proposals: false,
            priority: 7,
            difficulty_reasons: ['set by the coordinator'],
          },
        ],
      }),
    );
    await partition(api);

    const row = within(await proposal()).getByRole('row', { name: /Lote 1/ });

    expect(row).toHaveTextContent(/may 202540No12 %.*puesta por tirango 7/);
    expect(screen.getByText('152 secuencias entran')).toBeInTheDocument();
    expect(screen.getByText(/1 lote de hasta 40/)).toBeInTheDocument();
  });

  it('marks and unmarks every batch at once', async () => {
    await partition(partitionApi());
    await proposal();

    await click('Marcar todos los lotes', 'checkbox');
    expect(screen.getByRole('checkbox', { name: 'Marcar Lote 4' })).toBeChecked();
    await click('Marcar todos los lotes', 'checkbox');

    expect(screen.getByRole('checkbox', { name: 'Marcar Lote 1' })).not.toBeChecked();
    await click('Marcar Lote 1', 'checkbox');
    expect(screen.getByRole('checkbox', { name: 'Marcar todos los lotes' })).toBePartiallyChecked();
  });

  it('marks every batch from the cards of the narrow layout', async () => {
    vi.stubGlobal('innerWidth', 640);
    await partition(partitionApi());
    await screen.findByRole('list', { name: /Propuesta/ });

    await click('Marcar todos los lotes', 'checkbox');

    expect(screen.getByRole('checkbox', { name: 'Marcar Lote 4' })).toBeChecked();
  });

  it('keeps both of two quick changes', async () => {
    const first = gate();
    const api = new Scripted(async (path, input) => {
      if (path !== '/annotation/get_adjusted_proposal') {
        return undefined;
      }
      const { proposal: before, adjustment } = input as {
        proposal: Schemas['PartitionProposal'];
        adjustment: Schemas['ProposalAdjustment'];
      };
      await first.passed;
      return done({
        ...before,
        batches: before.batches.map((batch) =>
          batch.key === adjustment.batches[0]
            ? { ...batch, difficulty: must(adjustment.difficulty) }
            : batch,
        ),
      });
    });
    await partition(api);
    await proposal();

    await click(/^Dificultad de Lote 1/);
    await click('Difícil', 'menuitem');
    await click(/^Dificultad de Lote 2/);
    await click('Fácil', 'menuitem');
    await click('Aceptar la partición');
    first.open();

    await waitFor(() => {
      expect(accepted(api)).toHaveLength(1);
    });
    expect(
      accepted(api)[0]
        ?.batches.map((batch) => batch.difficulty)
        .slice(0, 2),
    ).toEqual([5 / 6, 1 / 6]);
  });

  it.each([
    ['sends the merged batches', done({ ...PROPOSAL, batches: BATCHES.slice(1) }), 1],
    ['sends nothing when the core refuses the merge', refused(503), 0],
  ])('accepting before the core answers a merge %s', async (_, answer, sent) => {
    const held = gate();
    const api = new Scripted(async (path) => {
      if (path !== '/annotation/get_adjusted_proposal') {
        return undefined;
      }
      await held.passed;
      return answer;
    });
    await partition(api);
    await proposal();
    await click('Marcar Lote 1', 'checkbox');
    await click('Marcar Lote 2', 'checkbox');

    await click('Unir');
    await click('Aceptar la partición');
    held.open();
    // The acceptance takes its turn after the merge, and its button stops being busy then.
    await waitFor(() => {
      const button = screen.queryByRole('button', { name: 'Aceptar la partición' });
      expect(button?.getAttribute('aria-busy') ?? null).toBeNull();
    });

    expect(accepted(api)).toHaveLength(sent);
    expect(accepted(api)[0]?.batches.length).toBe(sent === 1 ? 3 : undefined);
  });

  it('words a refused adjustment', async () => {
    const api = new Scripted();
    api.inner.answer('/annotation/get_adjusted_proposal', refused(503));
    await partition(api);
    await proposal();

    await click(/^Dificultad de Lote 1/);
    await click('Difícil', 'menuitem');

    expect(await screen.findByRole('alert')).toHaveTextContent(/no pudo escribir en el almacén/);
  });

  async function openMove(
    api: Scripted,
    draft: Partial<PartitionDraft> = {},
  ): Promise<HTMLElement> {
    await partition(api, draft);
    await proposal();
    await click('Marcar Lote 2', 'checkbox');
    await click('Mover secuencias');
    await screen.findByText('RIV03_R2-001');
    return screen.getByRole('dialog');
  }

  it('holds a move whose batches come back with their sets in another order', async () => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/get_adjusted_proposal',
      done({
        ...PROPOSAL,
        batches: BATCHES.map((batch) => ({ ...batch, fields: [...batch.fields].reverse() })),
      }),
    );
    const dialog = await openMove(api);

    await userEvent.click(within(dialog).getByText('RIV03_R2-001'));
    await click('Mover 1 secuencia');

    expect(await within(dialog).findByText('Las fechas se cruzarán.')).toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Mover secuencias de Lote 2' })).toBeInTheDocument();
    expect(dialog).toHaveTextContent('Lote 2 y Lote 1 ya no serán bloques');

    await click('Marcar las 36 que ves', 'checkbox');

    expect(within(dialog).queryByText('Las fechas se cruzarán.')).not.toBeInTheDocument();
  });

  it('narrows the list by day or night and marks only what she sees', async () => {
    const listing = (from: number, to: number) =>
      done({
        lines: Array.from({ length: to - from }, (_, index) => ({
          sequence: uuid(102, from + index),
          code: `RIV03_R2-${String(from + index + 1).padStart(3, '0')}`,
          captured_at: '2025-06-02T03:00:00Z',
          camera: uuid(5, 3),
          best_proposal: null,
        })),
      });
    const api = new Scripted((path, input) => {
      if (path !== '/annotation/get_sequence_listing') {
        return undefined;
      }
      const { filters, scope } = input as {
        filters: { partition_filters: Schemas['PartitionFilters'] };
        scope: { stations: string[] };
      };
      expect(scope.stations).toEqual([STATION_3, STATION_4]);
      const time = filters.partition_filters.day_or_night;
      if (time === null) {
        return listing(0, 36);
      }
      return time === 'Night' ? listing(0, 6) : listing(6, 36);
    });
    const dialog = await openMove(api);
    expect(within(dialog).getByRole('radio', { name: 'De día · 30' })).toBeInTheDocument();
    expect(within(dialog).getAllByText('2 jun · de noche')).toHaveLength(6);

    await click('De noche · 6', 'radio');
    await click('Marcar las 6 que ves', 'checkbox');

    expect(within(dialog).getByRole('status')).toHaveTextContent('6 marcadas');
    expect(within(dialog).queryByText('RIV03_R2-007')).not.toBeInTheDocument();
    expect(
      within(dialog).queryByRole('radio', { name: 'Todas las cámaras' }),
    ).not.toBeInTheDocument();
    await click('Todas · 36', 'radio');
    expect(screen.getByRole('checkbox', { name: 'Marcar las 36 que ves' })).toBePartiallyChecked();
    await click('De noche · 6', 'radio');
    await click('Marcar las 6 que ves', 'checkbox');
    expect(within(dialog).getByRole('status')).toHaveTextContent('0 marcadas');
  });

  it.each([
    [
      'deployments and a period',
      { choice: 'Deployments', deployments: [uuid(8, 3)], from: '2025-05-01', to: '2025-06-30' },
      { deployments: [uuid(8, 3)], period_start: '2025-05-01', period_end: '2025-06-30' },
    ],
    [
      'a prioritised set',
      { choice: 'PrioritisedSet', set: uuid(9, 1) },
      { prioritised_set: uuid(9, 1) },
    ],
  ] as const)("reads the dialog's list for %s only", async (_level, draft, scope) => {
    const api = new Scripted();

    await openMove(api, draft);

    expect(inputsOf<{ scope: unknown }>(api, '/annotation/get_sequence_listing')[0]?.scope).toEqual(
      expect.objectContaining(scope),
    );
  });

  it('narrows a batch of two cameras to one', async () => {
    const api = new Scripted();
    api.inner.answer(
      '/annotation/get_partition_proposal',
      done({
        ...PROPOSAL,
        batches: BATCHES.map((batch) => ({ ...batch, cameras: [uuid(5, 3), uuid(5, 4)] })),
      }),
    );
    const dialog = await openMove(api);

    await click('Cámara RIV04', 'radio');

    expect(within(dialog).queryByText('RIV03_R2-001')).not.toBeInTheDocument();
    expect(
      within(dialog).getByRole('checkbox', { name: 'Marcar las 0 que ves' }),
    ).not.toBeChecked();
  });

  it('marks a run of the rows she sees, and moves those that another tab hides', async () => {
    const api = new Scripted();
    const user = userEvent.setup();
    const dialog = await openMove(api);
    const row = (code: string) => within(dialog).getByText(code);
    await click('De noche · 6', 'radio');

    // The fake core counts every sixth line of all batches as of the night.
    await user.click(row('RIV03_R2-003'));
    await user.keyboard('{Shift>}');
    await user.click(row('RIV03_R2-015'));
    await user.keyboard('{/Shift}');
    expect(within(dialog).getByRole('status')).toHaveTextContent('3 marcadas');
    await click('De día · 30', 'radio');
    await user.click(row('RIV03_R2-002'));
    await click('Mover 4 secuencias');

    expect(
      inputsOf<{ adjustment: Schemas['ProposalAdjustment'] }>(
        api,
        '/annotation/get_adjusted_proposal',
      )[0]?.adjustment.sequences,
    ).toEqual([1, 2, 8, 14].map((index) => uuid(102, index)));
  });

  const glyph = (name: GlyphName): string => render(<Glyph name={name} />).container.innerHTML;

  it('draws a moon for a capture of the night and a sun for one of the day', async () => {
    const dialog = await openMove(new Scripted());
    const drawn = (code: string) =>
      within(dialog).getByText(code).closest('li')?.querySelector('.move-list__time')?.innerHTML;

    expect(drawn('RIV03_R2-003')).toBe(glyph('moon'));
    expect(drawn('RIV03_R2-001')).toBe(glyph('sun'));
  });

  // A core whose listings hold the sequences of the second batch at these places, or fail.
  const listings = (byTime: Record<string, readonly number[] | undefined>) =>
    new Scripted((path, input) => {
      if (path !== '/annotation/get_sequence_listing') {
        return undefined;
      }
      const { filters } = input as { filters: { partition_filters: Schemas['PartitionFilters'] } };
      const places = byTime[filters.partition_filters.day_or_night ?? 'every'];
      return places === undefined
        ? refused(503)
        : done({
            lines: places.map((place) => ({
              sequence: uuid(102, place),
              code: `RIV03_R2-${String(place + 1).padStart(3, '0')}`,
              captured_at: '2025-06-02T03:00:00Z',
              camera: uuid(5, 3),
              best_proposal: null,
            })),
          });
    });

  it('numbers the rows by their place, and gives no time to one of neither', async () => {
    await partition(listings({ Day: [1], Night: [6, 12] }));
    await proposal();
    await click('Marcar Lote 2', 'checkbox');
    await click('Mover secuencias');
    await screen.findByRole('radio', { name: 'De noche · 2' });

    const neither = screen.getByText('Secuencia 1').closest('li');
    expect(neither).not.toHaveTextContent('de día');
    expect(neither?.querySelector('.move-list__time')).toBeNull();
    await click('De noche · 2', 'radio');
    expect(screen.getByText('Secuencia 7')).toBeInTheDocument();
    expect(screen.getByText('Secuencia 13')).toBeInTheDocument();
  });

  it.each(['Day', 'Night'])(
    'offers no tab of day or night when the listing of %s fails',
    async (time) => {
      const all = Array.from({ length: 36 }, (_, index) => index);

      await openMove(listings({ every: all, Day: all, Night: all, [time]: undefined }));

      expect(screen.queryByRole('radio', { name: /^De (día|noche)/ })).not.toBeInTheDocument();
    },
  );

  it('closes when PACHA has made the proposal again after a lapse (UC-06 E6)', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let now = 0;
    const api = new Scripted((path) =>
      path === '/annotation/get_partition_proposal' ? copies() : undefined,
    );
    await partition(api, {}, { timing: { heartbeatMs: BEAT, clock: () => now } });
    await proposal();
    await click('Marcar Lote 2', 'checkbox');
    await click('Mover secuencias');
    await screen.findByRole('dialog');

    now = 11 * MINUTE;
    await pass(BEAT);

    expect(screen.getByText(/No cambió nada/)).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('splits off the sequences she marked, and stays busy meanwhile', async () => {
    const held = gate();
    const api = new Scripted((path) =>
      path === '/annotation/get_adjusted_proposal' ? held.passed : undefined,
    );
    await partition(api);
    await proposal();
    await click('Marcar Lote 2', 'checkbox');
    await click('Dividir');
    const row = (await screen.findByText('RIV03_R2-002')).closest('li');
    expect(row).toHaveTextContent('sin propuesta');
    expect(screen.getByText('RIV03_R2-001').closest('li')).toHaveTextContent('oso andino 0,48');
    await userEvent.click(screen.getByText('RIV03_R2-002'));

    await click('Separar 1 secuencia');

    expect(screen.getByRole('button', { name: /Separar/ })).toHaveAttribute('aria-busy', 'true');
    expect(
      inputsOf<{ adjustment: Schemas['ProposalAdjustment'] }>(
        api,
        '/annotation/get_adjusted_proposal',
      )[0]?.adjustment.sequences,
    ).toEqual([uuid(102, 1)]);
    held.open();
  });
});

describe('what stays out of the batches (UC-06 E2, E5)', () => {
  it('names every holder of an open batch', async () => {
    const batch = { ...must(HELD.batches[0]), holders: [HOLDER, uuid(1, 3)] };
    const api = new Scripted();
    api.inner.answer('/annotation/get_held_sequences', done({ count: 6, batches: [batch] })).answer(
      '/synchronisation/get_people_listing',
      done({
        people: [
          { person: HOLDER, full_name: 'Pilar Rivas' },
          { person: uuid(1, 3), full_name: 'Teo Lara' },
        ],
      } as never),
    );
    await partition(api);

    expect(await screen.findByText(/que tiene Pilar Rivas y Teo Lara/)).toBeInTheDocument();
  });

  it('counts sequences rather than media, words each problem and links to the import', async () => {
    const problems = [
      'Unverified',
      'Unreadable',
      'NotOnThisComputer',
      'MarkedLost',
      'Erased',
      'Retained',
    ] as const;
    const api = new Scripted();
    api.inner.answer(
      '/media/list_unverified_sequences',
      done(problems.map((problem) => ({ sequence: uuid(103, 0), medium: problem, problem }))),
    );
    await partition(api);

    expect(await screen.findByText(/1 secuencia con un medio/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Importar medios' })).toHaveAttribute(
      'href',
      '#/tarjetas',
    );
    await userEvent.click(screen.getByText('Ver esas secuencias'));
    expect((await screen.findAllByRole('listitem')).map((item) => item.textContent)).toEqual(
      expect.arrayContaining(
        [
          'sin verificar',
          'ilegible',
          'no está en este equipo',
          'marcado como perdido',
          'borrado',
          'retenido',
        ].map((word) => `RIV04_R1-001: ${word}`),
      ),
    );
  });

  it('says which lists it could not read', async () => {
    await partition(
      partitionApi()
        .answer('/annotation/get_held_sequences', refused(503))
        .answer('/media/list_unverified_sequences', refused(503)),
    );

    expect(await screen.findByText(/ya están en un lote abierto\.$/)).toBeInTheDocument();
    expect(screen.getByText(/un medio sin verificar o ilegible\.$/)).toBeInTheDocument();
  });
});

describe('the acceptance and the created batches (UC-06 main.4)', () => {
  const created = async (api: Scripted): Promise<void> => {
    await partition(api);
    await proposal();
    await click('Aceptar la partición');
  };

  it.each([
    ['/annotation/accept_partition', /no pudo escribir en el almacén/],
    ['/annotation/get_partition_result', /creó los lotes, pero no pudo mostrarlos.*almacén/],
  ] as const)('words a failure of %s', async (path, words) => {
    const api = new Scripted();
    api.inner.answer(path, refused(503));

    await created(api);

    expect(await screen.findByRole('alert')).toHaveTextContent(words);
  });

  it('shows every figure of a batch and, on request, what still waits and who holds it', async () => {
    const batch: Schemas['BatchSummary'] = {
      ...must(CREATED[0]),
      holders: [HOLDER],
      carries_proposals: false,
      fields: [SPECIES, COUNT, BEHAVIOUR],
      progress: [
        { field: SPECIES, asked: 40, final: 10 },
        { field: COUNT, asked: 40, final: 10 },
        { field: BEHAVIOUR, asked: 40, final: 40 },
      ],
      share_complete: 0.25,
      answers_still_needed: 90,
      expected_minutes: 'PT1H5M',
    };
    const api = new Scripted();
    api.inner.answer('/annotation/list_created_batches', done([batch])).answer(
      '/annotation/list_waiting_sequences',
      done([
        { sequence: uuid(101, 0), waiting_fields: [SPECIES] },
        { sequence: uuid(101, 1), waiting_fields: [COUNT] },
      ]),
    );
    await created(api);

    const row = await screen.findByRole('row', { name: /MON25-1002-7f30/ });
    expect(row).toHaveTextContent(/Monitoreo 2025RIV03_R1cámara RIV03may 202540 secuencias/);
    expect(row).toHaveTextContent(/ComportamientoSin propuestas10 % · Media/);
    expect(row).toHaveTextContent(/Sin prioridad25 % completasEspecie: 10 de 40 Final/);
    expect(row).toHaveTextContent(/Faltan 90 respuestas · unos 65 min/);

    await click('Ver lo que falta de MON25-1002-7f30');

    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText('RIV03_R1-001')).toBeInTheDocument();
    expect(dialog).toHaveTextContent('Lo tiene: Pilar Rivas.');
    expect(dialog).toHaveTextContent('Especie: 1 secuencia por responder');
    expect(dialog).toHaveTextContent('Conteo: 1 secuencia por responder');
    expect(dialog).not.toHaveTextContent('Comportamiento');
    expect(inputsOf<{ batch: string }>(api, '/annotation/list_waiting_sequences')[0]?.batch).toBe(
      batch.batch,
    );
  });

  it('shows the rank and reasons of a batch, and asks what waits of the one she opens', async () => {
    const ranked: Schemas['BatchSummary'] = {
      ...must(CREATED[1]),
      priority: 7,
      difficulty: 0.8,
      difficulty_reasons: ['uncertain models'],
      answers_still_needed: 1,
    };
    const api = new Scripted();
    api.inner
      .answer('/annotation/list_created_batches', done([must(CREATED[0]), ranked]))
      .answer('/annotation/list_waiting_sequences', done([]));
    await created(api);

    const row = await screen.findByRole('row', { name: /MON25-1002-7f31/ });
    expect(row).toHaveTextContent(/Con propuestas.*modelos inseguros.*rango 7/);
    expect(row).toHaveTextContent(/Falta 1 respuesta ·/);
    await click('Ver lo que falta de MON25-1002-7f31');

    const dialog = await screen.findByRole('dialog');
    expect(await within(dialog).findByText('Ninguna secuencia espera.')).toBeInTheDocument();
    expect(dialog).toHaveTextContent('Nadie lo tiene todavía.');
    expect(inputsOf<{ batch: string }>(api, '/annotation/list_waiting_sequences')).toMatchObject([
      { batch: ranked.batch },
    ]);
  });

  it.each([
    ['says why it cannot read what waits', refused(503), /no pudo escribir en el almacén/],
    [
      'names a sequence with no code by its identifier',
      done([{ sequence: uuid(150, 0), waiting_fields: [SPECIES] }]),
      /por responder00000000$/,
    ],
  ])('%s', async (_, reply, words) => {
    const api = new Scripted();
    api.inner.answer('/annotation/list_waiting_sequences', reply as never);
    await created(api);

    await click('Ver lo que falta de MON25-1002-7f30');

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toHaveTextContent(words);
    });
  });

  it('goes back to the page «Lotes»', async () => {
    await created(new Scripted());

    await userEvent.click(await screen.findByRole('button', { name: 'Volver a Lotes' }));

    expect(await screen.findByText('Todavía no hay lotes')).toBeInTheDocument();
  });
});

describe('the lock that lapsed (UC-06 E6)', () => {
  // A core where another coordinator holds the station RIV04 for as long as `taken` says.
  const takenWhile = (taken: () => boolean, conflict: unknown = done(stationLock(STATION_4))) =>
    new Scripted((path) => {
      if (path === '/annotation/get_lock_conflict') {
        return conflict;
      }
      if (path === '/annotation/get_partition_proposal') {
        return copies();
      }
      return path === '/annotation/lock_partition' && taken()
        ? refused(409, 'LevelLockedByAnotherCoordinator')
        : undefined;
    });

  it('offers to wait or change the scope, and then says that her changes are lost', async () => {
    let now = 0;
    let taken = false;
    const shared = stationLock(STATION_4);
    const wider = { ...shared.asked_for, stations: [STATION_3, STATION_4] };
    const api = takenWhile(() => taken, done({ ...shared, asked_for: wider }));
    await partition(
      api,
      { choice: 'Survey' },
      { timing: { heartbeatMs: 600_000, clock: () => now } },
    );
    await proposal();
    await click('Lote 1 a ciegas', 'switch');

    taken = true;
    now = 11 * MINUTE;
    await click('Aceptar la partición');

    // Silent since the last mark, lapsed ten minutes later, and accepted a minute after that.
    const alert = await screen.findByRole('alert');
    await waitFor(() => {
      expect(alert).toHaveTextContent(
        `responder a las ${hourOf(0)}, y tu reserva venció a las ${hourOf(10 * MINUTE)}.`,
      );
    });
    expect(alert).toHaveTextContent(`Aceptaste a las ${hourOf(11 * MINUTE)}`);
    expect(alert).toHaveTextContent('Tu reserva de la campaña venció');
    expect(alert).toHaveTextContent(
      /reservó las estaciones RIV03 y RIV04 a las .*: los dos pedidos comparten la estación RIV04\./,
    );
    expect(screen.queryByRole('button', { name: /Pedir solo/ })).not.toBeInTheDocument();
    await click('Cambiar el alcance');
    expect(await screen.findByRole('radio', { name: 'toda la campaña' })).toBeInTheDocument();
    await userEvent.keyboard('{Escape}');

    taken = false;
    await click('Esperar');

    expect(
      await screen.findByText(/No cambió nada\. Tus cambios a la propuesta se perdieron/),
    ).toBeInTheDocument();
    expect(screen.getByText('Tu reserva venció y la propuesta es la misma')).toBeInTheDocument();
    expect(screen.queryByText(/Tu reserva se venció/)).not.toBeInTheDocument();
  });

  it('opens the scope of a review sentence too, after her lock lapsed', async () => {
    let now = 0;
    let taken = false;
    await partition(
      takenWhile(() => taken),
      { kind: 'Review', fields: [] },
      { timing: { heartbeatMs: 600_000, clock: () => now } },
    );
    await proposal();
    taken = true;
    now = 11 * MINUTE;
    await click('Aceptar la partición');

    await click('Cambiar el alcance');

    expect(await screen.findByRole('radio', { name: 'Despliegues' })).toBeInTheDocument();
  });

  it('says nothing of the lost proposal once she changes the sentence', async () => {
    let now = 0;
    let taken = false;
    await partition(
      takenWhile(() => taken),
      {},
      { timing: { heartbeatMs: 600_000, clock: () => now } },
    );
    await proposal();
    taken = true;
    now = 11 * MINUTE;
    await click('Aceptar la partición');
    await screen.findByRole('button', { name: 'Cambiar el alcance' });

    taken = false;
    await click(/^Tamaño/);
    await userEvent.clear(screen.getByRole('textbox', { name: 'Secuencias por lote' }));
    await userEvent.type(screen.getByRole('textbox', { name: 'Secuencias por lote' }), '30{Enter}');

    await proposal();
    expect(screen.queryByText(/PACHA volvió a reservar/)).not.toBeInTheDocument();
  });

  it.each([
    ['nothing changed', PROPOSAL, /PACHA volvió a reservar.*No cambió nada/],
    [
      'fewer sequences enter',
      { ...PROPOSAL, sequences_entering: 112, batches: BATCHES.slice(1) },
      /antes 152.*ahora 112/,
    ],
  ])('claims no lapse after the core took her live lock away: %s', async (_, second, words) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let taken = false;
    let proposals = 0;
    const api = new Scripted((path) => {
      if (path === '/annotation/get_lock_conflict') {
        return done(stationLock(STATION_4));
      }
      if (path === '/annotation/get_partition_proposal') {
        return done(++proposals > 1 ? second : PROPOSAL);
      }
      return path === '/annotation/lock_partition' && taken
        ? refused(409, 'LevelLockedByAnotherCoordinator')
        : undefined;
    });
    await partition(api, {}, { timing: { heartbeatMs: BEAT, clock: () => 0 } });
    await proposal();

    taken = true;
    await pass(BEAT);
    const wait = screen.getByRole('button', { name: 'Esperar' });
    taken = false;
    await userEvent.click(wait);

    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(
      screen.getByText('Otra coordinadora tuvo reservada parte de lo que pides'),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Tu reserva/)).not.toBeInTheDocument();
  });

  it('drops the notice of the proposal made again once another takes the level', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let taken = false;
    let accepts = 0;
    const api = new Scripted((path) => {
      if (path === '/annotation/get_lock_conflict') {
        return done(stationLock(STATION_4));
      }
      if (path === '/annotation/accept_partition' && ++accepts === 1) {
        return refused(409, 'PartitionLockLapsed');
      }
      return path === '/annotation/lock_partition' && taken
        ? refused(409, 'LevelLockedByAnotherCoordinator')
        : undefined;
    });
    await partition(api, {}, { timing: { heartbeatMs: BEAT, clock: () => 0 } });
    await proposal();
    await click('Aceptar la partición');
    await screen.findByText(/PACHA volvió a reservar/);

    taken = true;
    await pass(BEAT);

    expect(screen.getByRole('button', { name: 'Esperar' })).toBeInTheDocument();
    expect(screen.queryByText(/PACHA volvió a reservar/)).not.toBeInTheDocument();
  });

  it('still says that her lock lapsed when the core cannot say who holds the level', async () => {
    let now = 0;
    let taken = false;
    await partition(
      takenWhile(() => taken, refused(404)),
      {},
      { timing: { heartbeatMs: 600_000, clock: () => now } },
    );
    await proposal();

    taken = true;
    now = 11 * MINUTE;
    await click('Aceptar la partición');

    await screen.findByRole('button', { name: 'Volver a intentar' });
    expect(screen.getByText('Tu reserva se venció y no se creó ningún lote.')).toBeInTheDocument();
  });

  it.each([
    ['she had changed nothing', false, /PACHA no reservó nada\.$/],
    [
      'she had made a change',
      true,
      /PACHA no reservó nada\. Tus cambios a la propuesta se perdieron\.$/,
    ],
  ])('claims no reservation when nothing can enter any more and %s', async (_, edits, words) => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let now = 0;
    let proposals = 0;
    const held = gate();
    const empty = done({ ...PROPOSAL, batches: [], sequences_entering: 0 });
    const api = new Scripted((path) =>
      path === '/annotation/get_partition_proposal' && ++proposals > 1
        ? held.passed.then(() => empty)
        : undefined,
    );
    await partition(api, {}, { timing: { heartbeatMs: BEAT, clock: () => now } });
    await proposal();
    if (edits) {
      await click('Lote 1 a ciegas', 'switch');
    }

    now = 11 * MINUTE;
    await pass(BEAT);
    expect(screen.getByText('Tu reserva se venció y no se creó ningún lote.')).toBeInTheDocument();
    held.open();

    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(screen.queryByText(/volvió a reservar/)).not.toBeInTheDocument();
  });

  it('leaves the sentence that she changed while the acceptance was on its way', async () => {
    const held = gate();
    const api = new Scripted((path) =>
      path === '/annotation/accept_partition'
        ? held.passed.then(() => refused(409, 'PartitionLockLapsed'))
        : undefined,
    );
    await partition(api);
    await proposal();
    await click('Aceptar la partición');
    await click(/^Tamaño/);
    await userEvent.clear(screen.getByRole('textbox', { name: 'Secuencias por lote' }));
    await userEvent.type(screen.getByRole('textbox', { name: 'Secuencias por lote' }), '30{Enter}');

    held.open();

    await waitFor(() => {
      expect(requests(api).at(-1)?.batch_size).toBe(30);
    });
    await proposal();
    expect(screen.queryByText(/Tu reserva/)).not.toBeInTheDocument();
  });

  it('says once that it proposed again, also when she asks for the sentence anew', async () => {
    let accepts = 0;
    const api = new Scripted((path) => {
      if (path === '/annotation/get_partition_result') {
        return refused(503);
      }
      return path === '/annotation/accept_partition' && ++accepts === 1
        ? refused(409, 'PartitionLockLapsed')
        : undefined;
    });
    await partition(api);
    await proposal();
    await click('Aceptar la partición');
    await screen.findByText(/PACHA volvió a reservar/);

    await click('Aceptar la partición');
    await userEvent.click(await screen.findByRole('button', { name: 'Volver a intentar' }));

    await proposal();
    expect(screen.queryByText(/PACHA volvió a reservar/)).not.toBeInTheDocument();
  });

  // Each reply of the core to a change, and whether it then counts as a change of hers.
  const merged = done({ ...PROPOSAL, batches: BATCHES.slice(1) });
  it.each([
    ['a change that the core holds back', false, [done(PROPOSAL)]],
    ['an earlier change before one held back', true, [merged, merged]],
  ])('counts %s as lost: %s', async (_, lost, replies) => {
    let now = 0;
    let changes = 0;
    const api = new Scripted((path) =>
      path === '/annotation/get_adjusted_proposal' ? replies[changes++] : undefined,
    );
    await partition(api, {}, { timing: { heartbeatMs: 600_000, clock: () => now } });
    await proposal();
    for (const asked of replies.keys()) {
      await click(/^Dificultad de Lote 1/);
      await click('Difícil', 'menuitem');
      await waitFor(() => {
        expect(changes).toBe(asked + 1);
      });
    }

    now = 11 * MINUTE;
    await click('Aceptar la partición');

    await screen.findByText(/PACHA volvió a reservar/);
    expect(screen.queryByText(/Tus cambios/) !== null).toBe(lost);
  });

  it.each(['Dificultad', 'Aceptar'])(
    'takes an old refusal away once «%s» succeeds',
    async (next) => {
      let changes = 0;
      const held = gate();
      const api = new Scripted((path) => {
        if (path === '/annotation/accept_partition') {
          return held.passed;
        }
        return path === '/annotation/get_adjusted_proposal' && ++changes === 1
          ? refused(503)
          : undefined;
      });
      await partition(api);
      await proposal();
      await click(/^Dificultad de Lote 1/);
      await click('Difícil', 'menuitem');
      await screen.findByRole('alert');

      if (next === 'Aceptar') {
        await click('Aceptar la partición');
      } else {
        await click(/^Dificultad de Lote 1/);
        await click('Difícil', 'menuitem');
      }

      await waitFor(() => {
        expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      });
      held.open();
    },
  );
});

describe('the banner of a level that another holds (UC-06 E3)', () => {
  const holding = (conflict: unknown) =>
    new Scripted((path) => {
      if (path === '/annotation/get_lock_conflict') {
        return conflict;
      }
      return path === '/annotation/lock_partition'
        ? refused(409, 'LevelLockedByAnotherCoordinator')
        : undefined;
    });

  it('names what the other asked and what both share, and counts what would enter', async () => {
    const shared = stationLock(STATION_4);
    const asked = { ...shared.asked_for, stations: [STATION_3, STATION_4] };
    await partition(holding(done({ ...shared, holder: uuid(1, 9), asked_for: asked })));

    const alert = await screen.findByRole('alert');

    expect(alert).toHaveTextContent(
      /otra persona de la organización reservó las estaciones RIV03 y RIV04 desde/,
    );
    expect(alert).toHaveTextContent(/comparte con esa reserva la estación RIV04\./);
    // The counts need no lock, and number no batch without a proposal (frame 237:23659).
    expect(await screen.findByText('152 secuencias entran')).toBeInTheDocument();
    expect(screen.queryByText(/lotes de hasta/)).not.toBeInTheDocument();
  });

  it('asks again for a lock that the core cannot describe', async () => {
    const api = holding(refused(404));
    await partition(api);

    await userEvent.click(await screen.findByRole('button', { name: 'Volver a intentar' }));

    await waitFor(() => {
      expect(lockIds(api)).toHaveLength(2);
    });
  });

  // RIV01 to RIV05, one deployment each, and a second one at RIV04.
  const deployments = [
    [1, 1],
    [2, 2],
    [3, 3],
    [4, 4],
    [5, 5],
    [4, 6],
  ].map(([station, place]) => ({
    deployment: uuid(8, must(place)),
    station: uuid(3, must(station)),
    code: `RIV0${String(station)}-D${place === 6 ? '2' : '1'}`,
    place: { code: `RIV0${String(station)}` },
  }));
  const onFirstOfFour = {
    ...stationLock(STATION_4),
    shared_levels: [
      {
        ...stationLock(STATION_4).asked_for,
        level: 'Deployments' as const,
        stations: [],
        deployments: [uuid(8, 4)],
      },
    ],
  };

  it('names two of the free deployments of a survey and counts the rest', async () => {
    const api = holding(done(onFirstOfFour));
    api.inner.answer('/field_register/list_deployments', done(deployments as never));
    await partition(api, { choice: 'Survey' });

    expect(
      await screen.findByRole('button', { name: 'Pedir solo RIV01-D1, RIV02-D1 y 3 más' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Pide solo RIV01-D1, RIV02-D1 y 3 más, que nadie reservó',
    );

    await click('Pedir solo RIV01-D1, RIV02-D1 y 3 más');

    await waitFor(() => {
      const asked = inputsOf<{ scope: Schemas['PartitionScope'] }>(
        api,
        '/annotation/lock_partition',
      ).at(-1);
      expect(asked?.scope.deployments.toSorted()).toEqual(
        [1, 2, 3, 5, 6].map((place) => uuid(8, place)),
      );
    });
    // The sentence names five deployments as the button did, and never dozens of codes.
    expect(screen.getByRole('button', { name: /^Alcance/ })).toHaveAccessibleName(
      /RIV01-D1, RIV02-D1 y 3 más/,
    );
  });

  it('marks the locked deployment and not the other one of its station', async () => {
    const api = new Scripted((path) =>
      path === '/annotation/list_scope_locks' ? done([onFirstOfFour]) : undefined,
    );
    api.inner.answer('/field_register/list_deployments', done(deployments as never));
    await partition(api);
    await proposal();
    await click(/^Alcance/);
    await click('Despliegues', 'radio');

    expect(
      screen.getByRole('checkbox', { name: /RIV04-D1 ?reservada por Pilar Rivas/ }),
    ).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'RIV04-D2' })).toBeInTheDocument();
  });
});

describe('the size that does not fit (UC-06 E4)', () => {
  it('says nothing of the size she used last while it does not fit', async () => {
    const api = partitionApi().answer(
      '/annotation/get_batch_size_range',
      done({ min: 1, max: 30 }),
    );
    await partition(api);

    await screen.findByText('Corrige el tamaño para ver la propuesta.');

    expect(screen.queryByText(/la última vez/)).not.toBeInTheDocument();
  });
});
