import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { OperationPath } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { COORDINATOR, FOLDER, mainFlowApi } from '../import-card/fixtures.ts';
import { TEXTS as CANVAS_TEXTS } from '../annotate-sequence/texts.ts';
import { conversationHash } from '../conversation/address.ts';
import { CARD_TEXTS } from '../review-field/review-texts.ts';
import { rememberArchive, rememberedArchive } from './archive-memory.ts';
import { CardsScreen } from './CardsScreen.tsx';
import {
  ANSWERED,
  ARCHIVE_RESULT,
  BLANK,
  BLANK_VALUE,
  CARD,
  CARD_ENTRIES,
  CARD_SEQUENCES,
  cardsApi,
  type CardsCore,
  DEPLOYMENTS,
  done,
  entryOf,
  HOLDER,
  IMPORTED,
  mediumOf,
  MOVE_RESULT,
  NEW_STATION,
  PROPOSAL,
  refused,
  SPECIES_FIELD,
  SPECIES_VALUE,
  STATION,
  SURVEY,
  TARGET,
  UNREGISTERED_ENTRIES,
} from './fixtures.ts';
import { ARCHIVE_TEXTS } from './texts.ts';

type User = ReturnType<typeof userEvent.setup>;

// The size slider and the import's switch measure themselves, which jsdom does not do.
class SilentResizeObserver {
  observe(): undefined {
    return undefined;
  }
  unobserve(): undefined {
    return undefined;
  }
  disconnect(): undefined {
    return undefined;
  }
}

// jsdom lacks the pointer capture and scrolling that the Radix Select calls.
const POINTER = ['hasPointerCapture', 'releasePointerCapture', 'scrollIntoView'] as const;

beforeEach(() => {
  for (const name of POINTER) {
    Object.defineProperty(Element.prototype, name, { value: () => false, configurable: true });
  }
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
  // jsdom gives no address to a file, and the views only hand it to an image.
  vi.stubGlobal(
    'URL',
    Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => undefined }),
  );
});

afterEach(() => {
  cleanup();
  for (const name of POINTER) {
    Reflect.deleteProperty(Element.prototype, name);
  }
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.useRealTimers();
  window.localStorage.clear();
});

function show(api: FakeLocalApi): User {
  render(
    <CurrentPersonProvider person={COORDINATOR}>
      <LocalApiProvider api={api}>
        <CardsScreen />
      </LocalApiProvider>
    </CurrentPersonProvider>,
  );
  return userEvent.setup();
}

function inputsOf(api: FakeLocalApi, path: OperationPath): readonly unknown[] {
  return api.calls.filter((call) => call.path === path).map((call) => call.input);
}

// Gives one operation an answer of the test's own, also one that the fake answers by its input.
function reply(
  api: CardsCore,
  replied: OperationPath,
  answer: (input: unknown) => Promise<unknown> | undefined,
): void {
  const call = api.call.bind(api);
  vi.spyOn(api, 'call').mockImplementation((path, input) => {
    const real = call(path, input);
    return (path === replied ? (answer(input) as typeof real | undefined) : undefined) ?? real;
  });
}

async function moveWholeCard(user: User): Promise<void> {
  await user.click(screen.getByRole('button', { name: 'Mover medios' }));
  await user.click(within(await chooseTarget(user)).getByRole('button', { name: 'Mover' }));
}

async function selectAndMove(user: User, ...names: readonly string[]): Promise<void> {
  for (const name of names) {
    await user.click(screen.getByRole('checkbox', { name: `Seleccionar ${name}` }));
  }
  await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));
  await user.click(within(await chooseTarget(user)).getByRole('button', { name: 'Mover' }));
}

// The first item of a fixture's list.
function firstOf<T>(items: readonly T[]): T {
  const [item] = items;
  if (item === undefined) {
    throw new Error('The fixture holds no item.');
  }
  return item;
}

const CONFLICT = 'Una condición impide este acto. Vuelve a abrir la pantalla y revisa los datos.';
const ROLE = 'Tu rol no permite este acto.';

// Leaves the calls of one operation unanswered, as a core that is still working does.
function hold(api: CardsCore, held: OperationPath): void {
  const call = api.call.bind(api);
  vi.spyOn(api, 'call').mockImplementation((path, input) =>
    path === held ? new Promise(() => undefined) : call(path, input),
  );
}

async function openTab(user: User, name: string): Promise<void> {
  await user.click(await screen.findByRole('tab', { name }));
}

async function openCard(user: User): Promise<void> {
  await openTab(user, 'Importaciones hechas');
  await user.click(await screen.findByRole('button', { name: /^Ver medios/ }));
  // While the photo opens, the tile's name also holds the words that it shows.
  await screen.findByRole('button', { name: /^Ver Foto 14:12:18(?: Abriendo…)?$/u });
}

async function chooseTarget(user: User): Promise<HTMLElement> {
  const dialog = await screen.findByRole('dialog');
  await user.click(within(dialog).getByRole('combobox', { name: 'A qué despliegue pertenecen' }));
  await user.click(await screen.findByRole('option', { name: /^ST06/ }));
  await within(dialog).findByRole('heading', { name: 'Qué pasa al mover' });
  return dialog;
}

const FIRST_SEQUENCE = {
  sequence: 's',
  media_count: 1,
  start: '2025-09-20T14:12:18-05:00',
  end: '2025-09-20T14:12:18-05:00',
};

describe('the tabs', () => {
  it('keep the focus on the tab that the arrow keys reach', async () => {
    const user = show(cardsApi());
    await openTab(user, 'Importaciones hechas');

    await user.keyboard('{ArrowRight}');

    await vi.waitFor(() => {
      expect(document.activeElement?.textContent).toBe('Repaso de vacías');
    });
    expect(
      await screen.findByRole('heading', { name: 'Lo que el detector propuso' }),
    ).toBeDefined();
  });
});

describe('the media of a card', () => {
  it('warns that the dates do not fit the deployment only when one falls outside it', async () => {
    const api = cardsApi().answer(
      '/media/list_card_sequences',
      done(
        CARD_SEQUENCES.map((each) => ({
          ...each,
          start: '2026-09-20T10:00:00-05:00',
          end: '2026-09-20T10:00:00-05:00',
        })),
      ),
    );
    const user = show(api);
    await openCard(user);

    expect(screen.getByText(/Las fechas no caben en el despliegue ST03/)).toBeDefined();
  });

  it('gives no clock warning to a card inside its deployment', async () => {
    const user = show(cardsApi());
    await openCard(user);

    expect(screen.queryByText(/Las fechas no caben/)).toBeNull();
  });

  it('reads the media of one page of sequences and more on request', async () => {
    const many = Array.from({ length: 13 }, (_, index) => ({
      ...FIRST_SEQUENCE,
      sequence: `s-${String(index)}`,
    }));
    const api = cardsApi().answer('/media/list_card_sequences', done(many));
    const user = show(api);
    await openTab(user, 'Importaciones hechas');
    await user.click(await screen.findByRole('button', { name: /^Ver medios/ }));
    await screen.findByText('12 de 13 secuencias a la vista');
    expect(inputsOf(api, '/media/list_sequence_media')).toHaveLength(12);

    await user.click(screen.getByRole('button', { name: 'Mostrar más secuencias' }));

    await vi.waitFor(() => {
      expect(screen.queryByText(/secuencias a la vista/)).toBeNull();
    });
  });
});

describe('moving media', () => {
  it('moves only the selected media and says that untouched sequences regroup (V3)', async () => {
    const api = cardsApi();
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18 (2)' }));
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));
    const dialog = await chooseTarget(user);
    expect(within(dialog).getByText(/las reagrupa en los dos despliegues/)).toBeDefined();
    expect(within(dialog).queryByText(/la tarjeta pasa con ellos/)).toBeNull();

    await user.click(within(dialog).getByRole('button', { name: 'Mover' }));

    const act = { coordinator: COORDINATOR, media: ['m-2'], deployment: TARGET };
    expect(inputsOf(api, '/media/get_media_move_warning')).toEqual([act]);
    expect(inputsOf(api, '/media/move_media')).toEqual([act]);
    expect(inputsOf(api, '/media/get_media_move_result')).toEqual([act]);
  });

  it('moves every medium of the card and says that answered sequences move whole (V12)', async () => {
    const api = cardsApi().answer(
      '/media/get_media_move_warning',
      done({ sequences_with_answers: 38, sequences_in_open_batches: 20 }),
    );
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('button', { name: 'Mover medios' }));
    const dialog = await chooseTarget(user);
    expect(within(dialog).getByText(/38 están respondidas/)).toBeDefined();
    expect(within(dialog).getByText('20 secuencias se quedan en su lote abierto.')).toBeDefined();
    expect(within(dialog).getByText(/la tarjeta pasa con ellos/)).toBeDefined();
    expect(within(dialog).queryByText(/las reagrupa/)).toBeNull();
    expect(within(dialog).getByText(/reagrupa las demás secuencias/)).toBeDefined();

    await user.click(within(dialog).getByRole('button', { name: 'Mover' }));

    expect(inputsOf(api, '/media/move_media')).toEqual([
      { coordinator: COORDINATOR, media: ['m-1', 'm-2', 'm-3', 'm-4'], deployment: TARGET },
    ]);
    expect(await screen.findByText('Se movieron 4 medios a ST06.')).toBeDefined();
    expect(screen.getByText(/La estación ST06 quedó protegida/)).toBeDefined();
    expect(screen.getByText('La tarjeta pasó al despliegue de ST06.')).toBeDefined();
    expect(
      screen.getByText(/1 versión de conjuntos de datos y 1 evaluación, con 2 medios/),
    ).toBeDefined();
    expect(screen.getByRole('heading', { level: 1, name: 'Tarjeta de ST06' })).toBeDefined();
  });

  it('keeps the card where it was when only some media moved', async () => {
    const api = cardsApi().answer(
      '/media/get_media_move_result',
      done({
        ...MOVE_RESULT,
        card_moved_to: null,
        moved_media: 1,
        target: { ...MOVE_RESULT.target, sequence_count: 1, media_count: 1 },
      }),
    );
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18' }));
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));
    const dialog = await chooseTarget(user);
    await user.click(within(dialog).getByRole('button', { name: 'Mover' }));

    expect(await screen.findByText('Se movió 1 medio a ST06.')).toBeDefined();
    expect(
      screen.getByText(/^ST06 queda ingestado, con 1 secuencia y 1 medio, el 40\s% de noche\.$/),
    ).toBeDefined();
    expect(screen.getByRole('heading', { level: 1, name: 'Tarjeta de ST03' })).toBeDefined();
    expect(screen.queryByText('La tarjeta pasó al despliegue de ST06.')).toBeNull();
    expect(await screen.findAllByText('Ahora en ST06')).toHaveLength(1);

    // The moved photo may go back to the card's own deployment, and to no other place it is in.
    await user.click(screen.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18' }));
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));
    const back = screen.getByRole('dialog');
    await user.click(within(back).getByRole('combobox', { name: 'A qué despliegue pertenecen' }));
    expect(screen.queryByRole('option', { name: /ST06/ })).toBeNull();
    await user.click(screen.getByRole('option', { name: /ST03/ }));
    await user.click(await within(back).findByRole('button', { name: 'Mover' }));

    expect(inputsOf(api, '/media/move_media').at(-1)).toMatchObject({ deployment: HOLDER });
    await vi.waitFor(() => {
      expect(screen.queryByText(/^Ahora en/)).toBeNull();
    });
  });

  it('says that the card moved when every file moved and the target has no visit yet', async () => {
    const api = cardsApi().answer(
      '/media/get_media_move_result',
      done({ ...MOVE_RESULT, card_moved_to: null }),
    );
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('button', { name: 'Mover medios' }));
    await user.click(within(await chooseTarget(user)).getByRole('button', { name: 'Mover' }));

    expect(await screen.findByText('La tarjeta pasó al despliegue de ST06.')).toBeDefined();
    expect(screen.getByRole('heading', { level: 1, name: 'Tarjeta de ST06' })).toBeDefined();
  });

  it('counts the sequences that stay in their open batch', async () => {
    const api = cardsApi().answer(
      '/media/get_media_move_warning',
      done({ sequences_with_answers: 0, sequences_in_open_batches: 2 }),
    );
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('button', { name: 'Mover medios' }));

    const dialog = await chooseTarget(user);

    expect(within(dialog).getByText('2 secuencias se quedan en su lote abierto.')).toBeDefined();
    expect(within(dialog).queryByText(/Nadie respondió/)).toBeNull();
  });

  it('says that the card moved when a held sequence took all its media', async () => {
    const user = show(cardsApi());
    await openCard(user);
    await user.click(screen.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18' }));
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));

    await user.click(within(await chooseTarget(user)).getByRole('button', { name: 'Mover' }));

    expect(await screen.findByText('La tarjeta pasó al despliegue de ST06.')).toBeDefined();
  });

  it('waits for the warning of a new choice before it offers the move', async () => {
    const api = cardsApi();
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18' }));
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));
    const dialog = await chooseTarget(user);
    hold(api, '/media/get_media_move_warning');

    await user.click(within(dialog).getByRole('combobox', { name: 'Qué medios' }));
    await user.click(await screen.findByRole('option', { name: /^Toda la tarjeta/ }));

    expect(within(dialog).queryByRole('heading', { name: 'Qué pasa al mover' })).toBeNull();
    expect(within(dialog).getByRole('button', { name: 'Mover' })).toHaveProperty('disabled', true);
  });

  it('drops the picked deployment once the choice of media rules it out', async () => {
    const api = cardsApi().answer(
      '/media/get_media_move_result',
      done({ ...MOVE_RESULT, card_moved_to: null, moved_media: 1 }),
    );
    const user = show(api);
    await openCard(user);
    const photo = 'Seleccionar Foto 14:12:18';
    await user.click(screen.getByRole('checkbox', { name: photo }));
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));
    await user.click(within(await chooseTarget(user)).getByRole('button', { name: 'Mover' }));
    await screen.findByText('Ahora en ST06');

    // The whole card sits in two deployments, so ST06 is offered until she picks the moved photo.
    await user.click(screen.getByRole('checkbox', { name: photo }));
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));
    const dialog = screen.getByRole('dialog');
    const which = within(dialog).getByRole('combobox', { name: 'Qué medios' });
    await user.click(which);
    await user.click(await screen.findByRole('option', { name: /^Toda la tarjeta/ }));
    await chooseTarget(user);
    await user.click(which);
    await user.click(await screen.findByRole('option', { name: /^Los seleccionados/ }));

    expect(within(dialog).getByRole('button', { name: 'Mover' })).toHaveProperty('disabled', true);
    expect(inputsOf(api, '/media/get_media_move_warning').at(-1)).toMatchObject({
      media: ['m-1', 'm-2', 'm-3', 'm-4'],
    });
  });

  it('keeps the dialog open and says why when the core refuses the move', async () => {
    const api = cardsApi().answer('/media/move_media', refused<'/media/move_media'>(403));
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('button', { name: 'Mover medios' }));
    const dialog = await chooseTarget(user);

    await user.click(within(dialog).getByRole('button', { name: 'Mover' }));

    expect(await within(dialog).findByText('Tu rol no permite este acto.')).toBeDefined();
    expect(inputsOf(api, '/media/get_media_move_result')).toEqual([]);
  });
});

