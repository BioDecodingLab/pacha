/** The flows of UC-06 through the screen, against the fake core. */

import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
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
import { renderWithAnswers } from '../../testing/render-with-answers.ts';
import { UUID_VERSION_7 } from '../../testing/uuid-version-7.ts';
import { Batches, type BatchesProps } from './Batches.tsx';
import { handOverPartition } from './handover.ts';
import {
  BATCHES,
  COORDINATOR,
  COUNT,
  CREATED,
  DRAFT,
  HELD,
  must,
  NEST,
  HOLDER,
  HoldingApi,
  partitionApi,
  PROPOSAL,
  refused,
  SPECIES,
  STATION_3,
  STATION_4,
  TakenLevelApi,
  uuid,
} from './fixtures.ts';
import { failureText } from './calls.ts';
import { hourOf } from './locks.ts';
import { CREATED as CREATED_TEXTS, ENTERING, FAILURES, TABLE } from './texts.ts';
import type { LockTiming } from './use-partition.ts';

// jsdom lacks the pointer and scroll methods that the Radix select calls.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;
beforeAll(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
});
afterAll(() => {
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
});

const QUIET: LockTiming = { heartbeatMs: 600_000, clock: () => 0 };
// The application's heartbeat (D-535). A test that waits for a heartbeat uses fake timers and moves
// the time on with `pass`, because a real heartbeat of 20 ms brings updates faster than a loaded
// machine renders them, and the opening then never ends (rule 12 of docs/testing.md).
const BEAT = 5000;

async function show(api: FakeLocalApi, props: Partial<BatchesProps> = {}): Promise<void> {
  await renderWithAnswers(() => {
    render(
      <LocalApiProvider api={api}>
        <Batches coordinator={COORDINATOR} timing={QUIET} {...props} />
      </LocalApiProvider>,
    );
  });
}

const partition = (api: FakeLocalApi, props: Partial<BatchesProps> = {}): Promise<void> =>
  show(api, { page: 'partition', draft: DRAFT, ...props });

const paths = (api: FakeLocalApi): OperationPath[] => api.calls.map((call) => call.path);

const inputsOf = <T,>(api: FakeLocalApi, path: OperationPath): T[] =>
  api.calls.filter((call) => call.path === path).map((call) => call.input as T);

afterEach(() => {
  vi.useRealTimers();
});

interface Lock {
  readonly lock: string;
  readonly scope: { readonly stations: string[]; readonly level: string };
}

interface Asked {
  readonly request: {
    readonly fields: string[];
    readonly period: unknown;
    readonly filters: unknown;
  };
}

// A core that writes the batches only when the test lets it, and records its calls in `inner`.
class GatedApi extends FakeLocalApi {
  readonly inner = partitionApi();
  #release: () => void = () => undefined;
  readonly #gate = new Promise<void>((resolve) => {
    this.#release = resolve;
  });

  open(): void {
    this.#release();
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/annotation/accept_partition') {
      await this.#gate;
    }
    return this.inner.call(path, input);
  }
}

// A core that holds every mark of the lock until the test lets it, so that the screen's queue
// stays busy while the proposal still shows.
class GatedMarkApi extends FakeLocalApi {
  readonly inner = partitionApi();
  marks = 0;
  #release: () => void = () => undefined;
  readonly #gate = new Promise<void>((resolve) => {
    this.#release = resolve;
  });

  open(): void {
    this.#release();
  }

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    if (path === '/annotation/lock_partition') {
      this.marks += 1;
      if (this.marks > 1) {
        await this.#gate;
      }
    }
    return this.inner.call(path, input);
  }
}

// A core whose scope offers no field, and which counts its causes for the second field alone.
class RefusingFirstFieldApi extends FakeLocalApi {
  readonly inner = partitionApi().answer('/annotation/list_askable_fields', refused(409));

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const recorded = await this.inner.call(path, input);
    if (path !== '/annotation/list_left_out_groups') {
      return recorded;
    }
    const [field] = (input as Asked).request.fields;
    return field === SPECIES
      ? refused<P>(422)
      : (done([{ reason: 'Withdrawn', count: 1 }]) as unknown as OperationResult<P>);
  }
}

interface Accept {
  readonly lock: string;
  readonly batch_size: number;
  readonly batches: typeof BATCHES;
}

const proposal = () => screen.findByRole('table', { name: /Propuesta: 4 lotes/ });

const done = <T,>(answer: T) => ({ outcome: CallOutcome.Done, answer }) as const;

// Moves the virtual time on, so that the heartbeats of a span run and no test sleeps.
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

