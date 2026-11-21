/**
 * The window's application: the frame around the screens of the route table, connected to the
 * core through the preload script's bridge, and the founding screens outside the frame.
 */

import { type ReactNode, useEffect, useState } from 'react';

import { LocalApiProvider } from './api/LocalApiContext.tsx';
import { bridgeLocalApi } from './api/local-api.ts';
import { BackgroundWorkTools } from './screens/background-work/BackgroundWorkTools.tsx';
import { FoundOrganisation } from './screens/founding/FoundOrganisation.tsx';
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
  useEffect(() => {
    if (founding) {
      document.title = FOUNDING_TITLE;
    }
  }, [founding]);
  if (founding) {
    return (
      <LocalApiProvider api={api}>
        <FoundOrganisation
          onDone={() => {
            // An empty address opens the frame's start screen.
            window.location.hash = '';
          }}
        />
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
