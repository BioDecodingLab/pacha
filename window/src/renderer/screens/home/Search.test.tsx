/**
 * Finding by name from any screen with Ctrl K (UC-51 V3), in the whole window.
 */

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import { App } from '../../App.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { done, SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import { homeCore, MARIO, NORA, NOW, WAITING } from './fixtures.ts';
import { EveryPart } from '../../testing/every-part.tsx';

const MATCHES = '/desktop_shell/list_matches';

afterEach(() => {
  window.location.hash = '';
  vi.useRealTimers();
});

// jsdom draws no layout and lacks scrollIntoView, which the search calls; a story checks in a
// browser that the list follows the active row.
// The screen of the cards, which one action opens, also watches sizes, which jsdom lacks.
beforeAll(() => {
  Element.prototype.scrollIntoView = () => undefined;
  globalThis.ResizeObserver = class {
    observe = vi.fn();
    unobserve = vi.fn();
    disconnect = vi.fn();
  };
});

function searchCore(person: typeof NORA): FakeLocalApi {
  return homeCore(person).answer(MATCHES, {
    outcome: CallOutcome.Done,
    answer: [
      { kind: 'Camera', name: 'EST04 · cámara', item: 'c1' },
      { kind: 'Sequence', name: 'EST09_R1-0412', item: 's1' },
    ],
  });
}

async function openSearch(api: FakeLocalApi): Promise<UserEvent> {
  vi.useFakeTimers({ toFake: ['Date'], now: NOW });
  const user = userEvent.setup();
  render(<App api={api} onHeavyWorkChange={() => undefined} />, { wrapper: EveryPart });
  await screen.findByRole('button', { name: /Buscar en PACHA/u });
  await user.keyboard('{Control>}k{/Control}');
  await screen.findByRole('combobox', { name: 'Buscar en PACHA' });
  return user;
}

const active = (): string =>
  document.getElementById(screen.getByRole('combobox').getAttribute('aria-activedescendant') ?? '')
    ?.textContent ?? '';