describe('what the card view shows', () => {
  it('counts the media that wait for their check', async () => {
    const api = cardsApi().answer(
      '/media/list_imports',
      done([{ ...IMPORTED, media_unverified: 2 }]),
    );
    const user = show(api);
    await openCard(user);

    expect(screen.getByText(/^2 archivos sin verificar/)).toBeDefined();
  });

  it.each([
    ['Missing', 'Falta en la nube'],
    ['Erased', 'Borrado'],
  ])('shows the state of a %s file and opens none', async (status, words) => {
    const api = cardsApi();
    const call = api.call.bind(api);
    vi.spyOn(api, 'call').mockImplementation(async (path, input) => {
      const answered = await call(path, input);
      return path === '/media/list_sequence_media' && answered.outcome === 'done'
        ? done(
            (answered.answer as unknown as { medium: string }[]).map((medium) => ({
              ...medium,
              status,
            })) as never,
          )
        : answered;
    });
    const user = show(api);
    await openTab(user, 'Importaciones hechas');
    await user.click(await screen.findByRole('button', { name: /^Ver medios/ }));

    // Four tiles, the detail's picture and its row of state.
    expect(await screen.findAllByText(words)).toHaveLength(6);
    expect(screen.getByRole('button', { name: `Ver Foto 14:12:18 ${words}` })).toBeVisible();
    expect(inputsOf(api, '/media/get_medium')).toEqual([]);
  });

  it('shows a photo as opening while PACHA fetches it again (UC-02 E1)', async () => {
    const api = cardsApi();
    const reads: unknown[] = [];
    reply(api, '/media/get_medium', (input) => {
      const first = !reads.some((read) => JSON.stringify(read) === JSON.stringify(input));
      reads.push(input);
      // The second read stays open, so the tile keeps what it shows between the two.
      return first
        ? Promise.resolve(
            done<'/media/get_medium'>({
              medium: 'm-1',
              kind: 'still',
              content: 'AAAA',
              opens: false,
            }),
          )
        : new Promise(() => undefined);
    });
    const user = show(api);
    await openCard(user);
    await vi.waitFor(() => {
      expect(reads.length).toBeGreaterThan(new Set(reads.map((read) => JSON.stringify(read))).size);
    });
    await act(() => Promise.resolve());

    // The name of a tile holds the words that stand in place of its picture (WCAG 2.5.3).
    expect(screen.getByRole('button', { name: 'Ver Foto 14:12:18 Abriendo…' })).toBeVisible();
    expect(screen.queryByText('PACHA no pudo abrir este archivo.')).toBeNull();
  });

  it('offers no move for a card of which PACHA holds no medium', async () => {
    const api = cardsApi().answer('/media/list_card_sequences', done([]));
    const user = show(api);
    await openTab(user, 'Importaciones hechas');
    await user.click(await screen.findByRole('button', { name: /^Ver medios/ }));

    expect(await screen.findByText('PACHA no tiene medios de esta tarjeta.')).toBeDefined();
    expect(screen.queryByRole('button', { name: 'Mover medios' })).toBeNull();
  });

  it('says nothing about the media of a card before it has read them', async () => {
    const api = cardsApi();
    hold(api, '/media/list_card_sequences');
    const user = show(api);
    await openTab(user, 'Importaciones hechas');

    await user.click(await screen.findByRole('button', { name: /^Ver medios/ }));

    expect(await screen.findByRole('heading', { level: 1, name: /^Tarjeta de/ })).toBeDefined();
    expect(screen.queryByText('PACHA no tiene medios de esta tarjeta.')).toBeNull();
  });

  it('gives the focus back to the tab when she leaves a card (WCAG 2.4.3)', async () => {
    const user = show(cardsApi());
    await openCard(user);

    await user.click(screen.getByRole('button', { name: 'Volver a tarjetas' }));

    await vi.waitFor(() => {
      expect(document.activeElement).toBe(
        screen.getByRole('tab', { name: 'Importaciones hechas' }),
      );
    });
  });

  it('takes a selection of every file as the whole card', async () => {
    const user = show(cardsApi());
    await openCard(user);
    for (const box of screen.getAllByRole('checkbox', { name: /^Seleccionar/ })) {
      await user.click(box);
    }
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));

    const dialog = await chooseTarget(user);

    expect(within(dialog).getByText(/la tarjeta pasa con ellos/)).toBeDefined();
  });

  it('keeps the dialog open while the move is under way', async () => {
    const api = cardsApi();
    hold(api, '/media/move_media');
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('button', { name: 'Mover medios' }));
    const dialog = await chooseTarget(user);
    await user.click(within(dialog).getByRole('button', { name: 'Mover' }));

    await user.keyboard('{Escape}');

    expect(screen.getByRole('dialog')).toBeDefined();
  });

  it('says that the window could not send a move', async () => {
    const api = cardsApi().answer('/media/move_media', {
      outcome: 'not-sent',
      reason: 'no-bridge' as never,
    });
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('button', { name: 'Mover medios' }));
    const dialog = await chooseTarget(user);
    await user.click(within(dialog).getByRole('button', { name: 'Mover' }));

    expect(
      await within(dialog).findByText('La ventana no pudo enviar el pedido a PACHA.'),
    ).toBeDefined();
  });

  it('asks for a survey before it lists the imports', async () => {
    const user = show(cardsApi().answer('/field_register/list_surveys', done([])));
    await openTab(user, 'Importaciones hechas');

    expect(await screen.findByText('Todavía no hay campañas')).toBeDefined();
  });

  it('hides the cards of one survey while it reads those of another', async () => {
    const api = cardsApi().answer(
      '/field_register/list_surveys',
      done(
        ['Monitoreo 2025', 'Monitoreo 2026'].map((name) => ({
          survey: name,
          code: name,
          name,
          deployments_count: 1,
          period: { start: '2025-05-01T00:00:00-05:00', end: '2025-10-31T00:00:00-05:00' },
        })),
      ),
    );
    const user = show(api);
    await openTab(user, 'Importaciones hechas');
    await screen.findByRole('button', { name: /^Ver medios/ });
    hold(api, '/media/list_imports');

    await user.click(screen.getByRole('combobox'));
    await user.click(await screen.findByRole('option', { name: /2026/ }));

    expect(screen.queryByRole('button', { name: /^Ver medios/ })).toBeNull();
  });
});

describe('the rules of the card view and of the move', () => {
  const many = Array.from({ length: 13 }, (_, index) => ({
    ...FIRST_SEQUENCE,
    sequence: `s-${String(index)}`,
  }));

  // Thirteen sequences of one photo each, one more than the first page shows.
  function manySequences(failing?: string): CardsCore {
    const api = cardsApi().answer('/media/list_card_sequences', done(many));
    reply(api, '/media/list_sequence_media', (input) => {
      const { sequence } = input as { sequence: string };
      return Promise.resolve(
        sequence === failing ? refused(409) : done([mediumOf(sequence, null)] as never),
      );
    });
    return api;
  }

  async function openMany(user: User): Promise<void> {
    await openTab(user, 'Importaciones hechas');
    await user.click(await screen.findByRole('button', { name: /^Ver medios/ }));
    await screen.findByText('12 de 13 secuencias a la vista');
  }

  it('moves every sequence of a card, also those beyond the first page', async () => {
    const api = manySequences();
    const user = show(api);
    await openMany(user);

    await moveWholeCard(user);

    expect(inputsOf(api, '/media/move_media')).toMatchObject([
      { media: many.map((each) => each.sequence) },
    ]);
  });

  it('moves nothing when one sequence of the card cannot be read', async () => {
    const api = manySequences('s-12');
    const user = show(api);
    await openMany(user);
    await user.click(screen.getByRole('button', { name: 'Mover medios' }));
    const dialog = screen.getByRole('dialog');
    await user.click(within(dialog).getByRole('combobox', { name: 'A qué despliegue pertenecen' }));

    await user.click(await screen.findByRole('option', { name: /^ST06/ }));

    expect(await within(dialog).findByText(CONFLICT)).toBeDefined();
    expect(within(dialog).getByRole('button', { name: 'Mover' })).toHaveProperty('disabled', true);
    expect(inputsOf(api, '/media/get_media_move_warning')).toEqual([]);
  });

  it('reads the card again after a move', async () => {
    const api = cardsApi();
    const user = show(api);
    await openCard(user);

    await moveWholeCard(user);

    await vi.waitFor(() => {
      expect(inputsOf(api, '/media/list_card_sequences')).toHaveLength(2);
    });
  });

  it('forgets an earlier selection when she moves the whole card', async () => {
    const api = cardsApi();
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18' }));

    await moveWholeCard(user);

    expect(inputsOf(api, '/media/move_media')).toMatchObject([
      { media: ['m-1', 'm-2', 'm-3', 'm-4'] },
    ]);
    expect(screen.queryByRole('button', { name: 'Quitar la selección' })).toBeNull();
  });

  it('empties the selection on request', async () => {
    const user = show(cardsApi());
    await openCard(user);
    const box = screen.getByRole('checkbox', { name: 'Seleccionar Foto 14:12:18' });
    await user.click(box);

    await user.click(screen.getByRole('button', { name: 'Quitar la selección' }));

    expect(box).toHaveProperty('checked', false);
    expect(screen.queryByRole('button', { name: 'Mover a otro despliegue' })).toBeNull();
  });

  it('details the medium that she opens, with its date and where it is after a move', async () => {
    // A move of one medium leaves the card where it was.
    const api = cardsApi().answer(
      '/media/get_media_move_result',
      done({ ...MOVE_RESULT, card_moved_to: null }),
    );
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('button', { name: 'Ver Video 18:48:05' }));
    const detail = screen.getByRole('complementary', { name: 'Detalle del medio' });
    expect(within(detail).getByRole('heading', { name: 'Video 18:48:05' })).toBeDefined();
    expect(within(detail).getByText('23 sep 2025, 18:48:05 (cámara)')).toBeDefined();
    expect(within(detail).getByText(/^ST03 ·/)).toBeDefined();

    await selectAndMove(user, 'Video 18:48:05');

    expect(await within(detail).findByText(/^ST06 ·/)).toBeDefined();
  });

  it('says that the card moved once earlier moves took the rest of its media', async () => {
    const api = cardsApi().answer(
      '/media/get_media_move_result',
      done({ ...MOVE_RESULT, card_moved_to: null }),
    );
    const user = show(api);
    await openCard(user);
    await selectAndMove(user, 'Foto 14:12:18');
    await screen.findByText('Ahora en ST06');
    expect(screen.queryByText('La tarjeta pasó al despliegue de ST06.')).toBeNull();

    await selectAndMove(user, 'Foto 14:12:18 (2)', 'Foto 18:48:02', 'Video 18:48:05');

    expect(await screen.findByText('La tarjeta pasó al despliegue de ST06.')).toBeDefined();
  });

  it('says that the media moved when PACHA cannot read the result', async () => {
    const api = cardsApi();
    reply(api, '/media/get_media_move_result', () => Promise.resolve(refused(501)));
    const user = show(api);
    await openCard(user);

    await moveWholeCard(user);

    expect(
      await screen.findByText('Los medios se movieron, pero PACHA no pudo leer el resultado.'),
    ).toBeDefined();
  });

  it('claims no protection that did not happen, and counts a medium once', async () => {
    const api = cardsApi().answer(
      '/media/get_media_move_result',
      done({
        ...MOVE_RESULT,
        target_station_protected: false,
        marked_dataset_versions: [
          { dataset_version: 'v-1', evaluations: ['a'], media_now_elsewhere: ['m-1', 'm-2'] },
          { dataset_version: 'v-2', evaluations: ['b'], media_now_elsewhere: ['m-1'] },
        ],
      }),
    );
    const user = show(api);
    await openCard(user);

    await moveWholeCard(user);

    expect(
      await screen.findByText(/2 versiones de conjuntos de datos y 2 evaluaciones, con 2 medios/),
    ).toBeDefined();
    expect(screen.queryByText(/quedó protegida/)).toBeNull();
  });

  it.each([
    '/media/list_card_sequences',
    '/media/list_sequence_media',
    '/media/get_media_move_warning',
  ] as const)('says why %s failed in the card view', async (path) => {
    const api = cardsApi();
    reply(api, path, () => Promise.resolve(refused(409)));
    const user = show(api);
    await openTab(user, 'Importaciones hechas');
    await user.click(await screen.findByRole('button', { name: /^Ver medios/ }));
    if (path === '/media/get_media_move_warning') {
      await user.click(await screen.findByRole('button', { name: 'Mover medios' }));
      const dialog = screen.getByRole('dialog');
      await user.click(
        within(dialog).getByRole('combobox', { name: 'A qué despliegue pertenecen' }),
      );
      await user.click(await screen.findByRole('option', { name: /^ST06/ }));
    }

    expect(await screen.findByText(CONFLICT)).toBeDefined();
  });

  it.each(['/media/list_imports', '/field_register/list_deployments'] as const)(
    'says why %s failed in the list of imports',
    async (path) => {
      const api = cardsApi();
      reply(api, path, () => Promise.resolve(refused(409)));
      const user = show(api);

      await openTab(user, 'Importaciones hechas');

      expect(await screen.findByRole('alert')).toHaveProperty('textContent', CONFLICT);
    },
  );

  it('says that no other deployment can take the media', async () => {
    const api = cardsApi().answer('/field_register/list_deployments', done([firstOf(DEPLOYMENTS)]));
    const user = show(api);
    await openCard(user);

    await user.click(screen.getByRole('button', { name: 'Mover medios' }));

    expect(screen.getByText('No hay otro despliegue al que moverlos.')).toBeDefined();
  });

  it('names no open batch when none holds a sequence', async () => {
    const api = cardsApi().answer(
      '/media/get_media_move_warning',
      done({ sequences_with_answers: 3, sequences_in_open_batches: 0 }),
    );
    const user = show(api);
    await openCard(user);
    await user.click(screen.getByRole('button', { name: 'Mover medios' }));

    const dialog = await chooseTarget(user);

    expect(within(dialog).queryByText(/en su lote abierto/)).toBeNull();
  });

  it('writes the plain dates of a card and the import on the clock of this computer', async () => {
    vi.stubEnv('TZ', 'America/Guayaquil');
    const api = cardsApi().answer(
      '/media/list_imports',
      done([{ ...IMPORTED, imported_at: '2025-10-15T01:00:00Z' }]),
    );
    const user = show(api);

    await openTab(user, 'Importaciones hechas');

    expect(await screen.findByRole('cell', { name: '20 sep 2025 – 23 sep 2025' })).toBeDefined();
    expect(screen.getByRole('cell', { name: '14 oct 2025 20:00' })).toBeDefined();
  });

  it('closes a card on a change of tab made while its deployments load', async () => {
    const api = cardsApi();
    const waiting: (() => void)[] = [];
    reply(
      api,
      '/field_register/list_deployments',
      () =>
        new Promise((resolve) => {
          waiting.push(() => {
            resolve(done<'/field_register/list_deployments'>([...DEPLOYMENTS]));
          });
        }),
    );
    const user = show(api);
    await openTab(user, 'Importaciones hechas');
    await user.click(await screen.findByRole('button', { name: /^Ver medios/ }));
    await openTab(user, 'Repaso de vacías');
    await openTab(user, 'Importaciones hechas');

    act(() => {
      for (const release of waiting) {
        release();
      }
    });

    expect(await screen.findByRole('rowheader', { name: /^ST03 ·/ })).toBeDefined();
    expect(screen.queryByRole('heading', { level: 1, name: /^Tarjeta de/ })).toBeNull();
  });

  it('hides the tabs once the import of one card leaves step 1', async () => {
    const user = show(mainFlowApi());
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
    expect(screen.getByRole('tab', { name: 'Importaciones hechas' })).toBeDefined();

    await user.click(screen.getByRole('button', { name: 'Leer la tarjeta' }));

    await screen.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
    expect(screen.queryByRole('tab')).toBeNull();
  });
});