describe('the page «Lotes»', () => {
  it('shows the loading state until the core answers', async () => {
    await show(new HoldingApi(['/annotation/list_batches_to_distribute']));

    expect(screen.getByRole('status', { name: 'Cargando los lotes' })).toBeInTheDocument();
  });

  it('offers to partition and to import while there are no batches', async () => {
    await show(partitionApi());
    // The first answers that this file reads: they show at once, or the opening ended too early.
    screen.getByText('Todavía no hay lotes');

    await userEvent.click(screen.getByRole('button', { name: 'Importar una tarjeta' }));

    expect(window.location.hash).toBe('#/tarjetas');
    window.location.hash = '';
    await userEvent.click(screen.getByRole('button', { name: 'Partir en lotes' }));
    expect(await screen.findByRole('heading', { name: 'Partir en lotes' })).toBeInTheDocument();
  });

  it('opens the partition with the sentence that «Secuencias» hands over, once (UC-52 V3)', async () => {
    handOverPartition(DRAFT);
    const api = partitionApi();

    await show(api);

    await waitFor(() => {
      expect(JSON.stringify(inputsOf(api, '/annotation/get_partition_proposal'))).toContain(
        String(DRAFT.stations[1]),
      );
    });
    cleanup();
    await show(partitionApi());
    expect(await screen.findByText('Todavía no hay lotes')).toBeInTheDocument();
  });

  it('words a failure and reads again', async () => {
    const api = partitionApi().answer('/annotation/list_batches_to_distribute', refused(403));
    await show(api);
    expect(await screen.findByRole('alert')).toHaveTextContent('Solo la coordinación');
    api.answer('/annotation/list_batches_to_distribute', done([]));

    await userEvent.click(screen.getByRole('button', { name: 'Volver a intentar' }));

    expect(await screen.findByText('Todavía no hay lotes')).toBeInTheDocument();
  });

  it('asks her to enter before anything', async () => {
    const api = partitionApi();

    await show(api, { coordinator: undefined });

    expect(screen.getByText(/Entra con tu cuenta/)).toBeInTheDocument();
    expect(api.calls).toEqual([]);
  });
});

