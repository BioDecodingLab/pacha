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
import { ShellList } from '../../shared/api/shell-lists.ts';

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

  it('keeps the known object for an equal reading, whatever the order of the roles', () => {
    const again = readSignedIn(done({ ...NORA, roles: ['expert', 'coordinator'] }));

    expect(stateAfterRead(NORA_KNOWN, again)).toBe(NORA_KNOWN);
  });

  it.each([
    ['person', { person: MARIO.person }],
    ['organisation', { organisation: MARIO.person }],
    ['name of the organisation', { organisation_name: 'Grupo Río Claro' }],
    ['name', { display_name: 'Nora S. Salcedo' }],
    ['role taken away', { roles: ['coordinator' as const] }],
    ['role swapped for another', { roles: ['coordinator' as const, 'annotator' as const] }],
    ['role added', { roles: ['coordinator' as const, 'expert' as const, 'annotator' as const] }],
    ['computer', { this_computer: MARIO.this_computer }],
  ])('takes a reading that differs in the %s', (_field, change) => {
    const read = readSignedIn(done({ ...NORA, ...change }));

    expect(stateAfterRead(NORA_KNOWN, read)).toBe(read);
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

  // Every exchange is a task of the background work, so a role that a coordinator gave or took
  // away arrives with a change of that list (UC-36 Update).
  it('reads the person again at a change of the background work, and of no other list', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer(done(NORA));
    await settle();

    act(() => {
      api.others.announce(ShellList.Notices);
    });
    expect(api.asked).toHaveLength(1);
    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    api.answer(done(MARIO));
    await settle();

    expect(screen.getByText('persona: Mario Cevallos')).toBeVisible();
    expect(screen.getByText('roles: annotator')).toBeVisible();
  });

  it('asks for one more reading for the changes that it hears during one', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer(done(NORA));
    await settle();

    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    expect(api.asked).toHaveLength(2);
    // The answer of the reading under way still counts, so a stream of changes never starves it.
    api.answer(done(MARIO));
    await settle();
    expect(screen.getByText('persona: Mario Cevallos')).toBeVisible();
    expect(api.asked).toHaveLength(3);
    api.answer(done(NORA));
    await settle();

    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
    expect(api.asked).toHaveLength(3);
  });

  it('reads once more after a reading on request that a change found under way', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer(done(NORA));
    await settle();

    act(() => {
      screen.getByRole('button', { name: 'Leer otra vez' }).click();
    });
    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    expect(api.asked).toHaveLength(2);
    api.answer(done(NORA));
    await settle();

    expect(api.asked).toHaveLength(3);
  });

  it('follows no change while it knows no person', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    api.answer(done(null));
    await settle();

    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });

    expect(api.asked).toHaveLength(1);
  });

  // The core can stop naming the person later, such as once she is anonymised (UC-36 Update).
  it('follows no more changes once the core stops naming the person', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer(done(NORA));
    await settle();
    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    api.answer(done(null));
    await settle();

    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });

    expect(screen.getByText('estado: no-person')).toBeVisible();
    expect(api.asked).toHaveLength(2);
  });

  it('keeps the person on view during such a reading and after one that fails', async () => {
    const api = new DeferredSignIn();
    arrange(api);
    api.answer(done(NORA));
    await settle();

    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
    api.answer({ outcome: CallOutcome.CoreUnavailable });
    await settle();

    expect(screen.getByText('persona: Nora Salcedo')).toBeVisible();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10 * RETRY_AFTER_MS);
    });
    expect(api.asked).toHaveLength(2);
  });

  it('draws no screen again for an answer equal to the person it knows', async () => {
    const api = new DeferredSignIn();
    const drawn = vi.fn();
    function Screen(): ReactNode {
      drawn(useSignedInPerson());
      return null;
    }
    render(
      <SignInProvider api={api}>
        <Screen />
      </SignInProvider>,
    );
    api.answer(done(NORA));
    await settle();
    const before = drawn.mock.calls.length;

    act(() => {
      api.others.announce(ShellList.BackgroundTasks);
    });
    api.answer(done(NORA));
    await settle();

    expect(drawn).toHaveBeenCalledTimes(before);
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
