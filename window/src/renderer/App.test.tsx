import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { PachaBridge } from '../shared/bridge.ts';
import { App } from './App.tsx';
import { FakeLocalApi } from './api/fake-local-api.ts';
import { CallOutcome } from './api/local-api.ts';
import { RETRY_AFTER_MS, type Role } from './api/sign-in.tsx';
import {
  DeferredSignIn,
  done,
  MARIO,
  NORA,
  openedCore,
  SIGNED_IN_PATH,
} from './api/sign-in-fixtures.ts';
import { ShellList } from '../shared/api/shell-lists.ts';
import { MAIN_TASKS } from './screens/background-work/fixtures.ts';

// The preload script hands the real window its bridge; here a double stands in for a core that
// has not started, since the top bar's bell listens to the core's messages from its first draw.
function bridgeOfNoCore(): PachaBridge {
  return {
    request: () => Promise.resolve({ outcome: 'core-unavailable' }),
    onCoreMessage: () => () => undefined,
    keepAwake: vi.fn<PachaBridge['keepAwake']>(),
    installUpdate: vi.fn<PachaBridge['installUpdate']>(),
    reportUnsavedWork: vi.fn<PachaBridge['reportUnsavedWork']>(),
    pathOfFile: vi.fn<PachaBridge['pathOfFile']>(),
  };
}

// Radix's switch, which the import screen draws, measures its hidden input with ResizeObserver,
// which jsdom lacks.
class SilentResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}

// A core that knows its person and lists background work, as a founded computer does.
function coreOfNora(): FakeLocalApi {
  return openedCore()
    .answer(SIGNED_IN_PATH, done(NORA))
    .answer('/desktop_shell/list_background_tasks', { outcome: CallOutcome.Done, answer: [] });
}

async function settle(): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.location.hash = '';
});

describe('App with the bridge of the window', () => {
  it('draws the full sidebar in a window of 1600 px while no core answers', async () => {
    vi.stubGlobal('innerWidth', 1600);
    vi.stubGlobal('pacha', bridgeOfNoCore());

    render(<App />);

    // The full sidebar carries the 168 px lockup, and the rail the 44 px mark.
    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' });
    expect(within(navigation).getByRole('img', { name: 'PACHA' })).toHaveAttribute('width', '168');
    // The frame says that no core answers, where a screen would ask who the person is.
    expect(
      await within(screen.getByRole('main')).findByRole('heading', {
        level: 1,
        name: 'PACHA todavía no responde',
      }),
    ).toBeVisible();
    expect(screen.queryByText('Falta saber quién eres')).not.toBeInTheDocument();
    expect(document.title).toBe('Inicio · PACHA');
    // Every top bar shows the bell, and without a person it hides the pill of the background work.
    expect(screen.getByRole('link', { name: 'Avisos' })).toBeVisible();
    expect(
      screen.queryByRole('button', { name: /Lo que PACHA está haciendo/u }),
    ).not.toBeInTheDocument();
  });

  it('asks the core who uses PACHA through the bridge, with no person in the input', async () => {
    const request = vi.fn<PachaBridge['request']>(() =>
      Promise.resolve({ outcome: 'core-unavailable' }),
    );
    vi.stubGlobal('pacha', { ...bridgeOfNoCore(), request });

    render(<App />);

    await screen.findByText('PACHA todavía no responde');
    expect(request).toHaveBeenCalledWith({
      method: 'POST',
      path: '/synchronisation/get_signed_in_person',
      body: {},
    });
  });

  it('keeps the computer awake through the bridge while heavy work runs for the person', async () => {
    const keepAwake = vi.fn<PachaBridge['keepAwake']>();
    // The core answers the person, the checks of the opening and the list of work, and nothing
    // else, as a core that started in a moment would.
    const answers: Readonly<Record<string, unknown>> = {
      [SIGNED_IN_PATH]: NORA,
      '/synchronisation/get_disk_lock_advice': null,
      '/desktop_shell/recover_background_work': null,
      '/desktop_shell/list_background_tasks': MAIN_TASKS,
    };
    const request: PachaBridge['request'] = (call) =>
      Promise.resolve(
        call.path in answers
          ? { outcome: 'answered', status: 200, body: answers[call.path] }
          : { outcome: 'core-unavailable' },
      );
    vi.stubGlobal('pacha', { ...bridgeOfNoCore(), request, keepAwake });

    render(<App />);

    await screen.findByRole('button', { name: /Lo que PACHA está haciendo/u });
    await waitFor(() => {
      expect(keepAwake).toHaveBeenCalledWith(true);
    });
  });
});

