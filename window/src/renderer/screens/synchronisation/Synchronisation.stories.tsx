import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { Glyph } from '../../components/icons.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable, ScreenGroup } from '../../shell/routes.tsx';
import type { Role } from '../../api/sign-in.tsx';
import {
  AFTER_NEW_KEY,
  ANNOTATOR_ROLES,
  COORDINATOR_ROLES,
  ExchangeCore,
  FILE_MISSING,
  FULL,
  MEMBER,
  MIXED,
  NEVER,
  NEVER_UNPLANNED,
  NEW_KEY,
  NOT_FITTED,
  NOTHING_NEW,
  NOW,
  OFFLINE,
  OFFLINE_AN_HOUR,
  OFFLINE_COORDINATOR,
  PHOTOS_WAITING,
  REFUSED,
  refusedWith,
  type RequestStep,
  type Scenario,
  STOPPED,
  succeedsInto,
  SYNCHRONISED,
  UNSTAMPED,
  WAITING,
} from './fixtures.ts';
import { SynchronisationDialog } from './SynchronisationDialog.tsx';
import { SynchronisationTools } from './SynchronisationTools.tsx';
import { useExchange } from './use-exchange.ts';
import '../../../../.storybook/galleries.css';

interface CaseProps {
  /** What the fake core says; none for a core that does not answer. */
  readonly scenario?: Scenario | undefined;
  /** What a request does; none for a core that answers no request. */
  readonly step?: RequestStep | undefined;
  /** How the act of a new key ends; the core makes the key by default. */
  readonly keyResult?: OperationResult<'/synchronisation/make_computer_key'> | undefined;
  /** Whether a request waits for ever, so the dialog shows an exchange that runs. */
  readonly holds?: boolean | undefined;
  /** Whether nobody has entered with her account yet. */
  readonly signedOut?: boolean | undefined;
  /** The person's roles; an annotator by default. */
  readonly roles?: readonly Role[] | undefined;
}

// The core stays the same while a story's state changes, so the pill and the dialog read the
// same fake over the whole story.
function useCore({ scenario, step, holds, keyResult }: CaseProps): ExchangeCore | undefined {
  const [core] = useState(() => {
    if (scenario === undefined) {
      return undefined;
    }
    const made = new ExchangeCore(scenario, step, holds);
    if (keyResult !== undefined) {
      made.answerNewKeyWith(keyResult);
    }
    return made;
  });
  return core;
}

// A core that answers nothing, as the window finds it before the core starts.
const SILENT = {
  call: () => Promise.resolve({ outcome: 'core-unavailable' as const }),
  onListChanged: () => () => undefined,
};

/** The dialog open on its own, as each state of the frames draws it. */
function OpenDialog({ roles }: { readonly roles: readonly Role[] }): ReactNode {
  const exchange = useExchange(roles);
  return (
    <SynchronisationDialog open exchange={exchange} onOpenChange={() => undefined} now={NOW} />
  );
}

function DialogCase(props: CaseProps): ReactNode {
  const core = useCore(props);
  return (
    <LocalApiProvider api={core ?? SILENT}>
      <CurrentPersonProvider person={MEMBER}>
        <OpenDialog roles={props.roles ?? ANNOTATOR_ROLES} />
      </CurrentPersonProvider>
    </LocalApiProvider>
  );
}

const meta = {
  title: 'Screens/Synchronisation',
  component: DialogCase,
  parameters: { layout: 'fullscreen' },
} satisfies Meta<typeof DialogCase>;

export default meta;

type Story = StoryObj<typeof meta>;

/** UC-10 main flow and V1: the last exchange succeeded; frame 51:2790. */
export const Synchronised: Story = {
  args: { scenario: SYNCHRONISED },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText('Sincronizado a las 10:42')).toBeVisible();
    await expect(dialog.getByText('vacía')).toBeVisible();
  },
};

/** A success while four records wait for the next send. */
export const Waiting: Story = {
  args: { scenario: WAITING },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText('4 registros')).toBeVisible();
  },
};

/** A success that sent nothing, received nothing and changed no field. */
export const NothingNew: Story = {
  args: { scenario: NOTHING_NEW },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText('nada nuevo')).toBeVisible();
  },
};

/** The singular forms and a field that changed to a state other than Final. */
export const Mixed: Story = {
  args: { scenario: MIXED },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/1 campo llegó a Final/u)).toBeVisible();
  },
};

