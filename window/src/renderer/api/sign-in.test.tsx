import { act, render, screen } from '@testing-library/react';
import fc from 'fast-check';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { useCurrentPerson } from './current-person.tsx';
import { FakeLocalApi } from './fake-local-api.ts';
import { RefusalReason } from '../../shared/bridge.ts';
import { CallOutcome, type OperationResult } from './local-api.ts';
import {
  RETRY_AFTER_MS,
  SignInKind,
  type SignInState,
  SignInProvider,
  readSignedIn,
  stateAfterRead,
  useRefreshSignIn,
  useSignedInPerson,
  useSignInState,
} from './sign-in.tsx';
import { DeferredSignIn, done, MARIO, NORA, SIGNED_IN_PATH } from './sign-in-fixtures.ts';

const LOADING: SignInState = { kind: SignInKind.Loading };
const NO_PERSON: SignInState = { kind: SignInKind.NoPerson };
const UNAVAILABLE: SignInState = { kind: SignInKind.Unavailable };
const NORA_KNOWN = readSignedIn(done(NORA));

describe('readSignedIn', () => {
  it('reads a person with her organisation, name, roles and computer', () => {
    expect(readSignedIn(done(NORA))).toEqual({
      kind: SignInKind.Known,
      person: {
        person: NORA.person,
        organisation: NORA.organisation,
        organisationName: 'Grupo Bosque Nublado',
        displayName: 'Nora Salcedo',
        roles: ['coordinator', 'expert'],
        thisComputer: 'b3c1f0a7d94e2685',
      },
    });
  });

  it('reads no person before a founding or a sign-up', () => {
    expect(readSignedIn(done(null))).toEqual(NO_PERSON);
  });

  const FAILURES: readonly (readonly [string, OperationResult<typeof SIGNED_IN_PATH>])[] = [
    ['no core answers', { outcome: CallOutcome.CoreUnavailable }],
    [
      'the main process sends nothing',
      { outcome: CallOutcome.NotSent, reason: RefusalReason.UnknownPage },
    ],
    [
      'the core refuses',
      { outcome: CallOutcome.Refused, refusal: { status: 500, body: { exception: 'CoreFault' } } },
    ],
  ];

  it.each(FAILURES)('reads a core that does not answer when %s', (_case, result) => {
    expect(readSignedIn(result)).toEqual(UNAVAILABLE);
  });

  it('refuses an answer whose person is no canonical identifier, a fault of the core', () => {
    expect(() => readSignedIn(done({ ...NORA, person: 'nora' }))).toThrow(
      /no person's identifier/u,
    );
  });
});

describe('stateAfterRead', () => {
  const states = fc.constantFrom(
    LOADING,
    NO_PERSON,
    UNAVAILABLE,
    NORA_KNOWN,
    readSignedIn(done(MARIO)),
  );

  it('takes every reading except a failed one after the person is known', () => {
    fc.assert(
      fc.property(states, states, (current, read) => {
        const kept = current.kind === SignInKind.Known && read.kind === SignInKind.Unavailable;

        expect(stateAfterRead(current, read)).toBe(kept ? current : read);
      }),
    );
  });
});

function Reader(): ReactNode {
  const state = useSignInState();
  const person = useSignedInPerson();
  const current = useCurrentPerson();
  const refresh = useRefreshSignIn();
  return (
    <>
      <p>{`estado: ${state.kind}`}</p>
      <p>{`persona: ${person?.displayName ?? 'nadie'}`}</p>
      <p>{`identificador: ${current ?? 'ninguno'}`}</p>
      <p>{`roles: ${person?.roles.join(',') ?? 'ninguno'}`}</p>
      <button type="button" onClick={refresh}>
        Leer otra vez
      </button>
    </>
  );
}

function arrange(api: DeferredSignIn | FakeLocalApi): void {
  render(
    <SignInProvider api={api}>
      <Reader />
    </SignInProvider>,
  );
}

async function settle(): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
}