describe('the proposal (UC-06 main)', () => {
  it('locks the level before it proposes, and counts what stays out', async () => {
    const api = partitionApi();

    await partition(api);
    await proposal();

    expect(paths(api).indexOf('/annotation/lock_partition')).toBeLessThan(
      paths(api).indexOf('/annotation/get_partition_proposal'),
    );
    expect(inputsOf<Lock>(api, '/annotation/lock_partition')[0]?.scope).toMatchObject({
      level: 'Stations',
      stations: [STATION_3, STATION_4],
    });
    expect(screen.getByText('214')).toBeInTheDocument();
    expect(screen.getByText('152 secuencias entran')).toBeInTheDocument();
    expect(screen.getByText(/15 de 214 ya son Final/)).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: /Nido/ })).toBeDisabled();
    expect(screen.getAllByText('pide Especie, Conteo, Comportamiento')).toHaveLength(4);
  });

  it('names the lock with a UUID version 7, which the core asks of a record (D-580)', async () => {
    const api = partitionApi();

    await partition(api);
    await proposal();

    expect(inputsOf<Lock>(api, '/annotation/lock_partition')[0]?.lock).toMatch(UUID_VERSION_7);
  });

  it('waits for a field before it locks anything', async () => {
    const api = partitionApi();
    await partition(api, { draft: { ...DRAFT, fields: [] } });
    await screen.findByRole('checkbox', { name: /Especie/ });
    expect(paths(api)).not.toContain('/annotation/lock_partition');

    await userEvent.click(screen.getByRole('checkbox', { name: /Especie/ }));

    await proposal();
    expect(paths(api)).toContain('/annotation/lock_partition');
  });

  it('keeps the lock for another size and takes a new one for another level', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Tamaño: 40 secuencias' }));
    await userEvent.clear(screen.getByRole('textbox', { name: 'Secuencias por lote' }));
    await userEvent.type(screen.getByRole('textbox', { name: 'Secuencias por lote' }), '30{Enter}');
    await waitFor(() => {
      expect(inputsOf(api, '/annotation/get_partition_proposal')).toHaveLength(2);
    });
    expect(paths(api)).not.toContain('/annotation/abandon_partition');
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: /^Alcance/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'RIV04' }));

    await waitFor(() => {
      expect(paths(api)).toContain('/annotation/abandon_partition');
    });
    const locks = inputsOf<Lock>(api, '/annotation/lock_partition');
    expect(locks[1]?.lock).toBe(locks[0]?.lock);
    await waitFor(() => {
      expect(inputsOf<Lock>(api, '/annotation/lock_partition')).toHaveLength(3);
    });
    expect(inputsOf<Lock>(api, '/annotation/lock_partition')[2]?.lock).not.toBe(locks[0]?.lock);
  });

  it('refuses a size out of range and keeps the old one (E4)', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Tamaño: 40 secuencias' }));
    await userEvent.clear(screen.getByRole('textbox', { name: 'Secuencias por lote' }));
    await userEvent.type(
      screen.getByRole('textbox', { name: 'Secuencias por lote' }),
      '215{Enter}',
    );

    expect(screen.getByRole('alert')).toHaveTextContent('entre 1 y 214');
    expect(inputsOf(api, '/annotation/get_partition_proposal')).toHaveLength(1);
  });

  it('reserves nothing for a remembered size above what the level fits (E4)', async () => {
    const api = partitionApi().answer(
      '/annotation/get_batch_size_range',
      done({ min: 1, max: 30 }),
    );
    await partition(api);

    expect(await screen.findByRole('alert')).toHaveTextContent('entre 1 y 30');
    expect(paths(api)).not.toContain('/annotation/lock_partition');

    await userEvent.click(screen.getByRole('button', { name: 'Tamaño: 40 secuencias' }));
    await userEvent.clear(screen.getByRole('textbox', { name: 'Secuencias por lote' }));
    await userEvent.type(screen.getByRole('textbox', { name: 'Secuencias por lote' }), '30{Enter}');

    await proposal();
    expect(screen.queryByText(/entre 1 y 30/)).not.toBeInTheDocument();
  });

  it('leaves a level with no sequence to the words of E1, with no size to type', async () => {
    const api = partitionApi().answer('/annotation/get_batch_size_range', done({ min: 1, max: 0 }));
    await partition(api);

    await waitFor(() => {
      expect(paths(api)).toContain('/annotation/get_partition_proposal');
    });
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('reserves no new level before the core gives the sizes that fit it', async () => {
    // The core answers the first question on the sizes, and never the one on the next level.
    class SilentApi extends FakeLocalApi {
      readonly inner = partitionApi();
      #asked = 0;

      override call<P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> {
        if (path === '/annotation/get_batch_size_range' && ++this.#asked > 1) {
          return new Promise(() => undefined);
        }
        return this.inner.call(path, input);
      }
    }
    const api = new SilentApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: /^Alcance/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'RIV04' }));

    await waitFor(() => {
      expect(paths(api.inner)).toContain('/annotation/abandon_partition');
    });
    expect(inputsOf(api.inner, '/annotation/lock_partition')).toHaveLength(1);
  });

  it('releases the lock and creates nothing when nothing can enter (E1)', async () => {
    const api = partitionApi().answer(
      '/annotation/get_partition_proposal',
      done({ ...PROPOSAL, batches: [], sequences_entering: 0 }),
    );

    await partition(api);

    expect(await screen.findByText(/Ninguna secuencia puede entrar/)).toBeInTheDocument();
    expect(paths(api)).toContain('/annotation/abandon_partition');
    expect(screen.getByRole('button', { name: 'Aceptar la partición' })).toBeDisabled();
  });

  it('counts by cause why nothing can enter a level that offers no field (E1)', async () => {
    const api = partitionApi()
      .answer('/annotation/list_askable_fields', refused(409))
      .answer(
        '/annotation/list_left_out_groups',
        done([
          { reason: 'HeldByOpenBatch', count: 4 },
          { reason: 'Withdrawn', count: 1 },
        ]),
      );

    await partition(api, { draft: { ...DRAFT, fields: [] } });

    expect(await screen.findByText('En el alcance')).toBeInTheDocument();
    expect(screen.getByText('En el alcance').nextSibling).toHaveTextContent('5');
    expect(screen.getByText(/Ninguna secuencia puede entrar/)).toBeInTheDocument();
    expect(screen.queryByText(ENTERING.waiting)).not.toBeInTheDocument();
    expect(paths(api)).not.toContain('/annotation/lock_partition');
  });

  it('asks the counts with another field when the core refuses one (E1)', async () => {
    const api = new RefusingFirstFieldApi();

    await partition(api, { draft: { ...DRAFT, fields: [] } });

    expect(await screen.findByText('En el alcance')).toBeInTheDocument();
    const asked = inputsOf<Asked>(api.inner, '/annotation/list_left_out_groups');
    expect(asked.map((input) => input.request.fields)).toEqual([[SPECIES], [COUNT]]);
  });

  it('says whose lock keeps her out (E3)', async () => {
    const api = partitionApi()
      .answer('/annotation/lock_partition', refused(409, 'LevelLockedByAnotherCoordinator'))
      .answer(
        '/annotation/get_lock_conflict',
        done({
          holder: HOLDER,
          since: '2026-11-02T15:00:00Z',
          asked_fields: [],
          asked_for: { ...DRAFT_SCOPE, stations: [STATION_4] },
          shared_levels: [{ ...DRAFT_SCOPE, stations: [STATION_4] }],
        }),
      );

    await partition(api);

    // UC-06 E3.1: who, since when, what she asked for and the levels that both share.
    const since = hourOf('2026-11-02T15:00:00Z');
    expect(await screen.findByRole('alert')).toHaveTextContent(
      `Pilar Rivas reservó la estación RIV04 desde las ${since}Pidió todos los campos. Tu pedido, las estaciones RIV03 y RIV04, comparte con esa reserva la estación RIV04.`,
    );
    expect(paths(api)).not.toContain('/annotation/get_partition_proposal');
    api.answer('/annotation/lock_partition', done(undefined as never));

    await userEvent.click(screen.getByRole('button', { name: 'Esperar' }));

    await proposal();
  });

  it('marks the levels that others locked', async () => {
    const api = partitionApi().answer(
      '/annotation/list_scope_locks',
      done([
        {
          holder: HOLDER,
          since: '2026-11-02T15:00:00Z',
          asked_fields: [],
          asked_for: { ...DRAFT_SCOPE, stations: [uuid(3, 5)] },
          shared_levels: [{ ...DRAFT_SCOPE, stations: [uuid(3, 5)] }],
        },
      ]),
    );

    await partition(api);

    expect(
      await screen.findByText(
        /Pilar Rivas reservó la estación RIV05 desde las \d\d:\d\d, con todos los campos/,
      ),
    ).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: /^Alcance/ }));
    expect(
      screen.getByRole('checkbox', { name: /RIV05 ?reservada por Pilar Rivas/ }),
    ).toBeInTheDocument();
  });

  it('names the open batches that hold sequences, once (E2)', async () => {
    const api = partitionApi().answer('/annotation/get_held_sequences', done(HELD));
    await partition(api);
    const dialog = await screen.findByRole('dialog', {
      name: '6 secuencias ya están en un lote abierto',
    });
    expect(dialog).toHaveTextContent(
      'Están en MON25-0930-a1c2, que tiene Pilar Rivas: 14 de sus 40 secuencias',
    );

    await userEvent.click(within(dialog).getByRole('button', { name: 'Entendido' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('lists the media that keep sequences out (E5)', async () => {
    await partition(partitionApi());
    await proposal();
    expect(screen.getByText(/1 secuencia con un medio sin verificar/)).toBeInTheDocument();

    await userEvent.click(screen.getByText('Ver esas secuencias'));

    expect(await screen.findByText('RIV04_R1-001: sin verificar')).toBeInTheDocument();
  });

  it('offers the released set to who may read it, and asks for its scope (V3)', async () => {
    const api = partitionApi().answer(
      '/annotation/get_latest_prioritised_set',
      done({
        set: uuid(11, 1),
        count: 200,
        released_by: 'Clara Benítez',
        released_on: '2026-10-01',
        model: { model: uuid(9, 1), name: 'm', untested: false },
      }),
    );
    await partition(api, { draft: { ...DRAFT, choice: 'Survey' } });
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: /^Alcance/ }));
    await userEvent.click(screen.getByRole('radio', { name: /conjunto priorizado/ }));

    await waitFor(() => {
      expect(inputsOf<Lock>(api, '/annotation/lock_partition').at(-1)?.scope).toMatchObject({
        level: 'PrioritisedSet',
      });
    });
  });

  it('does not offer a set that her role may not read', async () => {
    await partition(partitionApi());
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: /^Alcance/ }));

    expect(screen.queryByRole('radio', { name: /conjunto priorizado/ })).not.toBeInTheDocument();
  });

  it('narrows by a filter, and takes it off again', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Día o noche: + día o noche' }));
    await userEvent.click(screen.getByRole('radio', { name: 'De noche' }));
    await userEvent.click(screen.getByRole('button', { name: 'Quitar el filtro Día o noche' }));

    await waitFor(() => {
      expect(
        inputsOf<{ request: { filters: unknown } }>(api, '/annotation/get_partition_proposal')
          .map((input) => input.request.filters)
          .slice(1),
      ).toEqual([expect.objectContaining({ day_or_night: 'Night' }), null]);
    });
  });

  it('words a partition that the core cannot cut yet, and keeps no lock for it', async () => {
    const api = partitionApi().answer('/annotation/get_partition_proposal', refused(501));
    await partition(api);

    expect(await screen.findByRole('alert')).toHaveTextContent('todavía no puede partir');
    expect(paths(api)).toContain('/annotation/abandon_partition');
  });
});

