/**
 * The states of «Personas» inside the application frame, with a fake core of invented people.
 * The journeys of `e2e/people.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { MARIO, NORA } from '../../api/sign-in-fixtures.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import {
  BACKUP,
  CARNIVORA,
  COORDINATOR,
  done,
  IRENE,
  LAPTOP,
  MAMMALIA,
  MATEO,
  MATEO_DETAIL,
  NOW,
  PEOPLE,
  type PeopleApi,
  peopleApi,
  refused,
  withAnonymised,
  withSignUp,
  withSpecialty,
} from './fixtures.ts';
import { People } from './People.tsx';
import { computerName } from './people-view.ts';

const PEOPLE_ID = screenId('personas');

function PeopleInFrame({ api }: { readonly api: PeopleApi }): ReactNode {
  // The row draws the screen with the story's present, made once so it keeps its state.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(PEOPLE_ID).map((route) =>
          route.id === PEOPLE_ID ? { ...route, Screen: () => <People now={NOW} /> } : route,
        ),
      ),
  );
  return (
    <SignInProvider api={api}>
      <ApplicationFrame
        routes={routes}
        api={api}
        person={{ name: 'Nora Salcedo', roles: 'Coordinador', tone: AvatarTone.Amber }}
      />
    </SignInProvider>
  );
}

const meta = {
  title: 'Screens/People',
  component: PeopleInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: peopleApi(NORA) },
  beforeEach: () => {
    window.location.hash = '#/personas';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof PeopleInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

// Presses the buttons in turn, each found once the one before has drawn it; a dialog lives
// outside the story's root, so the search covers the page's body.
const pressing = (...names: readonly string[]): NonNullable<Story['play']> => {
  return async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    for (const name of names) {
      await userEvent.click(await page.findByRole('button', { name }));
    }
    await expect(page.getAllByRole('heading').length).toBeGreaterThan(0);
  };
};

// Fills the invitation and sends it, for the states that follow the form.
const inviting: NonNullable<Story['play']> = async ({ canvasElement }) => {
  const page = within(canvasElement.ownerDocument.body);
  await userEvent.click(await page.findByRole('button', { name: 'Invitar persona' }));
  await userEvent.type(await page.findByLabelText('Nombre completo'), 'Gabriel Ramos');
  await userEvent.type(
    page.getByLabelText('Correo de su cuenta de almacenamiento'),
    'gabriel@correo.example',
  );
  await userEvent.click(page.getByRole('button', { name: 'Invitar' }));
};

// Opens Mateo's page, sets the switches of the named roles and saves.
const saving = (...roles: readonly string[]): NonNullable<Story['play']> => {
  return async (context) => {
    await pressing('Mateo Ibarra')(context);
    const page = within(context.canvasElement.ownerDocument.body);
    for (const name of roles) {
      await userEvent.click(await page.findByRole('switch', { name }));
    }
    await userEvent.click(page.getByRole('button', { name: 'Guardar cambios' }));
  };
};

// A fake in which Mateo is the coordinator whose role the story removes.
function coordinatorMateo(): PeopleApi {
  const api = peopleApi();
  api.details.set(MATEO, {
    ...MATEO_DETAIL,
    roles: [...(api.details.get(COORDINATOR)?.roles ?? [])],
  });
  return api;
}

function revokedMateo(): PeopleApi {
  const api = peopleApi();
  api.details.set(MATEO, {
    ...MATEO_DETAIL,
    devices: [{ ...LAPTOP, revoked: true, revoked_by: 'Nora S.' }],
  });
  return api;
}

/** The listing (UC-36 Retrieve). */
export const Listing: Story = {
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByText('mateo.ibarra@correo.example');
  },
};

/** The core does not answer yet. */
export const CoreUnavailable: Story = {
  args: {
    api: peopleApi().answer('/synchronisation/get_people_listing', {
      outcome: 'core-unavailable',
    }),
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('button', { name: 'Reintentar' });
  },
};

/** One person's page, frame 53:3183. */
export const PersonPage: Story = { play: pressing('Mateo Ibarra') };

/** What each role may do (V5). */
export const RoleMatrix: Story = { play: pressing('Qué puede hacer cada rol') };

/** The invitation, frame 61:6174. */
export const Invite: Story = { play: pressing('Invitar persona') };

/** The join code of the person just registered, frame 929:158628. */
export const Registered: Story = {
  play: async (context) => {
    await inviting(context);
    await within(context.canvasElement.ownerDocument.body).findByText(
      'Registraste a Gabriel Ramos',
    );
  },
};