describe('the search', () => {
  it('lists what matches among what the core lets the person find, and opens the pick with Enter', async () => {
    const api = searchCore(NORA);
    const user = await openSearch(api);

    expect(screen.getByText('3 resultados')).toBeVisible();
    await user.keyboard('  EST  ');
    expect(await screen.findByRole('option', { name: /EST04 · cámara/u })).toBeVisible();
    expect(screen.getByText('2 resultados')).toBeVisible();
    expect(api.calls.findLast((call) => call.path === MATCHES)?.input).toEqual({
      member: NORA.person,
      name_part: 'EST',
    });
    // Actions of a coordinator come first, and Intro after a name opens its first match.
    expect(active()).toContain('EST04 · cámara');
    await user.keyboard('{Enter}');

    expect(window.location.hash).toBe('#/camaras');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('opens the row that a person clicks', async () => {
    const user = await openSearch(searchCore(NORA));
    await user.keyboard('EST');

    await user.click(await screen.findByRole('option', { name: /EST04 · cámara/u }));

    expect(window.location.hash).toBe('#/camaras');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it.each([
    [/^Partir en lotes/u, '#/lotes'],
    [/^Importar una tarjeta/u, '#/tarjetas'],
    [/^Tomar un lote/u, '#/anotar'],
    [/^Ajustes/u, '#/regla'],
  ])('leads the action or place %s to %s', async (name, hash) => {
    const user = await openSearch(searchCore({ ...NORA, roles: ['coordinator', 'annotator'] }));

    await user.click(screen.getByRole('option', { name }));

    expect(window.location.hash).toBe(hash);
  });

  it('keeps the search open on a match with no screen yet', async () => {
    const user = await openSearch(searchCore(NORA));

    await user.keyboard('Est');
    await screen.findByRole('option', { name: /EST09_R1-0412.*Todavía sin pantalla/u });
    await user.keyboard('{ArrowDown}');
    expect(active()).toContain('EST09_R1-0412');
    await user.keyboard('{Enter}');

    expect(screen.getByRole('dialog')).toBeVisible();
    expect(window.location.hash).toBe('');
  });

  it('offers an annotator only their actions and asks nothing before they type', async () => {
    const api = searchCore(MARIO);

    await openSearch(api);

    const list = within(screen.getByRole('listbox'));
    expect(list.getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Tomar un loteAnotar',
    ]);
    // Before a name the first row is active, so Intro opens it.
    expect(active()).toBe('Tomar un loteAnotar');
    expect(api.calls.filter((call) => call.path === MATCHES)).toEqual([]);
  });

  it('asks no match for a member without a role (V5)', async () => {
    const api = searchCore(WAITING);
    const user = await openSearch(api);

    await user.keyboard('EST');

    expect(await screen.findByText('Nada de lo que puedes ver coincide.')).toBeVisible();
    expect(screen.getByText('0 resultados')).toBeVisible();
    expect(api.calls.filter((call) => call.path === MATCHES)).toEqual([]);
  });

  it('says that PACHA cannot search yet, and Intro then opens nothing', async () => {
    const api = homeCore(NORA).answer(MATCHES, {
      outcome: CallOutcome.Refused,
      refusal: { status: 501, body: { exception: 'OperationNotBuilt' } },
    });
    const user = await openSearch(api);

    await user.keyboard('EST');

    expect(await screen.findByText('PACHA todavía no puede buscar por nombre.')).toBeVisible();
    expect(screen.getByRole('combobox')).not.toHaveAttribute('aria-activedescendant');
    await user.keyboard('{Enter}');
    expect(screen.getByRole('dialog')).toBeVisible();
    expect(window.location.hash).toBe('');
  });

  it('moves back with Shift Tab and the up arrow', async () => {
    const user = await openSearch(searchCore(NORA));

    // With the matches the search holds three groups, so back and forth differ.
    await user.keyboard('E');
    await screen.findByRole('option', { name: /EST09_R1-0412/u });
    expect(active()).toContain('EST04');
    await user.keyboard('{Shift>}{Tab}{/Shift}');
    expect(active()).toContain('Partir en lotes');
    await user.keyboard('{Shift>}{Tab}{/Shift}');
    expect(active()).toContain('Ajustes');
    await user.keyboard('{ArrowUp}');
    expect(active()).toContain('EST09_R1-0412');
    await user.keyboard('{ArrowDown}');
    expect(active()).toContain('Ajustes');
    // A new text starts again at the first match.
    await user.keyboard('S');
    await screen.findByRole('option', { name: /EST09_R1-0412/u });
    expect(active()).toContain('EST04');
  });

  it('never shows the answer to a shorter text under a longer one', async () => {
    const api = searchCore(NORA);
    const answered = api.call.bind(api);
    // The answer to «ES» stays on its way, as a slow read does.
    vi.spyOn(api, 'call').mockImplementation((path, input) =>
      path === MATCHES && (input as { name_part: string }).name_part === 'ES'
        ? new Promise(() => undefined)
        : answered(path, input),
    );
    const user = await openSearch(api);

    await user.keyboard('E');
    await screen.findByRole('option', { name: /EST09_R1-0412/u });
    await user.keyboard('S');

    expect(screen.queryByRole('option', { name: /EST09_R1-0412/u })).not.toBeInTheDocument();
    expect(screen.getByText('Buscando…')).toBeVisible();
    // No count while the answer is on its way.
    expect(screen.queryByText(/resultados?$/u)).not.toBeInTheDocument();
  });

  it('gives no search to a computer with no person', async () => {
    const api = searchCore(NORA).answer(SIGNED_IN_PATH, done(null));
    const user = userEvent.setup();
    render(<App api={api} onHeavyWorkChange={() => undefined} />, { wrapper: EveryPart });
    await screen.findByRole('heading', { level: 1, name: 'Falta saber quién eres' });

    await user.keyboard('{Control>}k{/Control}');

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Buscar en PACHA/u })).not.toBeInTheDocument();
  });

  it('closes with Escape and gives the focus back', async () => {
    const api = searchCore(NORA);
    const user = userEvent.setup();
    render(<App api={api} onHeavyWorkChange={() => undefined} />, { wrapper: EveryPart });
    const opener = await screen.findByRole('button', { name: /Buscar en PACHA/u });
    await user.click(opener);
    await screen.findByRole('dialog');

    await user.keyboard('{Escape}');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
    await waitFor(() => {
      expect(opener).toHaveFocus();
    });
  });
});