describe('the changes of the proposal (UC-06 V1, V7)', () => {
  it('sends a blind batch as blind, and shows its proposals as hidden', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('switch', { name: 'Lote 1 a ciegas' }));
    expect(screen.getAllByText('Ocultas')).toHaveLength(2);
    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));

    await waitFor(() => {
      expect(paths(api)).toContain('/annotation/accept_partition');
    });
    expect(inputsOf<Accept>(api, '/annotation/accept_partition')[0]?.batches[0]?.blind).toBe(true);
  });

  it('merges only batches that ask the same work', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();
    const merge = screen.getByRole('button', { name: 'Unir' });

    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 1' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 3' }));
    expect(merge).toBeDisabled();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 3' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 2' }));
    await userEvent.click(merge);
    expect(screen.getByText('Marca un lote para cambiarlo')).toBeInTheDocument();
    // A blind batch alone has no batch of the same work to receive its sequences.
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 3' }));
    expect(screen.getByRole('button', { name: 'Mover secuencias' })).toBeDisabled();

    await waitFor(() => {
      expect(paths(api)).toContain('/annotation/get_adjusted_proposal');
    });
    expect(
      inputsOf<{ adjustment: unknown }>(api, '/annotation/get_adjusted_proposal')[0]?.adjustment,
    ).toMatchObject({ kind: 'Merge', batches: ['b1', 'b2'] });
  });

  it('sets the difficulty she chooses', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: /Dificultad de Lote 1: Fácil/ }));
    await userEvent.click(screen.getByRole('menuitem', { name: 'Difícil' }));

    await waitFor(() => {
      expect(paths(api)).toContain('/annotation/get_adjusted_proposal');
    });
    expect(
      inputsOf<{ adjustment: unknown }>(api, '/annotation/get_adjusted_proposal')[0]?.adjustment,
    ).toMatchObject({ kind: 'OverrideDifficulty', batches: ['b1'], difficulty: 5 / 6 });
  });

  async function openMove(api: FakeLocalApi, button = 'Mover secuencias') {
    await partition(api);
    await proposal();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 2' }));
    await userEvent.click(screen.getByRole('button', { name: button }));
    const dialog = await screen.findByRole('dialog');
    await within(dialog).findByText('RIV03_R2-001');
    return dialog;
  }

  const boxes = (dialog: HTMLElement) => within(dialog).getAllByRole('checkbox').slice(1);

  it('moves to a batch of the same work, warning before the days cross', async () => {
    const api = partitionApi().answer(
      '/annotation/get_adjusted_proposal',
      done({ ...PROPOSAL, batches: BATCHES.slice(1) }),
    );
    const dialog = await openMove(api);
    within(dialog).getByRole('combobox').focus();
    await userEvent.keyboard('{Enter}');
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual([
      expect.stringContaining('Lote 1'),
      expect.stringContaining('Lote 4'),
    ]);
    await userEvent.keyboard('{Escape}');

    await userEvent.click(must(boxes(dialog)[5]));
    expect(within(dialog).getByRole('alert')).toHaveTextContent('Las fechas se cruzarán');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Mover 1 secuencia' }));

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(
      inputsOf<{ adjustment: unknown }>(api, '/annotation/get_adjusted_proposal')[0]?.adjustment,
    ).toMatchObject({
      kind: 'Move',
      batches: ['b2', 'b1'],
      sequences: [uuid(102, 5)],
      warning_confirmed: true,
    });
  });

  it('asks for her warning when the core holds the move back', async () => {
    // Without the listing the screen cannot see the days, so the core answers the question.
    const api = partitionApi()
      .answer('/annotation/get_sequence_listing', refused(501))
      .answer('/annotation/get_adjusted_proposal', done(PROPOSAL));
    await partition(api);
    await proposal();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 2' }));
    await userEvent.click(screen.getByRole('button', { name: 'Mover secuencias' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(must(boxes(dialog)[0]));
    const move = within(dialog).getByRole('button', { name: 'Mover 1 secuencia' });
    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();

    await userEvent.click(move);
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Las fechas se cruzarán');
    // Another choice of sequences asks the question anew.
    await userEvent.click(must(boxes(dialog)[1]));
    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
    await userEvent.click(must(boxes(dialog)[1]));
    await userEvent.click(move);
    await within(dialog).findByRole('alert');
    await userEvent.click(move);

    await waitFor(() => {
      expect(
        inputsOf<{ adjustment: { warning_confirmed: boolean } }>(
          api,
          '/annotation/get_adjusted_proposal',
        ).map((input) => input.adjustment.warning_confirmed),
      ).toEqual([false, false, true]);
    });
  });

  it('takes back the warning when she picks another target', async () => {
    const api = partitionApi()
      .answer('/annotation/get_sequence_listing', refused(501))
      .answer('/annotation/get_adjusted_proposal', done(PROPOSAL));
    await partition(api);
    await proposal();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 2' }));
    await userEvent.click(screen.getByRole('button', { name: 'Mover secuencias' }));
    const dialog = await screen.findByRole('dialog');
    await userEvent.click(must(boxes(dialog)[0]));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Mover 1 secuencia' }));
    await within(dialog).findByRole('alert');

    await userEvent.click(within(dialog).getByRole('combobox'));
    await userEvent.click(must(screen.getAllByRole('option')[1]));

    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
  });

  it.each([
    ['Lote 2', 'Lote 3 no está, porque es a ciegas'],
    ['Lote 3', 'Lote 1 no está, porque no es a ciegas'],
  ])('says beside the targets of %s why a batch is missing (D-513)', async (source, why) => {
    // A second blind batch, so that the blind one has a target and the line shows.
    const blind = BATCHES.map((batch, index) => ({ ...batch, blind: index >= 2 }));
    await partition(
      partitionApi().answer(
        '/annotation/get_partition_proposal',
        done({ ...PROPOSAL, batches: blind }),
      ),
    );
    await proposal();

    await userEvent.click(screen.getByRole('checkbox', { name: `Marcar ${source}` }));
    await userEvent.click(screen.getByRole('button', { name: 'Mover secuencias' }));

    expect(await screen.findByRole('dialog')).toHaveTextContent(why);
  });

  it('names the other fields as the reason when a batch asks different work (D-513)', async () => {
    const mixed = BATCHES.map((batch, index) => ({
      ...batch,
      blind: false,
      fields: index === 3 ? [SPECIES] : [SPECIES, COUNT],
    }));
    await partition(
      partitionApi().answer(
        '/annotation/get_partition_proposal',
        done({ ...PROPOSAL, batches: mixed }),
      ),
    );
    await proposal();

    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 1' }));
    await userEvent.click(screen.getByRole('button', { name: 'Mover secuencias' }));

    expect(await screen.findByRole('dialog')).toHaveTextContent(
      'igual de ciegos: Lote 4 no está, porque pide otros campos.',
    );
  });

  it('asks no warning about days for a split, which joins no other batch', async () => {
    const dialog = await openMove(partitionApi(), 'Dividir');

    await userEvent.click(must(boxes(dialog)[5]));

    expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
  });

  it('splits no batch of a single sequence', async () => {
    const one = BATCHES.map((batch) => ({ ...batch, sequences: batch.sequences.slice(0, 1) }));
    await partition(
      partitionApi().answer(
        '/annotation/get_partition_proposal',
        done({ ...PROPOSAL, batches: one }),
      ),
    );
    await proposal();

    await userEvent.click(screen.getByRole('checkbox', { name: 'Marcar Lote 2' }));

    expect(screen.getByRole('button', { name: 'Dividir' })).toBeDisabled();
  });

  it('never lets a move empty a batch', async () => {
    const dialog = await openMove(partitionApi());

    await userEvent.click(within(dialog).getByRole('checkbox', { name: 'Marcar las 36 que ves' }));

    expect(within(dialog).getByRole('button', { name: 'Mover 36 secuencias' })).toBeDisabled();
  });

  it('splits a run that the shift key marks', async () => {
    const api = partitionApi().answer(
      '/annotation/get_adjusted_proposal',
      done({ ...PROPOSAL, batches: BATCHES.slice(1) }),
    );
    const dialog = await openMove(api, 'Dividir');
    const user = userEvent.setup();

    await user.click(must(boxes(dialog)[0]));
    await user.keyboard('{Shift>}');
    await user.click(must(boxes(dialog)[2]));
    await user.keyboard('{/Shift}');
    await user.click(within(dialog).getByRole('button', { name: 'Separar 3 secuencias' }));

    await waitFor(() => {
      expect(paths(api)).toContain('/annotation/get_adjusted_proposal');
    });
    expect(
      inputsOf<{ adjustment: unknown }>(api, '/annotation/get_adjusted_proposal')[0]?.adjustment,
    ).toMatchObject({ kind: 'Split', batches: ['b2'] });
  });

  it('keeps the dialog open when the core refuses the change', async () => {
    const api = partitionApi().answer('/annotation/get_adjusted_proposal', refused(422));
    const dialog = await openMove(api, 'Dividir');

    await userEvent.click(must(boxes(dialog)[0]));
    await userEvent.click(within(dialog).getByRole('button', { name: 'Separar 1 secuencia' }));

    expect(await within(dialog).findByText('PACHA no hizo el cambio.')).toBeInTheDocument();
  });
});

describe('the acceptance (UC-06 main.3, main.4, E6, V4)', () => {
  it('creates the batches of the proposal and shows their codes', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));

    expect(await screen.findByRole('heading', { name: 'Se crearon 4 lotes' })).toBeInTheDocument();
    expect(screen.getByText('MON25-1002-7f30')).toBeInTheDocument();
    const [sent] = inputsOf<Accept>(api, '/annotation/accept_partition');
    expect(sent?.batch_size).toBe(40);
    expect(sent?.batches).toHaveLength(4);
    expect(sent?.lock).toBe(inputsOf<Lock>(api, '/annotation/lock_partition')[0]?.lock);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('says when another coordinator arrived first', async () => {
    const api = partitionApi().answer(
      '/annotation/get_partition_result',
      done({
        batches: CREATED,
        counted: false,
        earlier_act: 'lote de otra coordinadora',
        answers_discarded: 0,
        assignments_closed: [],
        fields_reopened: 0,
        sequences_freed: 0,
      }),
    );
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      /sin contar.*lote de otra coordinadora/,
    );
    expect(
      screen.getByRole('heading', { name: CREATED_TEXTS.notCountedTitle }),
    ).toBeInTheDocument();
    expect(screen.queryByText(CREATED_TEXTS.subtitle)).not.toBeInTheDocument();
  });

  it('says that it proposed again only once the new proposal is on the screen (E6)', async () => {
    const api = new TakenLevelApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));

    // The banner of the lapsed lock names who took the level meanwhile (frame 925:142754).
    expect(await screen.findByRole('alert')).toHaveTextContent(
      /Tu reserva de las estaciones RIV03 y RIV04 venció.*Pilar Rivas reservó.*Aceptaste a las \d\d:\d\d y PACHA no creó ningún lote/,
    );
    // The lock lapsed ten minutes after the computer went silent, not at that hour (D-904).
    expect(screen.getByRole('alert')).toHaveTextContent(
      /responder a las (\d\d:\d\d), y tu reserva venció a las (?!\1)\d\d:\d\d/,
    );
    expect(screen.queryByText(/PACHA volvió a reservar/)).not.toBeInTheDocument();
  });

  it('warns that the model is untested', async () => {
    await partition(
      partitionApi().answer(
        '/annotation/get_partition_proposal',
        done({ ...PROPOSAL, model_unproven: true }),
      ),
    );

    expect(await screen.findByText(TABLE.unproven)).toBeInTheDocument();
  });

  it('locks and proposes again after the lock lapsed, and creates nothing (E6)', async () => {
    const api = partitionApi().answer(
      '/annotation/accept_partition',
      refused(409, 'PartitionLockLapsed'),
    );
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));

    expect(await screen.findByText(/PACHA volvió a reservar.*No cambió nada/)).toBeInTheDocument();
    await waitFor(() => {
      expect(inputsOf(api, '/annotation/get_partition_proposal')).toHaveLength(2);
    });
    const locks = inputsOf<Lock>(api, '/annotation/lock_partition');
    expect(locks[1]?.lock).not.toBe(locks[0]?.lock);
    expect(paths(api)).not.toContain('/annotation/get_partition_result');
  });

  it('marks the lock alive while the proposal is open, and yields it to an earlier one', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const api = partitionApi();
    await partition(api, { timing: { heartbeatMs: BEAT, clock: () => 0 } });
    await proposal();
    await pass(2 * BEAT);
    const locks = inputsOf<Lock>(api, '/annotation/lock_partition');
    expect(locks.length).toBeGreaterThan(2);
    expect(new Set(locks.map((call) => call.lock)).size).toBe(1);

    act(() => {
      api.answer('/annotation/lock_partition', refused(409, 'LevelLockedByAnotherCoordinator'));
      api.answer('/annotation/get_lock_conflict', refused(404));
    });
    await pass(BEAT);

    expect(screen.getByText(/Otra coordinadora reservó/)).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: /Propuesta/ })).not.toBeInTheDocument();
  });

  it('releases the lock and goes back when she abandons (V4)', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Abandonar' }));

    expect(await screen.findByText('Todavía no hay lotes')).toBeInTheDocument();
    expect(paths(api)).toContain('/annotation/abandon_partition');
  });

  it('releases the lock when she leaves the screen', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    cleanup();

    await waitFor(() => {
      expect(paths(api)).toContain('/annotation/abandon_partition');
    });
  });
});

