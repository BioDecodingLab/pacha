/**
 * Component tests of the models screen against a fake core, one group per flow of UC-27 main
 * step 1 and UC-28 V1.1 and V4.1: the person opens «Modelos», finds every model and chooses one.
 */

import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { CurrentPersonProvider, personId } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { RefusalReason } from '../../../shared/bridge.ts';
import { IDS, MEMBER, MODELS, modelsApi, refused } from './fixtures.ts';
import { ModelList } from './ModelList.tsx';
import { Models, type ModelsProps, ModelsScreen } from './Models.tsx';
import type { ModelRow } from './model-view.ts';
import { FAILURE_TEXTS, TEXTS } from './texts.ts';

// Radix's menu asks the browser for pointer capture and scrolls its options into view; jsdom
// lacks them, so the stand-ins exist only while these tests run.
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

// A second person, who enters after the first one on the same computer.
const OTHER_MEMBER = personId('5d2a8f10-3b7c-4e96-9a41-7c0e6d1b8f52');

const startWidth = window.innerWidth;

function resizeTo(width: number): void {
  act(() => {
    window.innerWidth = width;
    window.dispatchEvent(new Event('resize'));
  });
}

afterEach(() => {
  resizeTo(startWidth);
});

function arrange(api: FakeLocalApi = modelsApi(), props: Partial<ModelsProps> = {}): FakeLocalApi {
  render(
    <LocalApiProvider api={api}>
      <Models member={MEMBER} {...props} />
    </LocalApiProvider>,
  );
  return api;
}

// The row header of the row that names a model, then its other cells, in the table's order.
async function cellsOf(name: string): Promise<string[]> {
  const header = await screen.findByRole('rowheader', { name: new RegExp(`^${name}`, 'u') });
  const row = header.closest('tr');
  if (row === null) {
    throw new Error(`The cell «${name}» stands in no row.`);
  }
  // The last cell holds the row's acts, which no column of the list names.
  return [header, ...within(row).getAllByRole('cell').slice(0, -1)].map((cell) => cell.textContent);
}

// The accessible name of a model's button is its visible text: the name and version, then the
// kind, so a test names the model and lets the kind follow.
function choiceName(title: string): RegExp {
  return new RegExp(`^${title} (Detector|Clasificador)`, 'u');
}

function manyModels(count: number): ModelRow[] {
  const [first] = MODELS;
  return Array.from({ length: count }, (_, index) => ({
    ...first,
    model: `33333333-4444-4555-8666-${String(index).padStart(12, '0')}`,
    model_name: `Modelo ${String(index + 1).padStart(2, '0')}`,
  })) as ModelRow[];
}

// The tests of the list alone press no row, so its handlers do nothing.
const NO_ACTS = {
  onSelect: () => undefined,
  onChangeMapping: () => undefined,
  onDelete: () => undefined,
};

describe('the screen of the route table', () => {
  it('asks the person to enter before it reads anything', () => {
    const api = modelsApi();
    render(
      <LocalApiProvider api={api}>
        <CurrentPersonProvider person={undefined}>
          <ModelsScreen />
        </CurrentPersonProvider>
      </LocalApiProvider>,
    );

    expect(screen.getByText(TEXTS.noMember)).toBeVisible();
    expect(api.calls).toEqual([]);
  });

  it('reads the models for the person who entered', async () => {
    const api = modelsApi();
    render(
      <LocalApiProvider api={api}>
        <CurrentPersonProvider person={MEMBER}>
          <ModelsScreen />
        </CurrentPersonProvider>
      </LocalApiProvider>,
    );

    await screen.findByRole('table', { name: 'Todos los modelos' });

    expect(api.calls).toEqual([
      { path: '/models/list_registered_models', input: { member: MEMBER } },
    ]);
  });
});

