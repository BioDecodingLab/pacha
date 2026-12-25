/** What PACHA does when it opens, seen in the whole window with a fake core (UC-50 V3.1). */

import { act, cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { App } from '../App.tsx';
import type { FakeLocalApi } from '../api/fake-local-api.ts';
import { CallOutcome, type OperationPath } from '../api/local-api.ts';
import { RETRY_AFTER_MS } from '../api/sign-in.tsx';
import { done, NORA, openedCore, SIGNED_IN_PATH } from '../api/sign-in-fixtures.ts';
import type { DiskLockAdvice } from './opening-checks.ts';

const ADVICE = '/synchronisation/get_disk_lock_advice';
const RECOVER = '/desktop_shell/recover_background_work';
const WARNING = 'El disco de esta computadora no está bloqueado. Para bloquearlo, activa';

class SilentResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}

// A founded computer whose disk is locked and whose core runs the recovery.
function coreOfNora(): FakeLocalApi {
  return openedCore()
    .answer(SIGNED_IN_PATH, done(NORA))
    .answer('/desktop_shell/list_background_tasks', { outcome: CallOutcome.Done, answer: [] });
}

const refused = {
  outcome: CallOutcome.Refused,
  refusal: { status: 500, body: { exception: 'CoreFault' } },
} as const;

const paths = (api: FakeLocalApi): OperationPath[] => api.calls.map((call) => call.path);

const settle = async (ms = 0): Promise<void> => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
};

const open = async (api: FakeLocalApi): Promise<void> => {
  render(<App api={api} onHeavyWorkChange={vi.fn()} />);
  await settle();
};

// Records each call at once and holds its answer until the returned function is called.
function holdBack(api: FakeLocalApi, path: OperationPath): () => void {
  let release = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  const call = api.call.bind(api);
  vi.spyOn(api, 'call').mockImplementation(async (asked, input) => {
    const result = await call(asked, input);
    if (asked === path) {
      await gate;
    }
    return result;
  });
  return release;
}

const asked = (api: FakeLocalApi, path: OperationPath): number =>
  paths(api).filter((made) => made === path).length;

const goTo = async (hash: string): Promise<void> => {
  await act(async () => {
    window.location.hash = hash;
    await vi.advanceTimersByTimeAsync(0);
  });
  await settle();
};

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.stubGlobal('ResizeObserver', SilentResizeObserver);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.location.hash = '';
});

