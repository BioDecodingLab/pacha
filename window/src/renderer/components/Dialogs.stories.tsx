import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, fn, userEvent, waitFor, within } from 'storybook/test';

import { Stage } from '../../../.storybook/stage.tsx';
import { BriefNoticeProvider, useBriefNotices } from './BriefNotices.tsx';
import { Button, ButtonVariant } from './Button.tsx';
import { ConfirmDialog, DialogTone } from './ConfirmDialog.tsx';
import { Glyph } from './icons.tsx';

// The two dialogs of the Figma frame «Diálogos y avisos» [78:9970], each open over its veil.
const meta = {
  title: 'Components/Dialogs',
  component: ConfirmDialog,
  args: {
    open: true,
    onOpenChange: fn(),
    onConfirm: fn(),
    tone: DialogTone.Plain,
    icon: <Glyph name="merge" />,
    title: 'Unir Animal 1 y Animal 2',
    description:
      'Son el mismo tapir: salió de cuadro y volvió. Queda una sola pista con el hueco marcado.',
    confirmLabel: 'Unir las pistas',
    confirmIcon: <Glyph name="merge" />,
  },
  decorators: [
    (Story) => (
      <Stage surface="page">
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof ConfirmDialog>;

export default meta;

type Story = StoryObj<typeof meta>;

/** A dialog whose action can be undone: the focus starts on Cancel. */
export const Merge: Story = {
  play: async ({ args }) => {
    const dialog = await within(document.body).findByRole('dialog', {
      name: 'Unir Animal 1 y Animal 2',
    });
    await expect(dialog).toHaveAccessibleDescription(args.description);
    await expect(within(dialog).getByRole('button', { name: 'Cancelar' })).toHaveFocus();
  },
};

/** The amber button runs the action at once. */
export const MergeConfirms: Story = {
  play: async ({ args }) => {
    const dialog = await within(document.body).findByRole('dialog', {
      name: 'Unir Animal 1 y Animal 2',
    });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Unir las pistas' }));
    await expect(args.onConfirm).toHaveBeenCalledOnce();
  },
};

/** The same dialog in the dark mode. */
export const MergeDark: Story = { globals: { mode: 'oscuro' } };

const DELETE_WEIGHTS = {
  tone: DialogTone.Danger,
  icon: <Glyph name="trash" />,
  title: 'Borrar los pesos de PACHA-Andes v2',
  description: 'Ya no se podrá correr. Su registro y sus evaluaciones se quedan.',
  confirmLabel: 'Borrar los pesos',
  confirmIcon: <Glyph name="trash" />,
  confirmName: 'PACHA-Andes v2',
} as const;

/** An action that cannot be undone asks for the name, and the focus starts in its field. */
export const DeleteWeights: Story = {
  args: DELETE_WEIGHTS,
  play: async () => {
    const dialog = await within(document.body).findByRole('dialog');
    await expect(
      within(dialog).getByLabelText('Para confirmar, escribe PACHA-Andes v2'),
    ).toHaveFocus();
    await expect(within(dialog).getByRole('button', { name: 'Borrar los pesos' })).toBeDisabled();
  },
};

/** The red button waits until the person types the exact name. */
export const DeleteWeightsWaitsForTheName: Story = {
  args: DELETE_WEIGHTS,
  play: async ({ args }) => {
    const dialog = await within(document.body).findByRole('dialog');
    const body = within(dialog);
    const field = body.getByLabelText('Para confirmar, escribe PACHA-Andes v2');
    const remove = body.getByRole('button', { name: 'Borrar los pesos' });
    await userEvent.type(field, 'PACHA-Andes{Enter}');
    await expect(args.onConfirm).not.toHaveBeenCalled();
    await userEvent.type(field, ' v2');
    await expect(remove).toBeEnabled();
  },
};

// A screen that opens the destructive dialog from its button and tells the result in a brief
// notice, as the main journey's screens will.
function WeightsScreen(): ReactNode {
  const [open, setOpen] = useState(false);
  const notices = useBriefNotices();
  return (
    <>
      <Button
        variant={ButtonVariant.Danger}
        icon={<Glyph name="trash" />}
        onClick={() => {
          setOpen(true);
        }}
      >
        Borrar los pesos
      </Button>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        tone={DialogTone.Danger}
        icon={<Glyph name="trash" />}
        title="Borrar los pesos de PACHA-Andes v2"
        description="Ya no se podrá correr. Su registro y sus evaluaciones se quedan."
        confirmLabel="Borrar los pesos"
        confirmIcon={<Glyph name="trash" />}
        confirmName="PACHA-Andes v2"
        onConfirm={() => {
          setOpen(false);
          notices.show({ text: 'Pesos borrados.' });
        }}
      />
    </>
  );
}

/** The screen at rest, for the keyboard journey of the end-to-end tests. */
export const Screen: Story = {
  render: () => (
    <BriefNoticeProvider>
      <WeightsScreen />
    </BriefNoticeProvider>
  ),
};

/**
 * The keyboard opens the dialog, Escape closes it and gives the focus back, and a confirmed
 * action ends with a brief notice.
 */
export const FromAButton: Story = {
  render: () => (
    <BriefNoticeProvider>
      <WeightsScreen />
    </BriefNoticeProvider>
  ),
  play: async ({ canvasElement }) => {
    const opener = within(canvasElement).getByRole('button', { name: 'Borrar los pesos' });
    opener.focus();
    await userEvent.keyboard('{Enter}');
    const page = within(document.body);
    await page.findByRole('dialog');
    await userEvent.keyboard('{Escape}');
    await waitFor(() => expect(page.queryByRole('dialog')).toBeNull());
    await waitFor(() => expect(opener).toHaveFocus());
    await userEvent.keyboard('{Enter}');
    await page.findByRole('dialog');
    await userEvent.keyboard('PACHA-Andes v2{Enter}');
    await waitFor(() => expect(page.queryByRole('dialog')).toBeNull());
    const region = within(page.getByRole('region', { name: /^Avisos breves/u }));
    const notice = await region.findByText('Pesos borrados.');
    await waitFor(() => expect(notice).toBeVisible());
  },
};