describe('the list of models (UC-27 main step 1, UC-28 V1.1 and V4.1)', () => {
  it('asks the core for the models of the person who uses PACHA, once', async () => {
    const api = arrange();

    await screen.findByRole('table', { name: 'Todos los modelos' });

    expect(api.calls).toEqual([
      { path: '/models/list_registered_models', input: { member: MEMBER } },
    ]);
  });

  it('reads again for another person who enters', async () => {
    const api = modelsApi();
    const view = render(
      <LocalApiProvider api={api}>
        <Models member={MEMBER} />
      </LocalApiProvider>,
    );
    await screen.findByRole('table', { name: 'Todos los modelos' });

    view.rerender(
      <LocalApiProvider api={api}>
        <Models member={OTHER_MEMBER} />
      </LocalApiProvider>,
    );

    await waitFor(() => {
      expect(api.calls).toHaveLength(2);
    });
    expect(api.calls[1]).toEqual({
      path: '/models/list_registered_models',
      input: { member: OTHER_MEMBER },
    });
  });

  it('shows each model with its name, kind, state, origin and weights, in the core’s order', async () => {
    arrange();

    const table = await screen.findByRole('table', { name: 'Todos los modelos' });

    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((header) => header.textContent),
    ).toEqual(['Modelo', 'Estado', 'Origen', 'Pesos', 'Acciones']);
    expect(await cellsOf('Selvanet v3')).toEqual([
      'Selvanet v3 Clasificador',
      'Actual',
      'Entrenado aquí · selva-2025-v2',
      'Disponibles',
    ]);
    expect(
      within(table)
        .getAllByRole('rowheader')
        .map((cell) => cell.textContent),
    ).toEqual([
      'Selvanet v3 Clasificador',
      'SpeciesNet v4 Clasificador',
      'Cuencas v1 Clasificador',
      'MegaDetector v6 Detector · tamaño compacto',
      'Selvanet v2 Clasificador',
      'Selvanet v4b Clasificador',
    ]);
  });

  it('words the origin of a model by the way it came in', async () => {
    arrange();

    expect((await cellsOf('SpeciesNet v4'))[2]).toBe('Público · Google');
    expect((await cellsOf('Cuencas v1'))[2]).toBe('Importado de un archivo');
    expect((await cellsOf('Selvanet v4b'))[2]).toBe('Entrenado aquí');
  });

  it('says whether the weights were retired, and writes the kind and size of a model', async () => {
    arrange();

    expect((await cellsOf('Selvanet v4b'))[3]).toBe('Pesos retirados');
    expect((await cellsOf('Selvanet v2'))[3]).toBe('Disponibles');
    expect((await cellsOf('MegaDetector v6'))[0]).toBe(
      'MegaDetector v6 Detector · tamaño compacto',
    );
  });

  it('writes each state in words and marks a model that nobody tested', async () => {
    arrange();

    expect((await cellsOf('SpeciesNet v4'))[1]).toBe('Aceptado');
    expect((await cellsOf('Selvanet v2'))[1]).toBe('Reemplazado');
    expect((await cellsOf('Selvanet v4b'))[1]).toBe('Rechazado');
    expect((await cellsOf('Cuencas v1'))[1]).toBe('Registrado');
    expect((await cellsOf('MegaDetector v6'))[1]).toBe('RegistradoSin probar');
  });

  it.each([
    ['Actual', 'success'],
    ['Aceptado', 'info'],
    ['Registrado', 'warning'],
    ['Reemplazado', 'neutral'],
    ['Rechazado', 'error'],
  ])(
    'colours the state «%s» with the tone «%s» and always writes its name',
    async (state, tone) => {
      arrange();

      const badges = await screen.findAllByText(state);

      expect(
        badges.every((badge) => badge.closest('.badge')?.classList.contains(`badge--${tone}`)),
      ).toBe(true);
    },
  );

  it('describes what a current model does while models exist', async () => {
    arrange();

    expect(await screen.findByText(TEXTS.screenDescription)).toBeVisible();
    expect(screen.queryByText(TEXTS.emptyDescription)).toBeNull();
  });

  it('counts the models and pages them ten at a time', async () => {
    arrange(modelsApi(manyModels(12)));

    expect(await screen.findByText('1–10 de 12')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Página siguiente' }));

    expect(screen.getByText('11–12 de 12')).toBeVisible();
    expect(screen.getByRole('button', { name: choiceName('Modelo 11 v3') })).toBeVisible();
    expect(screen.queryByRole('button', { name: choiceName('Modelo 01 v3') })).toBeNull();
  });

  it('draws each model as a card below 1024 px (D-403)', async () => {
    resizeTo(800);
    arrange();

    const cards = within(await screen.findByRole('list', { name: 'Todos los modelos' }));

    expect(screen.queryByRole('table')).toBeNull();
    expect(cards.getAllByRole('listitem')).toHaveLength(6);
    expect(cards.getAllByText('Origen')).toHaveLength(6);
  });
});

