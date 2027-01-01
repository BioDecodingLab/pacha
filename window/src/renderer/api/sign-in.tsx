/**
 * Tells every screen who uses PACHA on this computer, by asking the core.
 *
 * No operation of the catalog names the person who acts before the window knows her, so the
 * query `get_signed_in_person` takes no person (UC-50 V3.1). The window asks it when PACHA
 * opens and again after a founding or a sign-up, through one function that every screen shares.
 * A person gives the screens her identifier through `CurrentPersonProvider`, and the rest of the
 * result, her organisation, her name, her roles and this computer's key, through
 * `useSignedInPerson`. The core may still be starting when the window asks, so the provider asks
 * again by itself until the core answers (S9 of D-1061).
 *
 * A coordinator can give or take away a role while PACHA is open (UC-36 Update). The change
 * reaches this computer in a synchronisation, which is a task of the background work and ends
 * after the modules applied the records that arrived. While the window knows its person, it
 * therefore reads that person again at each change of that list (D-1059; D-1114).
 */

import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';

import type { components } from '../../shared/api/schema.ts';
import { ShellList } from '../../shared/api/shell-lists.ts';
import { CurrentPersonProvider, type PersonId, personId } from './current-person.tsx';
import { CallOutcome, type LocalApi, type OperationResult } from './local-api.ts';

/** How long the provider waits before it asks again after a core that did not answer. */
export const RETRY_AFTER_MS = 2000;

const SIGNED_IN_PATH = '/synchronisation/get_signed_in_person';

/** One of the roles that an organisation grants a person. */
export type Role = components['schemas']['Role'];

/** What the window knows of the person who uses PACHA, as `get_signed_in_person` gives it. */
export interface SignedInPerson {
  /** The person, whom every act of the window names. */
  readonly person: PersonId;
  /** The identifier of her organisation. */
  readonly organisation: string;
  /** The name of her organisation. */
  readonly organisationName: string;
  /** The name that she wrote at her founding or sign-up. */
  readonly displayName: string;
  /** The roles of her grants in force now; none for a member who awaits a role. */
  readonly roles: readonly Role[];
  /** The key of this computer, which the operations that name a computer take. */
  readonly thisComputer: string;
}

/** What the window knows of the person, by the state of its reading. */
export const SignInKind = {
  /** The first answer has not come yet. */
  Loading: 'loading',
  /** The core answered that nobody has founded an organisation or signed up here. */
  NoPerson: 'no-person',
  /** The core named the person. */
  Known: 'known',
  /** No core answers, or the core refused the query. */
  Unavailable: 'unavailable',
} as const;

/** The state of the reading. */
export type SignInState =
  | { readonly kind: typeof SignInKind.Loading }
  | { readonly kind: typeof SignInKind.NoPerson }
  | { readonly kind: typeof SignInKind.Known; readonly person: SignedInPerson }
  | { readonly kind: typeof SignInKind.Unavailable };

const LOADING: SignInState = { kind: SignInKind.Loading };
const NO_PERSON: SignInState = { kind: SignInKind.NoPerson };
const UNAVAILABLE: SignInState = { kind: SignInKind.Unavailable };

/**
 * Reads the result of one call of the query.
 *
 * @param result - How the call ended.
 * @returns The person, no person, or a core that does not answer.
 * @throws Error when the answer holds no canonical person identifier, a fault of the core,
 *     which checks each answer against its declared type.
 */
export function readSignedIn(result: OperationResult<typeof SIGNED_IN_PATH>): SignInState {
  if (result.outcome !== CallOutcome.Done) {
    return UNAVAILABLE;
  }
  const answer = result.answer;
  if (answer === null) {
    return NO_PERSON;
  }
  return {
    kind: SignInKind.Known,
    person: {
      person: personId(answer.person),
      organisation: answer.organisation,
      organisationName: answer.organisation_name,
      displayName: answer.display_name,
      roles: answer.roles,
      thisComputer: answer.this_computer,
    },
  };
}

// Each field of the person has its comparison here, so the compiler asks for the comparison of a
// field that a later change adds. A field without one would keep its old value on the screens
// until the next start (D-1114).
const IS_SAME_FIELD: Readonly<
  Record<keyof SignedInPerson, (known: SignedInPerson, read: SignedInPerson) => boolean>
> = {
  person: (known, read) => known.person === read.person,
  organisation: (known, read) => known.organisation === read.organisation,
  organisationName: (known, read) => known.organisationName === read.organisationName,
  displayName: (known, read) => known.displayName === read.displayName,
  // The core builds the roles from a set, so two answers that list the same roles in another
  // order name the same person.
  roles: (known, read) =>
    known.roles.length === read.roles.length &&
    known.roles.every((role) => read.roles.includes(role)),
  thisComputer: (known, read) => known.thisComputer === read.thisComputer,
};

function isSamePerson(known: SignedInPerson, read: SignedInPerson): boolean {
  return Object.values(IS_SAME_FIELD).every((isSame) => isSame(known, read));
}

/**
 * Decides what the window knows once a reading ends.
 *
 * Her record and this computer's key live on this computer, and a failed query changes neither,
 * as a lapsed storage sign-in changes neither (D-933). A core that does not answer therefore
 * never makes the person a stranger, and a failed reading keeps the person already known.
 *
 * A reading that gives the person already known keeps the known object, so no screen draws again
 * (D-1114).
 *
 * @param current - What the window knew before the reading.
 * @param read - What the reading gave.
 * @returns The reading, or what the window knew when the reading failed or gave the same person.
 */
