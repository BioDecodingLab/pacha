/**
 * The states of the models screen inside the application frame, with a fake core that lists
 * invented models. The journeys of `e2e/models.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, within } from 'storybook/test';
import { type ReactNode, useState } from 'react';

import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { ROUTES, RouteTable } from '../../shell/routes.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { IDS, MEMBER, modelsApi, refused } from './fixtures.ts';
import { Models, type ModelsProps } from './Models.tsx';

interface StoryProps extends ModelsProps {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
}

// The address of the models screen in the sidebar's group «Modelos».
const MODELS_ID = screenId('modelos');

// The sidebar's person card shows an invented ML practitioner (D-1082).
const PRACTITIONER: PersonCardProps = {
  name: 'Mario Ibarra',
  roles: 'Practicante de ML',
  tone: AvatarTone.Amber,
};

function ModelsInFrame({ api, ...props }: StoryProps): ReactNode {
  // The models row draws the screen with the story's state, made once so the screen keeps its
  // state across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        ROUTES.map((route) =>
          route.id === MODELS_ID ? { ...route, Screen: () => <Models {...props} /> } : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={PRACTITIONER} />;
}

const meta = {
  title: 'Screens/Models',
  component: ModelsInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: modelsApi(), member: MEMBER },
  // The frame opens the screen that the address names, so each story addresses the models
  // screen and gives the address back when it ends.
  beforeEach: () => {
    window.location.hash = `#/${MODELS_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ModelsInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Every model of the organisation, as frame 60:4739 draws the card «Todos los modelos». */
export const List: Story = {};

/** The model that the person chose, whose name stays underlined. */
export const Selected: Story = { args: { selected: IDS.speciesV4 } };

/** No model registered yet, as frame 136:13650 draws it. */
export const Empty: Story = { args: { api: modelsApi([]) } };

/** A search that no model matches. */
export const NoMatch: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(await canvas.findByRole('searchbox', { name: 'Buscar modelo' }), 'zzz');
    await expect(canvas.getByRole('heading', { name: 'Ningún modelo coincide' })).toBeVisible();
  },
};

/** The core does not answer. */
export const CoreUnavailable: Story = {
  args: {
    api: modelsApi().answer('/models/list_registered_models', { outcome: 'core-unavailable' }),
  },
};

/** The person is neither an expert nor an ML practitioner. */
export const RoleRefused: Story = {
  args: { api: modelsApi().answer('/models/list_registered_models', refused(403)) },
};

/** Nobody has entered yet. */
export const NoMember: Story = { args: { member: undefined } };
