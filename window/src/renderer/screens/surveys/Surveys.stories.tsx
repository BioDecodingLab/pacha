/**
 * The states of the surveys screen inside the application frame, with a fake core that answers
 * as UC-35's scenarios do. The journeys of `e2e/surveys.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import {
  conflict,
  DELETED,
  done,
  EXPERT_SURVEY,
  keepingContributors,
  MEMBER,
  neverSaving,
  READER_SURVEY,
  REMOVAL_CHANGE,
  SURVEY,
  surveysApi,
  TODAY,
} from './fixtures.ts';
import { Surveys, type SurveysProps } from './Surveys.tsx';
import { SurveyAccess } from './survey-view.ts';

interface StoryProps extends Omit<SurveysProps, 'today'> {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
}

// The address of the surveys screen, the first row of the sidebar's group «Coordinar».
const SURVEYS_ID = screenId('campanas');

// The sidebar's person card shows a person whose role grants the story's access, as frame
// 704:97954 shows the expert beside her banner; the names are invented (D-1082).
const PERSON_OF_ACCESS: Readonly<Record<SurveyAccess, PersonCardProps>> = {
  [SurveyAccess.Coordinator]: {
    name: 'Nora Salcedo',
    roles: 'Coordinadora',
    tone: AvatarTone.Amber,
  },
  [SurveyAccess.Expert]: { name: 'Clara Benítez', roles: 'Experta', tone: AvatarTone.Amber },
  [SurveyAccess.Reader]: { name: 'Mateo Ibarra', roles: 'Anotador', tone: AvatarTone.Leaf },
};

function SurveysInFrame({ api, ...props }: StoryProps): ReactNode {
  // The surveys row draws the screen with the story's state, made once so the screen keeps its
  // state across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(SURVEYS_ID).map((route) =>
          route.id === SURVEYS_ID
            ? { ...route, Screen: () => <Surveys {...props} today={TODAY} /> }
            : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={PERSON_OF_ACCESS[props.access]} />;
}

const meta = {
  title: 'Screens/Surveys',
  component: SurveysInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: surveysApi(), member: MEMBER, access: SurveyAccess.Coordinator },
  // The window opens the first row of the route table, and «Anotar» now comes before the surveys,
  // so each story names the surveys' address.
  beforeEach: () => {
    window.location.hash = '#/campanas';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof SurveysInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The list of surveys, as a coordinator sees it (UC-35 Listing). */
export const List: Story = {};

/** The list with the deleted surveys, one of which needs a fix to come back (UC-35 V2). */
export const WithDeleted: Story = { args: { showDeleted: true } };

/** No survey yet. */
export const Empty: Story = {
  args: {
    api: surveysApi().answer('/field_register/list_surveys', { outcome: 'done', answer: [] }),
  },
};

/** The core does not answer yet, and the list offers to read again. */
export const CoreUnavailable: Story = {
  args: {
    api: surveysApi().answer('/field_register/list_surveys', { outcome: 'core-unavailable' }),
  },
};

/** The person has not entered with her account yet. */
export const NoMember: Story = { args: { member: undefined } };

/** One survey, as a coordinator sees it (UC-35 Retrieve). */
export const Survey: Story = { args: { openSurvey: SURVEY.survey } };

// Presses «Quitar» on a typed name of the survey's card, as the states of a save start.
async function removeTypedName(canvasElement: HTMLElement): Promise<void> {
  const name = 'Quitar a Fermín Olaizola';
  await userEvent.click(await within(canvasElement).findByRole('button', { name }));
}

/** The members that the card of a survey offers while she types (UC-35 main-update.1). */
export const SurveySuggestions: Story = {
  args: { openSurvey: SURVEY.survey },
  play: async ({ canvasElement }) => {
    const card = within(canvasElement);
    const name = await card.findByRole('combobox', { name: 'Persona o institución' });
    await userEvent.type(name, 'nor');
    const page = within(canvasElement.ownerDocument.body);
    const option = await page.findByRole('option', { name: 'Norberto Quiroga' });
    await expect(option).toBeVisible();
  },
};

/** A change of the contributors under way: the card takes no second act. */
export const SurveySaving: Story = {
  args: { api: neverSaving(surveysApi()), openSurvey: SURVEY.survey },
  play: async ({ canvasElement }) => {
    await removeTypedName(canvasElement);
    const status = await within(canvasElement).findByText('Guardando los colaboradores…');
    await expect(status).toBeVisible();
  },
};

/** Someone else changed the survey meanwhile, and the card shows it as it is now (UC-35 E5). */
export const SurveyMeanwhile: Story = {
  args: {
    api: surveysApi().answer('/field_register/update_survey', conflict('SurveyEditedMeanwhile')),
    openSurvey: SURVEY.survey,
  },
  play: async ({ canvasElement }) => {
    await removeTypedName(canvasElement);
    const banner = await within(canvasElement).findByText(/Otra persona cambió esta campaña/);
    await expect(banner).toBeVisible();
  },
};

/** A change of the contributors that failed, with its reason. */
export const SurveySaveFailed: Story = {
  args: {
    api: surveysApi().answer('/field_register/update_survey', { outcome: 'core-unavailable' }),
    openSurvey: SURVEY.survey,
  },
  play: async ({ canvasElement }) => {
    await removeTypedName(canvasElement);
    await expect(await within(canvasElement).findByRole('alert')).toBeVisible();
  },
};