export function stateAfterRead(current: SignInState, read: SignInState): SignInState {
  if (current.kind !== SignInKind.Known) {
    return read;
  }
  const unchanged =
    read.kind === SignInKind.Unavailable ||
    (read.kind === SignInKind.Known && isSamePerson(current.person, read.person));
  return unchanged ? current : read;
}

interface SignIn {
  readonly state: SignInState;
  readonly refresh: () => void;
}

const SignInContext = createContext<SignIn | undefined>(undefined);

function useSignIn(api: LocalApi): SignIn {
  const [state, setState] = useState<SignInState>(LOADING);
  // Each request for a new reading, and each retry, raises the revision, and the effect reads.
  const [revision, setRevision] = useState(0);
  // Each answer that arrives raises the count, so the wait before a retry starts when an answer
  // fails and never while a call is still running.
  const [answers, setAnswers] = useState(0);
  // Whether a reading is under way, and whether the background work changed during it.
  const reading = useRef(false);
  const changedMeanwhile = useRef(false);

  useEffect(() => {
    // An answer that arrives after a newer reading started, or after the window closed, is
    // dropped, so a slow answer never replaces a fresher one.
    let current = true;
    reading.current = true;
    void api.call(SIGNED_IN_PATH, {}).then((result) => {
      if (current) {
        reading.current = false;
        setState((before) => stateAfterRead(before, readSignedIn(result)));
        setAnswers((count) => count + 1);
        if (changedMeanwhile.current) {
          changedMeanwhile.current = false;
          setRevision((count) => count + 1);
        }
      }
    });
    return () => {
      current = false;
    };
  }, [api, revision]);

  // The provider stands outside the one that `useListChanges` needs, so it listens to the client
  // itself. A run that reports unit by unit announces faster than a reading returns, and a new
  // reading for each change would drop every answer before it arrived. One reading therefore runs
  // at a time, and the changes heard during it ask for one more (D-1059).
  const known = state.kind === SignInKind.Known;
  useEffect(() => {
    if (!known) {
      return undefined;
    }
    return api.onListChanged((list) => {
      if (list !== ShellList.BackgroundTasks) {
        return;
      }
      if (reading.current) {
        changedMeanwhile.current = true;
      } else {
        setRevision((count) => count + 1);
      }
    });
  }, [api, known]);

  // The window opens while the core starts, and nothing tells the window when the core is up,
  // so a core that did not answer is asked again after a short wait (S9 of D-1061). The wait
  // starts when a failed answer arrives, so a retry never cancels a call that still runs, and a
  // core that takes longer than the wait to answer is still read. A known person and a computer
  // with no person need no retry. A reading on request sets the state to «loading» when no
  // person is known, which ends the wait.
  useEffect(() => {
    if (state.kind !== SignInKind.Unavailable) {
      return undefined;
    }
    const timer = setTimeout(() => {
      setRevision((count) => count + 1);
    }, RETRY_AFTER_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [state.kind, answers]);

  const refresh = useCallback(() => {
    // A known person stays on view while the new reading runs, so the screens keep their state.
    setState((before) => (before.kind === SignInKind.Known ? before : LOADING));
    setRevision((count) => count + 1);
  }, []);

  return useMemo(() => ({ state, refresh }), [state, refresh]);
}

/** What the provider holds. */
export interface SignInProviderProps {
  /** The client of the local API, or a fake of it. */
  readonly api: LocalApi;
  /** The part of the window that acts for the person. */
  readonly children: ReactNode;
}

/**
 * Asks the core who uses PACHA and gives the answer to every component inside it.
 *
 * @param props - The client and the components that act for the person.
 * @returns The components, inside `CurrentPersonProvider` once the person is known.
 */
export function SignInProvider({ api, children }: SignInProviderProps): ReactNode {
  const signIn = useSignIn(api);
  return (
    <SignInContext value={signIn}>
      <CurrentPersonProvider
        person={signIn.state.kind === SignInKind.Known ? signIn.state.person.person : undefined}
      >
        {children}
      </CurrentPersonProvider>
    </SignInContext>
  );
}

function useSignInContext(): SignIn {
  const signIn = useContext(SignInContext);
  if (signIn === undefined) {
    throw new Error('The sign-in hooks need a SignInProvider around the component.');
  }
  return signIn;
}

/**
 * Gives the state of the reading, which the frame shows while no screen can act.
 *
 * @returns Loading, no person, the known person or a core that does not answer.
 * @throws Error when no provider surrounds the component, a fault of the code around it.
 */
export function useSignInState(): SignInState {
  return useSignInContext().state;
}

/**
 * Gives what the core said of the person who uses PACHA.
 *
 * @returns The person with her organisation, name, roles and computer, or undefined while the
 *     window does not know her.
 * @throws Error when no provider surrounds the component, a fault of the code around it.
 */
export function useSignedInPerson(): SignedInPerson | undefined {
  const { state } = useSignInContext();
  return state.kind === SignInKind.Known ? state.person : undefined;
}

/**
 * Gives the function that reads the person again, which the founding and the sign-up call when
 * they end, so one function does the refresh.
 *
 * @returns The function; it keeps a known person on view while the new reading runs.
 * @throws Error when no provider surrounds the component, a fault of the code around it.
 */
export function useRefreshSignIn(): () => void {
  return useSignInContext().refresh;
}