async function readArchive(user: User): Promise<void> {
  await openTab(user, 'Un archivo de muchas tarjetas');
  await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');
  await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
  await screen.findByRole('heading', { name: 'Un despliegue por estación y periodo' });
}

const SOURCE = { location: 'this computer', top_folder: 'D:\\M' };

describe('importing an archive', () => {
  it('saves the folder pattern before it reads the tree (V9)', async () => {
    const api = cardsApi();
    const user = show(api);

    await readArchive(user);

    const paths = api.calls.map((call) => call.path);
    expect(paths.indexOf('/media/save_folder_name_pattern')).toBeLessThan(
      paths.indexOf('/media/get_archive_proposal'),
    );
    expect(inputsOf(api, '/media/save_folder_name_pattern')).toEqual([
      { coordinator: COORDINATOR, folder_name_pattern: '{station}_R{revision}' },
    ]);
  });

  it('keeps the proposal while she looks at another tab', async () => {
    const user = show(cardsApi());
    await readArchive(user);

    const proposal = { name: 'Un despliegue por estación y periodo' };
    await openTab(user, 'Importaciones hechas');
    expect(screen.queryByRole('heading', proposal)).toBeNull();
    await openTab(user, 'Un archivo de muchas tarjetas');

    expect(screen.getByRole('heading', proposal)).toBeDefined();
  });

  it('saves the pattern without the spaces around it', async () => {
    const api = cardsApi();
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');
    const pattern = screen.getByRole('textbox', { name: 'Cómo se llaman las carpetas de tarjeta' });
    await user.type(pattern, '  ');

    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));

    expect(inputsOf(api, '/media/save_folder_name_pattern')).toEqual([
      { coordinator: COORDINATOR, folder_name_pattern: '{station}_R{revision}' },
    ]);
  });

  it('confirms the registered deployments that stay marked, with their survey', async () => {
    const api = cardsApi();
    const user = show(api);
    await readArchive(user);

    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));

    expect(inputsOf(api, '/media/import_archive')).toEqual([
      {
        coordinator: COORDINATOR,
        confirmation: {
          source: SOURCE,
          confirmed_deployments: [HOLDER],
          folder_mappings: [],
          skipped_folders: [],
          survey_choices: [{ deployment: HOLDER, survey: expect.any(String) as string }],
        },
      },
    ]);
    await screen.findByRole('heading', { name: 'Archivo importado' });
  });

  it('leaves a deployment with no survey when she says so', async () => {
    const api = cardsApi();
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('combobox', { name: /^Campaña del despliegue ST03/ }));
    await user.click(await screen.findByRole('option', { name: 'Sin campaña' }));

    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));

    expect(inputsOf(api, '/media/import_archive')).toEqual([
      expect.objectContaining({
        confirmation: expect.objectContaining({ survey_choices: [] }) as unknown,
      }),
    ]);
  });

  it('reads nothing without a folder', async () => {
    const api = cardsApi();
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');

    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));

    expect(api.calls.filter((call) => call.path.startsWith('/media/'))).toEqual([]);
  });

  it('says how to write a pattern that the core refuses', async () => {
    const api = cardsApi().answer(
      '/media/save_folder_name_pattern',
      refused<'/media/save_folder_name_pattern'>(422),
    );
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));

    expect(await screen.findByText(/debe marcar \{station\} una vez/)).toBeDefined();
    expect(inputsOf(api, '/media/get_archive_proposal')).toEqual([]);
  });

  it('weighs the night share of each card by its media', async () => {
    const card = firstOf(ARCHIVE_RESULT.imported_cards);
    const cards = [
      { ...card, media_recorded: 100, night_share: 0.1 },
      { ...card, media_recorded: 300, night_share: 0.5, card: 'another' },
    ];
    const api = cardsApi().answer(
      '/media/get_archive_import_result',
      done({ ...ARCHIVE_RESULT, imported_cards: cards }),
    );
    const user = show(api);
    await readArchive(user);

    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));

    expect(await screen.findByText(/^40\s%$/)).toBeDefined();
  });

  it('imports nothing once she unmarks the only deployment', async () => {
    const user = show(cardsApi());
    await readArchive(user);

    await user.click(screen.getByRole('checkbox', { name: /^Confirmar el despliegue ST03/ }));

    const button = screen.getByRole('button', { name: 'Importar 0 tarjetas' });
    expect(button).toHaveProperty('disabled', true);
  });

  it('follows the task of a copy whose answer was lost until the task ends', async () => {
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/desktop_shell/get_background_task', RUNNING);
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByText('1 de 2 tarjetas listas');

    api.answer('/desktop_shell/get_background_task', done({ state: 'Finished' } as never));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });

    expect(await screen.findByRole('heading', { name: 'Archivo importado' })).toBeDefined();
  });

  it('cancels the task and says which card PACHA discarded (V10)', async () => {
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/desktop_shell/get_background_task', RUNNING)
      .answer('/desktop_shell/cancel_task', done(undefined));
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByText('1 de 2 tarjetas listas');
    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
    expect(inputsOf(api, '/desktop_shell/cancel_task')).toEqual([
      { member: COORDINATOR, task: ARCHIVE_RESULT.task },
    ]);

    api
      .answer(
        '/media/get_archive_import_result',
        done({ ...ARCHIVE_RESULT, discarded_card: 'ST03_R2', removed_files: 7 }),
      )
      .answer('/desktop_shell/get_background_task', done({ state: 'Cancelled' } as never));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });

    const cards = await screen.findByRole('region', { name: 'Tarjetas del archivo' });
    expect(cards.textContent).toContain('1 tarjeta terminadase queda importada');
    expect(cards.textContent).toContain('Tarjeta ST03_R2descartada entera');
    expect(screen.getByText('Cancelada en la tarjeta ST03_R2.')).toBeDefined();
    expect(
      screen.getByText('PACHA quitó los 7 archivos de la tarjeta ST03_R2 que ya había copiado.'),
    ).toBeDefined();
    expect(screen.getByText(/no propone la carpeta ya importada/)).toBeDefined();
    // The title names the folder of the archive, not its whole path.
    expect(
      screen.getByRole('heading', { name: 'Importación del archivo «M» cancelada' }),
    ).toBeDefined();
  });

  // Cancels the import of the archive in the folder given, whose task then ends as cancelled.
  async function cancelArchive(
    folder: string,
    result: Partial<typeof ARCHIVE_RESULT>,
  ): Promise<void> {
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/desktop_shell/get_background_task', RUNNING)
      .answer('/desktop_shell/cancel_task', done(undefined));
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), folder);
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
    await user.click(await screen.findByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByText('1 de 2 tarjetas listas');
    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
    api
      .answer('/media/get_archive_import_result', done({ ...ARCHIVE_RESULT, ...result }))
      .answer('/desktop_shell/get_background_task', done({ state: 'Cancelled' } as never));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });
    await screen.findByRole('region', { name: 'Tarjetas del archivo' });
  }

  it('shows no finished row and no note when the cancel came before any card finished', async () => {
    await cancelArchive('D:\\M', { imported_cards: [], discarded_card: 'ST03_R1' });

    const cards = screen.getByRole('region', { name: 'Tarjetas del archivo' });
    expect(cards.textContent).not.toMatch(/terminada/u);
    // The head counts the cards that she confirmed, finished or not.
    expect(cards.textContent).toContain('M · 2 tarjetas');
    expect(ARCHIVE_TEXTS.archiveSize('M', 1)).toBe('M · 1 tarjeta');
    expect(screen.queryByText(/no propone/u)).toBeNull();
  });

  it('counts several finished cards and one removed file, under the folder’s name', async () => {
    const card = firstOf(ARCHIVE_RESULT.imported_cards);

    await cancelArchive('/home/nora/Archivo de prueba', {
      imported_cards: [card, { ...card, card: 'another card' }],
      discarded_card: 'ST03_R2',
      removed_files: 1,
    });

    const cards = screen.getByRole('region', { name: 'Tarjetas del archivo' });
    expect(cards.textContent).toContain('Archivo de prueba · 2 tarjetas');
    expect(cards.textContent).toContain('2 tarjetas terminadasse quedan importadas');
    expect(screen.getByText(/no propone las 2 carpetas ya importadas/u)).toBeDefined();
    expect(
      screen.getByText('PACHA quitó el archivo de la tarjeta ST03_R2 que ya había copiado.'),
    ).toBeDefined();
    // The focus was on the button that cancelled, which the ended import no longer draws.
    expect(document.activeElement).toBe(
      screen.getByRole('heading', {
        name: 'Importación del archivo «Archivo de prueba» cancelada',
      }),
    );
  });

  // A focus that moves after the draw leaves a moment in which the heading shows and the body
  // still holds the focus, so this looks at the first draw that holds the heading.
  it('holds the focus on the heading of a cancelled import from the moment it shows', async () => {
    const focused: (Element | null)[] = [];
    const observer = new MutationObserver(() => {
      if (document.getElementById('archive-ended') !== null) {
        focused.push(document.activeElement);
      }
    });
    observer.observe(document.body, { childList: true, subtree: true });

    await cancelArchive('D:\\M', { imported_cards: [], discarded_card: 'ST03_R1' });
    observer.disconnect();

    expect(focused[0]).toBe(document.getElementById('archive-ended'));
  });

  it.each(['Failed', 'Interrupted'])('says that a %s task stopped the import', async (state) => {
    const api = cardsApi().answer('/desktop_shell/get_background_task', done({ state } as never));
    const user = show(api);
    await readArchive(user);

    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));

    expect(await screen.findByRole('heading', { name: 'La importación se detuvo' })).toBeDefined();
  });

  it.each(['OtherCameraFiles', 'FilesOutsidePeriod'])(
    'opens the media of a card that waits for %s, to move them (D-684)',
    async (reason) => {
      const other = {
        ...RESULT_CARD,
        card: 'another card',
        visit: { ...RESULT_CARD.visit, visit: 'f6f6f6f6-0000-4000-8000-000000000003' },
      };
      const api = cardsApi().answer(
        '/media/get_archive_import_result',
        resultWith({
          imported_cards: [other, RESULT_CARD],
          waiting_cards: [{ card_label: 'ST03_R2', reason: reason as never }],
        }),
      );
      const user = show(api);
      await importArchive(user);

      await user.click(
        screen.getByRole('button', { name: 'Decidir sobre los archivos de la tarjeta ST03_R2' }),
      );

      expect(
        await screen.findByRole('heading', { level: 1, name: 'Tarjeta de ST03' }),
      ).toBeDefined();
      expect(inputsOf(api, '/media/list_card_sequences')).toEqual([
        { coordinator: COORDINATOR, card: CARD },
      ]);
    },
  );

  it.each([
    ['ST03_R2', 'ClockFailed', /^Ninguna pantalla corrige la hora todavía/],
    ['ST09_R1', 'OtherCameraFiles', 'Ábrela en «Importaciones hechas».'],
  ])('offers no button for %s that waits for %s', async (label, reason, words) => {
    const api = cardsApi().answer(
      '/media/get_archive_import_result',
      done({ ...ARCHIVE_RESULT, waiting_cards: [{ card_label: label, reason: reason as never }] }),
    );
    const user = show(api);

    await importArchive(user);

    expect(screen.getByText(words)).toBeDefined();
    expect(screen.queryByRole('button', { name: /^Decidir/ })).toBeNull();
  });

  it('keeps the proposal when the window could not send the import', async () => {
    const api = cardsApi().answer('/media/import_archive', {
      outcome: 'not-sent',
      reason: 'invalid',
    } as never);
    const user = show(api);
    await readArchive(user);

    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));

    expect(await screen.findByText('La ventana no pudo enviar el pedido a PACHA.')).toBeDefined();
    expect(screen.getByRole('button', { name: 'Importar 2 tarjetas' })).toBeDefined();
    expect(inputsOf(api, '/media/get_archive_import_result')).toEqual([]);
  });

  it('marks the entries around the first photo and offers the others (V11.1, V11.2)', async () => {
    const api = cardsApi().answer(
      '/field_register/list_card_entries',
      done([
        ...CARD_ENTRIES,
        { ...entryOf('e-0', 'revision', '2025-04-01T09:00:00-05:00'), registered: true },
      ]),
    );
    const user = show(api);
    await readArchive(user);

    await user.click(
      screen.getByRole('button', { name: 'Proponer desde Epicollect el despliegue de ST07' }),
    );

    const marked = await screen.findAllByRole('checkbox', { name: /cámara e-/ });
    expect(marked.map((box) => (box as HTMLInputElement).checked)).toEqual([true, true, false]);
    expect(screen.queryByRole('checkbox', { name: /cámara e-0/ })).toBeNull();
    expect(inputsOf(api, '/field_register/list_card_entries')).toEqual([
      {
        coordinator: COORDINATOR,
        station: NEW_STATION,
        first_photo_time: '2025-03-04T08:00:00-05:00',
      },
    ]);
  });

  it('registers the entries that she leaves marked, and reads again (V11)', async () => {
    const api = cardsApi();
    const user = show(api);
    await readArchive(user);
    await user.click(
      screen.getByRole('button', { name: 'Proponer desde Epicollect el despliegue de ST07' }),
    );
    await user.click(await screen.findByRole('checkbox', { name: /cámara e-2/ }));
    await user.click(screen.getByRole('checkbox', { name: /cámara e-3/ }));
    const deployments = inputsOf(api, '/field_register/list_deployments').length;

    await user.click(screen.getByRole('button', { name: 'Registrar el despliegue' }));

    expect(inputsOf(api, '/field_register/register_deployment_from_entries')).toEqual([
      { coordinator: COORDINATOR, station: NEW_STATION, entries: ['e-1', 'e-3'] },
    ]);
    expect(inputsOf(api, '/media/get_archive_proposal')).toHaveLength(2);
    // The new deployment is read again, so its row can name it.
    expect(inputsOf(api, '/field_register/list_deployments').length).toBeGreaterThan(deployments);
  });

  it('asks the station of a card without visit before it offers entries', async () => {
    vi.setSystemTime(new Date('2025-10-14T12:00:00'));
    const api = cardsApi()
      .answer('/field_register/list_card_entries', done([]))
      .answer('/field_register/list_unregistered_entries', done([]));
    const user = show(api);
    await readArchive(user);

    await user.click(
      screen.getByRole('button', { name: 'Proponer desde Epicollect la visita de ST03_R9' }),
    );

    expect(await screen.findByText(/Epicollect no tiene visitas/)).toBeDefined();
    expect(inputsOf(api, '/field_register/list_unregistered_entries')).toEqual([
      {
        coordinator: COORDINATOR,
        station: STATION,
        period: { start: '2000-01-01', end: '2025-10-14' },
      },
    ]);
  });

  it('offers no entry for a card whose folder names no station', async () => {
    const api = cardsApi().answer(
      '/media/get_folder_station',
      done({ folder_name: 'ST03', station: null }),
    );
    const user = show(api);
    await readArchive(user);

    await user.click(
      screen.getByRole('button', { name: 'Proponer desde Epicollect la visita de ST03_R9' }),
    );

    expect(await screen.findByRole('alert')).toBeDefined();
    expect(inputsOf(api, '/field_register/list_unregistered_entries')).toEqual([]);
  });

  it('says why a cancel was refused', async () => {
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/desktop_shell/get_background_task', RUNNING)
      .answer('/desktop_shell/cancel_task', refused<'/desktop_shell/cancel_task'>(403));
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByText('1 de 2 tarjetas listas');

    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));

    expect(await screen.findByText('Tu rol no permite este acto.')).toBeDefined();
  });

  it('maps the code of an unmatched folder to a station and reads again (MI23)', async () => {
    const api = cardsApi();
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('combobox', { name: 'Estación de la carpeta CAM22_R1' }));
    await user.click(await screen.findByRole('option', { name: 'ST07' }));

    await user.click(screen.getByRole('button', { name: 'Guardar la estación de CAM22_R1' }));

    expect(inputsOf(api, '/media/save_folder_mapping')).toEqual([
      { coordinator: COORDINATOR, folder_name: 'CAM22', station: NEW_STATION },
    ]);
    expect(inputsOf(api, '/media/get_archive_proposal')).toHaveLength(2);
  });
});

