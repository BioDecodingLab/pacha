/**
 * The states of the tab «Registro de campo», drawn in the application's frame, with the
 * invented cameras and stations of the fake core (D-1082).
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, within } from 'storybook/test';
import { type ReactNode, useState } from 'react';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { Campaigns, CampaignTab } from '../deployments/CampaignsScreen.tsx';
import { DeploymentAccess } from '../deployments/deployment-view.ts';
import {
  CHANGE,
  CONNECTED,
  DETAIL,
  FAR_DOUBT,
  DISCONNECTED,
  ID,
  LONE_VISIT_DOUBT,
  MEMBER,
  MIXED_CHANGES,
  ok,
  PREVIEW,
  REBUILD,
  refused,
  registerApi,
  SUGGESTIONS,
} from './fixtures.ts';
import { rememberMapping, rememberOffset } from './memory.ts';

const CAMPAIGNS_ID = screenId('campanas');

function RegisterInFrame({ api }: { readonly api: FakeLocalApi }): ReactNode {
  // The route is made once, so the screen keeps its state across renders.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(CAMPAIGNS_ID).map((route) =>
          route.id === CAMPAIGNS_ID
            ? {
                ...route,
                Screen: () => (
                  <Campaigns
                    member={MEMBER}
                    access={DeploymentAccess.Coordinator}
                    today="2026-10-19"
                    tab={CampaignTab.Register}
                  />
                ),
              }
            : route,
        ),
      ),
  );
  return (
    <ApplicationFrame
      routes={routes}
      api={api}
      person={{ name: 'Nora Salcedo', roles: 'Coordinadora', tone: AvatarTone.Amber }}
    />
  );
}

const meta = {
  title: 'Screens/Field register',
  component: RegisterInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: registerApi() },
  // The time zone is fixed, so a screenshot reads alike on every computer.
  beforeEach: () => {
    window.location.hash = `#/${CAMPAIGNS_ID}`;
    window.localStorage.clear();
    rememberOffset(-300);
    return () => {
      window.location.hash = '';
      window.localStorage.clear();
    };
  },
} satisfies Meta<typeof RegisterInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

type Play = NonNullable<Story['play']>;

// Dialogs are drawn outside the story's canvas, so the steps search the whole page.
const page = (canvas: HTMLElement) => within(canvas.ownerDocument.body);

const press = async (canvas: HTMLElement, name: string | RegExp): Promise<void> => {
  await userEvent.click(await page(canvas).findByRole('button', { name }));
};

const readFile: Play = async ({ canvasElement }) => {
  await userEvent.type(
    await page(canvasElement).findByLabelText('Ruta del archivo exportado'),
    '/home/nora/visitas-2026-10-21.csv',
  );
  await press(canvasElement, 'Leer el archivo');
};

// Fills the dates of the search dialog and reads the project's entries of that period.
const searchPeriod = async (canvas: HTMLElement): Promise<void> => {
  const form = await page(canvas).findByRole('dialog', { name: 'Importar desde Epicollect' });
  await userEvent.type(within(form).getByLabelText('Desde'), '2026-01-01');
  await userEvent.type(within(form).getByLabelText('Hasta'), '2026-10-19');
  await userEvent.click(within(form).getByRole('button', { name: 'Leer las entradas' }));
};

/** The connected project, the import of a file and the lists for the form. */
export const Connected: Story = {};

/** No project yet: PACHA asks for its name and client app (V8). */
export const Disconnected: Story = {
  args: {
    api: registerApi().answer('/field_register/get_epicollect_connection', ok(DISCONNECTED)),
  },
};

/** Epicollect refuses the client app, with the time of the last read (E9). */
export const Refused: Story = {
  args: {
    api: registerApi().answer(
      '/field_register/get_epicollect_connection',
      ok({ ...CONNECTED, failure: 'AccessRefused' }),
    ),
  },
};

/** The entries deleted in Epicollect, decided and shown before and after (V16). */
export const DeletedEntries: Story = {
  args: {
    api: registerApi().answer('/field_register/list_visits_deleted_in_epicollect', ok(SUGGESTIONS)),
  },
  play: async ({ canvasElement }) => {
    await userEvent.click(await page(canvasElement).findByRole('radio', { name: /Mover/ }));
    await press(canvasElement, 'Aceptar: conservarla');
    await expect(
      await page(canvasElement).findByRole('table', { name: /Así queda/ }),
    ).toBeVisible();
  },
};

