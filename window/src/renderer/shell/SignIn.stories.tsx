import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, fn, within } from 'storybook/test';

import { App } from '../App.tsx';
import { FakeLocalApi } from '../api/fake-local-api.ts';
import { CallOutcome } from '../api/local-api.ts';
import { DeferredSignIn, done, NORA, openedCore, SIGNED_IN_PATH } from '../api/sign-in-fixtures.ts';
import { WORK } from '../screens/background-work/texts.ts';
import { PAGE } from '../screens/import-card/texts.ts';
import { SIGN_UP_TEXTS } from '../screens/sign-up/texts.ts';
import { HOLD_TEXTS, SHELL_TEXTS } from './shell-texts.ts';

// Each story opens the screen of its address, and the address returns to none after it.
function atAddress(hash: string): () => () => void {
  return () => {
    window.location.hash = hash;
    return () => {
      window.location.hash = '';
    };
  };
}

// A founded computer: the core names Nora and lists no background work.
function foundedComputer(): FakeLocalApi {
  return openedCore()
    .answer(SIGNED_IN_PATH, done(NORA))
    .answer('/desktop_shell/list_background_tasks', { outcome: CallOutcome.Done, answer: [] });
}

const meta = {
  title: 'Shell/SignIn',
  component: App,
  args: { onHeavyWorkChange: fn() },
  beforeEach: atAddress(''),
} satisfies Meta<typeof App>;

export default meta;

type Story = StoryObj<typeof meta>;

/**
 * The first reading has not come yet: the frame keeps its sidebar and top bar and says that
 * PACHA looks for the person, where the screen would say that nobody is known.
 */
export const Loading: Story = {
  args: { api: new DeferredSignIn() },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole('heading', { level: 1, name: HOLD_TEXTS.loading.title }),
    ).toBeVisible();
  },
};

/** The wait in the dark mode. */
export const LoadingDark: Story = { ...Loading, globals: { mode: 'oscuro' } };

/** A computer with no founding and no sign-up: the sign-up opens as the first screen. */
export const NoPerson: Story = {
  args: { api: new FakeLocalApi().answer(SIGNED_IN_PATH, done(null)) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByRole('heading', {
        level: 1,
        name: SIGN_UP_TEXTS.join.title,
      }),
    ).toBeVisible();
    await expect(canvas.queryByRole('navigation', { name: SHELL_TEXTS.mainNavigation })).toBeNull();
  },
};

/** The core does not answer yet: the frame says so and asks again by itself. */
export const CoreDoesNotAnswer: Story = {
  args: { api: new FakeLocalApi() },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('heading', {
        level: 1,
        name: HOLD_TEXTS.unavailable.title,
      }),
    ).toBeVisible();
  },
};

/** The core's silence in the dark mode. */
export const CoreDoesNotAnswerDark: Story = { ...CoreDoesNotAnswer, globals: { mode: 'oscuro' } };

/** A person is known: the import screen shows its steps and the top bar shows the pill. */
export const Person: Story = {
  args: { api: foundedComputer() },
  beforeEach: atAddress('#/tarjetas'),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('list', { name: PAGE.stepsName })).toBeVisible();
    await expect(
      await canvas.findByRole('button', { name: new RegExp(WORK.title, 'u') }),
    ).toHaveTextContent(WORK.nothingRunning);
    await expect(canvas.queryByText(PAGE.noPersonTitle)).toBeNull();
  },
};

/** The person's frame in the dark mode. */
export const PersonDark: Story = { ...Person, globals: { mode: 'oscuro' } };