describe('the opening of PACHA', () => {
  it('checks the disk and then recovers the work, and holds every screen until both ended', async () => {
    const api = coreOfNora();
    const release = holdBack(api, RECOVER);

    await open(api);
    const whileRecovering = paths(api);
    const held = screen.getByRole('heading', { level: 1, name: 'PACHA revisa esta computadora' });
    const search = screen.queryByRole('button', { name: /Buscar en PACHA/u });
    expect(held).toBeVisible();
    release();
    await settle();

    expect(whileRecovering).toEqual([SIGNED_IN_PATH, ADVICE, RECOVER]);
    expect(api.calls.slice(1, 3).map((made) => made.input)).toEqual([
      { this_computer: NORA.this_computer },
      { member: NORA.person },
    ]);
    expect(search).toBeNull();
    expect(paths(api)).toContain('/desktop_shell/list_background_tasks');
    expect(screen.queryByText('PACHA revisa esta computadora')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each<[DiskLockAdvice, string]>([
    ['BitLocker', 'BitLocker'],
    ['DeviceEncryption', '«Cifrado de dispositivo»'],
    ['FileVault', 'FileVault'],
    ['Luks', 'LUKS'],
  ])('warns of an unlocked disk and names %s as the lock to turn on', async (advice, lock) => {
    const api = coreOfNora().answer(ADVICE, { outcome: CallOutcome.Done, answer: advice });

    await open(api);

    expect(screen.getByRole('alert')).toHaveTextContent(`${WARNING} ${lock}.`);
  });

  it('warns of an unlocked disk before the recovery ends, also once the core gives it no answer', async () => {
    const api = coreOfNora()
      .answer(ADVICE, { outcome: CallOutcome.Done, answer: 'BitLocker' })
      .answer(RECOVER, { outcome: CallOutcome.CoreUnavailable });
    const release = holdBack(api, RECOVER);

    await open(api);
    // A recovery that still runs is not asked again, however long it takes.
    await settle(3 * RETRY_AFTER_MS);
    const whileRecovering = screen.getByRole('alert').textContent;
    const recoveries = asked(api, RECOVER);
    expect(
      screen.getByRole('heading', { level: 1, name: 'PACHA revisa esta computadora' }),
    ).toBeVisible();
    release();
    await settle();

    expect(whileRecovering).toContain(`${WARNING} BitLocker.`);
    expect(recoveries).toBe(1);
    expect(
      screen.getByRole('heading', { level: 1, name: 'PACHA todavía no responde' }),
    ).toBeVisible();
    expect(screen.getByRole('alert')).toHaveTextContent(`${WARNING} BitLocker.`);
  });

  it('shows a failed recovery also after she closed the warning of the disk', async () => {
    const api = coreOfNora()
      .answer(ADVICE, { outcome: CallOutcome.Done, answer: 'Luks' })
      .answer(RECOVER, refused);
    const release = holdBack(api, RECOVER);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTimeAsync });
    await open(api);

    await user.click(screen.getByRole('button', { name: 'Entendido' }));
    const afterClosing = screen.queryByRole('alert');
    release();
    await settle();

    expect(afterClosing).toBeNull();
    expect(screen.getByRole('alert')).toHaveTextContent(
      'PACHA no pudo recuperar el trabajo que quedó en curso.',
    );
    expect(screen.getByRole('alert')).not.toHaveTextContent(WARNING);
    // What she closed stays closed once she closes the later line too.
    await user.click(screen.getByRole('button', { name: 'Entendido' }));
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('says that it could not read the disk when the core refuses the question', async () => {
    const api = coreOfNora().answer(ADVICE, refused);

    await open(api);

    expect(screen.getByRole('alert')).toHaveTextContent('PACHA no pudo revisar el disco.');
    expect(paths(api)).toContain(RECOVER);
  });

  it('says that it could not recover the work, and opens the screens all the same', async () => {
    const api = coreOfNora().answer(RECOVER, refused);

    await open(api);

    expect(screen.getByRole('alert')).toHaveTextContent(
      'PACHA no pudo recuperar el trabajo que quedó en curso.',
    );
    expect(screen.queryByText('PACHA revisa esta computadora')).toBeNull();
  });

  it.each([
    [ADVICE, 3, 1],
    [RECOVER, 1, 3],
  ] as const)(
    'holds the screens while %s has no answer and asks again every two seconds',
    async (path, diskQuestions, recoveries) => {
      // Time moves only when the test says, so the wait can be measured to the millisecond.
      vi.useFakeTimers();
      const api = coreOfNora().answer(path, { outcome: CallOutcome.CoreUnavailable });

      await open(api);
      expect(
        screen.getByRole('heading', { level: 1, name: 'PACHA todavía no responde' }),
      ).toBeVisible();
      await settle(RETRY_AFTER_MS - 1);
      const beforeTheWaitEnds = asked(api, path);
      await settle(1);
      const afterTheWait = asked(api, path);
      openedCore(api);
      await settle(RETRY_AFTER_MS);

      expect([beforeTheWaitEnds, afterTheWait]).toEqual([1, 2]);
      expect(screen.queryByText('PACHA todavía no responde')).toBeNull();
      expect(screen.queryByRole('alert')).toBeNull();
      // Once answered, PACHA asks no more, and it asks nothing again that the core answered.
      await settle(3 * RETRY_AFTER_MS);
      expect([asked(api, ADVICE), asked(api, RECOVER)]).toEqual([diskQuestions, recoveries]);
    },
  );

  it('closes the warning, gives the focus to the screen, and checks once for the opening', async () => {
    const api = coreOfNora().answer(ADVICE, { outcome: CallOutcome.Done, answer: 'Luks' });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTimeAsync });
    await open(api);

    await user.click(screen.getByRole('button', { name: 'Entendido' }));
    const focused = document.activeElement;
    const main = screen.getByRole('main');
    // The card that replaces the client stands outside the frame, so she leaves it and returns.
    await goTo('#/reemplazar-cliente');
    await goTo('#/tarjetas');

    expect(focused).toBe(main);
    expect(screen.queryByRole('alert')).toBeNull();
    expect([asked(api, ADVICE), asked(api, RECOVER)]).toEqual([1, 1]);
  });

  it('asks for no recovery once the window went away during the check of the disk', async () => {
    const api = coreOfNora();
    const release = holdBack(api, ADVICE);
    const view = render(<App api={api} onHeavyWorkChange={vi.fn()} />);
    await settle();

    view.unmount();
    release();
    await settle();

    expect(paths(api)).toContain(ADVICE);
    expect(paths(api)).not.toContain(RECOVER);
  });

  it.each(['#/fundar', '#/registrarse', '#/reemplazar-cliente'])(
    'waits for the frame before it acts for her, so %s runs no check',
    async (address) => {
      window.location.hash = address;
      const api = coreOfNora();

      await open(api);

      expect(paths(api)).not.toContain(ADVICE);
      expect(paths(api)).not.toContain(RECOVER);
    },
  );
});
