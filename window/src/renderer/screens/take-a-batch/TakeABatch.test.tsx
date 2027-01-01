import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import {
  ANNOTATOR,
  ASSIGNMENT_ID,
  assignmentOf,
  BatchesCore,
  mainFlowSetup,
  OFFERS,
  offerOf,
  RECOMMENDED,
  REVIEW_NOBODY,
  SPANNING,
} from './fixtures.ts';
import { TakeABatch, type TakeABatchProps } from './TakeABatch.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { TAKEN } from './texts.ts';

const GIB = 1024 ** 3;

class SilentResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

// The waits of the real screen are 3 s and 10 s; a test gives 0 so each step runs at once.
function show(
  api: LocalApi,
  props: TakeABatchProps = { settleMs: 0, retryMs: 0 },
  signedIn = true,
): ReturnType<typeof userEvent.setup> {
  render(
    <CurrentPersonProvider person={signedIn ? ANNOTATOR : undefined}>
      <LocalApiProvider api={api}>
        <TakeABatch {...props} />
      </LocalApiProvider>
    </CurrentPersonProvider>,
  );
  return userEvent.setup();
}

async function listShown(): Promise<void> {
  await screen.findByRole('heading', { name: 'Elige tu próximo lote' });
  await screen.findByRole('radiogroup', { name: 'Lotes que puedes tomar' });
}

function rowOf(code: string): HTMLElement {
  return screen.getByRole('radio', { name: new RegExp(code, 'u') });
}

async function take(user: ReturnType<typeof userEvent.setup>): Promise<void> {
  await user.click(screen.getByRole('button', { name: 'Tomar este lote' }));
}

describe('the list (UC-01 main flow, steps 1 and 2)', () => {
  it('shows the offers, the recommended batch first and the others under their heading', async () => {
    const core = new BatchesCore();
    show(core);

    await listShown();

    expect(
      screen.getByText(
        'Hay 5 lotes con secuencias que aún no respondiste. Puedes tener uno a la vez.',
      ),
    ).toBeInTheDocument();
    const rows = screen
      .getAllByRole('radio')
      .filter((radio) => radio.className.includes('offer-row'));
    expect(rows.map((row) => /RIV25-\d{4}-[0-9a-f]{4}/u.exec(row.textContent)?.[0])).toStrictEqual(
      OFFERS.map((offer) => offer.code),
    );
    expect(screen.getByText('Recomendado para ti', { selector: 'p' })).toBeInTheDocument();
    expect(screen.getByText('Los demás lotes')).toBeInTheDocument();
    expect(core.callsTo('/annotation/list_offered_batches')).toBe(1);
    expect(core.calls[0]?.input).toStrictEqual({ annotator: ANNOTATOR, filter: 'All' });
  });

  it('names both deployments of a batch in its row and in its detail (UC-01 main.2)', async () => {
    const setup = mainFlowSetup();
    setup.offers = [SPANNING, ...OFFERS.slice(1)];
    show(new BatchesCore(setup));

    await listShown();

    const names = 'Despliegues: RIV03 CAM 031 2025-06-20 y RIV04 CAM 044 2025-06-28';
    expect(rowOf(SPANNING.code)).toHaveTextContent(names);
    expect(screen.getByRole('region', { name: 'Detalle del lote' })).toHaveTextContent(names);
  });

  it('names a code once for each of two deployments that share it (UC-13 E3)', async () => {
    const shared = 'RIV03 CAM 031 2025-06-20';
    const setup = mainFlowSetup();
    setup.offers = [{ ...SPANNING, deployment_codes: [shared, shared] }, ...OFFERS.slice(1)];
    const user = show(new BatchesCore(setup));
    await listShown();
    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    const names = `Despliegues: ${shared} y ${shared}`;
    expect(rowOf(SPANNING.code)).toHaveTextContent(names);
    expect(detail).toHaveTextContent(names);

    await user.click(rowOf('RIV25-1008-d21c'));

    expect(detail).toHaveTextContent('Despliegue: RIV20 CAM 052 2025-06-20');
    expect(detail).not.toHaveTextContent(shared);
  });

  it('writes each row with its survey, cameras, period, figures and difficulty', async () => {
    show(new BatchesCore());

    await listShown();

    const row = rowOf('RIV25-1003-0d4e');
    expect(within(row).getByText('Monitoreo 2025 · RIV03 · 20–25 jun')).toBeInTheDocument();
    expect(row).toHaveTextContent('Despliegue: RIV03 CAM 031 2025-06-20');
    expect(within(row).getByText('12 secuencias')).toBeInTheDocument();
    expect(within(row).getByText('≈ 25 min')).toBeInTheDocument();
    expect(within(row).getByText('Noche 0 %')).toBeInTheDocument();
    expect(within(row).getByText('Sin propuestas')).toBeInTheDocument();
    expect(within(row).getByText('Medio')).toBeInTheDocument();
    expect(within(rowOf('RIV25-1008-d21c')).getByText('≈ 1 h 5 min')).toBeInTheDocument();
    expect(within(rowOf('RIV25-1008-d21c')).getByText('Difícil')).toBeInTheDocument();
  });

  it('shows the recommended batch in the detail with the reason that decided', async () => {
    show(new BatchesCore());

    await listShown();

    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    expect(within(detail).getByRole('heading', { name: RECOMMENDED.code })).toBeInTheDocument();
    expect(within(detail).getByText('Recomendado para ti')).toBeInTheDocument();
    expect(
      within(detail).getByRole('heading', { name: 'Por qué te lo recomendamos' }),
    ).toBeInTheDocument();
    expect(within(detail).getByText('3 · Decide:')).toBeInTheDocument();
    expect(within(detail).getAllByText(/^no decidió;/u)).toHaveLength(2);
    expect(within(detail).getAllByRole('listitem')).toHaveLength(3);
  });

  it('names the method of the time estimate in plain words', async () => {
    show(new BatchesCore());

    await listShown();

    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    expect(within(detail).getByText('Unos 20 min')).toBeInTheDocument();
    expect(within(detail).getByText('24 × tu mediana de 50 s con propuestas')).toBeInTheDocument();
  });

  it("shows the media size and the disk's free space in the detail and the chip", async () => {
    show(new BatchesCore());

    await listShown();

    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    expect(await within(detail).findByText('0,6 GB')).toBeInTheDocument();
    expect(within(detail).getByText('De tus 3,1 GB libres')).toBeInTheDocument();
    expect(screen.getByText('3,1 GB libres en esta computadora')).toBeInTheDocument();
  });

  it('promises no time for a batch that nobody has timed, in its row, its detail and «Lote tomado»', async () => {
    const untimed = offerOf(RECOMMENDED.code, {
      recommended_by: 'ShortestTime',
      expected_duration: 'PT0S',
      duration_terms: {
        with_proposals: { sequences: 24, median_time: null, own_median: false },
        without_proposals: { sequences: 0, median_time: null, own_median: false },
      },
    });
    const core = new BatchesCore();
    core.setup.offers = [untimed];
    const user = show(core);
    await listShown();
    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    expect(
      within(detail).getByText('24 × una mediana por medir con propuestas'),
    ).toBeInTheDocument();
    expect(within(detail).getByText('—')).toBeInTheDocument();
    expect(screen.queryByText(/≈/u)).toBeNull();

    await take(user);

    await screen.findByRole('heading', { level: 1, name: `El lote ${untimed.code} es tuyo` });
    expect(screen.getByText('Puedes dejar una para luego y volver a ella.')).toBeInTheDocument();
  });

  it('leaves out «Este lote te pide» for a batch that asks her no field', async () => {
    const core = new BatchesCore();
    core.setup.offers = [offerOf(RECOMMENDED.code, { asked_fields: [] })];

    show(core);
    await listShown();

    expect(screen.queryByText('Este lote te pide')).toBeNull();
  });

  it('writes the fields that the batch asks and the order of the other batches', async () => {
    show(new BatchesCore());

    await listShown();

    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    expect(within(detail).getByText('Especie, cuántos y qué hace')).toBeInTheDocument();
    expect(screen.getByText('En el orden de la recomendación')).toBeInTheDocument();
  });

  it('changes the detail to the batch she chooses and drops the reasons for a batch that is not recommended', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();

    await user.click(rowOf('RIV25-1008-d21c'));

    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    expect(within(detail).getByRole('heading', { name: 'RIV25-1008-d21c' })).toBeInTheDocument();
    expect(within(detail).queryByText('Por qué te lo recomendamos')).toBeNull();
    expect(within(detail).queryByText('Recomendado para ti')).toBeNull();
    expect(within(detail).getByText('2 personas')).toBeInTheDocument();
    expect(within(detail).getByText('66 % de las fotos y videos')).toBeInTheDocument();
    expect(core.callsTo('/annotation/take_batch')).toBe(0);
  });

  it('says «Nadie aún» for a batch that nobody holds and counts one person', async () => {
    const user = show(new BatchesCore());
    await listShown();
    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    expect(within(detail).getByText('Nadie aún')).toBeInTheDocument();

    await user.click(rowOf('RIV25-1003-0d4e'));

    expect(within(detail).getByText('1 persona')).toBeInTheDocument();
  });

  it('leaves out the survey name and the cameras that the core cannot name', async () => {
    const setup = mainFlowSetup();
    setup.namesUnknown = true;
    show(new BatchesCore(setup));

    await listShown();

    expect(within(rowOf('RIV25-1003-0d4e')).getByText('20–25 jun')).toBeInTheDocument();
  });
});

