/**
 * The states of the models screen inside the application frame, with a fake core that lists
 * invented models. The journeys of `e2e/models.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, within } from 'storybook/test';

import { IDS, MEMBER, modelsApi, refused } from './fixtures.ts';
import { MODELS_ID, ModelsInFrame } from './models-frame.tsx';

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