/** The questions that differ from the saved mapping (E8). */
export const Questions: Story = {
  args: {
    api: registerApi().answer(
      '/field_register/list_changed_questions',
      ok([{ question: '14_Observaciones', change: 'New' }]),
    ),
  },
  play: async (context) => {
    await readFile(context);
    await expect(
      await page(context.canvasElement).findByRole('button', { name: 'Seguir' }),
    ).toBeVisible();
  },
};

// The questions of an invented form and what this computer saved for each, in the order of
// frame 128:12929, with one question that the form gained since.
const SAVED = [
  { question: '1_Accion', meaning: 'Action' },
  { question: '2_Fecha_y_hora', meaning: 'DateAndTime' },
  { question: '3_Encendida', meaning: 'CameraOn' },
  { question: '4_Tarjeta_que_sale', meaning: 'CardTakenOut' },
  { question: '5_Camara', meaning: 'Camera' },
  { question: '6_Nombre_de_la_estacion', meaning: 'StationName' },
  { question: '7_Fotos_de_control', meaning: 'ControlPhoto' },
] as const;

/** The page that matches each question with a datum of PACHA (V6, E8). */
export const Mapping: Story = {
  args: {
    api: registerApi()
      .answer(
        '/field_register/list_changed_questions',
        ok([{ question: '8_Observaciones', change: 'New' }]),
      )
      .answer(
        '/field_register/list_form_questions',
        ok(
          [...SAVED.map(({ question }) => question), '8_Observaciones'].map((title, index) => ({
            position: index + 1,
            title,
          })),
        ),
      ),
  },
  play: async ({ canvasElement }) => {
    rememberMapping(SAVED);
    await press(canvasElement, 'Buscar entradas nuevas');
    await searchPeriod(canvasElement);
    await userEvent.click(
      await page(canvasElement).findByRole('radio', { name: 'Emparejar con otra pregunta' }),
    );
    await press(canvasElement, 'Seguir');
    await expect(
      await page(canvasElement).findByRole('button', { name: 'Importar los despliegues' }),
    ).toBeEnabled();
  },
};

/** What the import would record, with a doubt and a typed station (V9, E14). */
export const Preview: Story = {
  play: async (context) => {
    await readFile(context);
    await expect(
      await page(context.canvasElement).findByRole('button', { name: /no tienen dudas/ }),
    ).toBeVisible();
  },
};

/** An entry changed in Epicollect, answer by answer (V14). */
export const Changed: Story = {
  args: {
    api: registerApi().answer('/field_register/list_visit_answer_changes', ok([CHANGE])),
  },
  play: async (context) => {
    await readFile(context);
    await userEvent.click(
      await page(context.canvasElement).findByRole('radio', { name: 'Tomar la de Epicollect' }),
    );
    await expect(
      await page(context.canvasElement).findByRole('table', { name: /Así queda/ }),
    ).toBeVisible();
  },
};

/**
 * Answers that both changed, that Epicollect emptied and that only she corrected, with a
 * camera that has no deployment to join (V14).
 */
export const ChangedWithoutDeployment: Story = {
  args: {
    api: registerApi()
      .answer('/field_register/list_visit_answer_changes', ok(MIXED_CHANGES))
      .answer(
        '/field_register/list_deployment_rebuilds',
        ok([{ ...REBUILD, doubts: [LONE_VISIT_DOUBT] }]),
      ),
  },
  play: async (context) => {
    await readFile(context);
    const takes = await page(context.canvasElement).findAllByRole('radio', {
      name: 'Tomar la de Epicollect',
    });
    for (const take of takes) {
      await userEvent.click(take);
    }
    await expect(
      await page(context.canvasElement).findByRole('table', { name: /Así queda/ }),
    ).toBeVisible();
  },
};

/** Entries that another computer registered first (E11). */
export const Conflict: Story = {
  args: {
    api: registerApi()
      .answer('/field_register/confirm_import', refused(409, 'EntryAlreadyRegistered'))
      .answer(
        '/field_register/get_existing_registration',
        ok({
          registered_visit: ID.visit,
          registered_by: MEMBER,
          registered_at: '2026-10-19T14:10:00Z',
          entry_not_registered: null,
        }),
      ),
  },
  play: async (context) => {
    await readFile(context);
    await press(context.canvasElement, /no tienen dudas/);
    await expect(
      await page(context.canvasElement).findByRole('button', { name: 'Volver a leer' }),
    ).toBeVisible();
  },
};

