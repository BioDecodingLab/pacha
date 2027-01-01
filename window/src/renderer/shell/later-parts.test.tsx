/**
 * The parts that a later version brings: the window draws no control for them, and no version
 * ships while its table still hides what that version promised (D-1114).
 */

import { render, screen, waitFor } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import packageJson from '../../../package.json' with { type: 'json' };
import { App } from '../App.tsx';
import { homeCore, NORA, NOW } from '../screens/home/fixtures.ts';
import { tabStops } from '../testing/tab-stops.ts';
import { LATER_PARTS } from './later-parts.ts';

afterEach(() => {
  window.location.hash = '';
  vi.useRealTimers();
});

// The three numbers of a version as one number, which orders versions of up to three digits each.
function ordinalOf(version: string): number {
  return version.split('.').reduce((total, part) => total * 1000 + Number(part), 0);
}

// The coordinator at home, once the checks of the start let the search appear.
async function openHome(): Promise<UserEvent> {
  vi.useFakeTimers({ toFake: ['Date'], now: NOW });
  const user = userEvent.setup();
  render(<App api={homeCore(NORA)} onHeavyWorkChange={() => undefined} />);
  await screen.findByRole('button', { name: /Ver la sincronización$/u });
  return user;
}

describe('the table of later parts', () => {
  it.each(LATER_PARTS)('names a version after the window’s for $part', ({ version, issues }) => {
    expect(ordinalOf(packageJson.version)).toBeLessThan(ordinalOf(version));
    expect(issues.length).toBeGreaterThan(0);
  });
});

describe('a window that holds the later parts back', () => {
  it('has no search box, no keyboard stop for one, and opens nothing with Ctrl K', async () => {
    const user = await openHome();

    await user.keyboard('{Control>}k{/Control}');

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.queryByRole('button', { name: /Buscar en PACHA/u })).toBeNull();
    const stops = await tabStops(user);
    expect(stops).toContain('Inicio');
    expect(stops.filter((name) => name.includes('Buscar en PACHA'))).toEqual([]);
  });

  it('has no entry for the dataset versions, and no keyboard stop for one', async () => {
    const user = await openHome();

    expect(screen.queryByRole('button', { name: 'Conjuntos de datos' })).toBeNull();
    const stops = await tabStops(user);
    expect(stops).toContain('Exportar');
    expect(stops).not.toContain('Conjuntos de datos');
  });

  it('opens the home at the address of the dataset versions', async () => {
    window.location.hash = '#/conjuntos';

    await openHome();

    await waitFor(() => {
      expect(document.title).toBe('Inicio · PACHA');
    });
    expect(screen.queryByRole('heading', { name: 'Conjuntos de datos' })).toBeNull();
  });
});
