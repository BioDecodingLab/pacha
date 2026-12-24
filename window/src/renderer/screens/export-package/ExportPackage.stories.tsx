/**
 * The states of the export screen inside the application frame, with a fake core that answers as
 * UC-11's flows do. The journeys of `e2e/export-package.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { ExportPackage } from './ExportPackage.tsx';
import {
  done,
  exportApi,
  ExportingCore,
  exportTask,
  MEMBER,
  PREVIEW,
  refused,
  WRITTEN,
} from './fixtures.ts';

interface StoryProps {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
  /** The person who uses PACHA, or none before she enters. */
  readonly member: PersonId | undefined;
}

// The address of the export screen, in the sidebar's group «Analizar».
const EXPORT_ID = screenId('exportar');

// The sidebar's person card shows an invented coordinator (D-1082).
const COORDINATOR: PersonCardProps = {
  name: 'Nora Salcedo',
  roles: 'Coordinadora',
  tone: AvatarTone.Amber,
};

const TASK = '77777777-8888-4999-8aaa-0000000000f1';

function ExportInFrame({ api, member }: StoryProps): ReactNode {
  // The export row draws the screen with the story's person, made once so the screen keeps its
  // state across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(EXPORT_ID).map((route) =>
          route.id === EXPORT_ID
            ? { ...route, Screen: () => <ExportPackage member={member} /> }
            : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={COORDINATOR} />;
}

