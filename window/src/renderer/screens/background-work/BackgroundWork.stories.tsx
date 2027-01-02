import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, userEvent, waitFor, within } from 'storybook/test';

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { done as signedIn, MARIO, SIGNED_IN_PATH } from '../../api/sign-in-fixtures.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { Glyph } from '../../components/icons.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import { BackgroundWorkDialog } from './BackgroundWorkDialog.tsx';
import { BackgroundWorkTools, NOTICES_SCREEN } from './BackgroundWorkTools.tsx';
import {
  CANCEL_TASKS,
  CANCELLED_UPLOAD,
  FAILED_DOWNLOAD,
  FAILED_TASKS,
  MAIN_TASKS,
  MEMBER,
  NOTICES,
  NOW,
  RESTARTED_TASKS,
  RETRY_TASKS,
  WAITING_TASKS,
} from './fixtures.ts';
import { NoticesScreen } from './NoticesScreen.tsx';
import type { BackgroundTask } from './task-view.ts';
import { useBackgroundWork } from './use-background-work.ts';
import '../../../../.storybook/galleries.css';

/** How the fake core of a story answers, besides the list of tasks. */
const CoreCase = {
  /** The notices list, and the warning of an evaluation counts 14 hours (UC-50 V1.1). */
  Answers: 'answers',
  /** The core refuses every act on a task, as when the task changed meanwhile. */
  RefusesActs: 'refuses-acts',
  /** No core answers the warning of a cancel. */
  WarningUnanswered: 'warning-unanswered',
  /** The core lists no notice. */
  NoNotices: 'no-notices',
  /** No core answers the notices. */
  NoticesUnanswered: 'notices-unanswered',
  /** No core answers a mark of reading. */
  MarkUnanswered: 'mark-unanswered',
} as const;

type CoreCase = (typeof CoreCase)[keyof typeof CoreCase];

const REFUSED = {
  outcome: 'refused',
  refusal: { status: 404, body: { exception: 'UnknownIdentifier' } },
} as const;

function coreWith(tasks: readonly BackgroundTask[] | undefined, core: CoreCase): FakeLocalApi {
  // The list stays as it was after a restart, as on the real core until the next exchange.
  const api = new FakeLocalApi().answer('/media/restart_photo_transfer', {
    outcome: 'done',
    answer: undefined,
  });
  // An annotator's notices hold no coordinator's card, whose stories are in
  // CoordinatorNotices.stories.tsx.
  api.answer(SIGNED_IN_PATH, signedIn(MARIO));
  if (core !== CoreCase.NoticesUnanswered) {
    api.answer('/desktop_shell/list_notices', {
      outcome: 'done',
      answer: core === CoreCase.NoNotices ? [] : [...NOTICES],
    });
  }
  if (core !== CoreCase.WarningUnanswered) {
    api.answer('/desktop_shell/get_cancel_warning', {
      outcome: 'done',
      answer: { hours_thrown_away: 'PT14H' },
    });
  }
  if (core === CoreCase.RefusesActs) {
    api
      .answer('/desktop_shell/retry_task', REFUSED)
      .answer('/desktop_shell/dismiss_task', REFUSED)
      .answer('/desktop_shell/cancel_task', REFUSED);
  }
  return tasks === undefined
    ? api
    : api.answer('/desktop_shell/list_background_tasks', { outcome: 'done', answer: [...tasks] });
}

/** The dialog open on its own, as each case screen of UC-50 draws it. */
function OpenDialog(): ReactNode {
  const work = useBackgroundWork();
  return <BackgroundWorkDialog open work={work} now={NOW} onOpenChange={() => undefined} />;
}

interface CaseProps {
  /** The tasks that the fake core lists, or none for a core that does not answer. */
  readonly tasks?: readonly BackgroundTask[] | undefined;
  /** How the fake core answers besides the tasks; it answers everything by default. */
  readonly core?: CoreCase | undefined;
}

/**
 * Draws the dialog over a fake core that lists the case's tasks.
 *
 * @param props - The case's tasks and how its core answers.
 * @returns The open dialog.
 */
