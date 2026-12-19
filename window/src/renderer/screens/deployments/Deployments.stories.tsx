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
import { ROUTES, RouteTable } from '../../shell/routes.tsx';
import { Campaigns, type CampaignsProps, CampaignTab } from './CampaignsScreen.tsx';
import { DeploymentAccess, type FormValues, NEW_STATION } from './deployment-view.ts';
import {
  CAMERA,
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
        ROUTES.map((route) =>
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
