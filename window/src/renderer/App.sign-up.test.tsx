/** The window's address of the sign-up, and what PACHA asks a member at its start (UC-44). */

import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { FakeLocalApi } from './api/fake-local-api.ts';
import { App } from './App.tsx';
import { done, invitedApi, joinCode, NUBE, PARAMO } from './screens/sign-up/sign-up.fixtures.ts';
import { EveryPart } from './testing/every-part.tsx';

const SIGNED_IN = '/synchronisation/get_signed_in_person';

const SARA = {
  person: 'b7d2b1c4-0000-4000-8000-000000000009',
  organisation: PARAMO.organisation,
  organisation_name: PARAMO.name,
  display_name: 'Sara O.',
  roles: ['annotator' as const],
  this_computer: 'llave-inventada',
};

class SilentResizeObserver {
  observe(): void {
    // jsdom draws no layout, so the observer has no size to report.
  }
  unobserve(): void {
    // Nothing was observed.
  }
  disconnect(): void {
    // Nothing was observed.
  }
}

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
});

afterEach(() => {
  window.location.hash = '';
});

const settle = async (): Promise<void> => {
  await act(async () => {
    await Promise.resolve();
  });
};

const OFFER = { name: 'Otra organización compartió su carpeta contigo' };

// Moves the window to another address and waits until the window heard of it.
const goTo = async (hash: string): Promise<void> => {
  await act(async () => {
    const moved = new Promise((resolve) => {
      window.addEventListener('hashchange', resolve, { once: true });
    });
    window.location.hash = hash;
    await moved;
  });
};

// Comes back to the frame and waits until the core answered the new question about offers.
async function comeBack(api: FakeLocalApi): Promise<void> {
  await goTo('');
  await waitFor(() => {
    const asked = api.calls.filter(
      (call) => call.path === '/synchronisation/list_organisations_offered',
    );
    expect(asked).toHaveLength(2);
  });
  await settle();
}

// The first test walks the whole sign-up inside the window, about 1 s alone. Rule 10 of
// docs/testing.md gives a longer limit to a walk of 0.8 s or more alone, because the node's
// parallel checks can slow it past vitest's default of 5 s. Each test of this file may therefore
// run for up to 20 s, so the file's next walk has the limit too. The waits keep testing-library's
// 1 s, and a walk that hangs still fails (D-1119).
const WALK = { timeout: 20_000 };

describe('the sign-up in the window', WALK, () => {
  it('opens at its address, asks the core again once she signed up and offers to found', async () => {
    window.location.hash = '#/registrarse';
    const api = invitedApi().answer(SIGNED_IN, done(null));
    const user = userEvent.setup();
    const reads = (): number => api.calls.filter((call) => call.path === SIGNED_IN).length;

    render(<App api={api} onHeavyWorkChange={vi.fn()} />, { wrapper: EveryPart });
    await settle();
    const title = document.title;
    api.answer(SIGNED_IN, done(SARA));
    await user.type(screen.getByLabelText('Código para unirse'), joinCode());
    await user.click(screen.getByRole('button', { name: 'Entrar con Google' }));
    await user.click(await screen.findByRole('button', { name: 'Unirme' }));
    await user.type(await screen.findByLabelText('Nombre visible'), 'Sara O.');
    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: 'Entrar a PACHA' }));
    const enter = await screen.findByRole('button', { name: 'Ir al inicio' });
    const readsAfterSignUp = reads();
    await user.click(enter);
    await settle();

    expect(title).toBe('Registrarse · PACHA');
    expect(window.location.hash).toBe('');
    // Once when the window opened, once when the core wrote her record and once at the end.
    expect(readsAfterSignUp).toBe(2);
    expect(reads()).toBe(3);
  });

  it('takes a person without a code to the founding (V3)', async () => {
    window.location.hash = '#/registrarse';
    const api = invitedApi().answer(SIGNED_IN, done(null));
    const user = userEvent.setup();

    render(<App api={api} onHeavyWorkChange={vi.fn()} />, { wrapper: EveryPart });
    await settle();
    await user.click(screen.getByRole('button', { name: 'Entrar con Google' }));
    await user.click(screen.getByRole('button', { name: 'Fundar una organización' }));

    expect(window.location.hash).toBe('#/fundar');
  });

  it('offers a known member another organisation in place of the frame (V6)', async () => {
    const api = invitedApi()
      .answer(SIGNED_IN, done(SARA))
      .answer('/synchronisation/get_display_name_conflict', done(null))
      .answer('/synchronisation/list_organisations_offered', done([NUBE]));

    render(<App api={api} onHeavyWorkChange={vi.fn()} />, { wrapper: EveryPart });

    expect(
      await screen.findByRole('heading', {
        name: 'Otra organización compartió su carpeta contigo',
      }),
    ).toBeVisible();
  });

  it('takes a member who finds no folder for the offered organisation to the founding', async () => {
    const api = invitedApi()
      .answer(SIGNED_IN, done(SARA))
      .answer('/synchronisation/get_display_name_conflict', done(null))
      .answer('/synchronisation/list_organisations_offered', done([NUBE]))
      .answer('/synchronisation/list_organisations_found', done([]))
      .answer('/synchronisation/list_folders_failing_check', done([]))
      .answer('/synchronisation/list_folders_with_founding_record', done([]));
    const user = userEvent.setup();

    render(<App api={api} onHeavyWorkChange={vi.fn()} />, { wrapper: EveryPart });
    await user.type(await screen.findByLabelText('Código para unirse'), joinCode());
    await user.click(screen.getByRole('button', { name: 'Unirme' }));
    await user.click(await screen.findByRole('button', { name: 'Fundar una organización' }));
    await waitFor(() => {
      expect(document.title).toBe('Fundar la organización · PACHA');
    });
    expect(window.location.hash).toBe('#/fundar');
    await comeBack(api);

    expect(screen.queryByRole('heading', OFFER)).not.toBeInTheDocument();
  });

  it('offers another organisation once at each start, also after another screen (V6)', async () => {
    const api = invitedApi()
      .answer(SIGNED_IN, done(SARA))
      .answer('/synchronisation/get_display_name_conflict', done(null))
      .answer('/synchronisation/list_organisations_offered', done([NUBE]));
    const user = userEvent.setup();
    render(<App api={api} onHeavyWorkChange={vi.fn()} />, { wrapper: EveryPart });
    await user.click(await screen.findByRole('button', { name: 'No unirme' }));
    await goTo('#/reemplazar-cliente');
    await comeBack(api);

    expect(screen.queryByRole('heading', OFFER)).not.toBeInTheDocument();
  });

  it('asks the core who she is again once she changed her name (E13)', async () => {
    const api = invitedApi()
      .answer(SIGNED_IN, done(SARA))
      .answer('/synchronisation/get_display_name_conflict', done('Sara O.'))
      .answer('/synchronisation/list_organisations_offered', done([]))
      .answer('/synchronisation/change_display_name', done(undefined));
    const user = userEvent.setup();
    const reads = (): number => api.calls.filter((call) => call.path === SIGNED_IN).length;

    render(<App api={api} onHeavyWorkChange={vi.fn()} />, { wrapper: EveryPart });
    await user.type(await screen.findByLabelText('Nombre visible'), 'Sara M.');
    const before = reads();
    await user.click(screen.getByRole('button', { name: 'Guardar' }));
    await settle();

    expect(reads()).toBe(before + 1);
  });
});