describe('the filters (UC-01 V3)', () => {
  it('counts each chip from the offers and shows the rule of night and proposals', async () => {
    show(new BatchesCore());
    await listShown();

    const chips = screen.getByRole('radiogroup', { name: 'Filtrar los lotes' });

    expect(within(chips).getByRole('radio', { name: 'Todos 5' })).toBeChecked();
    expect(within(chips).getByRole('radio', { name: 'De día 3' })).toBeInTheDocument();
    expect(within(chips).getByRole('radio', { name: 'De noche 2' })).toBeInTheDocument();
    expect(within(chips).getByRole('radio', { name: 'Con propuestas 3' })).toBeInTheDocument();
    expect(within(chips).getByRole('radio', { name: 'Sin propuestas 2' })).toBeInTheDocument();
    expect(
      screen.getByText(/5 de 5 lotes · un lote es de noche cuando más de la mitad de sus fotos/u),
    ).toBeInTheDocument();
  });

  it('asks the core for the day batches, recommends again among them and records nothing', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();

    await user.click(screen.getByRole('radio', { name: 'De noche 2' }));

    await waitFor(() => {
      expect(core.calls.at(-3)?.input).toStrictEqual({ annotator: ANNOTATOR, filter: 'Night' });
    });
    await waitFor(() => {
      expect(screen.getByText(/2 de 5 lotes/u)).toBeInTheDocument();
    });
    expect(screen.queryByRole('radio', { name: new RegExp(RECOMMENDED.code, 'u') })).toBeNull();
    // Among the night batches, the shortest is RIV25-1009-e60a (45 min against 1 h 5 min).
    const detail = screen.getByRole('region', { name: 'Detalle del lote' });
    expect(within(detail).getByRole('heading', { name: 'RIV25-1009-e60a' })).toBeInTheDocument();
    expect(within(detail).getByText('Recomendado para ti')).toBeInTheDocument();
    expect(core.callsTo('/annotation/take_batch')).toBe(0);
    expect(screen.getByRole('radio', { name: 'Todos 5' })).toBeInTheDocument();
  });

  it('returns the whole list when she asks for all again', async () => {
    const user = show(new BatchesCore());
    await listShown();
    await user.click(screen.getByRole('radio', { name: 'De noche 2' }));
    await screen.findByText(/2 de 5 lotes/u);

    await user.click(screen.getByRole('radio', { name: 'Todos 5' }));

    await screen.findByText(/5 de 5 lotes/u);
    expect(
      within(screen.getByRole('region', { name: 'Detalle del lote' })).getByRole('heading', {
        name: RECOMMENDED.code,
      }),
    ).toBeInTheDocument();
  });

  it('says that no batch matches a filter while other batches exist', async () => {
    const setup = mainFlowSetup();
    setup.offers = OFFERS.filter((offer) => offer.night_share <= 0.5);
    const user = show(new BatchesCore(setup));
    await listShown();

    await user.click(screen.getByRole('radio', { name: /^De noche/u }));

    expect(await screen.findByText(/Ningún lote coincide con este filtro/u)).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Detalle del lote' })).toBeNull();
  });
});

describe('taking a batch (UC-01 main flow, steps 3 and 4)', () => {
  it('takes the recommended batch, reads the result and shows the new assignment', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();

    await take(user);

    expect(
      await screen.findByRole('heading', { level: 1, name: `El lote ${RECOMMENDED.code} es tuyo` }),
    ).toHaveFocus();
    expect(screen.getAllByText('Asignación emitida')).toHaveLength(2);
    expect(
      screen.getByText(/24 secuencias te esperan\. Sus fotos y videos, 0,6 GB,/u),
    ).toBeInTheDocument();
    const taken = core.calls.filter((call) => call.path === '/annotation/take_batch');
    expect(taken.map((call) => call.input)).toStrictEqual([
      { holder: ANNOTATOR, batch: RECOMMENDED.batch },
    ]);
    expect(core.callsTo('/annotation/get_take_result')).toBe(1);
    expect(
      core.calls.some(
        (call) =>
          call.path === '/annotation/get_open_assignment' &&
          JSON.stringify(call.input) === JSON.stringify({ holder: ANNOTATOR, kind: 'annotation' }),
      ),
    ).toBe(true);
  });

  it('lists what follows: four steps, each with its state in words', async () => {
    const user = show(new BatchesCore());
    await listShown();

    await take(user);

    const list = await screen.findByRole('list', { name: TAKEN.next });
    const steps = within(list).getAllByRole('listitem');
    expect(steps.map((step) => step.textContent)).toStrictEqual([
      expect.stringMatching(/^Hecho: Asignación emitida/u),
      expect.stringMatching(
        /^En curso: Fotos y videos llegando0,4 de 0,6 GB\. Puedes empezar con las secuencias que ya llegaron\./u,
      ),
      expect.stringMatching(/^Pendiente: Anotar 24 secuenciasUnos 20 min a tu ritmo\./u),
      expect.stringMatching(/^Pendiente: Terminar el lote/u),
    ]);
  });

  it('takes the batch she chose and not the recommended one', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    await user.click(rowOf('RIV25-1003-0d4e'));

    await take(user);

    await screen.findByRole('heading', { level: 1, name: 'El lote RIV25-1003-0d4e es tuyo' });
    expect(core.calls.find((call) => call.path === '/annotation/take_batch')?.input).toStrictEqual({
      holder: ANNOTATOR,
      batch: OFFERS[1]?.batch,
    });
  });

  it('offers «Empezar a anotar» only when a screen can start the work', async () => {
    const onStart = vi.fn();
    const user = show(new BatchesCore(), { settleMs: 0, retryMs: 0, onStart });
    await listShown();
    await take(user);
    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });

    await user.click(screen.getByRole('button', { name: 'Empezar a anotar' }));

    expect(onStart).toHaveBeenCalledTimes(1);
    expect(onStart).toHaveBeenCalledWith(assignmentOf(RECOMMENDED));
  });

  it('shows no start button while no screen can start the work', async () => {
    const user = show(new BatchesCore());
    await listShown();
    await take(user);
    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });

    expect(screen.queryByRole('button', { name: 'Empezar a anotar' })).toBeNull();
  });

  it('sends one take however many times she presses the button while it runs', async () => {
    const core = new BatchesCore();
    let release: (() => void) | undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    const slow: LocalApi = {
      call: async <P extends OperationPath>(
        path: P,
        input: OperationInput<P>,
      ): Promise<OperationResult<P>> => {
        if (path === '/annotation/take_batch') {
          await gate;
        }
        return core.call(path, input);
      },
      onListChanged: () => () => undefined,
    };
    const user = show(slow);
    await listShown();

    await take(user);
    await take(user);
    await take(user);
    release?.();

    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });
    expect(core.callsTo('/annotation/take_batch')).toBe(1);
  });
});

