/**
 * The window's application: the frame around the screens of the route table, connected to the
 * core through the preload script's bridge, and the founding screens, the sign-up screens and
 * the card that replaces the client outside the frame.
 *
 * The window asks the core who uses PACHA when it opens, and every screen acts for her. A
 * computer that knows nobody opens the sign-up (UC-44), and the sidebar shows a known person her
 * card and the groups of her roles. A founding makes the window ask again when the core wrote
 * the organisation, so the founder can save the confidentiality commitment from the ready card,
 * and once more when it ends, so she finds her screens at once (UC-46, UC-50 V3.1). Before any
 * screen of hers asks the core anything, the window checks the lock of her disk and recovers her
 * background work (UC-50 V3.1).
 */

import { type ReactNode, useEffect, useState } from 'react';

import { CurrentPersonProvider } from './api/current-person.tsx';
import { LocalApiProvider } from './api/LocalApiContext.tsx';
import { bridgeLocalApi, type LocalApi } from './api/local-api.ts';
import {
  type Role,
  SignInProvider,
  SignInKind,
  useRefreshSignIn,
  useSignedInPerson,
  useSignInState,
} from './api/sign-in.tsx';
import { BackgroundWorkTools } from './screens/background-work/BackgroundWorkTools.tsx';
import { FoundOrganisation } from './screens/founding/FoundOrganisation.tsx';
import { ReplaceClient } from './screens/founding/ReplaceClient.tsx';
import { SearchDialog } from './screens/home/SearchDialog.tsx';
import { FollowUps } from './screens/sign-up/FollowUps.tsx';
import { SignUp } from './screens/sign-up/SignUp.tsx';
import { SIGN_UP_TEXTS } from './screens/sign-up/texts.ts';
import { SynchronisationTools } from './screens/synchronisation/SynchronisationTools.tsx';
import { APPLICATION_NAME, ApplicationFrame } from './shell/ApplicationFrame.tsx';
import { LaterPart, useIsLater } from './shell/later-parts.ts';
import { screenId } from './shell/navigation.ts';
import { useOpeningChecks } from './shell/opening-checks.ts';
import { OpeningNotice } from './shell/OpeningNotice.tsx';
import { ROUTES, RouteTable } from './shell/routes.tsx';
import { useScreenAddress } from './shell/screen-route.ts';
import { WINDOW_TITLES } from './shell/shell-texts.ts';
import { personCardOf } from './shell/sidebar-roles.ts';
import { holdFor, holdForOpening } from './shell/SignInHold.tsx';

// The table checks its rows once, when the window loads, so a duplicate identifier stops the
// window at its start, where every test sees it.
const ALL_SCREENS = new RouteTable(ROUTES);

// A person whom the window does not know holds no role: the sidebar shows her «Inicio» alone, and
// the synchronisation pill, which hides then, asks for nothing.
const NO_ROLES: readonly Role[] = [];

/**
 * The address of the founding screens, `#/fundar`, which stand outside the frame, since a
 * person without an organisation has no sidebar yet (UC-46).
 */
export const FOUNDING_SCREEN = screenId('fundar');

/** The window's title while the founding screens show. */
export const FOUNDING_TITLE = `${WINDOW_TITLES.founding} · ${APPLICATION_NAME}`;

/**
 * The address of the card that replaces the organisation's client, `#/reemplazar-cliente`. It
 * stands outside the frame, as the founding does, since frame 936:152574 draws it with the
 * founding's brand panel (UC-46 V3). The reminder of a client secret that expires opens it.
 */
export const REPLACE_CLIENT_SCREEN = screenId('reemplazar-cliente');

/** The window's title while the card that replaces the client shows. */
export const REPLACE_CLIENT_TITLE = `${WINDOW_TITLES.replaceClient} · ${APPLICATION_NAME}`;

/**
 * The address of the sign-up screens, `#/registrarse`, which stand outside the frame, since an
 * invited person has no sidebar before she signs up (UC-44).
 */
export const SIGN_UP_SCREEN = screenId('registrarse');

/** The window's title while the sign-up screens show. */
export const SIGN_UP_TITLE = `${SIGN_UP_TEXTS.windowTitle} · ${APPLICATION_NAME}`;

/** What the application takes besides the bridge, which a test or a story replaces. */
export interface AppProps {
  /** The client of the local API; the window's bridge gives it, and a story gives a fake. */
  readonly api?: LocalApi | undefined;
  /**
   * Hears whether heavy work runs, so the window keeps the computer awake (S8 of D-1061); the
   * bridge's function by default, and a spy or nothing in a story.
   */
  readonly onHeavyWorkChange?: ((runs: boolean) => void) | undefined;
  /**
   * The screens of the sidebar; every screen by default. A story with a visual baseline gives
   * the rows of storyRows, so the row of a new screen changes no baseline (D-1114).
   */
  readonly routes?: RouteTable | undefined;
}

/**
 * Draws the application.
 *
 * @param props - The client and the listener of heavy work, whose defaults are the bridge's.
 * @returns The founding or sign-up screens when the address names them, otherwise the frame
 *     with the screen that the address names.
 */