async function importArchive(user: User): Promise<void> {
  await readArchive(user);
  await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
  await screen.findByRole('heading', { name: 'Archivo importado' });
}

function announce(api: CardsCore): void {
  act(() => {
    api.announce(ShellList.BackgroundTasks);
  });
}

// The archive's task counts whole cards: one of the two that she confirmed is ready.
const RUNNING = done({ state: 'Running', units_done: 1, units_total: 2 } as never);
const FINISHED = done({ state: 'Finished' } as never);

function copiedCards(ready: number): never {
  return done({ state: 'Running', units_done: ready, units_total: 2 } as never) as never;
}

describe('the rules of the archive', () => {
  it('follows the copy and lets her cancel while the import still runs (V10)', async () => {
    const api = cardsApi()
      .answer('/desktop_shell/get_background_task', RUNNING)
      .answer('/desktop_shell/cancel_task', done(undefined));
    hold(api, '/media/import_archive');
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    const cancel = screen.getByRole('button', { name: 'Cancelar la importación' });
    expect(cancel).toHaveProperty('disabled', true);
    // Until the task is read, the total is the number of cards that she confirmed.
    expect(screen.getByText('0 de 2 tarjetas listas')).toBeDefined();
    // The task's own total counts from then on.
    api.answer(
      '/desktop_shell/get_background_task',
      done({ state: 'Running', units_done: 1, units_total: 3 } as never),
    );

    announce(api);

    expect(await screen.findByText('1 de 3 tarjetas listas')).toBeDefined();
    await user.click(cancel);
    expect(inputsOf(api, '/desktop_shell/cancel_task')).toEqual([
      { member: COORDINATOR, task: ARCHIVE_RESULT.task },
    ]);
  });

  it('says why a result cannot be read and reads it again on request', async () => {
    const api = cardsApi()
      .answer('/media/get_archive_import_result', refused(409))
      .answer('/desktop_shell/get_background_task', FINISHED);
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    expect(await screen.findByRole('alert')).toHaveProperty(
      'textContent',
      `PACHA no pudo leer el resultado de la importación. ${CONFLICT}`,
    );
    api.answer('/media/get_archive_import_result', done(ARCHIVE_RESULT));

    await user.click(screen.getByRole('button', { name: 'Volver a leer el resultado' }));

    expect(await screen.findByRole('heading', { name: 'Archivo importado' })).toBeDefined();
  });

  it('keeps following an import whose result could not be read', async () => {
    const api = cardsApi()
      .answer('/media/get_archive_import_result', refused(409))
      .answer('/desktop_shell/get_background_task', FINISHED);
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByRole('alert');
    api.answer('/media/get_archive_import_result', done(ARCHIVE_RESULT));

    announce(api);

    expect(await screen.findByRole('heading', { name: 'Archivo importado' })).toBeDefined();
  });

  it('lets her leave a copy whose result cannot be read', async () => {
    const api = cardsApi().answer('/media/get_archive_import_result', refused(409));
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));

    await user.click(await screen.findByRole('button', { name: 'Volver al origen' }));

    expect(screen.getByRole('heading', { name: 'Elegir el origen' })).toBeDefined();
  });

  it('keeps a lost copy that still runs and moves its progress', async () => {
    const card = firstOf(ARCHIVE_RESULT.imported_cards);
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/desktop_shell/get_background_task', copiedCards(0))
      // The result also lists three cards of an earlier import, each with a visit of its own.
      .answer(
        '/media/get_archive_import_result',
        done({
          ...ARCHIVE_RESULT,
          imported_cards: ['a', 'b', 'c'].map((name) => ({
            ...card,
            card: name,
            visit: { ...card.visit, visit: `earlier-${name}` },
          })),
        }),
      );
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByText('0 de 2 tarjetas listas');
    api.answer('/desktop_shell/get_background_task', copiedCards(1));

    announce(api);

    expect(await screen.findByText('1 de 2 tarjetas listas')).toBeDefined();
    expect(screen.queryByRole('heading', { name: 'Archivo importado' })).toBeNull();
  });

  it('reads the result again when the lists change and when the tab comes back', async () => {
    const api = cardsApi();
    const user = show(api);
    await importArchive(user);
    const waiting = { name: 'Tarjetas por resolver (1)' };
    await openTab(user, 'Importaciones hechas');
    // She resolves the card while the archive's tab is out of view, where no change is read.
    api.answer('/media/get_archive_import_result', done({ ...ARCHIVE_RESULT, waiting_cards: [] }));
    const reads = inputsOf(api, '/media/get_archive_import_result').length;
    announce(api);
    expect(inputsOf(api, '/media/get_archive_import_result')).toHaveLength(reads);

    await openTab(user, 'Un archivo de muchas tarjetas');

    await vi.waitFor(() => {
      expect(screen.queryByRole('heading', waiting)).toBeNull();
    });
    api.answer('/media/get_archive_import_result', done(ARCHIVE_RESULT));
    announce(api);
    expect(await screen.findByRole('heading', waiting)).toBeDefined();
  });

  it('gives a way back to the last archive after she leaves the screen', async () => {
    const api = cardsApi().answer('/desktop_shell/get_background_task', FINISHED);
    await importArchive(show(api));
    cleanup();
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');

    await user.click(screen.getByRole('button', { name: 'Ver el resultado del último archivo' }));

    expect(await screen.findByRole('heading', { name: 'Archivo importado' })).toBeDefined();
    expect(inputsOf(api, '/media/get_archive_import_result').at(-1)).toEqual({
      coordinator: COORDINATOR,
      source: SOURCE,
    });
    // The visits kept on this computer name each card in both tables.
    expect(screen.getAllByRole('rowheader', { name: 'ST03_R2' })).toHaveLength(2);
  });

  it('keeps no way back to an import that the core refused', async () => {
    const api = cardsApi().answer('/media/import_archive', refused(403));
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByText(ROLE);

    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));

    expect(screen.queryByRole('button', { name: /último archivo/ })).toBeNull();
  });

  it.each([
    ['/media/get_archive_proposal', undefined],
    ['/field_register/list_card_entries', 'entries'],
    ['/field_register/list_unregistered_entries', 'entries'],
    ['/field_register/register_deployment_from_entries', 'register'],
    ['/media/get_folder_station', 'card'],
    ['/media/save_folder_mapping', 'mapping'],
  ] as const)('says why %s was refused', async (path, step) => {
    const api = cardsApi();
    const user = show(api);
    if (step === undefined) {
      api.answer(path, refused(403));
      await openTab(user, 'Un archivo de muchas tarjetas');
      await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');
      await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
    } else {
      await readArchive(user);
      reply(api, path, () => Promise.resolve(refused(403)));
    }
    if (step === 'entries' || step === 'register') {
      await user.click(screen.getByRole('button', { name: /de ST07$/ }));
    }
    if (step === 'register') {
      await user.click(await screen.findByRole('button', { name: 'Registrar el despliegue' }));
    } else if (step === 'card') {
      await user.click(screen.getByRole('button', { name: /visita de ST03_R9$/ }));
    } else if (step === 'mapping') {
      await user.click(screen.getByRole('combobox', { name: /CAM22_R1$/ }));
      await user.click(await screen.findByRole('option', { name: 'ST07' }));
      await user.click(screen.getByRole('button', { name: /^Guardar la estación/ }));
    }

    expect(await screen.findByRole('alert')).toHaveProperty('textContent', ROLE);
  });

  it('says why the deployments could not be read, on the proposal only', async () => {
    const user = show(cardsApi().answer('/field_register/list_deployments', refused(403)));

    await openTab(user, 'Un archivo de muchas tarjetas');
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));

    expect(await screen.findByRole('alert')).toHaveProperty('textContent', ROLE);
    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('goes back to the folder from the proposal and from the result', async () => {
    const user = show(cardsApi());
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
    await user.click(await screen.findByRole('button', { name: 'Importar 2 tarjetas' }));

    await user.click(await screen.findByRole('button', { name: 'Importar otro archivo' }));

    expect(screen.getByRole('heading', { name: 'Elegir el origen' })).toBeDefined();
  });

  it('proposes the survey of the folder’s name, and says what the register holds', async () => {
    const period = { start: '2025-05-01', end: '2025-10-31' };
    const api = cardsApi().answer(
      '/field_register/list_surveys',
      done(
        [
          { survey: 'other', name: 'Monitoreo 2024' },
          { survey: SURVEY, name: 'Monitoreo 2025' },
        ].map(({ survey, name }) => ({
          survey,
          code: name,
          name,
          deployments_count: 1,
          period,
        })),
      ),
    );
    const user = show(api);
    await readArchive(user);
    expect(screen.getByText('El registro dice «Monitoreo 2025».')).toBeDefined();

    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));

    expect(inputsOf(api, '/media/import_archive')).toMatchObject([
      { confirmation: { survey_choices: [{ deployment: HOLDER, survey: SURVEY }] } },
    ]);
  });

  it('keeps the campaign folder of a new station once she registers it (V9.2)', async () => {
    const period = { start: '2025-05-01', end: '2025-10-31' };
    const surveys = [
      { survey: 'other', code: 'S24', name: 'Monitoreo 2024', deployments_count: 1, period },
      { survey: SURVEY, code: 'S25', name: 'Monitoreo 2025', deployments_count: 1, period },
    ];
    const api = cardsApi().answer('/field_register/list_surveys', done(surveys));
    const user = show(api);
    await readArchive(user);
    expect(screen.getByRole('cell', { name: 'La carpeta dice «Monitoreo 2025».' })).toBeDefined();
    await user.click(screen.getByRole('button', { name: /despliegue de ST07$/ }));
    const added = firstOf(PROPOSAL.new_deployments);
    api.answer(
      '/media/get_archive_proposal',
      done({
        ...PROPOSAL,
        registered_deployments: [{ ...added, deployment: TARGET, survey_name: 'Monitoreo 2024' }],
        new_deployments: [],
      }),
    );
    await user.click(await screen.findByRole('button', { name: 'Registrar el despliegue' }));
    expect(await screen.findByText('La carpeta dice «Monitoreo 2025».')).toBeDefined();

    await user.click(screen.getByRole('button', { name: 'Importar 1 tarjeta' }));

    expect(inputsOf(api, '/media/import_archive')).toMatchObject([
      { confirmation: { survey_choices: [{ deployment: NEW_STATION, survey: SURVEY }] } },
    ]);
  });

  it('holds the import until the surveys can be read', async () => {
    const api = cardsApi();
    const call = api.call.bind(api);
    let failing = true;
    vi.spyOn(api, 'call').mockImplementation((path, input) =>
      path === '/field_register/list_surveys' && failing
        ? Promise.resolve(refused(403))
        : call(path, input),
    );
    const user = show(api);
    await readArchive(user);
    const start = screen.getByRole('button', { name: 'Importar 2 tarjetas' });
    expect(screen.getByRole('alert').textContent).toContain(ROLE);
    expect(start).toHaveProperty('disabled', true);
    failing = false;

    await user.click(screen.getByRole('button', { name: 'Volver a intentar' }));

    await vi.waitFor(() => {
      expect(start).toHaveProperty('disabled', false);
    });
  });

  it('names each row by its deployment or, for a new station, by its folder code', async () => {
    const first = firstOf(PROPOSAL.registered_deployments);
    const api = cardsApi()
      .answer(
        '/field_register/list_deployments',
        done([
          ...DEPLOYMENTS,
          { ...firstOf(DEPLOYMENTS), deployment: 'second', start: '2024-05-13T10:00:00-05:00' },
        ]),
      )
      .answer(
        '/media/get_archive_proposal',
        done({
          ...PROPOSAL,
          registered_deployments: [first, { ...first, key: 'second', deployment: 'second' }],
        }),
      );
    const user = show(api);

    await readArchive(user);

    const boxes = screen.getAllByRole('checkbox', { name: /^Confirmar el despliegue ST03 · / });
    expect(new Set(boxes.map((box) => box.getAttribute('aria-label'))).size).toBe(2);
    expect(screen.getByRole('rowheader', { name: 'ST07' })).toBeDefined();
    expect(screen.queryByText('Estación sin código')).toBeNull();
  });

  it('writes the limit of Drive as 750 GB a day', async () => {
    const user = show(cardsApi());

    await readArchive(user);

    expect(screen.getByText(/Con el límite de 750\sGB al día/)).toBeDefined();
  });

  it('says that a folder holds no new card', async () => {
    const api = cardsApi().answer(
      '/media/get_archive_proposal',
      done({
        ...PROPOSAL,
        registered_deployments: [],
        new_deployments: [],
        cards_without_visit: [],
        unmatched_folders: [],
      }),
    );
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');

    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));

    expect(await screen.findByText(/PACHA no encontró tarjetas nuevas/)).toBeDefined();
    expect(screen.queryByRole('button', { name: /^Importar/ })).toBeNull();
  });

  it('shows what each card brought, its unverified files and the models that run', async () => {
    const card = firstOf(ARCHIVE_RESULT.imported_cards);
    const file = { file_name: 'IMG_1.JPG' } as never;
    const api = cardsApi().answer(
      '/media/get_archive_import_result',
      done({
        ...ARCHIVE_RESULT,
        imported_cards: [
          {
            ...card,
            unverified_files: [file, file],
            timestamp_issues: [file],
            classification: {
              task: 't',
              sequence_count: 50,
              models: [{ model: 'm', name: 'Detector', job: 'j', untested: true }],
            },
          },
        ],
      }),
    );
    const user = show(api);

    await importArchive(user);

    expect(screen.getByText('su copia no coincide con la huella del origen')).toBeDefined();
    expect(screen.getByText('1 tarjeta, 1 por resolver')).toBeDefined();
    expect(
      screen.getByRole('cell', {
        name: '1 archivo con problemas de hora · 2 archivos sin verificar',
      }),
    ).toBeDefined();
    expect(screen.getByRole('cell', { name: 'Ingestado' })).toBeDefined();
    expect(screen.getByText('Detector')).toBeDefined();
    expect(screen.getByText('sin probar')).toBeDefined();
  });

  it('gives each deployment the state it has today, such as ended by a swap', async () => {
    const card = firstOf(ARCHIVE_RESULT.imported_cards);
    const api = cardsApi().answer(
      '/media/get_archive_import_result',
      done({ ...ARCHIVE_RESULT, imported_cards: [{ ...card, deployment_state: 'Ended' }] }),
    );
    const user = show(api);

    await importArchive(user);

    expect(screen.getByRole('cell', { name: 'Terminado' })).toBeDefined();
  });
});

async function openSweep(user: User): Promise<void> {
  await openTab(user, 'Repaso de vacías');
  await screen.findByRole('heading', { name: 'Lo que el detector propuso' });
}

