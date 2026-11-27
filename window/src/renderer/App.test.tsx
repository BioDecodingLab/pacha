import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { PachaBridge } from '../shared/bridge.ts';
import { App } from './App.tsx';

// The preload script hands the real window its bridge; here a double stands in for a core that
// has not started, since the top bar's bell listens to the core's messages from its first draw.
function bridgeOfNoCore(): PachaBridge {
  return {
    request: () => Promise.resolve({ outcome: 'core-unavailable' }),
    onCoreMessage: () => () => undefined,
    keepAwake: vi.fn<PachaBridge['keepAwake']>(),
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('App', () => {
  it('draws the full sidebar in a window of 1600 px and opens the first screen', () => {
    vi.stubGlobal('innerWidth', 1600);
    vi.stubGlobal('pacha', bridgeOfNoCore());

    render(<App />);

    // The full sidebar carries the 168 px lockup, and the rail the 44 px mark.
    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' });
    expect(within(navigation).getByRole('img', { name: 'PACHA' })).toHaveAttribute('width', '168');
    // The route table lists the surveys screen first, as the Figma's sidebar does, so it opens.
    // No operation names this computer's person yet, so the screen asks the person to sign in.
    expect(
      within(screen.getByRole('main')).getByRole('heading', {
        level: 1,
        name: 'Campañas y despliegues',
      }),
    ).toBeVisible();
    expect(screen.getByText('Entra con tu cuenta para ver las campañas.')).toBeVisible();
    expect(document.title).toBe('Campañas y despliegues · PACHA');
    // Every top bar shows the bell, and without a person it hides the pill of the background work.
    expect(screen.getByRole('link', { name: 'Avisos' })).toBeVisible();
    expect(
      screen.queryByRole('button', { name: /Lo que PACHA está haciendo/u }),
    ).not.toBeInTheDocument();
  });
});

describe('App at the founding address', () => {
  afterEach(() => {
    window.location.hash = '';
  });

  it('draws the founding screens outside the frame and names the window after them', () => {
    window.location.hash = '#/fundar';

    render(<App />);

    expect(screen.getByRole('heading', { level: 1, name: 'Empieza con PACHA' })).toBeVisible();
    expect(screen.queryByRole('navigation', { name: 'Navegación principal' })).toBeNull();
    // The founding screens draw no top bar, so neither the bell nor the work pill shows.
    expect(screen.queryByRole('link', { name: 'Avisos' })).toBeNull();
    expect(document.title).toBe('Fundar la organización · PACHA');
  });
});

describe('App at the address that replaces the client', () => {
  afterEach(() => {
    window.location.hash = '';
  });

  it('draws the card that replaces the client outside the frame and names the window after it', () => {
    window.location.hash = '#/reemplazar-cliente';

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