function DialogCase({ tasks, core = CoreCase.Answers }: CaseProps): ReactNode {
  return (
    <LocalApiProvider api={coreWith(tasks, core)}>
      <CurrentPersonProvider person={MEMBER}>
        <OpenDialog />
      </CurrentPersonProvider>
    </LocalApiProvider>
  );
}

const meta = {
  title: 'Screens/BackgroundWork',
  component: DialogCase,
  parameters: { layout: 'fullscreen' },
} satisfies Meta<typeof DialogCase>;

export default meta;

type Story = StoryObj<typeof meta>;

/** UC-50 main flow: the finished import, the model on its card, the upload and the sync. */
export const MainFlow: Story = {
  args: { tasks: MAIN_TASKS },
  play: async () => {
    const dialog = await within(document.body).findByRole('dialog');
    await expect(await within(dialog).findAllByRole('listitem')).toHaveLength(4);
  },
};

/** The filter «Fallidas» of the main flow, which holds no task. */
export const EmptyFilter: Story = {
  args: { tasks: MAIN_TASKS },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('radio', { name: 'Fallidas 0' }));
    await expect(await dialog.findByText('No hay tareas en esta lista.')).toBeVisible();
  },
};

/** UC-50 V1: a cancelled training run, an evaluation, a discarded dataset, a sync, an archive. */
export const Cancelled: Story = { args: { tasks: CANCEL_TASKS } };

/** UC-50 V1.1: «Cancelar» on an evaluation warns of the 14 hours of runs it throws away. */
export const CancelWarning: Story = {
  args: { tasks: CANCEL_TASKS },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('button', { name: 'Cancelar: Evaluación' }));
    await expect(await dialog.findByRole('alert')).toHaveTextContent(
      'Si la cancelas, se pierden 14 horas de ejecuciones ya terminadas.',
    );
    await expect(dialog.getByRole('button', { name: 'Cancelar la evaluación' })).toBeVisible();
  },
};

/** UC-50 V1.1 when no core answers the warning: the band says so, and nothing is cancelled. */
export const CancelWarningUnanswered: Story = {
  args: { tasks: CANCEL_TASKS, core: CoreCase.WarningUnanswered },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('button', { name: 'Cancelar: Evaluación' }));
    await expect(await dialog.findByRole('alert')).toHaveTextContent(/no canceló la tarea/u);
  },
};

/** The band of an act that the core refuses: a retry of a download that changed meanwhile. */
export const ActRefused: Story = {
  args: { tasks: FAILED_TASKS, core: CoreCase.RefusesActs },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(
      await dialog.findByRole('button', { name: 'Reintentar: Descarga de fotos' }),
    );
    await expect(await dialog.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo hacerlo. La lista muestra la tarea como está ahora.',
    );
  },
};

/** UC-50 V2 and E2: an export that starts again, and one that stops at its safe point. */
export const Retried: Story = { args: { tasks: RETRY_TASKS } };

/** UC-50 E1 and V4: a failed download, an interrupted import, a dismissed upload, a wait. */
export const Failed: Story = { args: { tasks: FAILED_TASKS } };

/** The dialog in the dark mode. */
export const FailedDark: Story = { args: { tasks: FAILED_TASKS }, globals: { mode: 'oscuro' } };

/** UC-50 V3: PACHA opened again after a power cut, two tasks interrupted and two going on. */
export const Restarted: Story = { args: { tasks: RESTARTED_TASKS } };

/** UC-50 V5: a cancelled upload, with its photos complete and «Empezar otra vez». */
export const CancelledTransfer: Story = { args: { tasks: [CANCELLED_UPLOAD] } };

/** UC-50 V5.1 once the core accepted the restart: the row says when the transfer goes on. */
export const RestartAccepted: Story = {
  args: { tasks: [CANCELLED_UPLOAD] },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(
      await dialog.findByRole('button', { name: 'Empezar otra vez: Subida de fotos' }),
    );
    await expect(await dialog.findByText(/sigue con la próxima sincronización/u)).toBeVisible();
    await expect(dialog.queryByRole('button', { name: /Empezar otra vez/u })).toBeNull();
  },
};

/** UC-50 E1: a download that failed, with what it kept. */
export const FailedDownload: Story = { args: { tasks: [FAILED_DOWNLOAD] } };

/** The dialog while no core answers. */
export const CoreUnavailable: Story = { args: { tasks: undefined } };