describe('the media of the new assignment arrive (UC-01 main flow, step 4)', () => {
  const TAKEN_HEADING = { level: 1, name: `El lote ${RECOMMENDED.code} es tuyo` } as const;

  async function taken(
    api: LocalApi,
    props: TakeABatchProps = { settleMs: 0, retryMs: 0 },
  ): Promise<ReturnType<typeof userEvent.setup>> {
    const user = show(api, props);
    await listShown();
    await take(user);
    await screen.findByRole('heading', TAKEN_HEADING);
    return user;
  }

  function stepOf(title: RegExp): HTMLElement {
    return screen.getByText(title).closest('li') ?? screen.getByText(title);
  }

  it('asks for the media of her new assignment, with her and the assignment as input', async () => {
    const core = new BatchesCore();

    await taken(core);

    await screen.findByText('Descargando 0,4 de 0,6 GB');
    const asked = core.calls.filter((call) => call.path === '/media/get_media_wait');
    expect(asked.map((call) => call.input)).toStrictEqual([
      { annotator: ANNOTATOR, assignment: ASSIGNMENT_ID },
    ]);
  });

  it('shows a part of the media: the two figures, a bar at two thirds and the step under way', async () => {
    await taken(new BatchesCore());

    await screen.findByText('Descargando 0,4 de 0,6 GB');

    const bar = screen.getByRole('progressbar', { name: 'Avance de la descarga del lote' });
    expect(bar).toHaveAttribute('aria-valuenow', '67');
    const step = stepOf(/^Fotos y videos llegando$/u);
    expect(step.textContent).toBe(
      'En curso: Fotos y videos llegando0,4 de 0,6 GB. Puedes empezar con las secuencias que ya llegaron.',
    );
    expect(screen.getByText(/ya están llegando a esta computadora/u)).toBeInTheDocument();
  });

  it('shows an empty bar while nothing has arrived', async () => {
    const setup = mainFlowSetup();
    setup.mediaToCome = { sequences: 24, bytes: Math.round(0.6 * GIB) };
    await taken(new BatchesCore(setup), { settleMs: 0, retryMs: 0, onStart: vi.fn() });

    await screen.findByText('Descargando 0 MB de 0,6 GB');

    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '0');
    expect(screen.getByRole('button', { name: 'Empezar a anotar' })).toBeEnabled();
  });

  it('shows a full bar and the step done once every medium has arrived', async () => {
    const setup = mainFlowSetup();
    setup.mediaToCome = { sequences: 0, bytes: 0 };
    await taken(new BatchesCore(setup));

    await screen.findByText('Llegaron los 0,6 GB de fotos y videos');

    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '100');
    expect(stepOf(/^Fotos y videos llegaron$/u).textContent).toBe(
      'Hecho: Fotos y videos llegaron0,6 GB. Ya puedes anotar todo el lote.',
    );
    expect(
      screen.getByText(/Sus fotos y videos, 0,6 GB, ya están en esta computadora/u),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Descargando/u)).toBeNull();
  });

  it('reads again at each change of the background work and shows the new figures', async () => {
    const core = new BatchesCore();
    await taken(core);
    await screen.findByText('Descargando 0,4 de 0,6 GB');
    core.setup.mediaToCome = { sequences: 2, bytes: Math.round(0.1 * GIB) };

    act(() => {
      core.announce(ShellList.BackgroundTasks);
    });

    await screen.findByText('Descargando 0,5 de 0,6 GB');
    expect(core.callsTo('/media/get_media_wait')).toBe(2);
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '83');
  });

  it('turns the bar full and the step done when a later read finds every medium', async () => {
    const core = new BatchesCore();
    await taken(core);
    await screen.findByText('Descargando 0,4 de 0,6 GB');
    core.setup.mediaToCome = { sequences: 0, bytes: 0 };

    act(() => {
      core.announce(ShellList.BackgroundTasks);
    });

    await screen.findByText('Llegaron los 0,6 GB de fotos y videos');
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '100');
    expect(stepOf(/^Fotos y videos llegaron$/u).textContent).toMatch(/^Hecho: /u);
  });

  it('ignores a change of another list', async () => {
    const core = new BatchesCore();
    await taken(core);
    await screen.findByText('Descargando 0,4 de 0,6 GB');

    // A listener that reads calls the core before `announce` returns, so no wait is needed.
    act(() => {
      core.announce(ShellList.Notices);
    });

    expect(core.callsTo('/media/get_media_wait')).toBe(1);
  });

  it('reads no more while the page stays open, since it sets no timer of its own', async () => {
    // The clock moves with real time, so the waits of the test still end, and the test moves it
    // ahead by ten minutes without waiting for them.
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const core = new BatchesCore();
    await taken(core);
    await screen.findByText('Descargando 0,4 de 0,6 GB');

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10 * 60 * 1000);
    });

    expect(core.callsTo('/media/get_media_wait')).toBe(1);
  });

  it('stops following the background work when the page goes away', async () => {
    const core = new BatchesCore();
    await taken(core);
    await screen.findByText('Descargando 0,4 de 0,6 GB');
    await screen.findByRole('img', { name: TAKEN.photo });
    // The read of the media, of the next sequence and of the photo each follow the changes.
    expect(core.listenerCount).toBe(3);

    cleanup();

    expect(core.listenerCount).toBe(0);
  });

  it('gives the size alone, and no bar, when the read fails', async () => {
    const setup = mainFlowSetup();
    setup.mediaWaitFails = true;
    const core = new BatchesCore(setup);

    await taken(core, { settleMs: 0, retryMs: 0, onStart: vi.fn() });

    await waitFor(() => {
      expect(core.callsTo('/media/get_media_wait')).toBe(1);
    });
    expect(screen.queryByRole('progressbar')).toBeNull();
    expect(screen.queryByText(/Descargando/u)).toBeNull();
    expect(stepOf(/^Fotos y videos llegando$/u).textContent).toBe(
      'En curso: Fotos y videos llegando0,6 GB. Puedes empezar con las secuencias que ya llegaron.',
    );
    expect(screen.getByRole('button', { name: 'Empezar a anotar' })).toBeEnabled();
  });

  it('takes the figures away when a later read fails, since it says nothing of the media', async () => {
    const core = new BatchesCore();
    await taken(core);
    await screen.findByText('Descargando 0,4 de 0,6 GB');
    core.setup.mediaWaitFails = true;

    act(() => {
      core.announce(ShellList.BackgroundTasks);
    });

    await waitFor(() => {
      expect(screen.queryByRole('progressbar')).toBeNull();
    });
    expect(stepOf(/^Fotos y videos llegando$/u).textContent).toBe(
      'En curso: Fotos y videos llegando0,6 GB. Puedes empezar con las secuencias que ya llegaron.',
    );
  });

  it('drops a read that ends after a newer one began', async () => {
    const core = new BatchesCore();
    let releaseFirst: (() => void) | undefined;
    const held = new Promise<void>((resolve) => {
      releaseFirst = resolve;
    });
    let reads = 0;
    let firstRead: Promise<unknown> | undefined;
    const slowFirst: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) => {
        const answer = core.call(path, input);
        if (path !== '/media/get_media_wait') {
          return answer;
        }
        reads += 1;
        if (reads > 1) {
          return answer;
        }
        // The first read keeps the answer that it got, and hands it over only when released.
        const late = held.then(() => answer);
        firstRead = late;
        return late;
      },
      onListChanged: (listener) => core.onListChanged(listener),
    };
    await taken(slowFirst);
    // The first read answered «0,2 GB to come» and still waits; the newer read finds all of it.
    core.setup.mediaToCome = { sequences: 0, bytes: 0 };
    act(() => {
      core.announce(ShellList.BackgroundTasks);
    });
    await screen.findByText('Llegaron los 0,6 GB de fotos y videos');

    // The act settles when the first read's answer is back and React has drawn what it set.
    await act(async () => {
      releaseFirst?.();
      await firstRead;
    });

    expect(screen.getByText('Llegaron los 0,6 GB de fotos y videos')).toBeInTheDocument();
    expect(screen.queryByText(/Descargando/u)).toBeNull();
  });

  it('never makes the button wait for the media', async () => {
    const onStart = vi.fn();
    const setup = mainFlowSetup();
    setup.mediaToCome = { sequences: 24, bytes: Math.round(0.6 * GIB) };
    const user = await taken(new BatchesCore(setup), { settleMs: 0, retryMs: 0, onStart });

    await user.click(screen.getByRole('button', { name: 'Empezar a anotar' }));

    expect(onStart).toHaveBeenCalledWith(expect.objectContaining({ assignment: ASSIGNMENT_ID }));
  });

  it('shows no figure and no button when the core could not read the assignment', async () => {
    const core = new BatchesCore();
    const noAssignment: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        path === '/annotation/get_open_assignment'
          ? Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as OperationResult<P>)
          : core.call(path, input),
      onListChanged: (listener) => core.onListChanged(listener),
    };

    await taken(noAssignment, { settleMs: 0, retryMs: 0, onStart: vi.fn() });

    expect(screen.queryByRole('progressbar')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Empezar a anotar' })).toBeNull();
    expect(core.callsTo('/media/get_media_wait')).toBe(0);
  });
});

