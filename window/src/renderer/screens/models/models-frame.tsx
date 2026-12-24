/**
 * The models screen inside the application's frame, as the stories of the screen draw it.
 *
 * The stories live in two files, the list and the acts on a row, and both open the screen at its
 * address with the sidebar's person card, so they share this frame.
 */

import { type ReactNode, useState } from 'react';

import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { Models, type ModelsProps } from './Models.tsx';

/** What a story of the screen draws: the screen's own props and the fake core. */
export interface FramedModelsProps extends ModelsProps {
  /** The core that answers the screen. */
  readonly api: FakeLocalApi;
}

/** The address of the models screen in the sidebar's group «Modelos». */
export const MODELS_ID = screenId('modelos');

// The sidebar's person card shows an invented ML practitioner (D-1082).
const PRACTITIONER: PersonCardProps = {
  name: 'Mario Ibarra',
  roles: 'Practicante de ML',
  tone: AvatarTone.Amber,
};

/**
 * Draws the screen inside the application's frame.
 *
 * @param props - The screen's props and the fake core.
 * @returns The frame with the screen.
 */
export function ModelsInFrame({ api, ...props }: FramedModelsProps): ReactNode {
  // The models row draws the screen with the story's state, made once so the screen keeps its
  // state across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(MODELS_ID).map((route) =>
          route.id === MODELS_ID ? { ...route, Screen: () => <Models {...props} /> } : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={PRACTITIONER} />;
}
