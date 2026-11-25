/**
 * The window's application: the frame around the screens of the route table, connected to the
 * core through the preload script's bridge.
 */

import { type ReactNode, useState } from 'react';

import { bridgeLocalApi } from './api/local-api.ts';
import { ApplicationFrame } from './shell/ApplicationFrame.tsx';
import { BackgroundWorkTools } from './screens/background-work/BackgroundWorkTools.tsx';
import { ROUTES, RouteTable } from './shell/routes.tsx';

// The table checks its rows once, when the window loads, so a duplicate identifier stops the
// window at its start, where every test sees it.
const routes = new RouteTable(ROUTES);

/**
 * Draws the application.
 *
 * @returns The frame with the screen that the address names.
 */
export function App(): ReactNode {
  // The client is made once per window; the bridge exists before any page script runs.
  const [api] = useState(() => bridgeLocalApi(window.pacha));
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