describe('the exceptions that return her to the list', () => {
  it('E2: says nothing is left in the batch and shows the list again', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    core.setup.takeRefusal = 'BatchNothingLeftForHolder';

    await take(user);

    expect(
      await screen.findByText(
        `Ya no queda nada para ti en ${RECOMMENDED.code}, o el lote ya tiene las personas que su regla de consenso necesita. Esta es la lista otra vez.`,
      ),
    ).toBeInTheDocument();
    expect(core.callsTo('/annotation/list_offered_batches')).toBe(2);
    expect(screen.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /es tuyo/u })).toBeNull();
  });

  it('E7: says the batch left the offer when a coordinator cancelled or changed it', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    core.setup.takeRefusal = 'BatchNoLongerOnOffer';

    await take(user);

    // The batch's code leads the banner in bold, and the rest follows in regular weight.
    expect(await screen.findByText(`${RECOMMENDED.code} ya no está en la oferta:`)).toHaveClass(
      'take-notice__lead',
    );
    expect(screen.getByRole('status')).toHaveTextContent(
      `${RECOMMENDED.code} ya no está en la oferta: la coordinación lo borró, canceló o cambió, o lo está cambiando. Esta es la lista otra vez.`,
    );
    expect(core.callsTo('/annotation/list_offered_batches')).toBe(2);
  });

  it('E8: tells her that another take came first and issues her nothing', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['AnotherTakeCameFirst'];
    const user = show(core);
    await listShown();

    await take(user);

    expect(
      await screen.findByText(
        `${RECOMMENDED.code} ya tiene las personas que su regla de consenso necesita:`,
      ),
    ).toHaveClass('take-notice__lead');
    expect(screen.getByRole('status')).toHaveTextContent(
      `${RECOMMENDED.code} ya tiene las personas que su regla de consenso necesita: la toma de otra persona llegó antes a la nube. No se emitió ninguna asignación y no llegó ninguna foto a esta computadora. Esta es la lista otra vez.`,
    );
    expect(screen.queryByRole('heading', { name: /es tuyo/u })).toBeNull();
    expect(screen.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeInTheDocument();
    // The batch that another person's take filled is still the fake core's offer, so the test
    // checks the one thing that E8 changes: she holds nothing and has no media coming.
    expect(core.callsTo('/media/get_media_wait')).toBe(0);
    expect(core.callsTo('/annotation/get_open_assignment')).toBe(0);
  });

  it('dismisses a banner with «Entendido» and keeps the list', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    core.setup.takeRefusal = 'BatchNoLongerOnOffer';
    await take(user);
    await screen.findByText(/ya no está en la oferta/u);

    await user.click(screen.getByRole('button', { name: 'Entendido' }));

    expect(screen.queryByText(/ya no está en la oferta/u)).toBeNull();
    expect(screen.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeInTheDocument();
  });

  it('keeps the filter that she chose when the list returns', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    await user.click(screen.getByRole('radio', { name: 'De noche 2' }));
    await screen.findByText(/2 de 5 lotes/u);
    core.setup.takeRefusal = 'BatchNothingLeftForHolder';

    await take(user);

    await screen.findByText(/Ya no queda nada para ti en RIV25-1009-e60a/u);
    expect(screen.getByRole('radio', { name: 'De noche 2' })).toBeChecked();
    expect(screen.getByText(/2 de 5 lotes/u)).toBeInTheDocument();
  });
});