/** UC-10 V3: the records went up and 2 412 photos wait for a better connection. */
export const PhotosWaiting: Story = {
  args: { scenario: PHOTOS_WAITING },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/2\s412 fotos/u)).toBeVisible();
    await userEvent.click(dialog.getByRole('switch', { name: /Solo registros ahora/u }));
    await expect(dialog.getByRole('switch', { name: /Solo registros ahora/u })).toBeChecked();
  },
};

/** UC-10 V2: a computer that never synchronised shows its key and what it will receive. */
export const FirstTime: Story = {
  args: { scenario: NEVER, step: succeedsInto(SYNCHRONISED) },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText('unos 3 minutos')).toBeVisible();
  },
};

/** UC-10 V2 when the core cannot read the sizes in the cloud. */
export const FirstTimeUnplanned: Story = {
  args: { scenario: NEVER_UNPLANNED },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText('PACHA aún no sabe cuánto va a recibir.')).toBeVisible();
  },
};

/** UC-10 E1: the cloud cannot be reached; the last success was at 8:12 and 23 answers wait. */
export const Offline: Story = {
  args: { scenario: OFFLINE },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText('a las 8:12')).toBeVisible();
    await expect(dialog.getByText('23 registros')).toBeVisible();
  },
};

/** UC-10 E1 for a coordinator, whom the outbox summary does not admit: no time offline. */
export const OfflineCoordinator: Story = {
  args: { scenario: OFFLINE_COORDINATOR, roles: COORDINATOR_ROLES },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText('23 registros')).toBeVisible();
  },
};

/** UC-10 E3: the store is full; frame 755:103675. */
export const StoreFull: Story = {
  args: { scenario: FULL },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText('a las 10:35:22')).toBeVisible();
  },
};

/** UC-10 E3: the store refuses this computer. */
export const StoreRefused: Story = {
  args: { scenario: REFUSED },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(
      await dialog.findByText('La nube no acepta los archivos de esta computadora.'),
    ).toBeVisible();
  },
};

/** UC-10 E2: the last exchange stopped halfway. */
export const StoppedHalfway: Story = {
  args: { scenario: STOPPED },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/Nada incompleto se aplicó/u)).toBeVisible();
  },
};

/** UC-10 E12: a restored computer asks for a new key; frame 754:102443. */
export const NewKeyNeeded: Story = {
  args: { scenario: NEW_KEY, step: succeedsInto(AFTER_NEW_KEY) },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/^Si enviara, habría dos archivos/u)).toBeVisible();
  },
};

/** UC-10 E12 once the person made the key and the exchange ran; frame 754:103150. */
export const NewKeyMade: Story = {
  args: { scenario: NEW_KEY, step: succeedsInto(AFTER_NEW_KEY) },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('button', { name: 'Crear una llave nueva' }));
    await expect(await dialog.findByText(/^Lo que la nube ya tenía/u)).toBeVisible();
  },
};

/** UC-10 E12 when the exchange that follows the new key gets no answer. */
export const NewKeyUnanswered: Story = {
  args: { scenario: NEW_KEY },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('button', { name: 'Crear una llave nueva' }));
    await expect(await dialog.findByRole('alert')).toHaveTextContent(/No llegó respuesta/u);
  },
};

/** UC-10 E12 and E3.1: the cloud store does not answer, so the core makes no key. */
export const NewKeyNotMade: Story = {
  args: {
    scenario: NEW_KEY,
    keyResult: {
      outcome: CallOutcome.Refused,
      refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    },
  },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('button', { name: 'Crear una llave nueva' }));
    await expect(await dialog.findByRole('alert')).toHaveTextContent(/necesita la nube/u);
  },
};

/** UC-10 E14: the report names a file missing from a computer's series; frame 754:104260. */
export const FileMissing: Story = {
  args: { scenario: FILE_MISSING },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/^El archivo 0003 de la computadora/u)).toBeVisible();
  },
};

/** UC-10 E7: the photos of a batch did not fit; frame 237:29488. */
export const NotFitted: Story = {
  args: { scenario: NOT_FITTED },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(
      await dialog.findByText(/^Las fotos del lote RIV25-1002-7f3a piden/u),
    ).toBeVisible();
  },
};