/** A file that PACHA cannot read, such as an Excel matrix (E10). */
export const Unreadable: Story = {
  args: {
    api: registerApi()
      .answer('/field_register/list_changed_questions', refused(500))
      .answer('/field_register/get_register_file_problem', ok('ExcelMatrix')),
  },
  play: async (context) => {
    await readFile(context);
    await expect(await page(context.canvasElement).findByRole('alert')).toBeVisible();
  },
};

/** PACHA's lists for the form's search questions (V15). */
export const Lists: Story = {
  play: async ({ canvasElement }) => {
    await press(canvasElement, 'Preparar las listas');
    await expect(
      await page(canvasElement).findByRole('dialog', { name: 'Listas para el formulario' }),
    ).toBeVisible();
  },
};

/** The surveys that the deployments of the import join (UC-13 V9, D-785). */
export const SurveyChoice: Story = {
  args: {
    api: registerApi().answer(
      '/field_register/list_surveys',
      ok([
        { survey: ID.survey, name: 'Monitoreo 2025' },
        { survey: ID.other, name: 'Monitoreo 2026' },
      ] as never),
    ),
  },
  play: async ({ canvasElement }) => {
    await expect(
      await page(canvasElement).findByRole('checkbox', { name: 'Monitoreo 2026' }),
    ).toBeVisible();
  },
};

/** The period that the search of the project's new entries reads (V9). */
export const Search: Story = {
  play: async ({ canvasElement }) => {
    await press(canvasElement, 'Buscar entradas nuevas');
    await expect(
      await page(canvasElement).findByRole('dialog', { name: 'Importar desde Epicollect' }),
    ).toBeVisible();
  },
};

/** The new client app of the connected project (V13). */
export const ReplaceClient: Story = {
  play: async ({ canvasElement }) => {
    await press(canvasElement, 'Cambiar el ID y el secreto del cliente');
    await expect(await page(canvasElement).findByRole('dialog')).toBeVisible();
  },
};

/** The question before PACHA lets the project go (V13). */
export const Disconnect: Story = {
  play: async ({ canvasElement }) => {
    await press(canvasElement, 'Desconectar');
    await expect(
      await page(canvasElement).findByRole('dialog', { name: 'Desconectar el proyecto' }),
    ).toBeVisible();
  },
};

/** A rebuild that waits for the date of a retrieval that no entry records (E14, V14). */
export const RebuildDoubt: Story = {
  args: {
    api: registerApi()
      .answer('/field_register/list_visit_answer_changes', ok([CHANGE]))
      .answer(
        '/field_register/list_deployment_rebuilds',
        ok([
          {
            ...REBUILD,
            doubts: [
              {
                doubt: ID.doubt,
                built_deployment: ID.deployment,
                kind: 'MissingRetrieval',
                reason: 'No hay un retiro antes de la siguiente colocación.',
                proposed_fix: 'Poner la fecha del retiro.',
                visit: null,
              },
            ],
          },
        ]),
      ),
  },
  play: async (context) => {
    await readFile(context);
    await userEvent.click(
      await page(context.canvasElement).findByRole('radio', { name: 'Tomar la de Epicollect' }),
    );
    await expect(
      await page(context.canvasElement).findByRole('table', { name: /Así queda/ }),
    ).toBeVisible();
  },
};

/** A recorded deployment without a retrieval, which her date or its last photo ends (E14.1). */
export const MissingRetrieval: Story = {
  args: {
    api: registerApi()
      .answer(
        '/field_register/get_import_preview',
        ok({
          ...PREVIEW,
          deployments: PREVIEW.deployments.slice(0, 1).map((built) => ({
            ...built,
            end: null,
            doubts: [
              {
                ...FAR_DOUBT,
                built_deployment: ID.deployment,
                kind: 'MissingRetrieval',
                reason: 'No hay un retiro antes de la siguiente colocación.',
                proposed_fix: 'Poner la fecha del retiro.',
              },
            ],
          })),
        }),
      )
      .answer('/field_register/get_deployment', ok({ ...DETAIL, media_count: 12 })),
  },
  play: async (context) => {
    await readFile(context);
    await expect(
      await page(context.canvasElement).findByText(/^Terminarlo en la última foto con/),
    ).toBeVisible();
  },
};