describe('E1: she already holds an unfinished assignment', () => {
  function open() {
    const setup = mainFlowSetup();
    setup.open = {
      ...assignmentOf(offerOf('RIV25-1003-5b02', { sequences_left: 106 })),
      sequences_left: 106,
    };
    return new BatchesCore(setup);
  }

  it('says which batch is open and how many sequences are left, in a dialog', async () => {
    const core = open();
    show(core);

    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    expect(
      within(dialog).getByText(
        'Te faltan 106 secuencias de RIV25-1003-5b02. Puedes tener un lote de anotación a la vez: termínalo o devuélvelo.',
      ),
    ).toBeInTheDocument();
    expect(core.calls.map((call) => call.path)).toStrictEqual([
      '/annotation/list_offered_batches',
      '/annotation/get_open_assignment',
    ]);
  });

  it('keeps the same words on the page after she closes the dialog, and offers no batch', async () => {
    const user = show(open());
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.click(within(dialog).getByRole('button', { name: 'Entendido' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(
      screen.getByRole('heading', { level: 2, name: 'Ya tienes un lote abierto' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Tomar este lote' })).toBeNull();
    expect(screen.getByRole('heading', { level: 1, name: 'Elige tu próximo lote' })).toHaveFocus();
  });

  it('offers «Entendido» and no way on while no screen can start the work', async () => {
    const user = show(open());
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    expect(within(dialog).queryByRole('button', { name: 'Ir a mi lote' })).toBeNull();
    expect(within(dialog).getByRole('button', { name: 'Entendido' })).toHaveFocus();
    await user.click(within(dialog).getByRole('button', { name: 'Entendido' }));
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(screen.queryByRole('button', { name: 'Ir a mi lote' })).toBeNull();
  });

  it('opens her batch from «Ir a mi lote» with the assignment that the core returns', async () => {
    const onStart = vi.fn();
    const core = open();
    const user = show(core, { settleMs: 0, retryMs: 0, onStart });
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    expect(within(dialog).getByRole('button', { name: 'Ir a mi lote' })).toHaveFocus();
    expect(within(dialog).queryByRole('button', { name: 'Entendido' })).toBeNull();
    expect(within(dialog).queryByRole('button', { name: 'Devolver mi lote' })).toBeNull();
    await user.click(within(dialog).getByRole('button', { name: 'Ir a mi lote' }));

    expect(onStart).toHaveBeenCalledTimes(1);
    expect(onStart).toHaveBeenCalledWith(core.setup.open);
  });

  it('closes the dialog with its close button, starts nothing and leaves «Ir a mi lote» on the page', async () => {
    const onStart = vi.fn();
    const user = show(open(), { settleMs: 0, retryMs: 0, onStart });
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.click(within(dialog).getByRole('button', { name: 'Cerrar' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(onStart).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Ir a mi lote' }));
    expect(onStart).toHaveBeenCalledTimes(1);
  });

  it('closes the dialog with Escape and starts nothing', async () => {
    const onStart = vi.fn();
    const user = show(open(), { settleMs: 0, retryMs: 0, onStart });
    await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    await user.keyboard('{Escape}');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(onStart).not.toHaveBeenCalled();
  });

  it('offers «Entendido» when the core cannot read the assignment to open', async () => {
    const onStart = vi.fn();
    const core = open();
    const fail: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        path === '/annotation/get_open_assignment'
          ? Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as OperationResult<P>)
          : core.call(path, input),
      onListChanged: () => () => undefined,
    };
    show(fail, { settleMs: 0, retryMs: 0, onStart });

    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    expect(within(dialog).getByRole('button', { name: 'Entendido' })).toBeInTheDocument();
    expect(within(dialog).queryByRole('button', { name: 'Ir a mi lote' })).toBeNull();
    expect(onStart).not.toHaveBeenCalled();
  });

  it('says it without the batch when the core cannot read the assignment', async () => {
    const core = open();
    const fail: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        path === '/annotation/get_open_assignment'
          ? Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as OperationResult<P>)
          : core.call(path, input),
      onListChanged: () => () => undefined,
    };
    show(fail);

    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un lote abierto' });

    expect(
      within(dialog).getByText(/^Tienes un lote de anotación sin terminar\. Puedes tener un lote/u),
    ).toBeInTheDocument();
  });
});

describe('E3: no batch to take', () => {
  it('says there is no batch and offers no chip, list or button', async () => {
    const setup = mainFlowSetup();
    setup.offers = [];
    const core = new BatchesCore(setup);
    show(core);

    expect(
      await screen.findByRole('heading', { level: 2, name: 'No hay lotes para tomar' }),
    ).toBeInTheDocument();

    expect(screen.queryByRole('radiogroup')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Tomar este lote' })).toBeNull();
    expect(core.callsTo('/annotation/take_batch')).toBe(0);
  });
});

describe('E4: she lost the role the batch needs', () => {
  it('refuses the take and says she can no longer take batches', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    core.setup.takeRefusal = 'HolderMayNotTake';

    await take(user);

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Ya no puedes tomar lotes' }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/La coordinación cambió tu rol o marcó tu cuenta como inactiva/u),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Volver a intentarlo' })).toBeNull();
  });

  it('says the same when the core refuses the list as an act outside her roles', async () => {
    const setup = mainFlowSetup();
    setup.refuseRole = true;
    show(new BatchesCore(setup));

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Ya no puedes tomar lotes' }),
    ).toBeInTheDocument();
    // The list was never drawn, so the focus goes to the screen's heading (D-1106).
    await waitFor(() => {
      expect(
        screen.getByRole('heading', { level: 1, name: 'Elige tu próximo lote' }),
      ).toHaveFocus();
    });
  });
});

// The lines of frame 237:16733 after the count, which name the whole list by its size.
function lineUnder(matching: string, whole: string): string {
  return (
    `${matching} · un lote es de noche cuando más de la mitad de sus fotos son de noche, y con ` +
    'propuestas cuando más de la mitad de sus secuencias las llevan. «Todos» vuelve a mostrar ' +
    `${whole}.\nPACHA no guarda nada al filtrar.`
  );
}

// The line under the title, read as the page writes it, with its line break.
function headerLine(): string | null {
  return screen.getByText(/un lote es de noche/u).textContent;
}

describe('V3: the line under the title while a chip filters the list (frame 237:16733)', () => {
  it.each([
    ['De día 3', '3 de 5 lotes'],
    ['De noche 2', '2 de 5 lotes'],
    ['Con propuestas 3', '3 de 5 lotes'],
    ['Sin propuestas 2', '2 de 5 lotes'],
  ])(
    'says how many batches match «%s», what the chips mean and the way back',
    async (chip, matching) => {
      const user = show(new BatchesCore());
      await listShown();

      await user.click(screen.getByRole('radio', { name: chip }));

      await screen.findByText(new RegExp(matching, 'u'));
      expect(headerLine()).toBe(lineUnder(matching, 'los 5'));
      expect(screen.queryByText(/Puedes tener uno a la vez/u)).toBeNull();
    },
  );

  it('brings back the first line and the rule under the chips with «Todos»', async () => {
    const user = show(new BatchesCore());
    await listShown();
    await user.click(screen.getByRole('radio', { name: 'De día 3' }));
    await screen.findByText(/3 de 5 lotes/u);

    await user.click(screen.getByRole('radio', { name: 'Todos 5' }));

    await screen.findByText(/Hay 5 lotes con secuencias/u);
    expect(headerLine()).toBe(
      '5 de 5 lotes · un lote es de noche cuando más de la mitad de sus fotos son de noche, y con propuestas cuando más de la mitad de sus secuencias las llevan.',
    );
  });

  it('writes one batch in the singular', async () => {
    const core = new BatchesCore();
    core.setup.offers = [RECOMMENDED];
    const user = show(core);
    await listShown();

    await user.click(screen.getByRole('radio', { name: 'De día 1' }));

    await screen.findByText(/«Todos»/u);
    expect(headerLine()).toBe(lineUnder('1 de 1 lote', 'el lote'));
  });

  it('names only the batches on the list when the core cannot count them', async () => {
    const core = new BatchesCore();
    core.setup.countsUnknown = true;
    const user = show(core);
    await listShown();

    await user.click(screen.getByRole('radio', { name: 'De noche' }));

    await screen.findByText(/«Todos»/u);
    expect(headerLine()).toBe(lineUnder('2 lotes', 'todos'));
  });

  it('says that no batch is left when the core counts none under a chip (E3)', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    core.setup.offers = [];

    await user.click(screen.getByRole('radio', { name: 'De noche 2' }));

    expect(
      await screen.findByRole('heading', { name: 'No hay lotes para tomar' }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/«Todos»/u)).toBeNull();
  });
});

const SMALLER_ROOM_TITLE = 'No hay espacio para las fotos del lote';

/** A core whose recommended batch needs more than the room above the floor (UC-01 E5). */
function coreShortOfRoom(
  freeAboveFloor: number,
  needs: number = Math.round(1.8 * GIB),
): BatchesCore {
  const core = new BatchesCore();
  core.setup.freeAboveFloor = freeAboveFloor;
  core.setup.mediaSizes = { [RECOMMENDED.batch]: needs };
  return core;
}