// The notices at the fixtures' present, so «Hoy» and «Ayer» stay the same on every day.
function NoticesAtNow(): ReactNode {
  return <NoticesScreen now={NOW} />;
}

// A stand-in home screen, since the home arrives with its own task.
function Home(): ReactNode {
  return <h1 className="frame-story__screen">Inicio</h1>;
}

/** The home of the frame and the notices that the bell opens, which the sidebar does not list. */
const routes = new RouteTable([
  {
    id: screenId('inicio'),
    group: ScreenGroup.MyWork,
    label: 'Inicio',
    icon: <Glyph name="square" />,
    Screen: Home,
  },
  {
    id: NOTICES_SCREEN,
    group: ScreenGroup.MyWork,
    label: 'Avisos',
    icon: null,
    Screen: NoticesAtNow,
    listed: false,
  },
]);

interface FrameCaseProps extends CaseProps {
  /** Whether nobody has entered with her account yet, which the application shows today. */
  readonly signedOut?: boolean | undefined;
}

/**
 * Draws the application frame with the pill and the bell at the end of its top bar.
 *
 * @param props - The case's tasks, how its core answers and whether a person has entered.
 * @returns The frame.
 */
function FrameCase({
  tasks,
  core = CoreCase.Answers,
  signedOut = false,
}: FrameCaseProps): ReactNode {
  const api = coreWith(tasks, core);
  return (
    <SignInProvider api={api}>
      <CurrentPersonProvider person={signedOut ? undefined : MEMBER}>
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

// Each story opens the screen of its address, and the address returns to none after it.
function atAddress(hash: string): () => () => void {
  return () => {
    window.location.hash = hash;
    return () => {
      window.location.hash = '';
    };
  };
}

/** The top bar's pill and bell on the home: the model runs over a card (QA-1). */
export const TopBar: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: MAIN_TASKS },
  beforeEach: atAddress('#/inicio'),
};

/** A list whose tasks only wait, so the pill says so with a ring that does not turn (QA-1). */
export const TopBarWaiting: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: WAITING_TASKS },
  beforeEach: atAddress('#/inicio'),
};

/** The top bar over a cancelled upload, for the keyboard path that starts it again. */
export const TopBarCancelledTransfer: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: [CANCELLED_UPLOAD] },
  beforeEach: atAddress('#/inicio'),
};

/** The notices of UC-51 V2, unread first, which the bell opens. */
export const Notices: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: MAIN_TASKS },
  beforeEach: atAddress('#/avisos'),
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('heading', { level: 2, name: 'Hoy' }),
    ).toBeVisible();
  },
};

/** The notices in the dark mode. */
export const NoticesDark: StoryObj<typeof FrameCase> = {
  ...Notices,
  globals: { mode: 'oscuro' },
};

/** The top bar before a person enters with her account: the bell alone, as the application is today. */
export const TopBarSignedOut: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: MAIN_TASKS, signedOut: true },
  beforeEach: atAddress('#/inicio'),
};

/** The notices when nothing waits unread. */
export const NoticesEmpty: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: MAIN_TASKS, core: CoreCase.NoNotices },
  beforeEach: atAddress('#/avisos'),
};

/** The notices while no core answers. */
export const NoticesUnanswered: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: MAIN_TASKS, core: CoreCase.NoticesUnanswered },
  beforeEach: atAddress('#/avisos'),
};

/** The notices before a person enters with her account. */
export const NoticesSignedOut: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: MAIN_TASKS, signedOut: true },
  beforeEach: atAddress('#/avisos'),
};

/** The band after «Marcar todo como leído» finds no core to answer it. */
export const NoticesMarkFailed: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { tasks: MAIN_TASKS, core: CoreCase.MarkUnanswered },
  beforeEach: atAddress('#/avisos'),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const markAll = await canvas.findByRole('button', { name: 'Marcar todo como leído' });
    // The button stays disabled until the unread notices arrive, so an earlier press would do
    // nothing (D-1119).
    await waitFor(() => expect(markAll).toBeEnabled());
    await userEvent.click(markAll);
    await expect(await canvas.findByRole('alert')).toHaveTextContent(
      'PACHA no pudo marcar los avisos. Inténtalo otra vez.',
    );
  },
};