describe('App, the four states of the reading of the person', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('ResizeObserver', SilentResizeObserver);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('waits for the answer and shows no screen that would ask who the person is', async () => {
    const api = new DeferredSignIn();

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);

    expect(
      within(screen.getByRole('main')).getByRole('heading', {
        level: 1,
        name: 'Buscando quién usa PACHA',
      }),
    ).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent('PACHA lee quién usa esta computadora.');
    expect(screen.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible();
    expect(screen.queryByText('Falta saber quién eres')).not.toBeInTheDocument();
    expect(document.title).toBe('Inicio · PACHA');
    api.answer(done(null));
    await settle();
    expect(screen.queryByText('Buscando quién usa PACHA')).not.toBeInTheDocument();
  });

  it('opens the sign-up as the first screen of a computer that knows nobody', async () => {
    const api = new FakeLocalApi().answer(SIGNED_IN_PATH, done(null));

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    await settle();
    // jsdom announces a changed hash in a task of its own, after the effect that changes it.
    await settle();

    expect(window.location.hash).toBe('#/registrarse');
    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Entra con la cuenta a la que llegó la invitación',
      }),
    ).toBeVisible();
    expect(screen.queryByRole('navigation', { name: 'Navegación principal' })).toBeNull();
    expect(document.title).toBe('Registrarse · PACHA');
  });

  it('keeps the card that replaces the client open on a computer that knows nobody', async () => {
    window.location.hash = '#/reemplazar-cliente';
    const api = new FakeLocalApi().answer(SIGNED_IN_PATH, done(null));

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    await settle();
    await settle();

    expect(window.location.hash).toBe('#/reemplazar-cliente');
  });

  it('shows a known person her card and only the groups of her roles', async () => {
    vi.stubGlobal('innerWidth', 1600);
    const api = openedCore().answer(SIGNED_IN_PATH, done(MARIO));

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    await settle();

    const navigation = within(screen.getByRole('navigation', { name: 'Navegación principal' }));
    expect(navigation.getAllByRole('list')).toHaveLength(1);
    expect(navigation.getByRole('list', { name: 'Mi trabajo' })).toBeVisible();
    expect(navigation.getByText('Mario Cevallos')).toBeVisible();
    expect(navigation.getByText('Anotador')).toBeVisible();
  });

  it('drops from the menu the work of a role that a coordinator takes away (UC-36 Update)', async () => {
    vi.stubGlobal('innerWidth', 1600);
    const api = openedCore().answer(SIGNED_IN_PATH, done(MARIO));
    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    await settle();
    const navigation = within(screen.getByRole('navigation', { name: 'Navegación principal' }));
    expect(navigation.getByRole('button', { name: 'Anotar' })).toBeVisible();

    api.answer(SIGNED_IN_PATH, done({ ...MARIO, roles: [] }));
    act(() => {
      api.announce(ShellList.BackgroundTasks);
    });
    await settle();

    expect(navigation.queryByRole('button', { name: 'Anotar' })).not.toBeInTheDocument();
    expect(navigation.getByText('Espera un rol')).toBeVisible();
  });

  it('shows «Inicio» alone and no card while the window does not know the person', async () => {
    vi.stubGlobal('innerWidth', 1600);

    render(<App api={new FakeLocalApi()} onHeavyWorkChange={vi.fn()} />);
    await settle();

    const navigation = within(screen.getByRole('navigation', { name: 'Navegación principal' }));
    expect(navigation.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Inicio',
    ]);
    expect(navigation.queryByText('Espera un rol')).toBeNull();
  });

  it('acts for the person: the import shows its steps and the pill sits beside the bell', async () => {
    window.location.hash = '#/tarjetas';
    const api = coreOfNora();

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    await settle();

    const main = within(screen.getByRole('main'));
    expect(main.getByRole('heading', { level: 1, name: 'Tarjetas y medios' })).toBeVisible();
    const steps = main.getByRole('list', { name: 'Pasos de la importación' });
    expect(within(steps).getByText('Elegir la tarjeta')).toBeVisible();
    expect(screen.queryByText('Falta saber quién eres')).not.toBeInTheDocument();
    // The pill names the person's work, and the core was asked for it in her name.
    const pill = screen.getByRole('button', { name: /Lo que PACHA está haciendo/u });
    expect(pill).toHaveTextContent('Nada en segundo plano');
    const bell = screen.getByRole('link', { name: 'Avisos' });
    expect(pill.compareDocumentPosition(bell) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(pill.parentElement).toBe(bell.parentElement);
    expect(api.calls).toContainEqual({
      path: '/desktop_shell/list_background_tasks',
      input: { member: NORA.person },
    });
  });

  it("gives the person's roles to the synchronisation pill, which asks the outbox summary only for roles that the core admits", async () => {
    const asksOutbox = async (roles: readonly Role[]): Promise<boolean> => {
      const api = openedCore().answer(SIGNED_IN_PATH, done({ ...NORA, roles: [...roles] }));
      render(<App api={api} onHeavyWorkChange={vi.fn()} />);
      await settle();
      cleanup();
      return api.calls.some(({ path }) => path === '/synchronisation/get_outbox_summary');
    };

    expect(await asksOutbox(['coordinator'])).toBe(false);
    expect(await asksOutbox(['coordinator', 'expert'])).toBe(true);
  });

  it('says that no core answers and shows the screen once the core answers by itself', async () => {
    const api = new FakeLocalApi();

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    await settle();

    expect(
      within(screen.getByRole('main')).getByRole('heading', {
        level: 1,
        name: 'PACHA todavía no responde',
      }),
    ).toBeVisible();
    expect(screen.getByRole('status')).toHaveTextContent(
      'Esta pantalla aparece en cuanto el núcleo de PACHA arranque. PACHA lo intenta otra vez sola.',
    );
    expect(screen.queryByText('Falta saber quién eres')).not.toBeInTheDocument();

    // The core starts, and the next try of the window finds the person.
    openedCore(api)
      .answer(SIGNED_IN_PATH, done(NORA))
      .answer('/desktop_shell/list_background_tasks', { outcome: CallOutcome.Done, answer: [] });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(RETRY_AFTER_MS);
    });

    expect(screen.queryByText('PACHA todavía no responde')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Lo que PACHA está haciendo/u })).toBeInTheDocument();
  });

  it('gives the person to the card that replaces the client too, outside the frame', async () => {
    window.location.hash = '#/reemplazar-cliente';
    const api = coreOfNora();

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    await settle();

    expect(
      screen.getByRole('heading', { level: 1, name: 'Reemplazar el cliente de la organización' }),
    ).toBeVisible();
    expect(screen.queryByText('Falta saber quién eres')).not.toBeInTheDocument();
  });
});