export function App({ api: given, onHeavyWorkChange, routes = ALL_SCREENS }: AppProps): ReactNode {
  // The client is made once per window; the bridge exists before any page script runs.
  const [api] = useState(() => given ?? bridgeLocalApi(window.pacha));
  const keepAwake =
    onHeavyWorkChange ??
    ((runs: boolean): void => {
      window.pacha.keepAwake(runs);
    });
  return (
    <SignInProvider api={api}>
      <Screens api={api} onHeavyWorkChange={keepAwake} routes={routes} />
    </SignInProvider>
  );
}

interface ScreensProps {
  readonly api: LocalApi;
  readonly onHeavyWorkChange: (runs: boolean) => void;
  readonly routes: RouteTable;
}

function Screens({ api, onHeavyWorkChange, routes }: ScreensProps): ReactNode {
  const [addressed] = useScreenAddress();
  const refreshSignIn = useRefreshSignIn();
  const signIn = useSignInState();
  const person = useSignedInPerson();
  const roles = person?.roles ?? NO_ROLES;
  // Once she leaves the offer of another organisation, it does not return until the next start,
  // whatever screen she visits. FollowUps leaves with the frame on some screens, so the answer
  // lives here (UC-44 V6.1).
  const [offerAnswered, setOfferAnswered] = useState(false);
  const [searching, setSearching] = useState(false);
  const searchIsLater = useIsLater(LaterPart.Search);
  const signingUp = addressed === SIGN_UP_SCREEN;
  const founding = addressed === FOUNDING_SCREEN;
  const replacing = addressed === REPLACE_CLIENT_SCREEN;
  // The checks wait for the frame, so a sign-up or a founding ends before PACHA acts for her.
  const framed = !signingUp && !founding && !replacing;
  // UC-44 main step 1 makes the sign-up the first screen of a computer that knows nobody, and V3
  // offers the founding there (D-1114).
  const nobodyInTheFrame = framed && signIn.kind === SignInKind.NoPerson;
  useEffect(() => {
    if (nobodyInTheFrame) {
      window.location.hash = `#/${SIGN_UP_SCREEN}`;
    }
  }, [nobodyInTheFrame]);
  const checks = useOpeningChecks(api, framed ? person : undefined);
  const checked = checks.opening.kind === 'done';
  useEffect(() => {
    if (founding) {
      document.title = FOUNDING_TITLE;
    } else if (replacing) {
      document.title = REPLACE_CLIENT_TITLE;
    } else if (signingUp) {
      document.title = SIGN_UP_TITLE;
    }
  }, [founding, replacing, signingUp]);
  // An empty address opens the frame's start screen.
  const openStart = (): void => {
    window.location.hash = '';
  };
  const openFounding = (): void => {
    window.location.hash = `#/${FOUNDING_SCREEN}`;
  };
  if (signingUp) {
    // A sign-up made a person where there was none, as a founding does.
    const endSignUp = (): void => {
      refreshSignIn();
      openStart();
    };
    return (
      <LocalApiProvider api={api}>
        <SignUp onDone={endSignUp} onRegistered={refreshSignIn} onFoundInstead={openFounding} />
      </LocalApiProvider>
    );
  }
  if (founding) {
    // The founding made a person where there was none, so the window asks who she is as soon as
    // the organisation exists, for the acts of the ready card, and again before it opens the
    // start screen, in case the first answer failed.
    const endFounding = (): void => {
      refreshSignIn();
      openStart();
    };
    return (
      <LocalApiProvider api={api}>
        <FoundOrganisation onDone={endFounding} onFounded={refreshSignIn} />
      </LocalApiProvider>
    );
  }
  if (replacing) {
    return (
      <LocalApiProvider api={api}>
        <ReplaceClient onLeave={openStart} />
      </LocalApiProvider>
    );
  }
  const frame = (
    <ApplicationFrame
      routes={routes}
      api={api}
      person={person === undefined ? undefined : personCardOf(person)}
      roles={roles}
      holding={holdFor(signIn) ?? holdForOpening(person, checks.opening)}
      notice={<OpeningNotice {...checks} />}
      // Without a person there is nobody whose roles bound the search (UC-51 V3), and until the
      // search arrives the bar has neither its box nor Ctrl K (D-1117).
      onSearch={
        searchIsLater || person === undefined || !checked
          ? undefined
          : () => {
              setSearching(true);
            }
      }
      // The pills read nothing until the recovery ended, so they show what it left (UC-50 V3.1).
      tools={
        <CurrentPersonProvider person={checked ? person?.person : undefined}>
          <SynchronisationTools roles={roles} />
          <BackgroundWorkTools onHeavyWorkChange={onHeavyWorkChange} />
        </CurrentPersonProvider>
      }
    />
  );
  // The wrapper stays also before the window knows her, so the frame is not drawn anew once it
  // does.
  return (
    <LocalApiProvider api={api}>
      <FollowUps
        member={checked ? person : undefined}
        onChanged={refreshSignIn}
        onFoundInstead={openFounding}
        offerAnswered={offerAnswered}
        onOfferAnswered={() => {
          setOfferAnswered(true);
        }}
      >
        {frame}
      </FollowUps>
      {searching && person !== undefined ? (
        <SearchDialog
          person={person}
          onClose={() => {
            setSearching(false);
          }}
        />
      ) : null}
    </LocalApiProvider>
  );
}