describe('the sweep of blanks (V7)', () => {
  it('shows the proposal and hides the earlier answers until she answers', async () => {
    const api = cardsApi().answer('/annotation/get_answered_field', done(ANSWERED));
    const user = show(api);
    await openSweep(user);
    expect(screen.getByText('Foto 1 de la secuencia: Animal propuesto al 41 %')).toBeDefined();
    expect(inputsOf(api, '/annotation/get_answered_field')).toEqual([]);

    await user.click(screen.getByRole('button', { name: 'Está vacía' }));
    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));

    // Step 4 of the main flow: the earlier answer with its comment, the proposal, the state, the
    // conversation and the sequences left.
    const earlier = await screen.findByRole('region', { name: 'Respuestas anteriores' });
    expect(within(earlier).getByText('Marta Quispe')).toBeDefined();
    expect(within(earlier).getByText('«Solo se mueve la hierba.»')).toBeDefined();
    expect(within(earlier).getByText('sin probar')).toBeDefined();
    expect(screen.getByRole('region', { name: 'Qué hizo tu respuesta' })).toBeDefined();
    expect(screen.getByText('La cámara se movió ese día.')).toBeDefined();
    expect(
      screen.getByText('Quedan 2 secuencias en tu revisión, vacías o con dudas.'),
    ).toBeDefined();
    expect(screen.getByRole('button', { name: 'Está vacía' })).toHaveProperty('disabled', true);
    expect(inputsOf(api, '/annotation/record_answer')).toEqual([
      {
        member: COORDINATOR,
        field_of_a_sequence: BLANK.field,
        answer: {
          kind: 'value',
          value: BLANK_VALUE,
          rank: null,
          count: null,
          comment: null,
          tracks: [],
        },
      },
    ]);
  });

  it('says that it could not read the earlier answers, and claims no silence', async () => {
    const api = cardsApi().answer(
      '/annotation/get_answered_field',
      refused<'/annotation/get_answered_field'>(503),
    );
    const user = show(api);
    await openSweep(user);
    await user.click(screen.getByRole('button', { name: 'No sé' }));

    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));

    expect(
      await screen.findByText(
        'PACHA no pudo leer las respuestas anteriores ni el estado del campo.',
      ),
    ).toBeDefined();
    expect(screen.queryByRole('region', { name: 'Respuestas anteriores' })).toBeNull();
  });

  it.each([
    ['a species', /Venado colorado/, { kind: 'value', value: SPECIES_VALUE }],
    ['«No sé»', 'No sé', { kind: 'unknown', value: null }],
  ])('records %s as she picks it', async (_, choice, recorded) => {
    const api = cardsApi().answer('/annotation/get_answered_field', done(ANSWERED));
    const user = show(api);
    await openSweep(user);
    if (choice === 'No sé') {
      await user.click(screen.getByRole('button', { name: choice }));
    } else {
      await user.click(screen.getByRole('searchbox'));
      await user.click(screen.getByRole('radio', { name: choice }));
    }

    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));

    expect(inputsOf(api, '/annotation/record_answer')).toMatchObject([{ answer: recorded }]);
  });

  it.each([
    ['/annotation/list_broken_consistency_rules', 0],
    ['/annotation/record_answer', 1],
  ] as const)('never says saved when %s fails', async (path, records) => {
    const api = cardsApi().answer(path, refused(403));
    const user = show(api);
    await openSweep(user);
    await user.click(screen.getByRole('button', { name: 'Está vacía' }));

    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));

    expect(await screen.findByRole('alert')).toBeDefined();
    expect(screen.queryByText('Tu respuesta quedó guardada.')).toBeNull();
    expect(inputsOf(api, '/annotation/record_answer')).toHaveLength(records);
  });

  it('says why no blank could be read', async () => {
    const api = cardsApi().answer('/annotation/get_next_blank', refused(403));
    const user = show(api);

    await openTab(user, 'Repaso de vacías');

    expect(await screen.findByRole('alert')).toHaveProperty('textContent', ROLE);
  });

  it('starts the next blank with no choice', async () => {
    const api = cardsApi().answer('/annotation/get_answered_field', done(ANSWERED));
    const user = show(api);
    await openSweep(user);
    await user.click(screen.getByRole('button', { name: 'Está vacía' }));
    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));
    await screen.findByText('Tu respuesta quedó guardada.');
    api.answer('/annotation/get_next_blank', done({ ...BLANK, field: 'another' }));

    await user.click(screen.getByRole('button', { name: 'Siguiente vacía' }));

    const save = await screen.findByRole('button', { name: 'Guardar la respuesta' });
    expect(save).toHaveProperty('disabled', true);
  });

  it('writes an earlier «No sé» as such', async () => {
    const answer = firstOf(ANSWERED.earlier_answers);
    const api = cardsApi().answer(
      '/annotation/get_answered_field',
      done({ ...ANSWERED, earlier_answers: [{ ...answer, kind: 'unknown', value: null }] }),
    );
    const user = show(api);
    await openSweep(user);
    await user.click(screen.getByRole('button', { name: 'Está vacía' }));

    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));

    const earlier = await screen.findByRole('region', { name: 'Respuestas anteriores' });
    expect(within(earlier).getByText(CARD_TEXTS.unknownAnswer)).toBeDefined();
  });

  it('plays a clip of a blank sequence, so she can judge it', async () => {
    const clip = mediumOf('m-9', '2025-09-20T14:12:18-05:00', { kind: 'clip', duration: 'PT15S' });
    const api = cardsApi()
      .answer('/annotation/get_next_blank', done({ ...BLANK, media: [clip] }))
      .answer(
        '/media/get_medium',
        done({ medium: 'm-9', kind: 'clip', content: 'AAAA', opens: true }),
      );
    const user = show(api);

    await openSweep(user);

    await vi.waitFor(() => {
      expect(document.querySelector('video')).not.toBeNull();
    });
    expect(inputsOf(api, '/media/get_medium')).toEqual([{ member: COORDINATOR, medium: 'm-9' }]);
  });

  it('saves nothing while an error rule is broken (E5)', async () => {
    const api = cardsApi().answer(
      '/annotation/list_broken_consistency_rules',
      done([{ part: 'value', rule: 'No puede estar vacía.', severity: 'Error' }]),
    );
    const user = show(api);
    await openSweep(user);
    await user.click(screen.getByRole('button', { name: 'Está vacía' }));

    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));

    expect(await screen.findByText('No puede estar vacía.')).toBeDefined();
    expect(screen.queryByRole('button', { name: 'Guardar de todos modos' })).toBeNull();
    expect(inputsOf(api, '/annotation/record_answer')).toEqual([]);
  });

  it('saves past a warning only when she asks again (E5)', async () => {
    const api = cardsApi()
      .answer(
        '/annotation/list_broken_consistency_rules',
        done([{ part: 'value', rule: 'Mira otra vez.', severity: 'Warning' }]),
      )
      .answer('/annotation/get_answered_field', done(ANSWERED));
    const user = show(api);
    await openSweep(user);
    await user.click(screen.getByRole('button', { name: 'Está vacía' }));
    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));
    await screen.findByText('Mira otra vez.');
    expect(inputsOf(api, '/annotation/record_answer')).toEqual([]);

    await user.click(screen.getByRole('button', { name: 'Guardar de todos modos' }));

    await screen.findByText('Tu respuesta quedó guardada.');
    expect(inputsOf(api, '/annotation/record_answer')).toHaveLength(1);
  });

  it('checks a new choice again after a warning about the earlier one', async () => {
    const api = cardsApi().answer(
      '/annotation/list_broken_consistency_rules',
      done([{ part: 'value', rule: 'Mira otra vez.', severity: 'Warning' }]),
    );
    const user = show(api);
    await openSweep(user);
    await user.click(screen.getByRole('button', { name: 'Está vacía' }));
    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));
    await screen.findByText('Mira otra vez.');

    await user.click(screen.getByRole('button', { name: 'No sé' }));
    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));

    expect(await screen.findByRole('button', { name: 'Guardar de todos modos' })).toBeDefined();
    expect(inputsOf(api, '/annotation/record_answer')).toEqual([]);
    expect(inputsOf(api, '/annotation/list_broken_consistency_rules')).toHaveLength(2);
  });

  it('offers blank only as its own chip, and draws each box on its own photo', async () => {
    const second = { ...BLANK.media[0], medium: 'm-2' };
    const api = cardsApi().answer(
      '/annotation/get_next_blank',
      done({ ...BLANK, media: [...BLANK.media, second] as never }),
    );
    const user = show(api);
    await openSweep(user);

    await user.click(screen.getByRole('searchbox'));

    expect(screen.getByRole('radio', { name: /Venado colorado/ })).toBeDefined();
    expect(screen.queryByRole('radio', { name: /^Vacía/ })).toBeNull();
    expect(await screen.findByText('Animal propuesto al 41 %')).toBeDefined();
    await user.click(screen.getByRole('button', { name: 'Foto o video siguiente' }));
    expect(screen.queryByText('Animal propuesto al 41 %')).toBeNull();
  });

  it('says that it cannot save without a species field', async () => {
    const api = cardsApi().answer(
      '/annotation/get_observation_field',
      done({ ...SPECIES_FIELD, kind: 'list of values' }),
    );
    const user = show(api);
    await openTab(user, 'Repaso de vacías');

    expect(await screen.findByText(/PACHA no encontró el campo de especie/)).toBeDefined();
  });

  it('asks for the next blank and says when none waits', async () => {
    const api = cardsApi().answer('/annotation/get_answered_field', done(ANSWERED));
    const user = show(api);
    await openSweep(user);
    await user.click(screen.getByRole('button', { name: 'Está vacía' }));
    await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));
    await screen.findByText('Tu respuesta quedó guardada.');
    api.answer('/annotation/get_next_blank', done(null));

    await user.click(screen.getByRole('button', { name: 'Siguiente vacía' }));

    expect(await screen.findByText('No quedan vacías por repasar')).toBeDefined();
  });
});

// Holds the answer of one call of an operation until the test gives it.
function holdCall(
  api: CardsCore,
  held: OperationPath,
  turn: number,
): (answer: unknown) => Promise<void> {
  let give: (answer: unknown) => void = () => undefined;
  let calls = 0;
  reply(api, held, () => {
    calls += 1;
    if (calls !== turn) {
      return undefined;
    }
    return new Promise((resolve) => {
      give = resolve;
    });
  });
  return async (answer) => {
    await act(async () => {
      give(answer);
      await Promise.resolve();
    });
  };
}

// Holds the first answer of one operation until the test gives it.
function holdFirst(api: CardsCore, held: OperationPath): (answer: unknown) => Promise<void> {
  return holdCall(api, held, 1);
}

const SOURCE_HEADING = { name: 'Elegir el origen' };
const PROPOSAL_HEADING = { name: 'Un despliegue por estación y periodo' };
const COPY_HEADING = { name: 'Copiar y verificar, tarjeta por tarjeta' };
const ENDED_HEADING = { name: 'Archivo importado' };
const LAST_RESULT = { name: 'Ver el resultado del último archivo' };

async function startImport(user: User): Promise<void> {
  await readArchive(user);
  await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
}

async function offerStation(user: User): Promise<void> {
  await user.click(
    screen.getByRole('button', { name: 'Proponer desde Epicollect el despliegue de ST07' }),
  );
  await screen.findByRole('heading', { name: 'Visitas de ST07 en Epicollect' });
}

// The first card of the fixtures' result, which a test changes as it needs.
const RESULT_CARD = firstOf(ARCHIVE_RESULT.imported_cards);
const A_FILE = { file: 'DCIM/IMG_1.JPG', file_name: 'IMG_1.JPG' };

function resultWith(change: Partial<typeof ARCHIVE_RESULT>): never {
  return done<'/media/get_archive_import_result'>({ ...ARCHIVE_RESULT, ...change }) as never;
}

