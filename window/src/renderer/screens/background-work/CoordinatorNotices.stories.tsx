import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { done, MARIO, SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { BackgroundWorkTools, NOTICES_SCREEN } from './BackgroundWorkTools.tsx';
import {
  ACCESS,
  DRIVE_ACCESS,
  NOT_IN_DRIVE,
  NOT_SHARED,
  ADDED,
  aKindNotice,
  AWAITING_ROLE,
  CARD_NOTICES,
  COPIES_LOST,
  CoordinatorCore,
  type CoordinatorLists,
  KEPT,
  KEY,
  NEW_KEY,
  NORA_ID,
  NOW,
  nth,
  REFUSED_ACTS,
  REFUSED_KEY,
  SILENCE,
} from './fixtures.ts';
import { NoticesScreen } from './NoticesScreen.tsx';

// The notices at the fixtures' present, so «Hoy» stays the same on every day.
function NoticesAtNow(): ReactNode {
  return <NoticesScreen now={NOW} />;
}

const routes = new RouteTable([
  {
    id: NOTICES_SCREEN,
    group: ScreenGroup.MyWork,
    label: 'Avisos',
    icon: null,
    Screen: NoticesAtNow,
  },
]);

interface CoordinatorCaseProps extends CoordinatorLists {
  /** Whether the person is an annotator, whose roles hold no coordination. */
  readonly annotator?: boolean | undefined;
  /** Whether no core answers the list of the files that do not count. */
  readonly refusedUnanswered?: boolean | undefined;
}

/**
 * Draws the screen «Avisos» in the frame for the case's person.
 *
 * @param props - The case's lists and person.
 * @returns The frame, with the dialog open when the case holds cards.
 */
function CoordinatorCase({
  annotator = false,
  refusedUnanswered = false,
  ...lists
}: CoordinatorCaseProps): ReactNode {
  const api = new CoordinatorCore(lists);
  if (annotator) {
    api.answer(SIGNED_IN_PATH, done(MARIO));
  }
  if (refusedUnanswered) {
    api.answer('/synchronisation/list_refused_acts', { outcome: 'core-unavailable' });
  }
  return (
    <SignInProvider api={api}>
      <CurrentPersonProvider person={NORA_ID}>
        <ApplicationFrame
          routes={routes}
          api={api}
          person={{ name: 'Nora Salcedo', roles: 'Coordinador · experto', tone: AvatarTone.Amber }}
          tools={<BackgroundWorkTools now={NOW} />}
        />
      </CurrentPersonProvider>
    </SignInProvider>
  );
}

const meta = {
  title: 'Screens/CoordinatorNotices',
  component: CoordinatorCase,
  parameters: { layout: 'fullscreen' },
  // Each story starts with no card read, and at the address of «Avisos».
  beforeEach: () => {
    window.localStorage.clear();
    window.location.hash = '#/avisos';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof CoordinatorCase>;

export default meta;

type Story = StoryObj<typeof meta>;

/** UC-10 V6, E15 and E27: a new computer, a false signature and the item limit. */
export const Cards: Story = {
  args: { notices: CARD_NOTICES },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/Tania Rosero/u)).toBeVisible();
  },
};

/** The cards in the dark mode. */
export const CardsDark: Story = { ...Cards, globals: { mode: 'oscuro' } };

/** UC-10 E12, E15 and E9.1: a new key, a registration refused and acts that may count. */
export const NewKey: Story = {
  args: { notices: [NEW_KEY, REFUSED_KEY, KEPT] },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/La computadora de Bruno Salas/u)).toBeVisible();
  },
};

/** UC-10 E18 and E23: the files that no coordinator can count. */
export const RefusedFiles: Story = {
  args: { refused: REFUSED_ACTS },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/Bruno Salas con 2 registros/u)).toBeVisible();
  },
};

/** UC-10 E10: «Revisar el acceso» opens each folder and access. */
export const AccessReview: Story = {
  args: { notices: [ACCESS] },
  play: async ({ canvasElement }) => {
    await userEvent.click(
      await within(canvasElement).findByRole('button', { name: /^Revisar el acceso/u }),
    );
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/Bruno Salas/u)).toBeVisible();
  },
};

/** UC-10 E10 on a network drive, whose words name its permissions (D-812). */
export const AccessOnADrive: Story = {
  args: { notices: [DRIVE_ACCESS], onDrive: true },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByText(/quítalo en los permisos de la unidad/u),
    ).toBeVisible();
  },
};

/** UC-36 main-create.2: the folders that the coordinator shares in the storage herself. */
export const FoldersNotShared: Story = {
  args: { notices: [NOT_SHARED] },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByText(/No pudo compartir .* con Bruno Salas/u),
    ).toBeVisible();
  },
};

/** UC-36 main-create.2 on a shared drive, whose members the coordinators are (D-878). */
export const NewCoordinatorNotInDrive: Story = {
  args: { notices: [NOT_IN_DRIVE] },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByText(/No pudo agregar a Bruno Salas a la unidad/u),
    ).toBeVisible();
  },
};

/** The rows of «Avisos» once the dialog closes, with the files that do not count under them. */
export const Rows: Story = {
  args: { notices: [...CARD_NOTICES, ACCESS], refused: REFUSED_ACTS },
  play: async ({ canvasElement }) => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(nth(dialog.getAllByRole('button', { name: 'Cerrar' }), 0));
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('region', { name: 'Actos que no cuentan' })).toBeVisible();
    await expect(await canvas.findByText(/Tania Rosero añadió/u)).toBeVisible();
  },
};

// UC-10 E15.1, the second cause: a file whose key nobody registered.
const UNREGISTERED_FILE = aKindNotice('411', 'RecordFileRejected', {
  computer_key: KEY,
  reason: "no registration of the file's key reached this computer within a day",
});

/** UC-10 E15.1: the card of a file whose key nobody registered. */
export const UnregisteredKey: Story = {
  args: { notices: [UNREGISTERED_FILE] },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/no está registrada/u)).toBeVisible();
  },
};

/**
 * The rows that no card draws, under a notice already read: a member who waits for a role
 * (UC-10 E10.1) and a lost backup place (UC-15 V6.2).
 */
export const OtherRows: Story = {
  args: { notices: [AWAITING_ROLE, COPIES_LOST, { ...ADDED, read: true }] },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByText(/Tania Rosero espera un rol/u)).toBeVisible();
    await expect(await canvas.findByText(/Tania Rosero añadió/u)).toBeVisible();
  },
};

/** UC-10 E28: every member reads which checks stopped. */
export const SilentCoordinators: Story = {
  args: { notices: [SILENCE], annotator: true },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByText(/Están detenidos/u)).toBeVisible();
  },
};

/** The band when no core answers the files that do not count. */
export const RefusedUnavailable: Story = {
  args: { refusedUnanswered: true },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByText(/no pudo leer los actos que no cuentan/u),
    ).toBeVisible();
  },
};