/** The invitation without a name and a contact (E5). */
export const MissingData: Story = {
  play: async (context) => {
    await pressing('Invitar persona', 'Invitar')(context);
  },
};

/** A member with the same full name (V7). */
export const RepeatedName: Story = {
  args: {
    api: peopleApi().answer('/synchronisation/get_person_by_full_name', done(PEOPLE[1] ?? null)),
  },
  play: inviting,
};

/** A storage account that already belongs to a person (E1). */
export const RepeatedAccount: Story = {
  args: {
    api: peopleApi()
      .answer('/synchronisation/create_person', refused(409, 'ContactAlreadyRegistered'))
      .answer('/synchronisation/get_person_by_contact', done(PEOPLE[1] ?? null)),
  },
  play: inviting,
};

/** An organisation on a network drive, which has no join code (V11). */
export const NetworkDrive: Story = {
  args: {
    api: peopleApi()
      .answer('/synchronisation/get_storage_client', done(null))
      .answer(
        '/synchronisation/get_person_invitation',
        done({
          person: MATEO,
          full_name: 'Gabriel Ramos',
          roles: ['annotator'],
          status: 'Active',
          shared_folders: [],
          join_code: null,
        }),
      ),
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(await page.findByRole('button', { name: 'Invitar persona' }));
    await userEvent.type(await page.findByLabelText('Nombre completo'), 'Gabriel Ramos');
    await userEvent.type(await page.findByLabelText('Correo o teléfono'), '099 000 0000');
    await userEvent.click(page.getByRole('button', { name: 'Invitar' }));
  },
};

/** Setting inactive a person whose computer holds unsent media (V10). */
export const UnsentMedia: Story = {
  args: {
    api: peopleApi().answer(
      '/media/list_unsent_media',
      done([{ card: 'RIV07_R1', media_count: 12 }]),
    ),
  },
  play: pressing('Mateo Ibarra', 'Desactivar'),
};

/** The backups of a former coordinator, after her role is removed (V9). */
export const Backups: Story = {
  args: { api: coordinatorMateo().answer('/media/list_backups_kept', done([BACKUP])) },
  play: saving('Coordinador'),
};

/** A person who is no active coordinator and still keeps a backup (V9). */
export const KeptBackups: Story = {
  args: { api: peopleApi().answer('/media/list_backups_kept', done([BACKUP])) },
  play: pressing('Mateo Ibarra'),
};

/** Keeping or excluding the answers of a removed expert (V12). */
export const Exclude: Story = {
  play: async (context) => {
    await pressing('Irene Vallejo')(context);
    const page = within(context.canvasElement.ownerDocument.body);
    await userEvent.click(await page.findByRole('switch', { name: 'Experto' }));
    await userEvent.click(page.getByRole('button', { name: 'Guardar cambios' }));
    await page.findByText(/dejan de ser Final/u);
  },
};

/** The fields of a new specialist (V2). */
export const NewSpecialist: Story = {
  play: async (context) => {
    await pressing('Mateo Ibarra')(context);
    const page = within(context.canvasElement.ownerDocument.body);
    await userEvent.click(await page.findByRole('switch', { name: 'Especialista' }));
  },
};

/** A change that the core refuses, said on the page (E6, E8, E9). */
export const Refused: Story = {
  args: {
    api: peopleApi().answer(
      '/synchronisation/update_person',
      refused(409, 'LastActiveCoordinator'),
    ),
  },
  play: saving('Experto'),
};

/** A revoked computer whose revocation has not arrived yet (V4, D-603). */
export const RevokedComputer: Story = {
  args: { api: revokedMateo() },
  play: pressing('Mateo Ibarra'),
};

/** An anonymised person, who has no name (E13). */
export const Anonymised: Story = {
  args: { api: withAnonymised(peopleApi()) },
  play: pressing('Persona anonimizada'),
};

/** The open assignment that stops a deactivation (E3), frame 61:6227. */
export const OpenAssignment: Story = {
  args: {
    api: peopleApi().answer(
      '/synchronisation/update_person',
      refused(409, 'PersonHoldsOpenAssignment'),
    ),
  },
  play: async (context) => {
    await pressing('Mateo Ibarra', 'Desactivar')(context);
    const dialog = within(context.canvasElement.ownerDocument.body).getByRole('dialog');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Desactivar' }));
    await within(context.canvasElement.ownerDocument.body).findByText(
      'Mateo Ibarra tiene una asignación abierta',
    );
  },
};