describe('the search and the filters', () => {
  it('narrows the list by the typed text', async () => {
    arrange();

    await userEvent.type(await screen.findByRole('searchbox', { name: 'Buscar modelo' }), 'google');

    expect(screen.getByRole('button', { name: choiceName('SpeciesNet v4') })).toBeVisible();
    expect(screen.queryByRole('button', { name: choiceName('Selvanet v3') })).toBeNull();
    expect(screen.getByText('1–1 de 1')).toBeVisible();
  });

  it('keeps the models of the kind that the person ticks', async () => {
    arrange();

    await userEvent.click(await screen.findByRole('button', { name: 'Tipo' }));
    expect(
      (await screen.findAllByRole('menuitemcheckbox')).map((option) => option.textContent),
    ).toEqual(['Detector', 'Clasificador']);
    await userEvent.click(screen.getByRole('menuitemcheckbox', { name: 'Detector' }));
    // An open menu hides the rest of the page from the accessibility tree.
    await userEvent.keyboard('{Escape}');

    expect(screen.getByRole('button', { name: choiceName('MegaDetector v6') })).toBeVisible();
    expect(screen.queryByRole('button', { name: choiceName('Cuencas v1') })).toBeNull();
    expect(screen.getByRole('button', { name: 'Tipo · 1' })).toBeVisible();
  });

  it('keeps the models of the states that the person ticks', async () => {
    arrange();

    await userEvent.click(await screen.findByRole('button', { name: 'Estado' }));
    await userEvent.click(await screen.findByRole('menuitemcheckbox', { name: 'Reemplazado' }));
    await userEvent.click(await screen.findByRole('menuitemcheckbox', { name: 'Rechazado' }));
    await userEvent.keyboard('{Escape}');

    expect(screen.getByRole('button', { name: choiceName('Selvanet v2') })).toBeVisible();
    expect(screen.getByRole('button', { name: choiceName('Selvanet v4b') })).toBeVisible();
    expect(screen.queryByRole('button', { name: choiceName('Selvanet v3') })).toBeNull();
    expect(screen.getByRole('button', { name: 'Estado · 2' })).toBeVisible();
  });

  it('says so when no model matches, and counts none', async () => {
    arrange();

    await userEvent.type(await screen.findByRole('searchbox', { name: 'Buscar modelo' }), 'zzz');

    expect(screen.getByRole('heading', { level: 3, name: TEXTS.noMatchTitle })).toBeVisible();
    expect(screen.getByText(TEXTS.noMatchText)).toBeVisible();
    expect(screen.getByText('0 de 0')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Página 1' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });

  it.each([
    ['Tipo', 'Clasificador'],
    ['Estado', 'Actual'],
  ])('goes back to the first page when the filter «%s» changes', async (filter, value) => {
    arrange(modelsApi(manyModels(12)));
    await userEvent.click(await screen.findByRole('button', { name: 'Página siguiente' }));

    await userEvent.click(screen.getByRole('button', { name: filter }));
    await userEvent.click(await screen.findByRole('menuitemcheckbox', { name: value }));
    await userEvent.keyboard('{Escape}');

    expect(screen.getByText('1–10 de 12')).toBeVisible();
  });

  it('goes back to the first page when the search changes', async () => {
    arrange(modelsApi(manyModels(12)));
    await userEvent.click(await screen.findByRole('button', { name: 'Página siguiente' }));

    await userEvent.type(screen.getByRole('searchbox', { name: 'Buscar modelo' }), 'modelo');

    expect(screen.getByText('1–10 de 12')).toBeVisible();
  });

  it('shows the last page that is left when the models shrink', async () => {
    const view = render(<ModelList models={manyModels(12)} selected={undefined} {...NO_ACTS} />);
    await userEvent.click(screen.getByRole('button', { name: 'Página siguiente' }));

    view.rerender(<ModelList models={manyModels(3)} selected={undefined} {...NO_ACTS} />);

    expect(screen.getByText('1–3 de 3')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Página 1' })).toHaveAttribute(
      'aria-current',
      'page',
    );
  });
});

describe('the choice of a model', () => {
  it('offers each model as a button that is pressed once the person chooses it', async () => {
    arrange();
    const choice = await screen.findByRole('button', { name: choiceName('SpeciesNet v4') });
    expect(choice).toHaveAttribute('aria-pressed', 'false');

    await userEvent.click(choice);

    expect(choice).toHaveAttribute('aria-pressed', 'true');
  });

  it('keeps one model chosen, the last the person chose', async () => {
    arrange();
    const first = await screen.findByRole('button', { name: choiceName('Selvanet v3') });
    const second = screen.getByRole('button', { name: choiceName('SpeciesNet v4') });

    await userEvent.click(first);
    await userEvent.click(second);

    expect(first).toHaveAttribute('aria-pressed', 'false');
    expect(second).toHaveAttribute('aria-pressed', 'true');
  });

  it('opens with the model that the story or the caller names already chosen', async () => {
    arrange(modelsApi(), { selected: IDS.selvaV2 });

    expect(await screen.findByRole('button', { name: choiceName('Selvanet v2') })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });
});

describe('an organisation without models', () => {
  it('says so in the card of frame 136:13650 and describes the models in one line', async () => {
    arrange(modelsApi([]));

    expect(await screen.findByRole('heading', { level: 2, name: TEXTS.emptyTitle })).toBeVisible();
    expect(screen.getByRole('region', { name: TEXTS.emptyTitle })).toBeVisible();
    expect(screen.getByText(TEXTS.emptyText)).toBeVisible();
    expect(screen.getByText(TEXTS.emptyDescription)).toBeVisible();
    expect(screen.queryByText(TEXTS.screenDescription)).toBeNull();
    expect(screen.queryByRole('table')).toBeNull();
  });
});

describe('a read that does not succeed', () => {
  it('waits for the core while it reads, and describes no models yet', () => {
    arrange();

    expect(screen.getByText(TEXTS.loading)).toBeVisible();
    expect(screen.queryByText(TEXTS.screenDescription)).toBeNull();
    expect(screen.queryByText(TEXTS.emptyDescription)).toBeNull();
  });

  it('asks nothing and invites her in while nobody has entered', async () => {
    const api = arrange(modelsApi(), { member: undefined });

    expect(await screen.findByText(TEXTS.noMember)).toBeVisible();
    expect(api.calls).toEqual([]);
    expect(screen.queryByText(TEXTS.emptyDescription)).toBeNull();
  });

  it.each([
    [403, FAILURE_TEXTS.role],
    [404, FAILURE_TEXTS.unknown],
    [500, FAILURE_TEXTS.fault],
    [501, FAILURE_TEXTS.notBuilt],
    [503, FAILURE_TEXTS.unavailable],
  ] as const)('words the refusal %i in an alert', async (status, text) => {
    arrange(modelsApi().answer('/models/list_registered_models', refused(status)));

    expect(await screen.findByRole('alert')).toHaveTextContent(text);
    expect(screen.queryByText(TEXTS.screenDescription)).toBeNull();
    expect(screen.queryByText(TEXTS.emptyDescription)).toBeNull();
  });

  it('says so when no core answers, and reads again on request', async () => {
    const api = modelsApi().answer('/models/list_registered_models', {
      outcome: CallOutcome.CoreUnavailable,
    });
    arrange(api);

    expect(await screen.findByText(FAILURE_TEXTS.noCore)).toBeVisible();
    api.answer('/models/list_registered_models', {
      outcome: CallOutcome.Done,
      answer: [...MODELS],
    });
    await userEvent.click(screen.getByRole('button', { name: TEXTS.retry }));

    expect(await screen.findByRole('table', { name: 'Todos los modelos' })).toBeVisible();
    expect(api.calls).toHaveLength(2);
  });

  it('says when the window did not send the call', async () => {
    arrange(
      modelsApi().answer('/models/list_registered_models', {
        outcome: CallOutcome.NotSent,
        reason: RefusalReason.UnknownPage,
      }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(FAILURE_TEXTS.notSent);
  });
});
