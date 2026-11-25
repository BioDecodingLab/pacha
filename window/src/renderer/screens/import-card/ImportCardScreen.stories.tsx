import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { ROUTES, RouteTable } from '../../shell/routes.tsx';
import {
  anotherVisitPreview,
  COORDINATOR,
  CopyingLocalApi,
  CUT_RESULT,
  done,
  FAILED_CLOCK,
  FOLDER,
  importTaskOf,
  mainFlowApi,
  previewOf,
  resultOf,
} from './fixtures.ts';

const routes = new RouteTable(ROUTES);

interface ScreenStoryProps {
  /** The fake core behind the screen. */
  readonly api: LocalApi;
  /** Whether a person has signed in. */
  readonly signedIn: boolean;
}

// The screen inside the application frame, at its own address, as the window shows it.
function ScreenStory({ api, signedIn }: ScreenStoryProps): ReactNode {
  return (
    <CurrentPersonProvider person={signedIn ? COORDINATOR : undefined}>
      <ApplicationFrame
        routes={routes}
        api={api}
        person={{ name: 'Nora Salcedo', roles: 'Coordinadora', tone: AvatarTone.Amber }}
      />
    </CurrentPersonProvider>
  );
}

const meta = {
  title: 'Screens/Import a card',
  component: ScreenStory,
  args: { api: mainFlowApi(), signedIn: true },
  beforeEach: () => {
    window.location.hash = '#/tarjetas';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ScreenStory>;

export default meta;
type Story = StoryObj<typeof meta>;

// Gives the folder and reads the card, as step 1 asks (UC-14 main.1).
async function readTheCard(canvasElement: HTMLElement, timeLapse = false): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.type(canvas.getByRole('textbox', { name: 'Carpeta de la tarjeta' }), FOLDER);
  if (timeLapse) {
    await userEvent.click(canvas.getByRole('switch', { name: 'Son fotos de intervalo fijo' }));
  }
  await userEvent.click(canvas.getByRole('button', { name: 'Leer la tarjeta' }));
  await canvas.findByRole('heading', { name: 'Lo que PACHA leyó antes de copiar' });
}

/** Step 1: the coordinator gives the card's folder. */
export const Choose: Story = {};

/** Step 2 of the main flow: what PACHA read, the visit and the chart of sequences (UC-14 main.2). */
export const Review: Story = {
  args: { api: mainFlowApi() },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await expect(
      within(canvasElement).getByRole('img', { name: /702 secuencias con 30/u }),
    ).toBeVisible();
  },
};

/** Step 2 after she chose another visit among those that took a card out (UC-14 main.3). */
export const AnotherVisit: Story = {
  args: { api: mainFlowApi(anotherVisitPreview()) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: /^31 oct 2025 Recogida/u }));
    await expect(
      await canvas.findByRole('button', { name: /^31 oct 2025 Recogida.*Visita elegida$/u }),
    ).toHaveAttribute('aria-pressed', 'true');
  },
};

/** Step 2 of time-lapse photos, each a sequence of its own (UC-14 V4). */
export const TimeLapse: Story = {
  args: {
    api: mainFlowApi(
      previewOf({
        grouping_interval: null,
        sequence_count: 2412,
        interval_chart: [],
        suggested_interval: null,
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement, true);
  },
};

/** Step 2 with files outside the deployment's period, whose times are confirmed (UC-14 E2). */
export const OutsideThePeriod: Story = {
  args: { api: mainFlowApi(previewOf({ files_outside_period: 2 })) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
  },
};

/** Step 2 with a camera clock that went back to its factory date (UC-14 E4). */
export const ClockFailed: Story = {
  args: { api: mainFlowApi(previewOf(), FAILED_CLOCK) },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
  },
};

const copying = new CopyingLocalApi(mainFlowApi());

/** Step 3 while the card copies: half the files copied, fewer checked (UC-14 main.4). */
export const Copying: Story = {
  args: { api: copying },
  play: async ({ canvasElement }) => {
    const fake: FakeLocalApi = copying.fake;
    fake.answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 1206, media_copied: 1150 })),
    );
    await readTheCard(canvasElement);
    await userEvent.click(
      within(canvasElement).getByRole('button', { name: 'Importar y verificar' }),
    );
    fake.announce(ShellList.BackgroundTasks);
    await within(canvasElement).findByText('1 206 / 2 412');
  },
};

const cancelling = new CopyingLocalApi(mainFlowApi());

/** Step 1 again after she cancelled the copy, which discards the card whole (UC-14 V15). */
export const Cancelled: Story = {
  args: { api: cancelling },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    cancelling.fake.answer(
      '/media/get_card_import_result',
      done(resultOf({ media_recorded: 1206, media_copied: 1150 })),
    );
    await readTheCard(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Importar y verificar' }));
    cancelling.fake.announce(ShellList.BackgroundTasks);
    await canvas.findByText('1 206 / 2 412');
    await userEvent.click(canvas.getByRole('button', { name: 'Cancelar la importación' }));
    cancelling.release();
    await expect(await canvas.findByText(/^Importación de ST03_R4 cancelada/u)).toBeVisible();
  },
};

/** Step 3 once the card is imported, with the models that classify it (UC-14 main.4). */
export const Imported: Story = {
  args: { api: mainFlowApi() },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await userEvent.click(
      within(canvasElement).getByRole('button', { name: 'Importar y verificar' }),
    );
    await within(canvasElement).findByRole('heading', {
      level: 1,
      name: 'Tarjeta ST03_R4 importada',
    });
  },
};

/** The copy cut when the card reader came loose, and its task failed (UC-14 E3). */
export const CopyCut: Story = {
  args: {
    api: mainFlowApi()
      .answer('/media/import_card', { outcome: CallOutcome.CoreUnavailable })
      .answer('/media/get_card_import_result', done(CUT_RESULT))
      .answer('/desktop_shell/get_background_task', done(importTaskOf('Failed'))),
  },
  play: async ({ canvasElement }) => {
    await readTheCard(canvasElement);
    await userEvent.click(
      within(canvasElement).getByRole('button', { name: 'Importar y verificar' }),
    );
    await within(canvasElement).findByRole('heading', {
      level: 1,
      name: 'Se cortó la copia de ST03_R4',
    });
  },
};

/** The screen before anybody signs in, when PACHA cannot tell who imports. */
export const NoPerson: Story = { args: { signedIn: false } };