describe('what the sentence asks', () => {
  it('starts with the only survey and the size she used last', async () => {
    await partition(partitionApi(), { draft: { ...DRAFT, survey: undefined, size: '' } });

    expect(
      await screen.findByRole('button', { name: 'Campaña: Monitoreo 2025' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Tamaño: 40 secuencias' })).toBeInTheDocument();
  });

  it('asks no field that the scope refuses', async () => {
    const api = partitionApi();

    await partition(api, { draft: { ...DRAFT, fields: [NEST, SPECIES] } });
    await proposal();

    const sent = inputsOf<Asked>(api, '/annotation/get_partition_proposal');
    expect(sent.at(-1)?.request.fields).toEqual([SPECIES]);
  });

  it('sends the period she gives, and each filter in its own type', async () => {
    const api = partitionApi();
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Periodo: cualquier periodo' }));
    fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2025-05-01' } });
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2025-06-30' } });
    await userEvent.click(screen.getByRole('button', { name: 'Usar este periodo' }));
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: 'Dificultad: + dificultad' }));
    await userEvent.click(screen.getByRole('radio', { name: 'Media' }));
    await userEvent.click(screen.getByRole('button', { name: /^Especies con individuos:/ }));
    await userEvent.click(screen.getByRole('radio', { name: /Solo las especies/ }));

    await waitFor(() => {
      const request = inputsOf<Asked>(api, '/annotation/get_partition_proposal').at(-1)?.request;
      expect(request?.period).toEqual({ start: '2025-05-01', end: '2025-06-30' });
      expect(request?.filters).toMatchObject({ difficulty: 0.5, individually_identified: true });
    });
  });

  it('forgets the stations and fields of the survey she leaves', async () => {
    const api = partitionApi().answer(
      '/field_register/list_surveys',
      done([
        { survey: must(DRAFT.survey), name: 'Monitoreo 2025' },
        { survey: uuid(2, 2), name: 'Monitoreo 2026' },
      ] as never),
    );
    await partition(api);
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: /^Campaña/ }));
    await userEvent.click(screen.getByRole('radio', { name: 'Monitoreo 2026' }));

    expect(
      await screen.findByRole('button', { name: 'Alcance: elige el alcance' }),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /^Alcance/ }));
    await userEvent.click(screen.getByRole('radio', { name: 'toda la campaña' }));
    expect(await screen.findByRole('checkbox', { name: /Especie/ })).not.toBeChecked();
  });

  it('does not count her own lock as one of another coordinator', async () => {
    const api = partitionApi().answer(
      '/annotation/list_scope_locks',
      done([
        {
          holder: COORDINATOR,
          since: '2026-11-02T15:00:00Z',
          asked_fields: [],
          asked_for: null as never,
          shared_levels: [],
        },
      ]),
    );

    await partition(api);
    await proposal();

    expect(screen.queryByText(/está reservad/)).not.toBeInTheDocument();
  });
});