const meta = {
  title: 'Screens/Export package',
  component: ExportInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: exportApi(), member: MEMBER },
  // The frame opens the screen that the address names, so each story addresses the export
  // screen and gives the address back when it ends.
  beforeEach: () => {
    window.location.hash = `#/${EXPORT_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ExportInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

// The menus, the lists and the dialog of the screen open in a portal at the end of the page,
// so a story reads them from the body.
// Fills step 1 as frame 58:5368 shows it: «Monitoreo 2025», its title and the destination. The
// licence of the photos stays empty, which is the state the frame draws.
async function fillStepOne(canvasElement: HTMLElement): Promise<void> {
  const canvas = within(canvasElement);
  await userEvent.click(await canvas.findByRole('button', { name: 'Alcance' }));
  await userEvent.click(
    await within(document.body).findByRole('menuitemcheckbox', {
      name: 'Monitoreo 2025 · feb–jun 2025',
    }),
  );
  await userEvent.keyboard('{Escape}');
  await userEvent.type(
    canvas.getByRole('textbox', { name: 'Título' }),
    'Cámaras del sendero norte, 2025',
  );
  await userEvent.type(canvas.getByRole('textbox', { name: 'Destino' }), 'D:\\Exportes');
  await canvas.findByDisplayValue(
    'Nora Salcedo (coordinadora); Instituto Andino de Fauna (editora)',
  );
}

async function chooseMediaLicence(canvasElement: HTMLElement): Promise<void> {
  await userEvent.click(
    within(canvasElement).getByRole('combobox', { name: 'Licencia de las fotos' }),
  );
  await userEvent.click(await within(document.body).findByRole('option', { name: 'CC BY-NC 4.0' }));
}

async function askForTheDialog(canvasElement: HTMLElement): Promise<void> {
  await fillStepOne(canvasElement);
  await chooseMediaLicence(canvasElement);
  await userEvent.click(within(canvasElement).getByRole('button', { name: 'Producir el paquete' }));
  await expect(
    await within(document.body).findByRole('dialog', { name: 'Antes de escribir el paquete' }),
  ).toBeVisible();
}

async function confirmTheDialog(): Promise<void> {
  const dialog = await within(document.body).findByRole('dialog', {
    name: 'Antes de escribir el paquete',
  });
  await userEvent.click(within(dialog).getByRole('button', { name: 'Producir el paquete' }));
}

// A core in which the export runs and ends as the arguments say, after the call of the window.
function exporting(
  state: 'Running' | 'Finished' | 'Failed',
  extra: Parameters<typeof exportTask>[2] = {},
): ExportingCore {
  return exportApi(new ExportingCore()).afterExport(
    '/desktop_shell/list_background_tasks',
    done([exportTask(TASK, state, extra)]),
  );
}

/** The form before she chooses anything, with the data licence that the organisation set. */
export const Form: Story = {};

/**
 * The form after she asks for the package without the licence of the photos, as frame 58:5368
 * draws it (E4).
 */
export const MissingLicence: Story = {
  args: {
    api: exportApi().answer(
      '/publication/list_export_problems',
      done([
        {
          kind: 'MetadataIncomplete',
          file: 'datapackage.json',
          field: 'media licence',
          message: 'the package has no media licence',
        },
      ]),
    ),
  },
  play: async ({ canvasElement }) => {
    await fillStepOne(canvasElement);
    await userEvent.click(
      within(canvasElement).getByRole('button', { name: 'Producir el paquete' }),
    );
    await expect(
      await within(canvasElement).findByText('Falta la licencia de las fotos.'),
    ).toBeVisible();
  },
};

/** The dialog that asks before PACHA writes, as frame 959:174266 draws it (main steps 2 and 3). */
export const BeforeWriting: Story = {
  play: async ({ canvasElement }) => {
    await askForTheDialog(canvasElement);
  },
};

/** The dialog of a package that leaves locked, with the note on the mark. */
export const BeforeWritingLocked: Story = {
  args: {
    api: exportApi().answer(
      '/publication/get_export_preview',
      done({ ...PREVIEW, package_marks: ['InternalPeople'] }),
    ),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole('switch', { name: /Incluir fotos con personas/u }),
    );
    await userEvent.type(canvas.getByLabelText('Contraseña del paquete'), 'una clave larga');
    await askForTheDialog(canvasElement);
  },
};

/** The page that waits while the core writes the package (main step 4). */
export const Writing: Story = {
  args: { api: exporting('Running', { units_done: 5, units_total: 12 }) },
  play: async ({ canvasElement }) => {
    await askForTheDialog(canvasElement);
    await confirmTheDialog();
    await expect(await within(canvasElement).findByText('Escribiendo el paquete…')).toBeVisible();
  },
};

/** The page «Paquete listo», as frame 58:5621 draws it (main step 4). */
export const Ready: Story = {
  args: {
    api: exporting('Finished').afterExport('/publication/list_exported_packages', done([WRITTEN])),
  },
  play: async ({ canvasElement }) => {
    await askForTheDialog(canvasElement);
    await confirmTheDialog();
    await expect(
      await within(canvasElement).findByRole('heading', { name: 'Paquete listo' }),
    ).toBeVisible();
  },
};

/** The same journey from a blank form, which the keyboard journey of the spec drives. */
export const Journey: Story = {
  args: {
    api: exporting('Finished').afterExport('/publication/list_exported_packages', done([WRITTEN])),
  },
};

/** The package fails the validation of Camtrap DP, and the band lists the errors (E3). */
export const ValidationFailed: Story = {
  args: {
    api: exporting('Failed', { failure: 'validation' }).afterExport(
      '/publication/list_export_problems',
      done([
        {
          kind: 'ValidationError',
          file: 'deployments.csv',
          field: 'deploymentID',
          message: 'the value is no unique identifier',
        },
        {
          kind: 'ValidationError',
          file: 'media.csv',
          field: null,
          message: 'the table has no row',
        },
      ]),
    ),
  },
  play: async ({ canvasElement }) => {
    await askForTheDialog(canvasElement);
    await confirmTheDialog();
    await expect(await within(canvasElement).findByText('El paquete no se escribió')).toBeVisible();
  },
};

/** Nothing of the scope reaches the evidence level, so no dialog opens. */
export const NothingReaches: Story = {
  args: {
    api: exportApi().answer('/publication/get_export_preview', done({ ...PREVIEW, packages: [] })),
  },
  play: async ({ canvasElement }) => {
    await fillStepOne(canvasElement);
    await chooseMediaLicence(canvasElement);
    await userEvent.click(
      within(canvasElement).getByRole('button', { name: 'Producir el paquete' }),
    );
    await expect(
      await within(canvasElement).findByText(/Nada alcanza el nivel de evidencia/u),
    ).toBeVisible();
  },
};

/** The core does not answer. */
export const CoreUnavailable: Story = {
  args: {
    api: exportApi().answer('/field_register/list_surveys', { outcome: 'core-unavailable' }),
  },
};

/** The person is not a coordinator. */
export const RoleRefused: Story = {
  args: { api: exportApi().answer('/field_register/list_surveys', refused(403)) },
};

/** Nobody has entered yet. */
export const NoMember: Story = { args: { member: undefined } };