describe('E5: the media do not fit', () => {
  it('says that no room is free above the floor and that she must free room first', async () => {
    const core = coreShortOfRoom(0);
    core.setup.freeRoom = Math.ceil(1.1 * GIB);
    const user = show(core);
    await listShown();

    await take(user);

    const dialog = await screen.findByRole('dialog', { name: 'Falta espacio en esta computadora' });
    expect(dialog).toHaveAccessibleDescription(
      'Este lote necesita 1,8 GB y quedan 1,1 GB libres. Libera espacio primero: con menos de 2 GB libres no llegan más fotos ni videos.',
    );
    expect(
      within(dialog).getByText('Disco C: 254,9 de 256 GB usados · quedan 1,1 GB'),
    ).toBeInTheDocument();
    expect(within(dialog).queryByRole('button', { name: 'Ver lotes más pequeños' })).toBeNull();
  });

  it('writes the figures of frame 907:120709 for a batch of 1.8 GB on a disk with 3.0 GB free', async () => {
    const user = show(coreShortOfRoom(GIB));
    await listShown();

    await take(user);

    const dialog = await screen.findByRole('dialog', { name: SMALLER_ROOM_TITLE });
    expect(dialog).toHaveAccessibleDescription(
      'RIV25-1003-a71f necesita 1,8 GB y tu computadora tiene 3,0 GB libres. PACHA guarda 2 GB libres, así que quedan 1,0 GB y las fotos dejarían de llegar 0,8 GB antes del final. Libera espacio o toma un lote más pequeño, de hasta 1,0 GB.',
    );
    expect(
      Array.from(dialog.querySelectorAll('strong'), (figure) => figure.textContent),
    ).toStrictEqual(['1,8 GB', '3,0 GB', '1,0 GB']);
    expect(
      within(dialog)
        .getAllByRole('button')
        .map((button) => button.getAttribute('aria-label') ?? button.textContent),
    ).toStrictEqual(['Entendido', 'Ver lotes más pequeños', 'Cerrar']);
    expect(within(dialog).queryByRole('progressbar')).toBeNull();
  });

  it('takes a batch whose media fill the room above the floor exactly', async () => {
    const user = show(coreShortOfRoom(GIB, GIB));
    await listShown();

    await take(user);

    expect(await screen.findByRole('heading', { name: /es tuyo/u })).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('opens the dialog for media one byte over the room, and counts that byte as 1 MB', async () => {
    const user = show(coreShortOfRoom(GIB, GIB + 1));
    await listShown();

    await take(user);

    const dialog = await screen.findByRole('dialog', { name: SMALLER_ROOM_TITLE });
    expect(dialog).toHaveAccessibleDescription(
      /las fotos dejarían de llegar 1 MB antes del final/u,
    );
  });

  it.each([
    [1024 ** 2 - 1, 'Falta espacio en esta computadora'],
    [1024 ** 2, SMALLER_ROOM_TITLE],
  ])('opens for %s bytes of room the dialog «%s»', async (room, title) => {
    const user = show(coreShortOfRoom(room));
    await listShown();

    await take(user);

    expect(await screen.findByRole('dialog', { name: title })).toBeInTheDocument();
  });

  it('draws the used share of the disk in the bar of the dialog', async () => {
    const core = coreShortOfRoom(0);
    core.setup.disk = { name: '/', size: 4 * GIB };
    core.setup.freeRoom = GIB;
    const user = show(core);
    await listShown();

    await take(user);

    const dialog = await screen.findByRole('dialog', { name: 'Falta espacio en esta computadora' });
    const bar = within(dialog).getByRole('progressbar', { name: 'Espacio usado del disco' });
    expect(bar).toHaveAttribute('aria-valuenow', '75');
    expect(
      within(dialog).getByText('Disco /: 3 de 4 GB usados · quedan 1,0 GB'),
    ).toBeInTheDocument();
  });

  it('cuts the room down in the chip, the pane and the dialog, so «de hasta» names a size that fits', async () => {
    const user = show(coreShortOfRoom(Math.round(1.06 * GIB), Math.round(1.08 * GIB)));
    await listShown();
    await screen.findByText('De tus 3,0 GB libres');
    expect(screen.getByText('3,0 GB libres en esta computadora')).toBeInTheDocument();

    await take(user);

    const dialog = await screen.findByRole('dialog', { name: SMALLER_ROOM_TITLE });
    expect(dialog).toHaveAccessibleDescription(
      /tiene 3,0 GB libres\..+así que quedan 1,0 GB .+de hasta 1,0 GB\.$/u,
    );
  });

  it.each(['Entendido', 'Cerrar', 'Escape'])(
    'issues no assignment, closes with «%s» and gives the focus back to the take button',
    async (way) => {
      const core = coreShortOfRoom(GIB);
      const user = show(core);
      await listShown();
      await take(user);
      const dialog = await screen.findByRole('dialog', { name: SMALLER_ROOM_TITLE });

      if (way === 'Escape') {
        await user.keyboard('{Escape}');
      } else {
        await user.click(within(dialog).getByRole('button', { name: way }));
      }

      await waitFor(() => {
        expect(screen.queryByRole('dialog')).toBeNull();
      });
      expect(screen.getByRole('button', { name: 'Tomar este lote' })).toHaveFocus();
      expect(screen.queryByRole('heading', { name: /es tuyo/u })).toBeNull();
      expect(core.callsTo('/annotation/list_offered_batches')).toBe(1);
    },
  );

  it('reads the list again under her chip with «Ver lotes más pequeños», the batch still chosen', async () => {
    const core = new BatchesCore();
    const chosen = offerOf('RIV25-1003-0d4e');
    core.setup.mediaSizes = { [chosen.batch]: Math.round(1.8 * GIB) };
    const user = show(core);
    await listShown();
    await user.click(screen.getByRole('radio', { name: 'De día 3' }));
    await screen.findByText(/3 de 5 lotes/u);
    await user.click(rowOf(chosen.code));
    await take(user);
    const dialog = await screen.findByRole('dialog', { name: SMALLER_ROOM_TITLE });
    const before = core.callsTo('/annotation/list_offered_batches');

    await user.click(within(dialog).getByRole('button', { name: 'Ver lotes más pequeños' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(core.callsTo('/annotation/list_offered_batches')).toBe(before + 1);
    expect(
      core.calls.findLast((call) => call.path === '/annotation/list_offered_batches')?.input,
    ).toStrictEqual({ annotator: ANNOTATOR, filter: 'Day' });
    expect(screen.getByRole('radio', { name: 'De día 3' })).toBeChecked();
    expect(rowOf(chosen.code)).toBeChecked();
  });

  it('closes the dialog on «Ver lotes más pequeños» before the list answers', async () => {
    const core = coreShortOfRoom(GIB);
    let holds = false;
    const api: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        holds ? new Promise<OperationResult<P>>(() => undefined) : core.call(path, input),
      onListChanged: () => () => undefined,
    };
    const user = show(api);
    await listShown();
    await take(user);
    const dialog = await screen.findByRole('dialog', { name: SMALLER_ROOM_TITLE });
    holds = true;

    await user.click(within(dialog).getByRole('button', { name: 'Ver lotes más pequeños' }));

    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('keeps a row that she chooses while the list is read again after «Ver lotes más pequeños»', async () => {
    const core = coreShortOfRoom(GIB);
    let holds = false;
    let answer = (): void => undefined;
    const api: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) => {
        if (!holds || path !== '/annotation/list_offered_batches') {
          return core.call(path, input);
        }
        return new Promise<OperationResult<P>>((resolve) => {
          answer = () => {
            void core.call(path, input).then(resolve);
          };
        });
      },
      onListChanged: () => () => undefined,
    };
    const user = show(api);
    await listShown();
    await take(user);
    const dialog = await screen.findByRole('dialog', { name: SMALLER_ROOM_TITLE });
    holds = true;
    await user.click(within(dialog).getByRole('button', { name: 'Ver lotes más pequeños' }));
    await user.click(rowOf('RIV25-1003-0d4e'));

    await act(async () => {
      answer();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(core.callsTo('/annotation/list_offered_batches')).toBe(2);
    expect(rowOf('RIV25-1003-0d4e')).toBeChecked();
  });

  it.each([
    ['more room than the media need', 1.1],
    ['exactly the room that the media need', 0.6],
  ])(
    'returns under her chip to her batch, with a banner, when the check finds %s',
    async (_room, gigabytes) => {
      const core = new BatchesCore();
      const chosen = offerOf('RIV25-1003-0d4e');
      core.setup.takeRefusal = 'NoRoomForBatchMedia';
      core.setup.freeAboveFloor = Math.round(gigabytes * GIB);
      const user = show(core);
      await listShown();
      await user.click(screen.getByRole('radio', { name: 'De día 3' }));
      await screen.findByText(/3 de 5 lotes/u);
      await user.click(rowOf(chosen.code));

      await take(user);

      expect(await screen.findByRole('status')).toHaveTextContent(
        `Ya hay espacio para las fotos y videos de ${chosen.code}. Puedes tomarlo.`,
      );
      expect(screen.queryByRole('dialog')).toBeNull();
      expect(core.callsTo('/annotation/list_offered_batches')).toBe(3);
      expect(
        core.calls.findLast((call) => call.path === '/annotation/list_offered_batches')?.input,
      ).toStrictEqual({ annotator: ANNOTATOR, filter: 'Day' });
      expect(screen.getByRole('radio', { name: 'De día 3' })).toBeChecked();
      expect(rowOf(chosen.code)).toBeChecked();
    },
  );
});

describe('E6: the cloud store does not answer', () => {
  it('says that taking a batch needs the cloud and offers to try again', async () => {
    const setup = mainFlowSetup();
    setup.cloudDown = true;
    const core = new BatchesCore(setup);
    const user = show(core);

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Tomar un lote necesita la nube' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/No guardó nada\./u)).toBeInTheDocument();
    core.setup.cloudDown = false;

    await user.click(screen.getByRole('button', { name: 'Volver a intentarlo' }));

    await screen.findByRole('radiogroup', { name: 'Lotes que puedes tomar' });
  });

  it('keeps the list and says so in a banner when the connection drops as she takes the batch', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    core.setup.cloudDown = true;

    await take(user);

    expect(
      await screen.findByText(/Tomar un lote necesita la nube\. PACHA solo emite/u),
    ).toBeInTheDocument();
    expect(screen.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Tomar este lote' })).not.toHaveAttribute(
      'aria-busy',
    );
  });
});

describe('E9: the connection drops after her take left the computer', () => {
  const WAITING_TEXT = (code: string): string =>
    `Aún no sabemos si tu toma de ${code} contó. Se cortó tu conexión. No te emitimos nada ni te enviamos fotos todavía. Cuando vuelva la conexión, PACHA lo revisa.`;

  it('says that PACHA cannot yet tell above the list, then shows the assignment once the cloud store confirms', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore', 'NeverReachedCloudStore', 'Counted'];
    const release = core.holdLastTakeResult();
    const user = show(core);
    await listShown();

    await take(user);
    // From here the screen waits for the held answer, so nothing removes the banner.
    await waitFor(() => {
      expect(core.callsTo('/annotation/get_take_result')).toBe(3);
    });

    expect(
      await screen.findByText(`Aún no sabemos si tu toma de ${RECOMMENDED.code} contó.`),
    ).toHaveClass('take-notice__lead');
    expect(screen.getByRole('status')).toHaveTextContent(WAITING_TEXT(RECOMMENDED.code));
    expect(screen.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /es tuyo/u })).toBeNull();

    release();

    await screen.findByRole('heading', { level: 1, name: `El lote ${RECOMMENDED.code} es tuyo` });
    expect(screen.queryByText(/Aún no sabemos si tu toma/u)).toBeNull();
    expect(core.callsTo('/annotation/get_take_result')).toBe(3);
  });

  it('shows another person’s take when the cloud store says it came first', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore', 'AnotherTakeCameFirst'];
    const user = show(core, { settleMs: 0, retryMs: 5 });
    await listShown();

    await take(user);

    expect(
      await screen.findByText(
        `${RECOMMENDED.code} ya tiene las personas que su regla de consenso necesita:`,
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Aún no sabemos si tu toma/u)).toBeNull();
    expect(screen.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeInTheDocument();
  });

  it('offers no button in the banner, since no step of E9 names an act', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore'];
    const user = show(core, { settleMs: 0, retryMs: 3_600_000 });
    await listShown();

    await take(user);

    const banner = await screen.findByRole('status');
    expect(within(banner).queryByRole('button')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Revisar ahora' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Volver a la lista' })).toBeNull();
  });

  it('keeps the take button and the chips off while the wait lasts, so no second take starts', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore'];
    const user = show(core, { settleMs: 0, retryMs: 3_600_000 });
    await listShown();
    await take(user);
    await screen.findByRole('status');

    await user.click(screen.getByRole('button', { name: 'Tomar este lote' }));
    await user.click(screen.getByRole('radio', { name: /^De noche/u }));

    expect(screen.getByRole('button', { name: 'Tomar este lote' })).toHaveAttribute(
      'aria-busy',
      'true',
    );
    expect(screen.getByRole('radio', { name: /^De noche/u })).toBeDisabled();
    expect(core.callsTo('/annotation/take_batch')).toBe(1);
    expect(core.callsTo('/annotation/list_offered_batches')).toBe(1);
  });

  it('frees the take button when the take did not count, so she can take another batch', async () => {
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore', 'AnotherTakeCameFirst'];
    const user = show(core, { settleMs: 0, retryMs: 5 });
    await listShown();
    await take(user);
    await screen.findByText(/ya tiene las personas que su regla de consenso necesita/u);

    expect(screen.getByRole('button', { name: 'Tomar este lote' })).not.toHaveAttribute(
      'aria-busy',
    );
    expect(screen.getByRole('radio', { name: /^De noche/u })).toBeEnabled();
  });

  it('reads again when the wait is over and not before, whatever she chooses meanwhile', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore', 'Counted'];
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    render(
      <CurrentPersonProvider person={ANNOTATOR}>
        <LocalApiProvider api={core}>
          <TakeABatch settleMs={0} retryMs={1_000} />
        </LocalApiProvider>
      </CurrentPersonProvider>,
    );
    await listShown();
    await take(user);
    await screen.findByRole('status');
    await act(async () => {
      await vi.advanceTimersByTimeAsync(600);
    });
    expect(core.callsTo('/annotation/get_take_result')).toBe(1);

    // A choice of another batch restarts nothing: the read comes 1,000 ms after the last one.
    await user.click(screen.getByRole('radio', { name: /RIV25-1008-d21c/u }));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(600);
    });

    expect(core.callsTo('/annotation/get_take_result')).toBe(2);
    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });
  });

  it('stops reading once her take counted', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const core = new BatchesCore();
    core.setup.takeResults = ['NeverReachedCloudStore', 'Counted'];
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    render(
      <CurrentPersonProvider person={ANNOTATOR}>
        <LocalApiProvider api={core}>
          <TakeABatch settleMs={0} retryMs={1_000} />
        </LocalApiProvider>
      </CurrentPersonProvider>,
    );
    await listShown();
    await take(user);
    await screen.findByRole('status');
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1_000);
    });
    await screen.findByRole('heading', { level: 1, name: /es tuyo/u });

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(core.callsTo('/annotation/get_take_result')).toBe(2);
  });
});