describe('the progress and the faults of a copy', () => {
  it.each([500, 503])(
    'shows what entered when a fault of status %s cut the copy',
    async (status) => {
      const api = cardsApi()
        .answer('/media/import_archive', refused(status as 503))
        .answer('/desktop_shell/get_background_task', done({ state: 'Failed' } as never));
      const user = show(api);

      await startImport(user);

      expect(
        await screen.findByRole('heading', { name: 'La importación se detuvo' }),
      ).toBeDefined();
      // The card that entered, in the result by card and in the waiting cards.
      expect(screen.getAllByRole('rowheader', { name: 'ST03_R2' })).toHaveLength(2);
    },
  );

  it.each([
    ['never imported the archive', refused(404), FINISHED],
    [
      'lists only the cards of an earlier import',
      resultWith({
        imported_cards: [{ ...RESULT_CARD, visit: { ...RESULT_CARD.visit, visit: 'earlier' } }],
      }),
      done({ state: 'Cancelled' } as never),
    ],
  ])('returns to the proposal when after a fault this computer %s', async (_, result, task) => {
    const api = cardsApi()
      .answer('/media/import_archive', refused(500))
      .answer('/media/get_archive_import_result', result as never)
      .answer('/desktop_shell/get_background_task', task as never);
    const user = show(api);

    await startImport(user);

    expect(await screen.findByRole('button', { name: 'Importar 2 tarjetas' })).toBeDefined();
    expect(screen.getByRole('alert').textContent).toBe(
      'PACHA falló al hacerlo. Vuelve a intentarlo.',
    );
    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));
    expect(screen.queryByRole('button', LAST_RESULT)).toBeNull();
  });

  it('keeps following a copy that still runs after a fault', async () => {
    const api = cardsApi()
      .answer('/media/import_archive', refused(503))
      .answer('/media/get_archive_import_result', resultWith({ imported_cards: [] }))
      .answer('/desktop_shell/get_background_task', RUNNING);
    const user = show(api);

    await startImport(user);

    expect(await screen.findByText('1 de 2 tarjetas listas')).toBeDefined();
  });

  // The import answers as usual after a cancel too, so an unread task ends nothing.
  it.each([
    ['lost its answer', { outcome: 'core-unavailable' }],
    ['answered', done(undefined)],
  ])('says why the task cannot be read after an import that %s', async (_, answer) => {
    const api = cardsApi()
      .answer('/media/import_archive', answer as never)
      .answer('/desktop_shell/get_background_task', refused(404) as never);
    const user = show(api);

    await startImport(user);

    expect((await screen.findByRole('alert')).textContent).toContain('no pudo leer el resultado');
    expect(screen.queryByRole('heading', ENDED_HEADING)).toBeNull();
    expect(screen.getByRole('button', { name: 'Volver al origen' })).toBeDefined();
    api.answer('/desktop_shell/get_background_task', done({ state: 'Cancelled' } as never));
    await user.click(screen.getByRole('button', { name: 'Volver a leer el resultado' }));
    expect(await screen.findByText('Ninguna tarjeta quedó a medias.')).toBeDefined();
    expect(screen.queryByText(/no queda nada en la nube/)).toBeNull();
    expect(screen.queryByText('descartada entera')).toBeNull();
  });

  it.each([409, 422])(
    'keeps the copy in view when the result answers %s after a fault',
    async (status) => {
      const api = cardsApi()
        .answer('/media/import_archive', refused(500))
        .answer('/media/get_archive_import_result', refused(status as 409));
      const user = show(api);

      await startImport(user);

      expect(await screen.findByRole('button', { name: 'Volver al origen' })).toBeDefined();
      expect(screen.getByRole('heading', COPY_HEADING)).toBeDefined();
      expect(rememberedArchive(COORDINATOR)).toBeDefined();
    },
  );

  it('keeps the copy in view when a lost import left no result yet', async () => {
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/media/get_archive_import_result', refused(404));
    const user = show(api);

    await startImport(user);

    expect(await screen.findByRole('button', { name: 'Volver al origen' })).toBeDefined();
    expect(screen.getByRole('heading', COPY_HEADING)).toBeDefined();
  });

  it('starts a copy with no reason of an earlier refusal', async () => {
    const api = cardsApi().answer('/media/import_archive', refused(403));
    const user = show(api);
    await startImport(user);
    await screen.findByText(ROLE);
    hold(api, '/media/import_archive');

    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));

    expect(screen.getByRole('heading', COPY_HEADING)).toBeDefined();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('shows the last archive with no reason of a failed read of the folder', async () => {
    rememberArchive(COORDINATOR, { id: 'kept', source: SOURCE, total: 2, cards: {} });
    const api = cardsApi()
      .answer('/media/save_folder_name_pattern', refused(403))
      .answer('/desktop_shell/get_background_task', RUNNING);
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
    await screen.findByText(ROLE);

    await user.click(screen.getByRole('button', LAST_RESULT));

    await screen.findByText('1 de 2 tarjetas listas');
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('keeps the progress and the cancel when a read fails during the import', async () => {
    const api = cardsApi().answer('/desktop_shell/get_background_task', RUNNING);
    hold(api, '/media/import_archive');
    const user = show(api);
    await startImport(user);
    announce(api);
    await screen.findByText('1 de 2 tarjetas listas');
    api.answer('/media/get_archive_import_result', refused(409));

    announce(api);

    expect((await screen.findByRole('alert')).textContent).toContain(CONFLICT);
    expect(screen.getByText('1 de 2 tarjetas listas')).toBeDefined();
    const cancel = screen.getByRole('button', { name: 'Cancelar la importación' });
    expect(cancel).toHaveProperty('disabled', false);
    expect(screen.queryByRole('button', { name: 'Volver al origen' })).toBeNull();
  });

  it('keeps the last archive under way while its task runs', async () => {
    const api = cardsApi().answer('/desktop_shell/get_background_task', FINISHED);
    await importArchive(show(api));
    cleanup();
    api.answer('/desktop_shell/get_background_task', RUNNING);
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');

    await user.click(screen.getByRole('button', LAST_RESULT));

    expect(await screen.findByText('1 de 2 tarjetas listas')).toBeDefined();
    expect(screen.queryByRole('heading', ENDED_HEADING)).toBeNull();
  });

  it('says why a result on screen cannot be read again, and keeps it', async () => {
    const api = cardsApi();
    await importArchive(show(api));
    api.answer('/media/get_archive_import_result', refused(409));

    announce(api);

    expect((await screen.findByRole('alert')).textContent).toContain(CONFLICT);
    expect(screen.getByRole('heading', ENDED_HEADING)).toBeDefined();
  });

  it.each([403, 500])(
    'keeps the way back to the earlier archive when one of status %s copied nothing',
    async (status) => {
      const api = cardsApi();
      const user = show(api);
      await importArchive(user);
      const earlier = rememberedArchive(COORDINATOR);
      await user.click(screen.getByRole('button', { name: 'Importar otro archivo' }));
      await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
      api
        .answer('/media/import_archive', refused(status as 403))
        .answer('/media/get_archive_import_result', refused(404));
      await user.click(await screen.findByRole('button', { name: 'Importar 2 tarjetas' }));
      await screen.findByRole('alert');

      await user.click(await screen.findByRole('button', { name: 'Volver al origen' }));

      expect(screen.getByRole('button', LAST_RESULT)).toBeDefined();
      expect(rememberedArchive(COORDINATOR)).toEqual(earlier);
    },
  );

  it('keeps a newer import over a refusal that reaches a screen that she left', async () => {
    const api = cardsApi();
    const give = holdFirst(api, '/media/import_archive');
    await startImport(show(api));
    cleanup();
    await importArchive(show(api));
    const newer = rememberedArchive(COORDINATOR);

    await give(refused(403));

    expect(rememberedArchive(COORDINATOR)).toEqual(newer);
  });

  it('keeps a newer import over a second late read of one that copied nothing', async () => {
    const api = cardsApi().answer('/media/import_archive', refused(500));
    const reads: ((value: unknown) => void)[] = [];
    reply(api, '/media/get_archive_import_result', () =>
      reads.length < 2
        ? new Promise((resolve) => {
            reads.push(resolve);
          })
        : undefined,
    );
    const user = show(api);
    await startImport(user);
    announce(api);
    await act(async () => {
      reads[0]?.(refused(404));
      await Promise.resolve();
    });
    api.answer('/media/import_archive', done(undefined));
    await user.click(await screen.findByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByRole('heading', ENDED_HEADING);
    const newer = rememberedArchive(COORDINATOR);

    await act(async () => {
      reads[1]?.(refused(404));
      await Promise.resolve();
    });

    expect(rememberedArchive(COORDINATOR)).toEqual(newer);
  });

  it('keeps the last archive of each person apart', () => {
    rememberArchive('one', { id: 'kept', source: SOURCE, total: 1, cards: {} });

    expect(rememberedArchive('another')).toBeUndefined();
  });
});

describe('a read that arrives late', () => {
  it.each([
    ['imports another archive', []],
    ['reads another folder', ['Leer el árbol de carpetas']],
  ])('leaves the step alone once she %s', async (_, more) => {
    const api = cardsApi();
    const user = show(api);
    await importArchive(user);
    const give = holdFirst(api, '/media/get_archive_import_result');
    announce(api);
    await user.click(screen.getByRole('button', { name: 'Importar otro archivo' }));
    for (const name of more) {
      await user.click(screen.getByRole('button', { name }));
      await screen.findByRole('heading', PROPOSAL_HEADING);
    }

    await give(resultWith({}));

    expect(screen.queryByRole('heading', ENDED_HEADING)).toBeNull();
    const step = more.length === 0 ? SOURCE_HEADING : PROPOSAL_HEADING;
    expect(screen.getByRole('heading', step)).toBeDefined();
  });

  it('brings back no copy that she left', async () => {
    const api = cardsApi().answer('/media/get_archive_import_result', refused(409));
    const user = show(api);
    await startImport(user);
    await screen.findByRole('alert');
    const give = holdFirst(api, '/media/get_archive_import_result');
    announce(api);
    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));

    await give(resultWith({}));

    expect(screen.queryByRole('heading', COPY_HEADING)).toBeNull();
    expect(screen.getByRole('heading', SOURCE_HEADING)).toBeDefined();
  });

  it.each([
    ['arrived', done(undefined), FINISHED, ENDED_HEADING],
    ['was lost', { outcome: 'core-unavailable' }, RUNNING, COPY_HEADING],
  ])('keeps a copy whose answer %s over a read made before', async (_, answer, task, heading) => {
    const api = cardsApi().answer('/desktop_shell/get_background_task', task as never);
    const answers: ((value: unknown) => void)[] = [];
    const call = api.call.bind(api);
    // Holds the import and the read that a change starts while it runs.
    vi.spyOn(api, 'call').mockImplementation((path, input) => {
      const held =
        path === '/media/import_archive' ||
        (path === '/media/get_archive_import_result' && answers.length === 1);
      return held
        ? new Promise((resolve) => {
            answers.push(resolve);
          })
        : call(path, input);
    });
    const user = show(api);
    await startImport(user);
    announce(api);
    await act(async () => {
      answers[0]?.(answer);
      await Promise.resolve();
    });
    await screen.findByRole('heading', heading);

    await act(async () => {
      answers[1]?.(refused(409));
      await Promise.resolve();
    });

    expect(screen.getByRole('heading', heading)).toBeDefined();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('keeps the next result over a late read of the earlier archive', async () => {
    const api = cardsApi();
    const user = show(api);
    await importArchive(user);
    const give = holdFirst(api, '/media/get_archive_import_result');
    announce(api);
    await user.click(screen.getByRole('button', { name: 'Importar otro archivo' }));
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
    await user.click(await screen.findByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByRole('heading', ENDED_HEADING);

    await give(resultWith({ waiting_cards: [] }));

    expect(screen.getByRole('heading', { name: 'Tarjetas por resolver (1)' })).toBeDefined();
  });

  it('keeps the next copy clear of a late read of the earlier one', async () => {
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/media/get_archive_import_result', refused(409))
      .answer('/desktop_shell/get_background_task', RUNNING);
    const user = show(api);
    await startImport(user);
    await screen.findByRole('alert');
    const give = holdFirst(api, '/media/get_archive_import_result');
    announce(api);
    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));
    api.answer('/media/get_archive_import_result', done(ARCHIVE_RESULT));
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
    await user.click(await screen.findByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByText('1 de 2 tarjetas listas');

    await give(refused(409));

    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('ends no copy while import_archive still runs', async () => {
    // Before the new task is listed, the result can name the task of an earlier cancel.
    const api = cardsApi().answer(
      '/desktop_shell/get_background_task',
      done({ state: 'Cancelled' } as never),
    );
    hold(api, '/media/import_archive');
    const user = show(api);
    await startImport(user);

    announce(api);
    await vi.waitFor(() => {
      expect(inputsOf(api, '/desktop_shell/get_background_task')).toHaveLength(1);
    });
    await act(async () => {
      await Promise.resolve();
    });

    expect(screen.getByRole('heading', COPY_HEADING)).toBeDefined();
  });
});

describe('the proposal of an archive', () => {
  it.each([
    ['unmatched folders', { cards_without_visit: [] }],
    ['cards without a visit', { unmatched_folders: [] }],
  ])('claims no empty folder while %s remain', async (_, left) => {
    const api = cardsApi().answer(
      '/media/get_archive_proposal',
      done({ ...PROPOSAL, registered_deployments: [], new_deployments: [], ...left }),
    );
    const user = show(api);

    await readArchive(user);

    expect(screen.queryByText(/no encontró tarjetas nuevas/)).toBeNull();
  });

  it('gives no time estimate to an archive within one day’s limit', async () => {
    const estimate = { ...PROPOSAL.estimate, minimum_days: 0 };
    const user = show(
      cardsApi().answer('/media/get_archive_proposal', done({ ...PROPOSAL, estimate })),
    );

    await readArchive(user);

    expect(screen.queryByText(/necesita al menos/)).toBeNull();
  });

  it('names a new station by its card when its folder cannot be read', async () => {
    const user = show(cardsApi().answer('/media/get_folder_station', refused(403) as never));

    await readArchive(user);

    expect(screen.getByRole('rowheader', { name: 'ST07_R1' })).toBeDefined();
  });

  it('starts a new read with nothing of the earlier one', async () => {
    const api = cardsApi();
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('checkbox', { name: /^Confirmar el despliegue ST03/ }));
    await user.click(screen.getByRole('combobox', { name: /^Campaña del despliegue ST03/ }));
    await user.click(await screen.findByRole('option', { name: 'Sin campaña' }));
    await offerStation(user);
    const added = firstOf(PROPOSAL.new_deployments);
    const registered = firstOf(PROPOSAL.registered_deployments);
    api.answer(
      '/media/get_archive_proposal',
      done({
        ...PROPOSAL,
        registered_deployments: [registered, { ...added, deployment: TARGET, survey_name: null }],
        new_deployments: [],
      }),
    );
    await user.click(screen.getByRole('button', { name: 'Registrar el despliegue' }));
    await screen.findByText('La carpeta dice «Monitoreo 2025».');
    api.answer('/media/import_archive', refused(403));
    await user.click(screen.getByRole('button', { name: /^Importar/ }));
    await screen.findByText(ROLE);

    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));
    expect(screen.queryByRole('alert')).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));

    const box = await screen.findByRole('checkbox', { name: /^Confirmar el despliegue ST03/ });
    expect(box).toHaveProperty('checked', true);
    const survey = screen.getByRole('combobox', { name: /^Campaña del despliegue ST03/ });
    expect(survey.textContent).toContain('Monitoreo 2025');
    expect(screen.queryByText('La carpeta dice «Monitoreo 2025».')).toBeNull();
  });

  it('keeps the register’s hint in sight under the survey that it describes', async () => {
    const user = show(cardsApi());

    await readArchive(user);

    const hint = screen.getByText('El registro dice «Monitoreo 2025».');
    expect(hint.closest('.visually-hidden')).toBeNull();
    const survey = screen.getByRole('combobox', { name: /^Campaña del despliegue ST03/ });
    expect(survey.getAttribute('aria-describedby')).toBe(hint.id);
  });

  it('keeps each campaign folder with its own deployment of one station', async () => {
    const added = firstOf(PROPOSAL.new_deployments);
    const [first] = added.cards;
    const next = { ...firstOf(added.cards), card_label: 'ST07_R2', folder: 'D:\\M\\ST07_R2' };
    const later = { ...firstOf(added.cards), card_label: 'ST07_R5', folder: 'D:\\M\\ST07_R5' };
    const two = { ...PROPOSAL, new_deployments: [{ ...added, cards: [first, next, later] }] };
    const cards = [first, next];
    const one = { ...added, key: TARGET, deployment: TARGET, survey_name: null, cards };
    const other = { ...one, key: 'second', deployment: 'second', cards: [later] };
    const api = cardsApi()
      .answer('/media/get_archive_proposal', done(two as never))
      .answer('/media/get_folder_station', done({ folder_name: 'ST07', station: NEW_STATION }));
    const user = show(api);
    await readArchive(user);
    await offerStation(user);
    api.answer(
      '/media/get_archive_proposal',
      done({
        ...PROPOSAL,
        registered_deployments: [one as never],
        new_deployments: [],
        cards_without_visit: [later],
      }),
    );
    await user.click(screen.getByRole('button', { name: 'Registrar el despliegue' }));
    await screen.findByText('La carpeta dice «Monitoreo 2025».');
    await user.click(
      screen.getByRole('button', { name: 'Proponer desde Epicollect la visita de ST07_R5' }),
    );
    api.answer(
      '/media/get_archive_proposal',
      done({
        ...PROPOSAL,
        registered_deployments: [one as never, other as never],
        new_deployments: [],
        cards_without_visit: [],
      }),
    );

    await user.click(await screen.findByRole('button', { name: 'Registrar el despliegue' }));

    await vi.waitFor(() => {
      expect(screen.getAllByRole('checkbox', { name: /^Confirmar el despliegue/ })).toHaveLength(2);
    });
    expect(screen.getAllByText('La carpeta dice «Monitoreo 2025».')).toHaveLength(1);
  });
});