describe('the lock and the answers of the core', () => {
  it('counts down the lock while the core stops answering', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let now = 0;
    const api = partitionApi();
    await partition(api, { timing: { heartbeatMs: BEAT, clock: () => now } });
    await proposal();
    expect(screen.getByText(/quedan 10:00/)).toBeInTheDocument();

    api.answer('/annotation/lock_partition', { outcome: CallOutcome.CoreUnavailable });
    const marks = inputsOf(api, '/annotation/lock_partition').length;
    await pass(BEAT);
    expect(inputsOf(api, '/annotation/lock_partition').length).toBeGreaterThan(marks);
    now = 48_000;
    await pass(BEAT);

    expect(screen.getByText(/quedan 9:12/)).toBeInTheDocument();
  });

  it('restarts the countdown with each mark that the core takes', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let now = 0;
    await partition(partitionApi(), { timing: { heartbeatMs: 500, clock: () => now } });
    await proposal();

    now = 300_000;
    await pass(2000);

    expect(screen.getByText(/quedan 10:00/)).toBeInTheDocument();
  });

  it('counts again from the moment a new sentence marks the lock', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let now = 0;
    const api = partitionApi();
    await partition(api, { timing: { heartbeatMs: 600_000, clock: () => now } });
    await proposal();

    now = 300_000;
    await userEvent.click(screen.getByRole('button', { name: 'Tamaño: 40 secuencias' }));
    await userEvent.clear(screen.getByRole('textbox', { name: 'Secuencias por lote' }));
    await userEvent.type(screen.getByRole('textbox', { name: 'Secuencias por lote' }), '30{Enter}');
    await waitFor(() => {
      expect(inputsOf(api, '/annotation/get_partition_proposal')).toHaveLength(2);
    });
    await pass(2000);

    expect(screen.getByText(/quedan 10:00/)).toBeInTheDocument();
  });

  it('says that nothing can enter when the core offers no field for that reason', async () => {
    await partition(partitionApi().answer('/annotation/list_askable_fields', refused(409)));

    expect(await screen.findByText(FAILURES.nothingEnters)).toBeInTheDocument();
  });

  it('does not send a proposal whose sentence changed before its turn to be accepted', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const api = new GatedMarkApi();
    await partition(api, { timing: { heartbeatMs: BEAT, clock: () => 0 } });
    await proposal();
    await pass(BEAT);
    expect(api.marks).toBeGreaterThan(1);

    await userEvent.click(screen.getByRole('button', { name: /^Criterio/ }));
    await userEvent.click(screen.getByRole('radio', { name: 'azar' }));
    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));
    act(() => {
      api.open();
    });

    await waitFor(() => {
      expect(inputsOf(api.inner, '/annotation/get_partition_proposal')).toHaveLength(2);
    });
    await proposal();
    expect(paths(api.inner)).not.toContain('/annotation/accept_partition');
    expect(screen.getByRole('button', { name: 'Aceptar la partición' })).not.toHaveAttribute(
      'aria-busy',
      'true',
    );
  });

  it('shows the codes that the list of created batches gives', async () => {
    const listed = CREATED.map((batch) => ({ ...batch, code: `${batch.code}-b` }));
    await partition(partitionApi().answer('/annotation/list_created_batches', done(listed)));
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));

    expect(await screen.findByText('MON25-1002-7f30-b')).toBeInTheDocument();
  });

  it('shows the batches of the result when the list of them fails', async () => {
    await partition(partitionApi().answer('/annotation/list_created_batches', refused(500)));
    await proposal();

    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));

    expect(await screen.findByText('MON25-1002-7f30')).toBeInTheDocument();
  });

  it('drops a sentence that she changes while the batches are written', async () => {
    const api = new GatedApi();
    await partition(api);
    await proposal();
    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la partición' }));
    expect(screen.getByRole('button', { name: 'Aceptar la partición' })).toHaveAttribute(
      'aria-busy',
      'true',
    );

    await userEvent.click(screen.getByRole('button', { name: /^Criterio/ }));
    await userEvent.click(screen.getByRole('radio', { name: 'azar' }));
    act(() => {
      api.open();
    });

    await screen.findByRole('heading', { name: 'Se crearon 4 lotes' });
    expect(inputsOf(api.inner, '/annotation/lock_partition')).toHaveLength(1);
    expect(screen.getByRole('heading', { name: 'Se crearon 4 lotes' })).toBeInTheDocument();
  });
});

