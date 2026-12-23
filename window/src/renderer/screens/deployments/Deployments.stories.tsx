/**
 * The states of the screen «Campañas y despliegues» inside the application frame, with a fake
 * core that answers as UC-13's scenarios do. The journeys of `e2e/deployments.spec.ts` open
 * these stories, check each one with axe and compare the ones that the Figma draws with their
 * baselines.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, within } from 'storybook/test';
import { type ReactNode, useState } from 'react';

import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { Campaigns, type CampaignsProps, CampaignTab } from './CampaignsScreen.tsx';
import { DeploymentAccess, type FormValues, NEW_STATION } from './deployment-view.ts';
import {
  CAMERA,
  conflict,
  type DeploymentsCore,
  deploymentsApi,
  DEPLOYMENT,
  done,
  MEMBER,
  STATION,
  SURVEY,
  TODAY,
} from './fixtures.ts';

interface StoryProps extends Omit<CampaignsProps, 'today'> {
  /** The fake core of the story. */
  readonly api: DeploymentsCore;
}

// The address of the screen in the sidebar's group «Coordinar».
const CAMPAIGNS_ID = screenId('campanas');

// The sidebar's person card shows a person whose role grants the story's access; the names are
// invented (D-1082).
const PERSON_OF_ACCESS: Readonly<Record<DeploymentAccess, PersonCardProps>> = {
  [DeploymentAccess.Coordinator]: {
    name: 'Nora Salcedo',
    roles: 'Coordinadora',
    tone: AvatarTone.Amber,
  },
  [DeploymentAccess.Reader]: { name: 'Clara Benítez', roles: 'Experta', tone: AvatarTone.Amber },
};

function CampaignsInFrame({ api, ...props }: StoryProps): ReactNode {
  // The route draws the screen with the story's state, made once so the screen keeps its state
  // across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(CAMPAIGNS_ID).map((route) =>
          route.id === CAMPAIGNS_ID
            ? { ...route, Screen: () => <Campaigns {...props} today={TODAY} /> }
            : route,
        ),
      ),
  );
  const access = props.access ?? DeploymentAccess.Reader;
  return <ApplicationFrame routes={routes} api={api} person={PERSON_OF_ACCESS[access]} />;
}