/** The revocation of a computer (V4), frame 61:6255. */
export const Revoke: Story = {
  play: pressing('Mateo Ibarra', `Revocar ${computerName(LAPTOP, NOW)}`),
};

/** Anonymising an inactive person, frame 929:158698. */
export const Anonymise: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.type(await page.findByRole('searchbox'), 'hugo');
    await userEvent.click(await page.findByRole('button', { name: 'Hugo Salas' }));
    await userEvent.click(await page.findByRole('button', { name: 'Anonimizar' }));
    await page.findByText('No se puede deshacer.');
  },
};

/** Deleting a person, frame 929:158733. */
export const Delete: Story = { play: pressing('Elisa Cordero', 'Borrar') };

/** Her own record, which anyone else than a coordinator sees (V6, V8). */
export const OwnRecord: Story = {
  args: { api: peopleApi(MARIO) },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByRole('combobox', { name: 'Idioma' });
  },
};

// Opens the invitation of an expert, whose specialty it asks (D-768).
const invitingExpert: NonNullable<Story['play']> = async ({ canvasElement }) => {
  const page = within(canvasElement.ownerDocument.body);
  await userEvent.click(await page.findByRole('button', { name: 'Invitar persona' }));
  await userEvent.click(await page.findByRole('button', { name: 'Experto' }));
};

/** The invitation on a network drive, which has no code and no accounts (V11). */
export const NetworkDriveInvite: Story = {
  args: { api: peopleApi().answer('/synchronisation/get_storage_client', done(null)) },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(await page.findByRole('button', { name: 'Invitar persona' }));
    await page.findByLabelText('Correo o teléfono');
  },
};

/** The specialty of an expert, chosen from the species list (D-768). */
export const ExpertInvite: Story = {
  play: async (context) => {
    await invitingExpert(context);
    const page = within(context.canvasElement.ownerDocument.body);
    await userEvent.click(await page.findByRole('button', { name: 'Mammalia' }));
  },
};

/** A species list with no class, order or family yet (UC-43 V2). */
export const NoSpeciesGroups: Story = {
  args: { api: peopleApi().answer('/annotation/list_taxonomic_groups', done([])) },
  play: async (context) => {
    await invitingExpert(context);
    await within(context.canvasElement.ownerDocument.body).findByText(/todavía no tiene clases/u);
  },
};

/** The page of an expert with her specialty (UC-36 Retrieve and Update). */
export const ExpertPage: Story = {
  args: { api: withSpecialty(peopleApi(), IRENE, [MAMMALIA.group, CARNIVORA.group]) },
  play: async (context) => {
    await pressing('Irene Vallejo')(context);
    await within(context.canvasElement.ownerDocument.body).findByRole('button', {
      name: 'Carnivora',
    });
  },
};

const signUpPage = pressing('Lidia Cárdenas');

/** A sign-up that waits on a network drive: the page asks which entry she is (UC-44 E2, E3). */
export const WaitingSignUp: Story = {
  args: { api: withSignUp(peopleApi()) },
  play: async (context) => {
    await signUpPage(context);
    await within(context.canvasElement.ownerDocument.body).findByRole('radio', {
      name: /Lidia Cardenas/u,
    });
  },
};

/** The same page once the coordinator chose the entry, whose roles fill the form in. */
export const WaitingSignUpJoined: Story = {
  args: { api: withSignUp(peopleApi()) },
  play: async (context) => {
    await signUpPage(context);
    const page = within(context.canvasElement.ownerDocument.body);
    const entry = await page.findByRole('radio', { name: /Lidia Cardenas/u });
    await userEvent.click(entry);
    await expect(entry).toBeChecked();
  },
};

/** The same page saved before the coordinator answers, which changes nothing (UC-44 E3). */
export const WaitingSignUpUnanswered: Story = {
  args: { api: withSignUp(peopleApi()) },
  play: async (context) => {
    await signUpPage(context);
    const page = within(context.canvasElement.ownerDocument.body);
    await page.findByRole('radio', { name: /Lidia Cardenas/u });
    await userEvent.click(await page.findByRole('button', { name: 'Guardar cambios' }));
    await page.findByText(/Responde primero/u);
  },
};

/** The entries that could not be read, with the retry; nothing saves meanwhile. */
export const WaitingSignUpUnread: Story = {
  args: {
    api: withSignUp(peopleApi()).answer('/synchronisation/get_join_code', refused(500, 'Unread')),
  },
  play: async (context) => {
    await signUpPage(context);
    await within(context.canvasElement.ownerDocument.body).findByRole('button', {
      name: 'Reintentar',
    });
  },
};
