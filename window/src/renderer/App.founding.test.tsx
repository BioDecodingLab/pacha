import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from './App.tsx';
import { useCurrentPerson } from './api/current-person.tsx';
import { FakeLocalApi } from './api/fake-local-api.ts';
import { DeferredSignIn, done, NORA } from './api/sign-in-fixtures.ts';

// The founding walks seven cards, which FoundOrganisation.test.tsx covers. This file checks only
// what the application does when the organisation exists and when the founding ends, so a
// stand-in gives each as one button and shows the person whom the window names.
vi.mock('./screens/founding/FoundOrganisation.tsx', () => ({
  FoundOrganisation: ({
    onDone,
    onFounded,
  }: {
    readonly onDone: () => void;
    readonly onFounded: () => void;
  }) => (
    <>
      <p>{useCurrentPerson() === undefined ? 'Nadie' : 'Una persona'}</p>
      <button type="button" onClick={onFounded}>
        Escribir la organización
      </button>
      <button type="button" onClick={onDone}>
        Terminar la fundación
      </button>
    </>
  ),
}));

// Lets the answer that a test gave reach the provider and the screen redraw.
async function settle(): Promise<void> {
  await act(async () => {
    await Promise.resolve();
  });
}

describe('App while the founder founds', () => {
  beforeEach(() => {
    window.location.hash = '#/fundar';
  });

  afterEach(() => {
    window.location.hash = '';
  });

  it('reads who uses PACHA as soon as the organisation exists, and stays on the founding', async () => {
    const api = new DeferredSignIn(new FakeLocalApi());
    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    api.answer(done(null));
    await settle();
    expect(screen.getByText('Nadie')).toBeVisible();

    await userEvent
      .setup({ delay: null })
      .click(screen.getByRole('button', { name: 'Escribir la organización' }));

    expect(api.asked).toHaveLength(2);
    expect(window.location.hash).toBe('#/fundar');
    api.answer(done(NORA));
    await settle();
    expect(screen.getByText('Una persona')).toBeVisible();
  });
});

describe('App when the founding ends', () => {
  beforeEach(() => {
    window.location.hash = '#/fundar';
  });

  afterEach(() => {
    window.location.hash = '';
  });

  it('reads who uses PACHA again, opens the start screen and shows the new person', async () => {
    const api = new DeferredSignIn(new FakeLocalApi());
    render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    // Before the founding, the core knows nobody.
    api.answer(done(null));
    await settle();
    expect(api.asked).toHaveLength(1);

    await userEvent
      .setup({ delay: null })
      .click(screen.getByRole('button', { name: 'Terminar la fundación' }));

    expect(window.location.hash).toBe('');
    expect(api.asked).toHaveLength(2);
    // The frame waits for the answer, where the start screen would say that nobody is known.
    expect(
      screen.getByRole('heading', { level: 1, name: 'Buscando quién usa PACHA' }),
    ).toBeVisible();
    api.answer(done(NORA));
    await settle();
    expect(screen.queryByText('Buscando quién usa PACHA')).not.toBeInTheDocument();
    expect(screen.queryByText('Falta saber quién eres')).not.toBeInTheDocument();
  });
});