/** UC-10 E11 on a coordinator's computer: a file a day without its stamps; frame 756:104529. */
export const Unstamped: Story = {
  args: { scenario: UNSTAMPED, roles: COORDINATOR_ROLES },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/^El archivo 0003 de la computadora/u)).toBeVisible();
  },
};

/** The six steps of an exchange in plain words, which «Ver los seis pasos» opens (D-583). */
export const SixSteps: Story = {
  args: { scenario: SYNCHRONISED },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('button', { name: 'Ver los seis pasos' }));
    await expect(await dialog.findByText('Informar.')).toBeVisible();
  },
};

/** The request is under way: the button is busy and a line says so. */
export const Working: Story = {
  args: { scenario: SYNCHRONISED, step: succeedsInto(SYNCHRONISED), holds: true },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('button', { name: 'Sincronizar ahora' }));
    await expect(await dialog.findByRole('status')).toHaveTextContent(/PACHA está sincronizando/u);
  },
};

/** The core refuses the request because the store filled meanwhile (E3). */
export const RequestRefused: Story = {
  args: {
    scenario: SYNCHRONISED,
    step: refusedWith(FULL, { status: 507, body: { exception: 'CloudNeeded', store: 'Full' } }),
  },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await userEvent.click(await dialog.findByRole('button', { name: 'Sincronizar ahora' }));
    await expect(await dialog.findByRole('alert')).toHaveTextContent(/El núcleo no aceptó/u);
  },
};

/** The dialog while no core answers. */
export const CoreUnavailable: Story = {
  args: { scenario: undefined },
  play: async () => {
    const dialog = within(await within(document.body).findByRole('dialog'));
    await expect(await dialog.findByText(/PACHA todavía no responde/u)).toBeVisible();
  },
};

// A stand-in home screen, since the home arrives with its own task.
function Home(): ReactNode {
  return <h1 className="frame-story__screen">Inicio</h1>;
}

const routes = new RouteTable([
  {
    id: screenId('inicio'),
    group: ScreenGroup.MyWork,
    label: 'Inicio',
    icon: <Glyph name="square" />,
    Screen: Home,
  },
]);

function FrameCase(props: CaseProps): ReactNode {
  const core = useCore(props);
  return (
    <CurrentPersonProvider person={props.signedOut === true ? undefined : MEMBER}>
      <ApplicationFrame
        routes={routes}
        api={core ?? SILENT}
        person={{ name: 'Nora Salcedo', roles: 'Coordinadora · experta', tone: AvatarTone.Amber }}
        tools={<SynchronisationTools roles={props.roles ?? ANNOTATOR_ROLES} now={NOW} />}
      />
    </CurrentPersonProvider>
  );
}

// Each story opens the screen of its address, and the address returns to none after it.
function atHome(): () => () => void {
  return () => {
    window.location.hash = '#/inicio';
    return () => {
      window.location.hash = '';
    };
  };
}

/** The pill of a computer that is synchronised, in the top bar; frame 395:691. */
export const TopBar: StoryObj<typeof FrameCase> = {
  render: (args) => <FrameCase {...args} />,
  args: { scenario: SYNCHRONISED },
  beforeEach: atHome(),
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('button', { name: /^Sincronizado ?\./u }),
    ).toBeVisible();
  },
};

/** The pill of a computer that works offline for an hour with two answers waiting; frame 62:8867. */
export const TopBarOffline: StoryObj<typeof FrameCase> = {
  ...TopBar,
  args: { scenario: OFFLINE_AN_HOUR },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('button', {
        name: /^Sin conexión · 1 h · 2 por enviar ?\./u,
      }),
    ).toBeVisible();
  },
};

/** The pill while the store is full and four records wait. */
export const TopBarFull: StoryObj<typeof FrameCase> = {
  ...TopBar,
  args: { scenario: FULL },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('button', { name: /^Nube llena · 4 por enviar ?\./u }),
    ).toBeVisible();
  },
};

/** The pill while no core answers. */
export const TopBarUnanswered: StoryObj<typeof FrameCase> = {
  ...TopBar,
  args: { scenario: undefined },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('button', { name: /^Sincronización ?\./u }),
    ).toBeVisible();
  },
};

/** The top bar before a person enters with her account: no pill. */
export const TopBarSignedOut: StoryObj<typeof FrameCase> = {
  ...TopBar,
  args: { scenario: SYNCHRONISED, signedOut: true },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('heading', { name: 'Inicio' }),
    ).toBeVisible();
  },
};