describe('the entries of the register', () => {
  it('asks with the first photo of the first card, and orders the entries by date', async () => {
    const added = firstOf(PROPOSAL.new_deployments);
    const second = { ...firstOf(added.cards), first_photo_time: '2025-04-09T08:00:00-05:00' };
    const api = cardsApi()
      .answer(
        '/media/get_archive_proposal',
        done({
          ...PROPOSAL,
          new_deployments: [{ ...added, cards: [...added.cards, second] }],
        }),
      )
      .answer('/field_register/list_card_entries', done([...CARD_ENTRIES].reverse()))
      .answer(
        '/field_register/list_unregistered_entries',
        done([entryOf('e-0', 'revision', '2025-01-05T09:00:00-05:00')]),
      );
    const user = show(api);
    await readArchive(user);

    await offerStation(user);

    expect(inputsOf(api, '/field_register/list_card_entries')).toMatchObject([
      { first_photo_time: '2025-03-04T08:00:00-05:00' },
    ]);
    const names = screen.getAllByRole('checkbox', { name: /cámara e-/ });
    expect(names.map((box) => /e-\d/.exec(box.closest('label')?.textContent ?? '')?.[0])).toEqual([
      'e-0',
      'e-1',
      'e-2',
    ]);
  });

  it('asks a card without visit around its own first photo, under its station’s code', async () => {
    const card = { ...firstOf(PROPOSAL.cards_without_visit) };
    const own = { ...card, first_photo_time: '2025-06-02T07:00:00-05:00' };
    const api = cardsApi()
      .answer('/media/get_archive_proposal', done({ ...PROPOSAL, cards_without_visit: [own] }))
      .answer('/media/get_folder_station', done({ folder_name: 'CAM9', station: STATION }));
    const user = show(api);
    await readArchive(user);

    await user.click(
      screen.getByRole('button', { name: 'Proponer desde Epicollect la visita de ST03_R9' }),
    );

    expect(
      await screen.findByRole('heading', { name: 'Visitas de ST03 en Epicollect' }),
    ).toBeDefined();
    expect(inputsOf(api, '/field_register/list_card_entries')).toMatchObject([
      { station: STATION, first_photo_time: '2025-06-02T07:00:00-05:00' },
    ]);
  });

  it('registers nothing once she unmarks every entry', async () => {
    const user = show(cardsApi());
    await readArchive(user);
    await offerStation(user);

    await user.click(screen.getByRole('checkbox', { name: /cámara e-1/ }));
    await user.click(screen.getByRole('checkbox', { name: /cámara e-2/ }));

    const register = screen.getByRole('button', { name: 'Registrar el despliegue' });
    expect(register).toHaveProperty('disabled', true);
  });

  it('adds the entries of the dates that she picks and keeps her marked ones (V11.2)', async () => {
    const api = cardsApi();
    const user = show(api);
    await readArchive(user);
    await offerStation(user);
    api.answer(
      '/field_register/list_unregistered_entries',
      done([entryOf('e-4', 'revision', '2025-08-01T09:00:00-05:00')]),
    );

    fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2025-07-15' } });
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2025-08-31' } });
    await user.click(screen.getByRole('button', { name: 'Buscar visitas' }));

    expect(inputsOf(api, '/field_register/list_unregistered_entries').at(-1)).toMatchObject({
      period: { start: '2025-07-15', end: '2025-08-31' },
    });
    const boxes = screen.getAllByRole('checkbox', { name: /cámara e-/ });
    expect(boxes.map((box) => (box as HTMLInputElement).checked)).toEqual([true, true, false]);
    expect(screen.queryByRole('checkbox', { name: /cámara e-3/ })).toBeNull();
  });

  it.each(['Desde', 'Hasta'])('searches no entry while «%s» is empty', async (label) => {
    const user = show(cardsApi());
    await readArchive(user);
    await offerStation(user);

    fireEvent.change(screen.getByLabelText(label), { target: { value: '' } });

    const search = screen.getByRole('button', { name: 'Buscar visitas' });
    expect(search).toHaveProperty('disabled', true);
  });

  it('closes the entries and drops an earlier refusal once she registers', async () => {
    const api = cardsApi().answer('/field_register/register_deployment_from_entries', refused(403));
    const user = show(api);
    await readArchive(user);
    await offerStation(user);
    await user.click(screen.getByRole('button', { name: 'Registrar el despliegue' }));
    await screen.findByText(ROLE);
    api.answer('/field_register/register_deployment_from_entries', done(undefined));

    await user.click(screen.getByRole('button', { name: 'Registrar el despliegue' }));

    await vi.waitFor(() => {
      expect(screen.queryByRole('heading', { name: /^Visitas de ST07/ })).toBeNull();
    });
    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('the result of an archive', () => {
  it('names a card of an earlier import by its station', async () => {
    const earlier = { ...RESULT_CARD, visit: { ...RESULT_CARD.visit, visit: 'earlier' } };
    const api = cardsApi().answer(
      '/media/get_archive_import_result',
      resultWith({ imported_cards: [earlier] }),
    );

    await importArchive(show(api));

    expect(screen.getByRole('rowheader', { name: 'ST03' })).toBeDefined();
  });

  it('shows once a tested model that ran on two cards', async () => {
    const model = { model: 'm', name: 'Detector', job: 'j', untested: false };
    const classification = { task: 't', sequence_count: 1, models: [model] };
    const api = cardsApi().answer(
      '/media/get_archive_import_result',
      resultWith({
        imported_cards: [
          { ...RESULT_CARD, classification },
          { ...RESULT_CARD, card: 'another', classification },
        ],
      }),
    );

    await importArchive(show(api));

    expect(screen.getAllByText('Detector')).toHaveLength(1);
    expect(screen.queryByText('sin probar')).toBeNull();
  });

  it.each([
    [
      1,
      2,
      1,
      '1 archivo que no se puede leer · 2 archivos que quedaron fuera · 1 archivo que falta',
    ],
    [
      2,
      1,
      2,
      '2 archivos que no se pueden leer · 1 archivo que quedó fuera · 2 archivos que faltan',
    ],
  ])(
    'counts %s unreadable, %s left out and %s missing files under their words',
    async (unreadable, leftOut, missing, words) => {
      const files = (count: number): never => Array.from({ length: count }, () => A_FILE) as never;
      const card = {
        ...RESULT_CARD,
        unreadable_videos: files(unreadable),
        files_left_out: files(leftOut),
        missing_files: files(missing),
      };
      const api = cardsApi().answer(
        '/media/get_archive_import_result',
        resultWith({ imported_cards: [card] }),
      );

      await importArchive(show(api));

      expect(screen.getByRole('cell', { name: words })).toBeDefined();
    },
  );
});

async function openWaiting(user: User): Promise<void> {
  await importArchive(user);
  await user.click(
    screen.getByRole('button', { name: 'Decidir sobre los archivos de la tarjeta ST03_R2' }),
  );
  await screen.findByRole('heading', { level: 1, name: 'Tarjeta de ST03' });
}

// A core whose archive has ST03_R2 waiting, in a deployment that ended before its photos.
function waitingCore(reason: 'OtherCameraFiles' | 'FilesOutsidePeriod'): CardsCore {
  const ended = DEPLOYMENTS.map((each) => ({ ...each, end: '2025-09-01T10:00:00-05:00' }));
  const files = [
    { ...A_FILE, time: '2025-03-04T08:00:00-05:00' },
    { file: 'DCIM/IMG_2.JPG', file_name: 'IMG_2.JPG', time: null },
  ] as never;
  const api = cardsApi();
  api
    .answer('/field_register/list_deployments', done(ended))
    .answer('/media/list_files_of_other_camera', done(files))
    .answer('/media/list_files_outside_period', done(files))
    .answer(
      '/media/get_archive_import_result',
      resultWith({
        waiting_cards: [{ card_label: 'ST03_R2', reason }],
        imported_cards: [{ ...RESULT_CARD, unverified_files: [A_FILE, A_FILE] as never }],
      }),
    );
  return api;
}

describe('the files of a waiting card', () => {
  it.each([
    ['OtherCameraFiles', '/media/list_files_of_other_camera', 'Archivos de otra cámara', 1],
    [
      'FilesOutsidePeriod',
      '/media/list_files_outside_period',
      'Archivos fuera del periodo del despliegue',
      0,
    ],
  ] as const)('lists what %s asks her to decide on', async (reason, path, title, clocks) => {
    const api = waitingCore(reason);

    await openWaiting(show(api));

    expect(await screen.findByText('IMG_2.JPG · sin hora legible')).toBeDefined();
    expect(screen.getByText(/^IMG_1\.JPG · .*2025.*08:00:00$/)).toBeDefined();
    expect(screen.getByRole('heading', { name: title })).toBeDefined();
    expect(screen.getByText('2 archivos en la carpeta de la tarjeta.')).toBeDefined();
    expect(inputsOf(api, path)).toEqual([
      {
        coordinator: COORDINATOR,
        card_folder: 'D:\\Monitoreo 2025\\ST03_R2',
        deployment: HOLDER,
      },
    ]);
    expect(screen.queryAllByText(/Corrige la hora/)).toHaveLength(clocks);
    expect(screen.getByText(/^2 archivos sin verificar: su copia/)).toBeDefined();
  });

  it('keeps judging the files against the card’s first deployment after a move', async () => {
    const api = waitingCore('OtherCameraFiles');
    const user = show(api);
    await openWaiting(user);
    await screen.findByText('IMG_2.JPG · sin hora legible');

    await moveWholeCard(user);

    await screen.findByRole('heading', { level: 1, name: 'Tarjeta de ST06' });
    expect(inputsOf(api, '/media/list_files_of_other_camera')).toEqual([
      expect.objectContaining({ deployment: HOLDER }),
    ]);
  });

  it('says that it reads the folder while the list is on its way', async () => {
    const api = waitingCore('OtherCameraFiles');
    hold(api, '/media/list_files_of_other_camera');

    await openWaiting(show(api));

    const section = screen.getByRole('region', { name: 'Archivos de otra cámara' });
    expect(within(section).getByRole('status').textContent).toBe('Leyendo…');
  });

  it.each([
    [422, /No pudo leer la carpeta D:.*ST03_R2\. Vuelve a conectarla/],
    [403, /Tu rol no permite este acto/],
  ])('says why the folder gave no list, with status %s', async (status, words) => {
    const api = waitingCore('OtherCameraFiles').answer(
      '/media/list_files_of_other_camera',
      refused(status as 403),
    );

    await openWaiting(show(api));

    expect((await screen.findByRole('alert')).textContent).toMatch(words);
  });
});

describe('the rules of a move that no other test breaks', () => {
  it('keeps the card when earlier moves took its media elsewhere', async () => {
    const third = {
      ...firstOf(DEPLOYMENTS),
      deployment: 'third',
      station: 'another',
      code: 'ST09',
      place: { ...firstOf(DEPLOYMENTS).place, code: 'ST09' },
    };
    const api = cardsApi()
      .answer('/field_register/list_deployments', done([...DEPLOYMENTS, third as never]))
      .answer('/media/get_media_move_result', done({ ...MOVE_RESULT, card_moved_to: null }));
    const user = show(api);
    await openCard(user);
    await selectAndMove(user, 'Foto 14:12:18');
    await screen.findByText('Ahora en ST06');
    for (const name of ['Foto 14:12:18 (2)', 'Foto 18:48:02', 'Video 18:48:05']) {
      await user.click(screen.getByRole('checkbox', { name: `Seleccionar ${name}` }));
    }
    await user.click(screen.getByRole('button', { name: 'Mover a otro despliegue' }));
    const dialog = screen.getByRole('dialog');
    await user.click(within(dialog).getByRole('combobox', { name: 'A qué despliegue pertenecen' }));
    await user.click(screen.getByRole('option', { name: /^ST09/ }));

    await user.click(await within(dialog).findByRole('button', { name: 'Mover' }));

    await screen.findAllByText('Ahora en ST09');
    expect(screen.queryByText(/^La tarjeta pasó/)).toBeNull();
    expect(screen.getByRole('heading', { level: 1, name: 'Tarjeta de ST03' })).toBeDefined();
  });

  it('gives each deployment of a move its own state', async () => {
    const user = show(cardsApi());
    await openCard(user);

    await moveWholeCard(user);

    expect(await screen.findByText(/^ST03 queda terminado, /)).toBeDefined();
    expect(screen.getByText(/^ST06 queda ingestado, /)).toBeDefined();
  });
});

async function saveBlank(user: User): Promise<void> {
  await user.click(screen.getByRole('button', { name: 'Está vacía' }));
  await user.click(screen.getByRole('button', { name: 'Guardar la respuesta' }));
}

describe('the rules of the sweep that no other test breaks', () => {
  it('locks the species and «No sé» once she saves', async () => {
    const user = show(cardsApi());
    await openSweep(user);

    await saveBlank(user);
    await screen.findByText('Tu respuesta quedó guardada.');

    expect(screen.getByRole('button', { name: 'No sé' })).toHaveProperty('disabled', true);
    expect(screen.getByRole('searchbox')).toHaveProperty('disabled', true);
  });

  it('draws the box of a proposal on the second photo there', async () => {
    const second = { ...BLANK.media[0], medium: 'm-2' };
    const proposal = { ...firstOf(BLANK.overridden_proposals), media: 'm-2' };
    const api = cardsApi().answer(
      '/annotation/get_next_blank',
      done({
        ...BLANK,
        media: [...BLANK.media, second] as never,
        overridden_proposals: [proposal],
      }),
    );
    const user = show(api);
    await openSweep(user);
    await screen.findByRole('button', { name: 'Foto o video siguiente' });
    expect(screen.queryByText('Animal propuesto al 41 %')).toBeNull();

    await user.click(screen.getByRole('button', { name: 'Foto o video siguiente' }));

    expect(await screen.findByText('Animal propuesto al 41 %')).toBeDefined();
  });

  it('names a clip as a video in the list of proposals', async () => {
    const clip = mediumOf('m-1', '2025-09-20T14:12:18-05:00', { kind: 'clip', duration: 'PT15S' });
    const api = cardsApi().answer('/annotation/get_next_blank', done({ ...BLANK, media: [clip] }));
    const user = show(api);

    await openSweep(user);

    expect(screen.getByText('Video 1 de la secuencia: Animal propuesto al 41 %')).toBeDefined();
  });

  it('works the magnifier with Z and the light with C', async () => {
    const user = show(cardsApi());
    await openSweep(user);
    const lens = await screen.findByRole('button', { name: CANVAS_TEXTS.magnifier });
    const light = screen.getByRole('button', { name: CANVAS_TEXTS.brightness });
    lens.focus();

    await user.keyboard('zc');

    expect(lens.getAttribute('aria-pressed')).toBe('true');
    expect(light.getAttribute('aria-expanded')).toBe('true');
  });

  it('links the conversation of the sequence and counts the one sequence left', async () => {
    const api = cardsApi().answer(
      '/annotation/get_answered_field',
      done({ ...ANSWERED, sequences_left: ['s-2'] }),
    );
    const user = show(api);
    await openSweep(user);

    await saveBlank(user);

    expect(
      await screen.findByText('Queda 1 secuencia en tu revisión, vacía o con dudas.'),
    ).toBeDefined();
    const links = screen.getAllByRole('link').map((link) => link.getAttribute('href'));
    expect(links).toContain(conversationHash(BLANK.sequence));
  });

  it('drops the reason of a failed save once she chooses again', async () => {
    const api = cardsApi().answer('/annotation/record_answer', refused(409));
    const user = show(api);
    await openSweep(user);
    await saveBlank(user);
    await screen.findByRole('alert');

    await user.click(screen.getByRole('button', { name: 'No sé' }));

    expect(screen.queryByRole('alert')).toBeNull();
  });
});

// Lets every answer that the fake core already gave run to its end.
async function settle(): Promise<void> {
  await act(async () => {
    for (let hop = 0; hop < 20; hop += 1) {
      await Promise.resolve();
    }
  });
}

const READING = 'Leyendo nombres, tamaños y huellas, sin descargar las fotos.';
const REGISTER = { name: 'Registrar el despliegue' };
const SEARCH = { name: 'Buscar visitas' };
const ENTRIES_ST07 = { name: 'Visitas de ST07 en Epicollect' };
const ENTRIES_ST03 = { name: 'Visitas de ST03 en Epicollect' };
const ASK_ST07 = { name: 'Proponer desde Epicollect el despliegue de ST07' };
const ASK_CARD = { name: 'Proponer desde Epicollect la visita de ST03_R9' };

async function readAndOffer(user: User): Promise<void> {
  await readArchive(user);
  await offerStation(user);
}

async function register(user: User): Promise<void> {
  await readAndOffer(user);
  await user.click(screen.getByRole('button', REGISTER));
}

async function saveMapping(user: User): Promise<void> {
  await readArchive(user);
  await user.click(screen.getByRole('combobox', { name: 'Estación de la carpeta CAM22_R1' }));
  await user.click(await screen.findByRole('option', { name: 'ST07' }));
  await user.click(screen.getByRole('button', { name: 'Guardar la estación de CAM22_R1' }));
}

describe('a tree read that ends after she moved on', () => {
  it.each([
    ['registers a deployment', register],
    ['maps a folder', saveMapping],
  ])('holds the import while PACHA reads the tree after she %s', async (_, act_) => {
    const api = cardsApi();
    const user = show(api);
    const call = api.call.bind(api);
    const reads: ((answer: unknown) => void)[] = [];
    // Holds the second read of the tree, which follows her act.
    vi.spyOn(api, 'call').mockImplementation((path, input) => {
      const real = call(path, input);
      return path === '/media/get_archive_proposal' && inputsOf(api, path).length === 2
        ? new Promise((resolve) => {
            reads.push(resolve);
          })
        : real;
    });

    await act_(user);

    const start = screen.getByRole('button', { name: 'Importar 2 tarjetas' });
    expect(start).toHaveProperty('disabled', true);
    expect(screen.getByText(READING)).toBeDefined();
    await act(async () => {
      reads[0]?.(done<'/media/get_archive_proposal'>(PROPOSAL));
      await Promise.resolve();
    });
    await vi.waitFor(() => {
      expect(screen.queryByText(READING)).toBeNull();
    });
    const again = screen.getByRole('button', { name: 'Importar 2 tarjetas' });
    expect(again).toHaveProperty('disabled', false);
  });

  it('stays busy with the read that she started after the one that she left', async () => {
    const api = cardsApi();
    const user = show(api);
    await readAndOffer(user);
    const call = api.call.bind(api);
    let endFirst: (answer: unknown) => void = () => undefined;
    // Holds the read that her registration starts, and the next one that she starts.
    vi.spyOn(api, 'call').mockImplementation((path, input) => {
      if (path === '/media/get_archive_proposal') {
        return new Promise((resolve) => {
          endFirst = resolve;
        });
      }
      const held = path === '/media/save_folder_name_pattern';
      return held ? new Promise(() => undefined) : call(path, input);
    });
    await user.click(screen.getByRole('button', REGISTER));
    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));
    const read = screen.getByRole('button', { name: 'Leer el árbol de carpetas' });
    await user.click(read);

    await act(async () => {
      endFirst(done<'/media/get_archive_proposal'>(PROPOSAL));
      await Promise.resolve();
    });
    await settle();

    expect(read).toHaveProperty('disabled', true);
  });

  it.each([
    ['proposal', done<'/media/get_archive_proposal'>(PROPOSAL)],
    ['refusal', refused(409)],
  ])('keeps the origin over a late %s of the tree', async (_, answer) => {
    const api = cardsApi();
    const user = show(api);
    await readAndOffer(user);
    const give = holdFirst(api, '/media/get_archive_proposal');
    await user.click(screen.getByRole('button', REGISTER));

    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));
    const read = screen.getByRole('button', { name: 'Leer el árbol de carpetas' });
    // The read that she left keeps nothing busy here.
    expect(read).toHaveProperty('disabled', false);
    await give(answer);
    await settle();

    expect(screen.getByRole('heading', SOURCE_HEADING)).toBeDefined();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each([
    ['proposal', '/media/get_archive_proposal', done<'/media/get_archive_proposal'>(PROPOSAL)],
    ['refusal of the proposal', '/media/get_archive_proposal', refused(409)],
    ['refusal of a folder’s code', '/media/get_folder_station', refused(409)],
    ['refusal of the pattern', '/media/save_folder_name_pattern', refused(422)],
  ] as const)('keeps the last archive over a late %s', async (_, path, answer) => {
    rememberArchive(COORDINATOR, { id: 'kept', source: SOURCE, total: 2, cards: {} });
    const api = cardsApi().answer('/desktop_shell/get_background_task', RUNNING);
    const user = show(api);
    await openTab(user, 'Un archivo de muchas tarjetas');
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');
    const give = holdFirst(api, path);
    await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
    await settle();
    await user.click(screen.getByRole('button', LAST_RESULT));
    await screen.findByRole('heading', COPY_HEADING);

    await give(answer);
    await settle();

    expect(screen.getByRole('heading', COPY_HEADING)).toBeDefined();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each([
    ['registration', register, '/field_register/register_deployment_from_entries'],
    ['mapping', saveMapping, '/media/save_folder_mapping'],
  ] as const)('gives no reason of a refused %s that she left', async (_, act_, path) => {
    const api = cardsApi();
    const give = holdFirst(api, path);
    const user = show(api);
    await act_(user);
    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));

    await give(refused(403));
    await settle();

    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each(['list_card_entries', 'no late answer'])(
    'closes the entries of the archive read before, with %s on its way',
    async (held) => {
      const api = cardsApi();
      const user = show(api);
      await readArchive(user);
      let give: ((answer: unknown) => Promise<void>) | undefined;
      if (held === 'list_card_entries') {
        give = holdFirst(api, '/field_register/list_card_entries');
        await user.click(screen.getByRole('button', ASK_ST07));
      } else {
        await offerStation(user);
      }
      await user.click(screen.getByRole('button', { name: 'Volver al origen' }));
      await user.click(screen.getByRole('button', { name: 'Leer el árbol de carpetas' }));
      await screen.findByRole('heading', PROPOSAL_HEADING);

      await give?.(done<'/field_register/list_card_entries'>([...CARD_ENTRIES]));
      await settle();

      expect(screen.queryByRole('heading', ENTRIES_ST07)).toBeNull();
    },
  );
});

describe('a search of entries that ends after she changed the list', () => {
  async function searching(api: CardsCore): Promise<{
    user: User;
    give: (answer: unknown) => Promise<void>;
  }> {
    const user = show(api);
    await readAndOffer(user);
    const give = holdFirst(api, '/field_register/list_unregistered_entries');
    await user.click(screen.getByRole('button', SEARCH));
    return { user, give };
  }

  it('keeps what she unmarked and the dates that she changed meanwhile', async () => {
    const api = cardsApi();
    const { user, give } = await searching(api);
    const search = screen.getByRole('button', SEARCH);
    expect(search.getAttribute('aria-busy')).toBe('true');
    await user.click(screen.getByRole('checkbox', { name: /cámara e-2/ }));
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2025-08-31' } });

    await give(done<'/field_register/list_unregistered_entries'>([...UNREGISTERED_ENTRIES]));

    expect(screen.getByRole('checkbox', { name: /cámara e-2/ })).toHaveProperty('checked', false);
    expect(screen.getByLabelText('Hasta')).toHaveProperty('value', '2025-08-31');
    expect(search.getAttribute('aria-busy')).toBeNull();
    await user.click(screen.getByRole('button', REGISTER));
    expect(inputsOf(api, '/field_register/register_deployment_from_entries')).toMatchObject([
      { entries: ['e-1'] },
    ]);
  });

  it.each([
    ['answer', done<'/field_register/list_unregistered_entries'>([...UNREGISTERED_ENTRIES])],
    ['refusal', refused(409)],
  ])('keeps the list closed over a late %s once she registered', async (_, answer) => {
    const { user, give } = await searching(cardsApi());
    await user.click(screen.getByRole('button', REGISTER));
    await vi.waitFor(() => {
      expect(screen.queryByRole('heading', ENTRIES_ST07)).toBeNull();
    });

    await give(answer);
    await settle();

    expect(screen.queryByRole('heading', ENTRIES_ST07)).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each([
    [
      'answer',
      done<'/field_register/list_unregistered_entries'>([
        entryOf('e-9', 'revision', '2025-05-02T09:00:00-05:00'),
      ]),
    ],
    ['refusal', refused(409)],
  ])('keeps the list of another row over a late %s of a search', async (_, answer) => {
    const { user, give } = await searching(cardsApi());
    await user.click(screen.getByRole('button', ASK_CARD));
    await screen.findByRole('heading', ENTRIES_ST03);

    await give(answer);
    await settle();

    expect(screen.getByRole('heading', ENTRIES_ST03)).toBeDefined();
    expect(screen.queryByRole('checkbox', { name: /cámara e-9/ })).toBeNull();
    expect(screen.getByRole('button', SEARCH).getAttribute('aria-busy')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('drops each earlier reason as a search starts', async () => {
    const api = cardsApi().answer('/field_register/register_deployment_from_entries', refused(403));
    const user = show(api);
    await register(user);
    expect(screen.getByRole('alert')).toHaveProperty('textContent', ROLE);
    api.answer('/field_register/list_unregistered_entries', refused(409));

    await user.click(screen.getByRole('button', SEARCH));

    // The reason of the registration goes, and the list says why its search failed.
    expect(screen.getByRole('alert')).toHaveProperty('textContent', CONFLICT);
    // A failed search takes no entry off the list.
    expect(screen.getByRole('checkbox', { name: /cámara e-3/ })).toBeDefined();
    hold(api, '/field_register/list_unregistered_entries');

    await user.click(screen.getByRole('button', SEARCH));

    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('keeps the list that she asked for while a registration ran', async () => {
    const api = cardsApi();
    const give = holdFirst(api, '/field_register/register_deployment_from_entries');
    const user = show(api);
    await register(user);
    await user.click(screen.getByRole('button', ASK_CARD));
    await screen.findByRole('heading', ENTRIES_ST03);

    await give(done(undefined));
    await settle();

    expect(inputsOf(api, '/media/get_archive_proposal')).toHaveLength(2);
    expect(screen.getByRole('heading', ENTRIES_ST03)).toBeDefined();
  });

  it.each([
    ['list_card_entries', done<'/field_register/list_card_entries'>([...CARD_ENTRIES])],
    ['list_card_entries', refused(409)],
    [
      'list_unregistered_entries',
      done<'/field_register/list_unregistered_entries'>([...UNREGISTERED_ENTRIES]),
    ],
    ['list_unregistered_entries', refused(409)],
  ] as const)(
    'shows the second row that she asked over a late %s of the first',
    async (operation, answer) => {
      const api = cardsApi();
      const user = show(api);
      await readArchive(user);
      const give = holdFirst(api, `/field_register/${operation}`);
      await user.click(screen.getByRole('button', ASK_ST07));
      await user.click(screen.getByRole('button', ASK_CARD));
      await screen.findByRole('heading', ENTRIES_ST03);

      await give(answer);
      await settle();

      expect(screen.getByRole('heading', ENTRIES_ST03)).toBeDefined();
      expect(screen.queryByRole('alert')).toBeNull();
    },
  );

  it.each([
    [
      'folder with no station',
      done<'/media/get_folder_station'>({ folder_name: 'x', station: null }),
    ],
    ['refusal of the folder', refused(409)],
  ])('says nothing of a late %s of the card that she asked first', async (_, answer) => {
    const api = cardsApi();
    const user = show(api);
    await readArchive(user);
    const give = holdFirst(api, '/media/get_folder_station');
    await user.click(screen.getByRole('button', ASK_CARD));
    await user.click(screen.getByRole('button', ASK_ST07));
    await screen.findByRole('heading', ENTRIES_ST07);

    await give(answer);
    await settle();

    expect(screen.getByRole('heading', ENTRIES_ST07)).toBeDefined();
    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('the reason of an act that failed', () => {
  async function typeFolder(user: User): Promise<HTMLElement> {
    await openTab(user, 'Un archivo de muchas tarjetas');
    await user.type(screen.getByRole('textbox', { name: 'Carpeta de arriba' }), 'D:\\M');
    return screen.getByRole('button', { name: 'Leer el árbol de carpetas' });
  }

  it.each([
    ['copy', 'Importar 2 tarjetas', COPY_HEADING],
    ['origin', 'Volver al origen', SOURCE_HEADING],
  ])('stays off the %s when a row is refused late', async (_, leave, heading) => {
    // The lost answer of the import keeps the copy in view.
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/desktop_shell/get_background_task', RUNNING);
    const user = show(api);
    await readArchive(user);
    const give = holdFirst(api, '/field_register/list_card_entries');
    await user.click(screen.getByRole('button', ASK_ST07));
    await user.click(screen.getByRole('button', { name: leave }));

    await give(refused(409));
    await settle();

    expect(screen.getByRole('heading', heading)).toBeDefined();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('stays off the origin when a cancel is refused late', async () => {
    const api = cardsApi()
      .answer('/media/import_archive', { outcome: 'core-unavailable' })
      .answer('/desktop_shell/get_background_task', RUNNING);
    const give = holdFirst(api, '/desktop_shell/cancel_task');
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', { name: 'Importar 2 tarjetas' }));
    await screen.findByText('1 de 2 tarjetas listas');
    await user.click(screen.getByRole('button', { name: 'Cancelar la importación' }));
    // She may leave the copy once its task cannot be read.
    api.answer('/desktop_shell/get_background_task', refused(403));
    announce(api);
    await user.click(await screen.findByRole('button', { name: 'Volver al origen' }));

    await give(refused(403));
    await settle();

    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('goes once a second read of the tree succeeds (V9)', async () => {
    const api = cardsApi().answer('/media/get_archive_proposal', refused(409));
    const user = show(api);
    const read = await typeFolder(user);
    await user.click(read);
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', CONFLICT);
    api.answer('/media/get_archive_proposal', done<'/media/get_archive_proposal'>(PROPOSAL));

    await user.click(read);

    expect(await screen.findByRole('heading', PROPOSAL_HEADING)).toBeDefined();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('leaves the origin saying that PACHA reads the tree', async () => {
    const api = cardsApi();
    hold(api, '/media/get_archive_proposal');
    const user = show(api);
    const read = await typeFolder(user);

    await user.click(read);

    expect(screen.getByRole('status')).toHaveProperty('textContent', READING);
  });

  it('goes once a second save of a mapping succeeds (MI23)', async () => {
    const api = cardsApi().answer('/media/save_folder_mapping', refused(409));
    const user = show(api);
    await saveMapping(user);
    expect(screen.getByRole('alert')).toHaveProperty('textContent', CONFLICT);
    const start = screen.getByRole('button', { name: 'Importar 2 tarjetas' });
    expect(start).toHaveProperty('disabled', false);
    api.answer('/media/save_folder_mapping', done(undefined));

    await user.click(screen.getByRole('button', { name: 'Guardar la estación de CAM22_R1' }));

    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each([
    ['refusal of a folder’s code', '/media/get_folder_station', refused(409)],
    [
      'proposal of the tree',
      '/media/get_archive_proposal',
      done<'/media/get_archive_proposal'>(PROPOSAL),
    ],
  ] as const)('keeps the origin over a late %s that a mapping asked', async (_, path, answer) => {
    const api = cardsApi();
    // The first read of the tree makes the first call of each.
    const give = holdCall(api, path, 2);
    const user = show(api);
    await saveMapping(user);
    await user.click(screen.getByRole('button', { name: 'Volver al origen' }));

    await give(answer);
    await settle();

    expect(screen.getByRole('heading', SOURCE_HEADING)).toBeDefined();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('goes once she asks for the row again', async () => {
    const api = cardsApi().answer('/field_register/list_card_entries', refused(409));
    const user = show(api);
    await readArchive(user);
    await user.click(screen.getByRole('button', ASK_ST07));
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', CONFLICT);
    api.answer(
      '/field_register/list_card_entries',
      done<'/field_register/list_card_entries'>([...CARD_ENTRIES]),
    );

    await offerStation(user);

    expect(screen.queryByRole('alert')).toBeNull();
  });
});
