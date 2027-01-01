import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, fn, waitFor, within } from 'storybook/test';

import { App } from '../App.tsx';
import { CallOutcome, type LocalApi } from '../api/local-api.ts';
import { homeCore, NORA } from '../screens/home/fixtures.ts';
import { DISK_LOCK_NAMES } from '../screens/sign-up/texts.ts';
import { OPENING_TEXTS } from './opening-texts.ts';

const ADVICE = '/synchronisation/get_disk_lock_advice';
const RECOVER = '/desktop_shell/recover_background_work';

const REFUSED = {
  outcome: CallOutcome.Refused,
  refusal: { status: 500, body: { exception: 'CoreFault' } },
} as const;

// A core whose recovery never ends, so the screens stay held.
function recoveryUnderWay(): LocalApi {
  const core = homeCore(NORA);
  return {
    call: (path, input) =>
      path === RECOVER ? new Promise<never>(() => undefined) : core.call(path, input),
    onListChanged: core.onListChanged.bind(core),
  };
}

const meta = {
  title: 'Shell/Opening',
  component: App,
  args: { onHeavyWorkChange: fn() },
  beforeEach: () => {
    window.location.hash = '';
  },
} satisfies Meta<typeof App>;

export default meta;

type Story = StoryObj<typeof meta>;

/** PACHA checks the disk and recovers the work before any screen shows (UC-50 V3.1). */
export const Checking: Story = {
  args: { api: recoveryUnderWay() },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('heading', {
        level: 1,
        name: OPENING_TEXTS.checking.title,
      }),
    ).toBeVisible();
  },
};

/** The wait in the dark mode. */
export const CheckingDark: Story = { ...Checking, globals: { mode: 'oscuro' } };

/** The disk is not locked: the warning names the lock of this computer's system (UC-44 V7). */
export const DiskUnlocked: Story = {
  args: {
    api: homeCore(NORA).answer(ADVICE, { outcome: CallOutcome.Done, answer: 'DeviceEncryption' }),
  },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByRole('alert')).toHaveTextContent(
      OPENING_TEXTS.unlocked(DISK_LOCK_NAMES.DeviceEncryption),
    );
  },
};

/** The warning of the disk in the dark mode. */
export const DiskUnlockedDark: Story = { ...DiskUnlocked, globals: { mode: 'oscuro' } };

/** Both checks failed: the warning says what PACHA could not do, and the screens show. */
export const ChecksFailed: Story = {
  args: { api: homeCore(NORA).answer(ADVICE, REFUSED).answer(RECOVER, REFUSED) },
  play: async ({ canvasElement }) => {
    const warning = await within(canvasElement).findByRole('alert');
    await expect(warning).toHaveTextContent(OPENING_TEXTS.unreadDisk);
    // The answer about the recovery comes after the one about the disk, which opens the warning.
    await waitFor(() => expect(warning).toHaveTextContent(OPENING_TEXTS.notRecovered));
  },
};

/** The failed checks in the dark mode. */
export const ChecksFailedDark: Story = { ...ChecksFailed, globals: { mode: 'oscuro' } };