// Presses Tab until the control holds the focus. The bound ends the walk of a control that the
// keyboard cannot reach.
async function tabTo(
  user: ReturnType<typeof userEvent.setup>,
  control: HTMLElement,
): Promise<void> {
  for (let stop = 0; stop < 40 && document.activeElement !== control; stop += 1) {
    await user.tab();
  }
  expect(control).toHaveFocus();
}

describe('App, «Tu registro»', () => {
  // UC-36 V6 and V8 give «Tu registro» to any person, so the card opens it for every role, and
  // each layout needs its own way there (D-403).
  it.each([
    { layout: 'wide', width: 1600, who: 'an annotator', person: MARIO },
    { layout: 'medium', width: 1280, who: 'an annotator', person: MARIO },
    { layout: 'narrow', width: 800, who: 'an annotator', person: MARIO },
    { layout: 'wide', width: 1600, who: 'a coordinator', person: NORA },
    { layout: 'wide', width: 1600, who: 'a member with no role', person: { ...MARIO, roles: [] } },
  ])(
    'opens from the card by the keyboard alone, for $who in the $layout layout',
    async ({ width, person }) => {
      vi.stubGlobal('innerWidth', width);
      const user = userEvent.setup();
      const api = openedCore().answer(SIGNED_IN_PATH, done(person));
      render(<App api={api} onHeavyWorkChange={vi.fn()} />);
      if (width < 1024) {
        await tabTo(user, await screen.findByRole('button', { name: 'Abrir el menú' }));
        await user.keyboard('{Enter}');
      }

      await tabTo(user, await screen.findByRole('button', { name: /Tu registro/u }));
      await user.keyboard('{Enter}');

      expect(await screen.findByRole('heading', { level: 1, name: 'Tu registro' })).toBeVisible();
      expect(screen.queryByRole('dialog', { name: 'Menú' })).toBeNull();
      expect(document.title).toBe('Tu registro · PACHA');
      // The page reads her own computers, from the computer that she uses.
      expect(api.calls).toContainEqual({
        path: '/synchronisation/list_connected_devices',
        input: { person: person.person, this_computer: person.this_computer },
      });
    },
  );

  // The page belongs to the person, so its trail names no group that her sidebar may hide.
  it('names no group in its top bar', async () => {
    vi.stubGlobal('innerWidth', 1600);
    window.location.hash = '#/tu-registro';
    const api = openedCore().answer(SIGNED_IN_PATH, done(MARIO));

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);

    expect(await screen.findByRole('heading', { level: 1, name: 'Tu registro' })).toBeVisible();
    const trail = screen.getByRole('navigation', { name: 'Migas de pan' });
    expect(within(trail).getByRole('list')).toHaveTextContent(/^Tu registro$/u);
  });

  // Hiding a group protects nothing, so the address of its screen still opens it (D-190).
  it('keeps a screen of a hidden group open at its address', async () => {
    window.location.hash = '#/personas';
    const api = openedCore().answer(SIGNED_IN_PATH, done(MARIO));

    render(<App api={api} onHeavyWorkChange={vi.fn()} />);

    expect(await screen.findByRole('heading', { level: 1, name: 'Tu registro' })).toBeVisible();
    expect(document.title).toBe('Personas · PACHA');
  });
});