const DRAFT_SCOPE = {
  kind: 'Annotation' as const,
  level: 'Stations' as const,
  survey: null,
  stations: [] as string[],
  deployments: [] as string[],
  prioritised_set: null,
  batches: [] as string[],
};

describe('what the screen reads before it proposes', () => {
  it.each([
    '/field_register/list_surveys',
    '/annotation/list_observation_fields',
    '/field_register/list_cameras',
    '/annotation/get_last_batch_size',
  ] as const)('says why it cannot start when %s is refused', async (path) => {
    await partition(partitionApi().answer(path, refused(403)));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURES.role);
  });

  it('says that the field names cannot be read while the core has not built that read', async () => {
    await partition(partitionApi().answer('/annotation/list_observation_fields', refused(501)));

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURES.noFieldNames);
  });

  it.each([
    [403, FAILURES.role],
    [404, FAILURES.unknown],
    [501, FAILURES.notBuilt],
    [503, FAILURES.unavailable],
    [500, FAILURES.fault],
  ])('words a refusal of status %i', (status, words) => {
    expect(failureText({ outcome: CallOutcome.Refused, refusal: { status } })).toBe(words);
  });

  it('tells a call that never left apart from a core that does not answer', () => {
    expect(failureText({ outcome: CallOutcome.NotSent })).toBe(FAILURES.notSent);
    expect(failureText({ outcome: CallOutcome.CoreUnavailable })).toBe(FAILURES.noCore);
  });

  it('asks for no counts while the sentence names one day of its period', async () => {
    const api = partitionApi().answer('/annotation/list_askable_fields', refused(409));

    await partition(api, { draft: { ...DRAFT, fields: [], from: '2025-05-01' } });

    expect(await screen.findByText(FAILURES.nothingEnters)).toBeInTheDocument();
    expect(paths(api)).not.toContain('/annotation/list_left_out_groups');
  });
});
