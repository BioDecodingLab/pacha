import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, fn, within } from 'storybook/test';

import { Stage } from '../../../.storybook/stage.tsx';
import { Button, ButtonVariant } from './Button.tsx';
import { FrameDialog } from './FrameDialog.tsx';
import { Glyph } from './icons.tsx';

// The frame of the dialogs that draw their own body, in each of its widths and icon colours.
const meta = {
  title: 'Components/Frame dialog',
  component: FrameDialog,
  args: {
    onClose: fn(),
    title: 'Nueva campaña',
    description: 'Da su nombre y su periodo.',
    icon: <Glyph name="plus" />,
    children: <Button variant={ButtonVariant.Soft}>Cancelar</Button>,
  },
  decorators: [
    (Story) => (
      <Stage surface="page">
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof FrameDialog>;

export default meta;

type Story = StoryObj<typeof meta>;

/** 600 px with an amber tile, the look of an addition or a warning. */
export const Narrow: Story = {
  play: async ({ args }) => {
    const dialog = await within(document.body).findByRole('dialog', { name: args.title });
    await expect(dialog).toHaveAccessibleDescription(args.description);
  },
};

/** 680 px with a blue tile, the width of a form. */
export const Form: Story = { args: { width: 'form', iconTone: 'blue' } };

/** 880 px, the width of a dialog that holds a table. */
export const Table: Story = { args: { width: 'table' } };

/** A pale green tile, the look of the questions of an import, which only reads. */
export const Green: Story = { args: { iconTone: 'green' } };