describe('App at the founding address', () => {
  it('draws the founding screens outside the frame and names the window after them', () => {
    window.location.hash = '#/fundar';
    vi.stubGlobal('pacha', bridgeOfNoCore());

    render(<App />);

    expect(screen.getByRole('heading', { level: 1, name: 'Empieza con PACHA' })).toBeVisible();
    expect(screen.queryByRole('navigation', { name: 'Navegación principal' })).toBeNull();
    // The founding screens draw no top bar, so neither the bell nor the work pill shows.
    expect(screen.queryByRole('link', { name: 'Avisos' })).toBeNull();
    expect(document.title).toBe('Fundar la organización · PACHA');
  });
});

describe('App at the address that replaces the client', () => {
  it('draws the card that replaces the client outside the frame and names the window after it', () => {
    window.location.hash = '#/reemplazar-cliente';
    vi.stubGlobal('pacha', bridgeOfNoCore());

    render(<App />);

    expect(
      screen.getByRole('heading', { level: 1, name: 'Reemplazar el cliente de la organización' }),
    ).toBeVisible();
    expect(screen.queryByRole('navigation', { name: 'Navegación principal' })).toBeNull();
    expect(document.title).toBe('Reemplazar el cliente · PACHA');
  });

  it('opens the start screen when the coordinator leaves the card that replaces the client', async () => {
    vi.stubGlobal('pacha', bridgeOfNoCore());
    window.location.hash = '#/reemplazar-cliente';
    render(<App />);

    await userEvent.setup().click(screen.getByRole('button', { name: 'Volver' }));

    expect(window.location.hash).toBe('');
  });
});