/** A survey whose contributors the fake core keeps, for the journey that changes them. */
export const SurveyKeeping: Story = {
  args: { api: keepingContributors(surveysApi()), openSurvey: SURVEY.survey },
};

/** A survey that groups no deployment yet. */
export const SurveyWithoutDeployments: Story = {
  args: {
    api: surveysApi({ ...SURVEY, area: null, deployments: [], trap_nights: 0 }),
    openSurvey: SURVEY.survey,
  },
};

/** One survey, as an expert sees it: she changes only its design (D-606). */
export const Expert: Story = {
  args: { api: surveysApi(EXPERT_SURVEY), access: SurveyAccess.Expert, openSurvey: SURVEY.survey },
};

/** One survey, as an annotator sees it: no area and no deployments (D-791). */
export const Reader: Story = {
  args: { api: surveysApi(READER_SURVEY), access: SurveyAccess.Reader, openSurvey: SURVEY.survey },
};

/** The form of a new survey (UC-35 Create). */
export const Create: Story = { args: { dialog: { kind: 'create' } } };

// The new survey's form and its name field, which the dialog draws at the end of the page.
async function nameField(
  canvasElement: HTMLElement,
): Promise<{ readonly dialog: HTMLElement; readonly name: HTMLElement }> {
  const page = within(canvasElement.ownerDocument.body);
  const dialog = await page.findByRole('dialog', { name: 'Nueva campaña' });
  const name = await within(dialog).findByRole('combobox', { name: 'Persona o institución' });
  return { dialog, name };
}

/** The members that the form offers while she types (UC-35 Create). */
export const CreateSuggestions: Story = {
  args: { dialog: { kind: 'create' } },
  play: async ({ canvasElement }) => {
    const { dialog, name } = await nameField(canvasElement);
    await userEvent.type(name, 'nor');
    await expect(await within(dialog).findByRole('option', { name: 'Nora Salcedo' })).toBeVisible();
  },
};

/** A member's account added beside a typed name (UC-35 Create). */
export const CreateContributors: Story = {
  args: { dialog: { kind: 'create' } },
  play: async ({ canvasElement }) => {
    const { dialog, name } = await nameField(canvasElement);
    const form = within(dialog);
    const role = form.getByRole('textbox', { name: 'Rol' });
    await userEvent.type(name, 'nora');
    await userEvent.click(await form.findByRole('option', { name: 'Nora Salcedo' }));
    await userEvent.type(role, 'Investigadora principal');
    await userEvent.click(form.getByRole('button', { name: 'Añadir' }));
    await userEvent.type(name, 'Instituto Bosque Alto');
    await userEvent.click(form.getByRole('radio', { name: 'Institución' }));
    await userEvent.type(role, 'Socio');
    await userEvent.click(form.getByRole('button', { name: 'Añadir' }));
    await expect(form.getAllByRole('listitem')).toHaveLength(2);
  },
};

/** The members could not be read, and the form offers to read them again. */
export const CreateMembersFailed: Story = {
  args: {
    api: surveysApi().answer('/synchronisation/get_people_listing', {
      outcome: 'core-unavailable',
    }),
    dialog: { kind: 'create' },
  },
};

/** Deployments added by the survey's own period (UC-35 V3). */
export const AddByDates: Story = {
  args: { openSurvey: SURVEY.survey, dialog: { kind: 'add', survey: SURVEY } },
};

/** Deployments picked from the list, narrowed by a period between two dates (UC-35 V3.1). */
export const AddFromList: Story = {
  args: { openSurvey: SURVEY.survey, dialog: { kind: 'add', survey: SURVEY } },
  play: async ({ canvasElement }) => {
    // The dialog and the select's options open in portals at the end of the page.
    const page = within(canvasElement.ownerDocument.body);
    const dialog = within(
      await page.findByRole('dialog', { name: 'Añadir despliegues a Monitoreo 2025' }),
    );
    await userEvent.click(dialog.getByRole('radio', { name: 'Elegir de la lista' }));
    await userEvent.click(dialog.getByRole('combobox', { name: 'Periodo' }));
    await userEvent.click(await page.findByRole('option', { name: 'Entre dos fechas' }));
    await expect(await dialog.findByLabelText('Hasta')).toBeVisible();
  },
};

/** A deployment removed from a survey that counts trap-nights (UC-35 E3). */
export const Remove: Story = {
  args: {
    api: surveysApi().answer('/field_register/get_trap_nights_change', done({ ...REMOVAL_CHANGE })),
    openSurvey: SURVEY.survey,
    dialog: {
      kind: 'remove',
      survey: SURVEY,
      deployment: SURVEY.deployments?.[6] ?? {
        deployment: '',
        code: '',
        state: 'Active',
        nights_counted: 0,
      },
    },
  },
};

/** A survey that groups seven deployments, about to be deleted (UC-35 E2). */
export const Delete: Story = {
  args: { openSurvey: SURVEY.survey, dialog: { kind: 'delete', survey: SURVEY } },
};

/** A deleted survey whose name another survey took, about to be restored (UC-35 V2). */
export const Restore: Story = {
  args: { showDeleted: true, dialog: { kind: 'restore', deleted: DELETED } },
};

/** The warning before a restore is undone (UC-35 V2.4). */
export const UndoRestore: Story = {
  args: {
    dialog: {
      kind: 'undo',
      restored: { survey: DELETED.survey, code: DELETED.code, name: 'Piloto 2024 (restaurada)' },
    },
  },
};
