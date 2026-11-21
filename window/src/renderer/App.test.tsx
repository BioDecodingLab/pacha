import { render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { App } from './App.tsx';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('App', () => {
  it('draws the full sidebar in a window of 1600 px and opens the first screen', () => {
    vi.stubGlobal('innerWidth', 1600);

    render(<App />);

    // The full sidebar carries the 168 px lockup, and the rail the 44 px mark.
    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' });
    expect(within(navigation).getByRole('img', { name: 'PACHA' })).toHaveAttribute('width', '168');
    // No operation names this computer's person yet, so the import screen says it cannot act.
    expect(
      within(screen.getByRole('main')).getByRole('heading', {
        level: 1,
        name: 'Tarjetas y medios',
      }),
    ).toBeVisible();
    expect(screen.getByRole('heading', { name: 'Falta saber quién eres' })).toBeVisible();
    expect(document.title).toBe('Tarjetas y medios · PACHA');
  });
});
