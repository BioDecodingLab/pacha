import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, fn, userEvent, waitFor, within } from 'storybook/test';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  ASSIGNMENT,
  CLOSING,
  CODE,
  type CoreScript,
  handBackCore,
  HOLDER,
  OPEN_NUMBER,
  OPEN_SEQUENCE,
  PREVIEW,
  RESULT,
} from './fixtures.ts';
import { HandBackDialog, type HandBackDialogProps } from './HandBackDialog.tsx';

const ARGS: HandBackDialogProps = {
  holder: HOLDER,
  assignment: ASSIGNMENT,
  code: CODE,
  kind: 'annotation',
  open: { kind: 'sequence', sequence: OPEN_SEQUENCE, number: OPEN_NUMBER },
  onWithdraw: fn(),
  onLeave: fn(),
};

const meta = {
  title: 'Screens/Hand back a batch',
  component: HandBackDialog,
  args: ARGS,
} satisfies Meta<typeof HandBackDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Draws the dialog over a core that answers as the script says. */
function withCore(script: CoreScript): NonNullable<Story['render']> {
  return (args) => (
    <LocalApiProvider api={handBackCore(script)}>
      <HandBackDialog {...args} />
    </LocalApiProvider>
  );
}

// The dialog draws in a portal at the end of the page, outside the story's own element.
const page = () => within(document.body);

// She picks a reason and confirms, as step 3 of the use case does.
const handBack = async (reason: string): Promise<void> => {
  await userEvent.click(await page().findByRole('radio', { name: reason }));
  await userEvent.click(page().getByRole('button', { name: 'Devolver el lote' }));
};

export const Form: Story = {
  render: withCore({}),
  play: async () => {
    await expect(await page().findByText('31 respuestas')).toBeVisible();
  },
};

export const NothingLost: Story = {
  args: { open: { kind: 'none' } },
  render: withCore({ preview: { ...PREVIEW, set_aside: [] } }),
  play: async () => {
    await expect(await page().findByText(/^Nada:/u)).toBeVisible();
  },
};

export const OutboxWaiting: Story = {
  render: withCore({ preview: { ...PREVIEW, outbox_warning: true } }),
  play: async () => {
    await expect(await page().findByText(/todavía no confirma/u)).toBeVisible();
  },
};

export const Review: Story = {
  args: { kind: 'review', open: { kind: 'field', field: 'f-1' } },
  render: withCore({ preview: { ...PREVIEW, answered: 20, set_aside: [] } }),
  play: async () => {
    await expect(await page().findByText('El campo que tienes abierto.')).toBeVisible();
  },
};

export const ReasonMissing: Story = {
  render: withCore({}),
  play: async () => {
    await handBack('Otro motivo');
    await expect(await page().findByRole('alert')).toBeVisible();
  },
};

export const ReadFailed: Story = {
  render: (args) => (
    <LocalApiProvider
      api={handBackCore({}).answer('/annotation/get_hand_back_preview', {
        outcome: 'core-unavailable',
      })}
    >
      <HandBackDialog {...args} />
    </LocalApiProvider>
  ),
  play: async () => {
    await expect(await page().findByRole('button', { name: 'Reintentar' })).toBeVisible();
  },
};

export const Offline: Story = {
  render: withCore({ exchange: 'NotConnected' }),
  play: async () => {
    await handBack('No tengo tiempo');
    await expect(await page().findByText(/necesita la nube/u)).toBeVisible();
  },
};

export const Waiting: Story = {
  render: withCore({ result: { ...RESULT, state: 'Being worked' } }),
  play: async () => {
    await handBack('No tengo tiempo');
    await expect(await page().findByText('Tu devolución quedó guardada')).toBeVisible();
  },
};

export const Complete: Story = {
  render: withCore({ previewRefused: 'AssignmentAlreadyComplete' }),
  play: async () => {
    await expect(await page().findByRole('button', { name: 'Entendido' })).toBeVisible();
  },
};

export const Closed: Story = {
  render: withCore({ previewRefused: 'AssignmentNoLongerOpen' }),
  play: async () => {
    // The line that says PACHA is reading has the same role, so the story waits for the words.
    await waitFor(() =>
      expect(page().getByRole('status')).toHaveTextContent(/se cerró como Reasignada/u),
    );
  },
};

export const ClosedAtTimeLimit: Story = {
  args: { kind: 'review', mayChoose: false },
  render: withCore({
    previewRefused: 'AssignmentNoLongerOpen',
    closing: { ...CLOSING, state: 'Handed back', reason: 'her time ran out' },
  }),
  play: async () => {
    await expect(await page().findByText(/porque pasó tu plazo/u)).toBeVisible();
  },
};

export const HandedBack: Story = {
  render: withCore({}),
  play: async () => {
    await handBack('No tengo tiempo');
    await expect(await page().findByText(/liberaron 0,6 GB/u)).toBeVisible();
  },
};

export const HandedBackForTheMedia: Story = {
  render: withCore({ result: { ...RESULT, batch_on_offer: false } }),
  play: async () => {
    await handBack('Un problema con las fotos o videos');
    await expect(await page().findByText(/fuera de la oferta/u)).toBeVisible();
  },
};

export const ReviewHandedBack: Story = {
  args: { kind: 'review', open: { kind: 'none' } },
  render: withCore({ preview: { ...PREVIEW, answered: 20, set_aside: [] } }),
  play: async () => {
    await handBack('No tengo tiempo');
    await expect(await page().findByText(/oferta de las expertas/u)).toBeVisible();
  },
};
