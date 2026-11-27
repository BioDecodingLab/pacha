/**
 * The window's application: the frame around the screens of the route table, connected to the
 * core through the preload script's bridge, and the founding screens and the card that replaces
 * the client outside the frame.
 */

import { type ReactNode, useEffect, useState } from 'react';

import { LocalApiProvider } from './api/LocalApiContext.tsx';
import { bridgeLocalApi } from './api/local-api.ts';
import { BackgroundWorkTools } from './screens/background-work/BackgroundWorkTools.tsx';
import { FoundOrganisation } from './screens/founding/FoundOrganisation.tsx';
import { ReplaceClient } from './screens/founding/ReplaceClient.tsx';
import { APPLICATION_NAME, ApplicationFrame } from './shell/ApplicationFrame.tsx';
import { screenId } from './shell/navigation.ts';
import { ROUTES, RouteTable } from './shell/routes.tsx';
import { useScreenAddress } from './shell/screen-route.ts';

// The table checks its rows once, when the window loads, so a duplicate identifier stops the
// window at its start, where every test sees it.
const routes = new RouteTable(ROUTES);

/**
 * The address of the founding screens, `#/fundar`, which stand outside the frame, since a
 * person without an organisation has no sidebar yet (UC-46).
 */
export const FOUNDING_SCREEN = screenId('fundar');

/** The window's title while the founding screens show. */
export const FOUNDING_TITLE = `Fundar la organización · ${APPLICATION_NAME}`;

/**
 * The address of the card that replaces the organisation's client, `#/reemplazar-cliente`. It
 * stands outside the frame, as the founding does, since frame 936:152574 draws it with the
 * founding's brand panel (UC-46 V3). The reminder of a client secret that expires opens it.
 */
export const REPLACE_CLIENT_SCREEN = screenId('reemplazar-cliente');

/** The window's title while the card that replaces the client shows. */
export const REPLACE_CLIENT_TITLE = `Reemplazar el cliente · ${APPLICATION_NAME}`;

/**
 * Draws the application.
 *
 * @returns The founding screens when the address names them, otherwise the frame with the
 *     screen that the address names.
 */
export function App(): ReactNode {
  // The client is made once per window; the bridge exists before any page script runs.
  const [api] = useState(() => bridgeLocalApi(window.pacha));
  const [addressed] = useScreenAddress();
  const founding = addressed === FOUNDING_SCREEN;
  const replacing = addressed === REPLACE_CLIENT_SCREEN;
  useEffect(() => {
    if (founding) {
      document.title = FOUNDING_TITLE;
    } else if (replacing) {
      document.title = REPLACE_CLIENT_TITLE;
    }
  }, [founding, replacing]);
  const leave = (): void => {
    // An empty address opens the frame's start screen.
    window.location.hash = '';
  };
  if (founding) {
    return (
      <LocalApiProvider api={api}>
        <FoundOrganisation onDone={leave} />
      </LocalApiProvider>
    );
  }
  if (replacing) {
    return (
      <LocalApiProvider api={api}>
        <ReplaceClient onLeave={leave} />
      </LocalApiProvider>
    );
  }
  return (
    <ApplicationFrame
      routes={routes}
      api={api}
      tools={
        <BackgroundWorkTools
          onHeavyWorkChange={(on) => {
            window.pacha.keepAwake(on);
          }}
        />
      }
    />
  );
}