describe('the failures of the core', () => {
  it('says that PACHA does not answer yet when no core runs', async () => {
    show({
      call: <P extends OperationPath>() =>
        Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as OperationResult<P>),
      onListChanged: () => () => undefined,
    });

    expect(
      await screen.findByRole('heading', { level: 2, name: 'PACHA aún no responde' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Volver a intentarlo' })).toBeInTheDocument();
  });

  it('asks who she is before anybody signs in and calls nothing', () => {
    const core = new BatchesCore();
    show(core, { settleMs: 0, retryMs: 0 }, false);

    expect(
      screen.getByRole('heading', { level: 2, name: 'Falta saber quién eres' }),
    ).toBeInTheDocument();
    expect(core.calls).toHaveLength(0);
  });

  it('keeps the list when the counts fail and shows the chips without numbers', async () => {
    const core = new BatchesCore();
    const noCounts: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        path === '/annotation/get_offer_counts'
          ? Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as OperationResult<P>)
          : core.call(path, input),
      onListChanged: () => () => undefined,
    };
    show(noCounts);

    await listShown();

    expect(screen.getByRole('radio', { name: 'Todos' })).toBeChecked();
    expect(screen.getByText(/Hay 5 lotes con secuencias/u)).toBeInTheDocument();
  });
});

describe('what the screen does with late and failed answers', () => {
  it('drops a list that ends after a newer one began', async () => {
    const core = new BatchesCore();
    let releaseNight: (() => void) | undefined;
    const held = new Promise<void>((resolve) => {
      releaseNight = resolve;
    });
    const slowNight: LocalApi = {
      call: async <P extends OperationPath>(path: P, input: OperationInput<P>) => {
        const answer = core.call(path, input);
        if (
          path === '/annotation/list_offered_batches' &&
          (input as { filter: string }).filter === 'Night'
        ) {
          await held;
        }
        return answer;
      },
      onListChanged: () => () => undefined,
    };
    const user = show(slowNight);
    await listShown();

    await user.click(screen.getByRole('radio', { name: 'De noche 2' }));
    await user.click(screen.getByRole('radio', { name: 'De día 3' }));
    await screen.findByText(/3 de 5 lotes/u);
    releaseNight?.();

    await waitFor(() => {
      expect(core.callsTo('/annotation/list_offered_batches')).toBe(3);
    });
    expect(screen.getByText(/3 de 5 lotes/u)).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'De día 3' })).toBeChecked();
  });

  it('reads each survey and camera once, however often the list changes', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    const surveys = core.callsTo('/field_register/get_survey');
    const cameras = core.callsTo('/field_register/get_camera');

    await user.click(screen.getByRole('radio', { name: 'De noche 2' }));
    await screen.findByText(/2 de 5 lotes/u);

    expect(surveys).toBe(1);
    expect(core.callsTo('/field_register/get_survey')).toBe(1);
    expect(core.callsTo('/field_register/get_camera')).toBe(cameras);
  });

  it('shows the assignment without a size when the core cannot read it after a counted take', async () => {
    const core = new BatchesCore();
    const noAssignment: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        path === '/annotation/get_open_assignment'
          ? Promise.resolve({ outcome: CallOutcome.CoreUnavailable } as OperationResult<P>)
          : core.call(path, input),
      onListChanged: () => () => undefined,
    };
    const user = show(noAssignment);
    await listShown();

    await take(user);

    expect(
      await screen.findByText(/^24 secuencias te esperan\. Sus fotos y videos ya están llegando/u),
    ).toBeInTheDocument();
  });

  it('says that the batch left the offer when the core does not know it', async () => {
    const core = new BatchesCore();
    const unknown: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        path === '/annotation/take_batch'
          ? Promise.resolve({
              outcome: CallOutcome.Refused,
              refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
            } as unknown as OperationResult<P>)
          : core.call(path, input),
      onListChanged: () => () => undefined,
    };
    const user = show(unknown);
    await listShown();

    await take(user);

    expect(await screen.findByText(/ya no está en la oferta/u)).toBeInTheDocument();
    expect(core.callsTo('/annotation/list_offered_batches')).toBe(2);
  });

  it('keeps the list and says that PACHA could not take the batch after a fault', async () => {
    const core = new BatchesCore();
    const fault: LocalApi = {
      call: <P extends OperationPath>(path: P, input: OperationInput<P>) =>
        path === '/annotation/take_batch'
          ? Promise.resolve({
              outcome: CallOutcome.Refused,
              refusal: { status: 500, body: { exception: 'CoreFault' } },
            } as unknown as OperationResult<P>)
          : core.call(path, input),
      onListChanged: () => () => undefined,
    };
    const user = show(fault);
    await listShown();

    await take(user);

    expect(
      await screen.findByText(
        /PACHA no pudo tomar el lote\. El núcleo de PACHA respondió con un fallo/u,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole('radiogroup', { name: 'Lotes que puedes tomar' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /es tuyo/u })).toBeNull();
  });
});