const meta = {
  title: 'Screens/Deployments',
  component: CampaignsInFrame,
  parameters: { layout: 'fullscreen' },
  args: {
    api: deploymentsApi(),
    member: MEMBER,
    access: DeploymentAccess.Coordinator,
    tab: CampaignTab.Deployments,
  },
  // The frame opens the screen that the address names, so each story addresses the screen and
  // gives the address back when it ends.
  beforeEach: () => {
    window.location.hash = `#/${CAMPAIGNS_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof CampaignsInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

// A form that is ready to save, for a new station at the invented coordinates of the scenario of
// UC-13 E4; the story names the offset, so the screenshot reads alike on every computer.
const NEW_STATION_FORM: Partial<FormValues> = {
  camera: CAMERA.r205,
  station: NEW_STATION,
  stationCode: 'ST22',
  locationName: 'Mirador del cóndor',
  latitude: '-0,4291',
  longitude: '-78,5302',
  start: '2026-10-19T09:30',
  utcOffset: '-300',
  surveys: [SURVEY.m26],
  setUpBy: 'Nora Salcedo, Mateo Ibarra',
  delay: '30',
  capture: '3 fotos y video de 15 s',
  height: '0,45',
  tilt: '10',
  heading: '270',
  distance: '3',
};

// The same form for a station of the list, which holds no deployment that ended.
const LISTED_FORM: Partial<FormValues> = {
  ...NEW_STATION_FORM,
  station: STATION.st04,
  stationCode: '',
  locationName: '',
  latitude: '',
  longitude: '',
};

async function saveForm({ canvasElement }: { readonly canvasElement: HTMLElement }): Promise<void> {
  const page = within(canvasElement);
  await userEvent.click(await page.findByRole('button', { name: 'Guardar el despliegue' }));
}

/** The list with the first deployment's page, as a coordinator sees it (Listing, Retrieve). */
export const List: Story = {};

/** A deployment with its group, geometry and period without work (Retrieve). */
export const Grouped: Story = { args: { deployments: { selected: DEPLOYMENT.d0302 } } };

/** The list as an expert sees it: generalised positions, no name of a place and no act (QA-0). */
export const Expert: Story = {
  args: { api: deploymentsApi(true), access: DeploymentAccess.Reader },
};

/** The list narrowed to the deployments of one state. */
export const Filtered: Story = {
  args: {
    deployments: {
      filters: {
        survey: 'any',
        camera: 'any',
        state: 'Active',
        periodKind: 'any',
        from: '',
        to: '',
      },
    },
  },
};

/** No deployment yet. */
export const Empty: Story = {
  args: { api: deploymentsApi().answer('/field_register/list_deployments', done([])) },
};

/** The core does not answer. */
export const CoreUnavailable: Story = {
  args: {
    api: deploymentsApi().answer('/field_register/list_deployments', {
      outcome: 'core-unavailable',
    }),
  },
};

/** The person has not entered with her account yet. */
export const NoMember: Story = { args: { member: undefined } };

/** An annotator's role lists no deployments here (D-675). */
export const NoAccess: Story = { args: { access: undefined } };

/** The surveys part of the same screen, with the tabs (UC-35 Listing). */
export const SurveysTab: Story = { args: { tab: CampaignTab.Surveys } };

/** The form of a new deployment, empty (UC-13 Create). */
export const FormEmpty: Story = { args: { deployments: { form: { utcOffset: '-300' } } } };

/** The form of a new deployment at a new station, filled (UC-13 Create). */
export const Form: Story = { args: { deployments: { form: NEW_STATION_FORM } } };

/** A camera that is deployed elsewhere cannot take the deployment (UC-13 E1). */
export const CameraUnavailable: Story = {
  args: { deployments: { form: { ...NEW_STATION_FORM, camera: CAMERA.r202 } } },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByText(/Elige otra cámara\./)).toBeVisible();
  },
};

/** The dates overlap another deployment of the camera (UC-13 E2). */
export const Conflicts: Story = {
  args: {
    deployments: {
      form: { ...LISTED_FORM, camera: CAMERA.r207, start: '2026-03-10T09:30' },
    },
  },
  play: saveForm,
};

/** The coordinates are invalid, so the form names the longitude (UC-13 E4). */
export const CoordinatesRefused: Story = {
  args: { deployments: { form: { ...NEW_STATION_FORM, longitude: '300' } } },
  play: saveForm,
};

/** The longitude is far from the other deployments, and the person decides (UC-13 E4). */
export const CoordinatesFar: Story = {
  args: {
    deployments: { form: { ...NEW_STATION_FORM, latitude: '-0,3203', longitude: '78,1945' } },
  },
  play: saveForm,
};

/** The start falls before the period of the survey, so 4 nights count in none (UC-13 E5). */
export const OutsideSurveys: Story = {
  args: {
    deployments: {
      form: { ...LISTED_FORM, camera: CAMERA.r218, start: '2026-01-08T10:00' },
    },
  },
  play: saveForm,
};

/** The deployment saved, and the station's last deployment is proposed as its previous (V1). */
export const Previous: Story = {
  args: {
    deployments: { form: { ...LISTED_FORM, station: STATION.st16 } },
  },
  play: saveForm,
};

/** A placement that waits in Epicollect, which the form offers to register first (E15). */
export const EntryWaiting: Story = {
  args: {
    api: deploymentsApi().answer(
      '/field_register/get_existing_registration',
      done({
        registered_visit: null,
        registered_by: null,
        registered_at: null,
        entry_not_registered: 'e-1',
      }),
    ),
    deployments: { form: LISTED_FORM },
  },
  play: saveForm,
};

// The stories of the acts on a deployment, on the Active deployment of ST04.
const ACTIVE = { deployments: { selected: DEPLOYMENT.d0401 } };

// Opens one act from the buttons under the page, and returns the dialog, which sits in the body.
async function openAct(canvasElement: HTMLElement, name: string) {
  const group = await within(canvasElement).findByRole('group', {
    name: 'Acciones del despliegue',
  });
  // The undo button shows only once the core answered what it would change, so this waits.
  await userEvent.click(await within(group).findByRole('button', { name }));
  return within(await within(canvasElement.ownerDocument.body).findByRole('dialog'));
}

async function type(field: HTMLElement, value: string): Promise<void> {
  await userEvent.clear(field);
  await userEvent.type(field, value);
}

const deletedOffer = {
  deployment: {
    deployment: DEPLOYMENT.d0303,
    camera: CAMERA.r201,
    code: 'ST03 CAM 201 2026-01-08',
    end: null,
    place: {
      code: 'ST03',
      exact_coordinates: null,
      generalised_position: null,
      habitat: null,
      height: null,
      height_band: null,
      location_name: null,
    },
    start: '2026-01-08T15:30:00Z',
    state: 'Active',
    station: STATION.st03,
    trap_nights: 284,
  },
  needs_fix: true,
} as const;

// The core proposes to end a restored deployment when the camera's next one starts (D-674).
const endAtTheNextStart = {
  ended_at: '2026-10-10T15:00:00Z',
  new_readable_code: null,
  retrieval_result: null,
} as const;

// The conflicts say that RIV 201 went out again to ST04, so its open deployment is that one.
function deletedApi(): DeploymentsCore {
  return deploymentsApi()
    .wentOutAgain(DEPLOYMENT.d0302, {
      station: STATION.st04,
      code: 'ST04 CAM 201 2026-10-10',
      start: '2026-10-10T15:00:00Z',
    })
    .answer(
      '/field_register/list_deleted_deployments',
      done<'/field_register/list_deleted_deployments'>([deletedOffer]),
    )
    .answer(
      '/field_register/list_deployment_restore_conflicts',
      done<'/field_register/list_deployment_restore_conflicts'>([
        {
          kind: 'CameraUnavailable',
          camera_status: {
            camera: CAMERA.r201,
            state: 'Deployed',
            station: 'ST04',
            since: '2026-10-10',
          },
          conflicting_deployment: null,
          proposed_fix: endAtTheNextStart,
        },
        // The camera's later deployment also crosses the deleted one, which has no end.
        {
          kind: 'PeriodOverlap',
          camera_status: null,
          conflicting_deployment: {
            ...deletedOffer.deployment,
            deployment: DEPLOYMENT.d0302,
            code: 'ST04 CAM 201 2026-10-10',
            start: '2026-10-10T15:00:00Z',
            station: STATION.st04,
          },
          proposed_fix: endAtTheNextStart,
        },
      ]),
    );
}

// Opens the restore and types the day on which the camera left, as frame 789:105484 does.
async function openRestore(canvasElement: HTMLElement) {
  const page = within(canvasElement);
  await userEvent.click(await page.findByRole('button', { name: 'Ver borrados' }));
  await userEvent.click(await page.findByRole('button', { name: 'Restaurar ST03 · RIV 201' }));
  const dialog = within(await within(canvasElement.ownerDocument.body).findByRole('dialog'));
  await type(await dialog.findByLabelText('Fin de ST03 · RIV 201'), '2026-10-06T15:00');
  return dialog;
}

/** The page of an Active deployment with the buttons of its acts (frame 54:3887). */
export const Acts: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole('group', { name: 'Acciones del despliegue' }),
    ).toBeVisible();
  },
};

/** The end of a deployment whose only card cannot be read (frame 61:6494; UC-13 V5). */
export const EndCard: Story = {
  args: { ...ACTIVE, api: deploymentsApi().withoutMedia(DEPLOYMENT.d0401) },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Terminar');
    await userEvent.click(dialog.getByRole('radio', { name: 'Tarjeta perdida o ilegible' }));
    await type(dialog.getByLabelText('Fin'), '2026-10-19T11:20');
    await type(dialog.getByRole('textbox', { name: /Motivo/ }), 'La tarjeta no se puede leer');
  },
};

/** The banner after a retrieval that found the camera off (frame 786:105435; D-666). */
export const Ended: Story = {
  // The end changes the fake's deployment, so this story takes a core of its own.
  args: { ...ACTIVE, api: deploymentsApi() },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Terminar');
    await type(dialog.getByLabelText('Fin'), '2026-10-19T10:00');
    await userEvent.click(dialog.getByRole('radio', { name: 'Retiro con falla' }));
    await userEvent.click(dialog.getByRole('button', { name: 'Terminar' }));
    await expect(await within(canvasElement).findByText(/terminado\. Resultado/)).toBeVisible();
  },
};

/** The dialog that corrects a deployment (UC-13 Update). */
export const Correct: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    await openAct(canvasElement, 'Corregir');
  },
};

/** A period without work that covers imported media (frame 788:105279; UC-13 E12). */
export const PeriodWarning: Story = {
  args: {
    ...ACTIVE,
    api: deploymentsApi().answer(
      '/field_register/get_period_without_work_check',
      done<'/field_register/get_period_without_work_check'>({
        outside_deployment: false,
        overlapping_deployment: null,
        photo_count: 58,
        video_count: 1,
        nights_left_out: 7,
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Periodo sin trabajar');
    await type(dialog.getByLabelText(/No funcionó desde/), '2026-07-06');
    await type(dialog.getByLabelText(/Hasta/), '2026-07-13');
    await type(dialog.getByRole('textbox', { name: /Por qué/ }), 'La cámara se cayó');
    await userEvent.click(dialog.getByRole('button', { name: 'Registrar' }));
    await expect(await dialog.findByRole('button', { name: 'Registrar así' })).toBeVisible();
  },
};

/** A visit recorded by hand (frame 786:104945; UC-13 V11). */
export const Visit: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Añadir una visita');
    await type(dialog.getByLabelText('Fecha y hora'), '2026-06-16T10:00');
  },
};

/** A visit that waits in Epicollect, which the dialog offers to register instead (E15). */
export const VisitEntryWaiting: Story = {
  args: {
    ...ACTIVE,
    api: deploymentsApi().answer(
      '/field_register/get_existing_registration',
      done({
        registered_visit: null,
        registered_by: null,
        registered_at: null,
        entry_not_registered: 'e-1',
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Añadir una visita');
    await type(dialog.getByLabelText('Fecha y hora'), '2026-06-16T10:00');
    await userEvent.click(dialog.getByRole('button', { name: 'Anotar la visita' }));
    await expect(await dialog.findByRole('button', { name: 'Registrar la entrada' })).toBeVisible();
  },
};

/** The warning before a deployment with media is deleted (frame 61:6466; UC-13 E3). */
export const DeleteMedia: Story = {
  args: {
    ...ACTIVE,
    api: deploymentsApi().answer(
      '/field_register/get_deployment_deletion_warning',
      done<'/field_register/get_deployment_deletion_warning'>({
        photo_count: 1200,
        video_count: 30,
        answer_count: 2460,
        open_batch_holds: [
          { batch: 'RIV26-0903-4f2a', sequence_count: 21 },
          { batch: 'RIV26-0914-b81e', sequence_count: 14 },
        ],
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Borrar');
    await expect(await dialog.findByRole('button', { name: 'Borrar igual' })).toBeVisible();
  },
};

/** A restore whose camera went elsewhere (frame 789:105484; UC-13 E13). */
export const RestoreConflict: Story = {
  args: { api: deletedApi() },
  play: async ({ canvasElement }) => {
    const dialog = await openRestore(canvasElement);
    await expect(
      await dialog.findByRole('button', { name: 'Restaurar y terminarlo' }),
    ).toBeVisible();
  },
};

/** The restored deployment, with the undo of the restore (frame 789:105916). */
export const Restored: Story = {
  args: { api: deletedApi() },
  play: async ({ args, canvasElement }) => {
    const dialog = await openRestore(canvasElement);
    // The restore that the next click runs brings the deployment back into the lists, and only
    // then has an undo, so the button of the restored page shows once the restore ran.
    args.api
      .bringBack()
      .answer(
        '/field_register/list_deleted_deployments',
        done<'/field_register/list_deleted_deployments'>([]),
      )
      .answer(
        '/field_register/get_restore_outcome',
        done<'/field_register/get_restore_outcome'>({
          deployment: {
            deployment: DEPLOYMENT.d0303,
            camera: CAMERA.r201,
            end: '2026-10-06T20:00:00Z',
            media_count: 1884,
            trap_nights: 271,
          } as never,
          undo_available: true,
          undo_blocked_by: [],
          undo_changes: ['deleted_again', 'end_returns_open'],
        }),
      );
    await userEvent.click(await dialog.findByRole('button', { name: 'Restaurar y terminarlo' }));
    await expect(
      await within(canvasElement).findByRole('button', { name: 'Deshacer' }),
    ).toBeVisible();
  },
};

const replaced = {
  deployment: DEPLOYMENT.d0302,
  camera: CAMERA.r201,
  code: 'ST03 CAM 201',
  station: STATION.st04,
  end: '2026-05-15T14:00:00Z',
} as never;

function reopenApi(offered: boolean): DeploymentsCore {
  return deploymentsApi().answer(
    '/field_register/get_reopen_offer',
    done<'/field_register/get_reopen_offer'>({
      offer_available: offered,
      replaced_deployment: replaced,
      replaced_camera_status: {
        camera: CAMERA.r201,
        state: offered ? 'Registered' : 'Deployed',
        station: offered ? null : 'ST03',
        since: offered ? null : '2026-05-15',
      },
    }),
  );
}

function undoApi(blocked: boolean): DeploymentsCore {
  return deploymentsApi().answer(
    '/field_register/get_restore_outcome',
    done<'/field_register/get_restore_outcome'>({
      deployment: {} as never,
      undo_available: !blocked,
      undo_blocked_by: blocked ? ['PeriodWithoutWorkRecorded'] : [],
      undo_changes: ['deleted_again', 'end_returns:2026-10-06'],
    }),
  );
}

/** A lost or stolen camera (UC-13 V2). */
export const Lost: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    await openAct(canvasElement, 'Se perdió o la robaron');
  },
};

/** The end that leaves nights outside the surveys, with its figures (UC-13 E5). */
export const EndWarning: Story = {
  args: {
    ...ACTIVE,
    api: deploymentsApi()
      .answer(
        '/field_register/update_deployment',
        conflict<'/field_register/update_deployment'>('WarningNotConfirmed'),
      )
      .answer(
        '/field_register/get_survey_period_check',
        done<'/field_register/get_survey_period_check'>({
          nights_outside_all_surveys: 3,
          survey_periods: [
            {
              survey: SURVEY.m26,
              survey_name: 'Monitoreo 2026',
              period: { start: '2026-02-01', end: '2026-10-01' },
            },
          ],
        }),
      ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Terminar');
    await userEvent.click(dialog.getByRole('button', { name: 'Terminar' }));
    await expect(await dialog.findByRole('button', { name: 'Guardar así' })).toBeVisible();
  },
};

/** An end refused because it leaves out imported photos (UC-13 E6). */
export const RefusedMedia: Story = {
  args: {
    ...ACTIVE,
    api: deploymentsApi()
      .answer(
        '/field_register/update_deployment',
        conflict<'/field_register/update_deployment'>('DatesExcludeImportedMedia'),
      )
      .answer(
        '/media/get_media_time_bounds',
        done<'/media/get_media_time_bounds'>({
          first_medium_time: null,
          last_confirmed_medium_time: '2026-10-08T04:51:00Z',
          card: null,
        }),
      ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Terminar');
    await userEvent.click(dialog.getByRole('button', { name: 'Terminar' }));
    await expect(await dialog.findByRole('alert')).toBeVisible();
  },
};

/** A correction after another person saved the deployment (UC-13 E7). */
export const EditedMeanwhile: Story = {
  args: {
    ...ACTIVE,
    api: deploymentsApi().answer(
      '/field_register/update_deployment',
      conflict<'/field_register/update_deployment'>('DeploymentEditedMeanwhile'),
    ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Corregir');
    await type(dialog.getByLabelText('Retardo en segundos'), '10');
    await userEvent.click(dialog.getByRole('button', { name: 'Guardar los cambios' }));
    await expect(
      await within(canvasElement.ownerDocument.body).findByText(/Otra persona cambió/),
    ).toBeVisible();
  },
};

/** The surveys of a deployment (UC-35 E3). */
export const Surveys: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    await openAct(canvasElement, 'Cambiar sus campañas');
  },
};

/** A period without work outside the deployment (UC-13 E12). */
export const PeriodRefused: Story = {
  args: {
    ...ACTIVE,
    api: deploymentsApi().answer(
      '/field_register/get_period_without_work_check',
      done<'/field_register/get_period_without_work_check'>({
        outside_deployment: true,
        overlapping_deployment: null,
        photo_count: 0,
        video_count: 0,
        nights_left_out: 2,
      }),
    ),
  },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Periodo sin trabajar');
    await type(dialog.getByLabelText(/No funcionó desde/), '2026-07-06');
    await type(dialog.getByLabelText(/Hasta/), '2026-07-08');
    await userEvent.click(dialog.getByRole('button', { name: 'Registrar' }));
    await expect(await dialog.findByRole('alert')).toBeVisible();
  },
};

/** A card among several that was lost or cannot be read (UC-13 V12). */
export const CardProblem: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    await openAct(canvasElement, 'Tarjeta perdida o ilegible');
  },
};

/** Why an ended deployment has no media (UC-13 V5.1). */
export const Reason: Story = {
  args: {
    ...ACTIVE,
    api: deploymentsApi()
      .endedOn(DEPLOYMENT.d0401, '2026-10-01T15:00:00Z')
      .withoutMedia(DEPLOYMENT.d0401),
  },
  play: async ({ canvasElement }) => {
    await openAct(canvasElement, 'Anotar por qué no hay medios');
  },
};

/** The camera that a swap brings (UC-13 V11). */
export const VisitSwap: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Añadir una visita');
    await userEvent.click(dialog.getByRole('combobox', { name: /Acción/ }));
    await userEvent.click(
      await within(canvasElement.ownerDocument.body).findByRole('option', {
        name: 'Cambio de cámara',
      }),
    );
  },
};

/** A relocation to a station that is not in the list (UC-13 V11). */
export const VisitRelocation: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    const body = within(canvasElement.ownerDocument.body);
    const dialog = await openAct(canvasElement, 'Añadir una visita');
    await userEvent.click(dialog.getByRole('combobox', { name: /Acción/ }));
    await userEvent.click(await body.findByRole('option', { name: 'Reubicación' }));
    await userEvent.click(dialog.getByRole('combobox', { name: /Estación nueva/ }));
    await userEvent.click(await body.findByRole('option', { name: 'Una que no está en la lista' }));
  },
};

/** The deletion of a deployment without media (UC-13 Delete). */
export const DeleteEmpty: Story = {
  args: ACTIVE,
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Borrar');
    await expect(await dialog.findByText(/Sale de las listas/)).toBeVisible();
  },
};

/** The offer to reopen the deployment that this one replaced (UC-13 V17). */
export const ReopenOffered: Story = {
  args: { ...ACTIVE, api: reopenApi(true) },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Borrar');
    await expect(await dialog.findByRole('checkbox')).toBeVisible();
  },
};

/** Why the replaced deployment cannot be reopened (UC-13 V17.1). */
export const ReopenRefused: Story = {
  args: { ...ACTIVE, api: reopenApi(false) },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Borrar');
    await expect(await dialog.findByText(/no ofrece reabrir/)).toBeVisible();
  },
};

/** The changes that undoing a restore makes (UC-13 V10.2). */
export const Undo: Story = {
  args: { ...ACTIVE, api: undoApi(false) },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Deshacer la restauración');
    await expect(await dialog.findByText(/Recupera el fin/)).toBeVisible();
  },
};

/** An undo that something recorded since blocks (UC-13 V10.2). */
export const UndoBlocked: Story = {
  args: { ...ACTIVE, api: undoApi(true) },
  play: async ({ canvasElement }) => {
    const dialog = await openAct(canvasElement, 'Deshacer la restauración');
    await expect(await dialog.findByText(/depende de la restauración/)).toBeVisible();
  },
};