describe('SignInProvider', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('asks the core for the person at the start, with no person in the input', async () => {
    const api = new DeferredSignIn();

    arrange(api);

    expect(screen.getByText('estado: loading')).toBeVisible();
    expect(api.asked).toEqual([{}]);
    api.answer(done(NORA));
    await settle();
    expect(api.asked).toHaveLength(1);
  });

  it('gives the person to every screen, her whole result and her identifier', async () => {
    const api = new FakeLocalApi().answer(SIGNED_IN_PATH, done(NORA));

    arrange(api);
    await settle();

    expect(screen.getByText('estado: known')).toBeVisible();
    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
    expect(screen.getByText(`identificador: ${NORA.person}`)).toBeVisible();
    expect(screen.getByText('roles: coordinator,expert')).toBeVisible();
  });

  it('gives no person before a founding, and keeps asking nothing more', async () => {
    const api = new FakeLocalApi().answer(SIGNED_IN_PATH, done(null));

    arrange(api);
    await settle();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10 * RETRY_AFTER_MS);
    });

    expect(screen.getByText('estado: no-person')).toBeVisible();
    expect(screen.getByText('identificador: ninguno')).toBeVisible();
    expect(api.calls).toHaveLength(1);
  });

  it('says that the core does not answer and asks again by itself until it does', async () => {
    const api = new DeferredSignIn();

    arrange(api);
    api.answer({ outcome: CallOutcome.CoreUnavailable });
    await settle();
    expect(screen.getByText('estado: unavailable')).toBeVisible();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(RETRY_AFTER_MS - 1);
    });
    expect(api.asked).toHaveLength(1);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(api.asked).toHaveLength(2);
    // The second try fails too, and the provider tries a third time after the same wait.
    api.answer({ outcome: CallOutcome.CoreUnavailable });
    await settle();
    expect(screen.getByText('estado: unavailable')).toBeVisible();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(RETRY_AFTER_MS);
    });
    expect(api.asked).toHaveLength(3);
    api.answer(done(NORA));
    await settle();

    expect(screen.getByText('estado: known')).toBeVisible();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10 * RETRY_AFTER_MS);
    });
    expect(api.asked).toHaveLength(3);
  });

  it('reads the person from a retry that the core answers after more than the wait', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer({ outcome: CallOutcome.CoreUnavailable });
    await settle();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(RETRY_AFTER_MS);
    });
    expect(api.asked).toHaveLength(2);

    // The core is slow: the retry runs for three waits, and no timer cancels it or asks again.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3 * RETRY_AFTER_MS);
    });
    expect(api.asked).toHaveLength(2);
    expect(api.waiting).toBe(1);
    api.answer(done(NORA));
    await settle();

    expect(screen.getByText('estado: known')).toBeVisible();
    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
    expect(api.asked).toHaveLength(2);
  });

  it('waits again from the moment a slow retry fails, not from the moment it started', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer({ outcome: CallOutcome.CoreUnavailable });
    await settle();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(RETRY_AFTER_MS);
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3 * RETRY_AFTER_MS);
    });
    api.answer({ outcome: CallOutcome.CoreUnavailable });
    await settle();
    expect(api.asked).toHaveLength(2);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(RETRY_AFTER_MS - 1);
    });
    expect(api.asked).toHaveLength(2);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(api.asked).toHaveLength(3);
  });

  it('reads the person again on request and shows the wait while no person is known', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer(done(null));
    await settle();
    expect(screen.getByText('estado: no-person')).toBeVisible();

    act(() => {
      screen.getByRole('button', { name: 'Leer otra vez' }).click();
    });

    expect(screen.getByText('estado: loading')).toBeVisible();
    expect(api.asked).toHaveLength(2);
    api.answer(done(NORA));
    await settle();
    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
  });

  it('keeps the person while a reading on request is under way, and takes the new person', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer(done(NORA));
    await settle();

    act(() => {
      screen.getByRole('button', { name: 'Leer otra vez' }).click();
    });

    expect(screen.getByText('estado: known')).toBeVisible();
    api.answer(done(MARIO));
    await settle();
    expect(screen.getByText('persona: Mario Cevallos')).toBeVisible();
    expect(screen.getByText('roles: annotator')).toBeVisible();
  });

  it('keeps the person when a later reading finds no core, and asks nothing more by itself', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer(done(NORA));
    await settle();

    act(() => {
      screen.getByRole('button', { name: 'Leer otra vez' }).click();
    });
    api.answer({ outcome: CallOutcome.CoreUnavailable });
    await settle();

    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10 * RETRY_AFTER_MS);
    });
    // The person is known, so no timer asks again by itself.
    expect(api.asked).toHaveLength(2);
  });

  it('drops the answer of a reading that a newer one replaced', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    act(() => {
      screen.getByRole('button', { name: 'Leer otra vez' }).click();
    });
    expect(api.asked).toHaveLength(2);

    // The newer reading answers first; the older one arrives late with another person.
    api.answer(done(NORA), 1);
    await settle();
    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
    api.answer(done(MARIO), 0);
    await settle();

    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
  });

  it('stops asking when the window closes', async () => {
    const api = new DeferredSignIn();
    const { unmount } = render(
      <SignInProvider api={api}>
        <Reader />
      </SignInProvider>,
    );
    api.answer({ outcome: CallOutcome.CoreUnavailable });
    await settle();

    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10 * RETRY_AFTER_MS);
    });

    expect(api.asked).toHaveLength(1);
  });
});