describe('what a choice, a banner and a stale room do', () => {
  it('keeps the batch that she chose when she changes the filter and the batch still matches', async () => {
    const user = show(new BatchesCore());
    await listShown();
    await user.click(rowOf('RIV25-1003-0d4e'));

    // Among the day batches PACHA recommends another one, so only her choice keeps this one.
    await user.click(screen.getByRole('radio', { name: 'De día 3' }));

    await screen.findByText(/3 de 5 lotes/u);
    expect(
      within(screen.getByRole('region', { name: 'Detalle del lote' })).getByRole('heading', {
        name: 'RIV25-1003-0d4e',
      }),
    ).toBeInTheDocument();
  });

  it('removes a banner when she changes the filter', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    core.setup.takeRefusal = 'BatchNoLongerOnOffer';
    await take(user);
    await screen.findByText(/ya no está en la oferta/u);

    await user.click(screen.getByRole('radio', { name: 'De día 3' }));

    await screen.findByText(/3 de 5 lotes/u);
    expect(screen.queryByText(/ya no está en la oferta/u)).toBeNull();
  });

  it('announces a banner to a screen reader as a status', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    core.setup.takeRefusal = 'BatchNothingLeftForHolder';

    await take(user);

    expect(await screen.findByRole('status')).toHaveTextContent(/Ya no queda nada para ti/u);
  });

  it('reads the room again when the take is refused, so the dialog shows the room of that moment', async () => {
    const core = new BatchesCore();
    const user = show(core);
    await listShown();
    await screen.findByText('De tus 3,1 GB libres');
    core.setup.freeAboveFloor = 0;

    await take(user);

    const dialog = await screen.findByRole('dialog', { name: 'Falta espacio en esta computadora' });
    expect(within(dialog).getByText(/quedan 2,0 GB libres\. Libera espacio/u)).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Entendido' }));
    expect(screen.getByText('2,0 GB libres en esta computadora')).toBeInTheDocument();
  });

  it('marks the take button busy while the take runs and frees it after a refusal', async () => {
    const user = show(coreShortOfRoom(GIB));
    await listShown();

    await take(user);

    await screen.findByRole('dialog');
    expect(
      screen.getByRole('button', { name: 'Tomar este lote', hidden: true }),
    ).not.toHaveAttribute('aria-busy');
  });
});

// The trail lives in the application frame's top bar, so these tests draw the frame around the
// screen with a table of the one row that opens it.
function showInFrame(
  label: string,
  props: TakeABatchProps,
  core: BatchesCore = new BatchesCore(),
): ReturnType<typeof userEvent.setup> {
  const routes = new RouteTable([
    {
      id: screenId('anotar'),
      group: ScreenGroup.MyWork,
      label,
      icon: null,
      Screen: () => <TakeABatch {...props} settleMs={0} retryMs={0} />,
    },
  ]);
  render(
    <CurrentPersonProvider person={ANNOTATOR}>
      <ApplicationFrame routes={routes} api={core} />
    </CurrentPersonProvider>,
  );
  return userEvent.setup();
}

function trail(): (string | null)[] {
  const crumbs = screen.getByRole('navigation', { name: 'Migas de pan' });
  return within(crumbs)
    .getAllByRole('listitem')
    .map((item) => item.textContent);
}

describe('the trail of the top bar (frames 48:1817 and 48:2109)', () => {
  it('reads «Anotar › Tomar un lote» on the list and adds the code on «Lote tomado»', async () => {
    const user = showInFrame('Anotar', {});
    await listShown();
    expect(trail()).toStrictEqual(['Anotar', 'Tomar un lote']);

    await take(user);

    await screen.findByRole('heading', { name: /es tuyo/u });
    expect(trail()).toStrictEqual(['Anotar', 'Tomar un lote', RECOMMENDED.code]);
  });

  it('keeps «Tomar un lote» on a page that replaces the list, as that of E6', async () => {
    const core = new BatchesCore();
    core.setup.cloudDown = true;
    showInFrame('Anotar', {}, core);

    await screen.findByRole('heading', { level: 2, name: 'Tomar un lote necesita la nube' });

    expect(trail()).toStrictEqual(['Anotar', 'Tomar un lote']);
  });

  it('adds the code of a review batch on the page of her review take (frame 237:16511)', async () => {
    const user = showInFrame('Revisar', { kind: 'review' });
    await screen.findByRole('button', { name: 'Tomar este lote' });

    await take(user);

    await screen.findByRole('heading', { name: /es tuyo/u });
    expect(trail()).toStrictEqual(['Revisar', 'Tomar un lote', REVIEW_NOBODY.code]);
  });
});
