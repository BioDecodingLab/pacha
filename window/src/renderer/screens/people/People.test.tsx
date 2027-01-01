/**
 * The screen «Personas» against a fake core: each flow of UC-36 that the screen carries.
 */

import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent, { type UserEvent } from '@testing-library/user-event';
import { beforeAll, describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { MARIO, NORA } from '../../api/sign-in-fixtures.ts';
import { SignInProvider } from '../../api/sign-in.tsx';
import { ScreenBarHost } from '../../shell/screen-bar.tsx';
import {
  ANONYMISED,
  annotatorApi,
  AUTHOR,
  BACKUP,
  CARNIVORA,
  COORDINATOR,
  HUGO,
  done,
  ELISA,
  FELIDAE,
  GROUPS,
  IRENE,
  JOIN_CODE,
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
  withSpecialty,
} from './fixtures.ts';
import { OwnRecordScreen, People } from './People.tsx';
import { computerName, type PersonDetail, type PersonListItem, type Role } from './people-view.ts';

function open(api: PeopleApi = peopleApi()): { api: PeopleApi; user: UserEvent } {
  render(
    <SignInProvider api={api}>
      <LocalApiProvider api={api}>
        <People now={NOW} />
      </LocalApiProvider>
    </SignInProvider>,
  );
  return { api, user: userEvent.setup() };
}

const press = async (user: UserEvent, name: string | RegExp): Promise<void> => {
  await user.click(await screen.findByRole('button', { name }));
};

// The acts and reads of one operation, with what the screen sent.
const sent = (api: PeopleApi, path: string): unknown[] =>
  api.calls.filter((call) => call.path === path).map((call) => call.input);

// What one read asked about. A read can run twice, and every run must ask about the same, so two
// different inputs come back as a list, which matches no expected object.
const asked = (api: PeopleApi, path: string): unknown => {
  const inputs = sent(api, path);
  return new Set(inputs.map((input) => JSON.stringify(input))).size === 1 ? inputs[0] : inputs;
};

async function openPerson(name: string, api?: PeopleApi): Promise<ReturnType<typeof open>> {
  const opened = open(api);
  await press(opened.user, name);
  await screen.findByRole('heading', { level: 1, name });
  return opened;
}

// A Radix select opens by keyboard here, since jsdom captures no pointer.
async function choose(user: UserEvent, list: string, option: string): Promise<void> {
  (await screen.findByRole('combobox', { name: list })).focus();
  await user.keyboard('{Enter}');
  (await screen.findByRole('option', { name: option })).focus();
  await user.keyboard('{Enter}');
}

const dialog = (): HTMLElement => screen.getByRole('dialog');

async function confirm(user: UserEvent, name: string): Promise<void> {
  const button = await within(dialog()).findByRole('button', { name });
  // A button that waits for a warning ignores a click.
  await waitFor(() => {
    expect(button).toBeEnabled();
  });
  await user.click(button);
}

/** The computer that the tests revoke and disconnect, as the screen words it. */
const LAPTOP_NAME = computerName(LAPTOP, NOW);

// jsdom lays nothing out, so a Radix select finds no way to scroll its list.
const scrolled = vi.fn<Element['scrollIntoView']>();
beforeAll(() => {
  Element.prototype.scrollIntoView = scrolled;
});

describe('the listing', () => {
  it('counts the people and reads the contact and computers of each row', async () => {
    const { api } = open();

    expect(
      await screen.findByText('5 personas activas en Grupo Bosque Nublado.', { exact: false }),
    ).toHaveTextContent('1 persona tiene la carpeta de coordinación.');
    expect(await screen.findByText('mateo.ibarra@correo.example')).toBeVisible();
    expect(screen.getByText('2 computadoras')).toBeVisible();
    expect(screen.getByText('1 asignación abierta')).toBeVisible();
    expect(screen.getByText('1–5 de 6')).toBeVisible();
    expect(screen.getByText(/Nora Salcedo es el único coordinador activo/u)).toBeVisible();
    expect(asked(api, '/synchronisation/get_people_listing')).toEqual({
      coordinator: COORDINATOR,
      role: null,
      status: null,
    });
  });

  it('narrows by name without accents', async () => {
    const { user } = open();

    await user.type(await screen.findByRole('searchbox'), 'irene');

    expect(screen.getByRole('button', { name: 'Irene Vallejo' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Mateo Ibarra' })).toBeNull();
  });

  it('asks the core which person holds a typed contact', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/get_person_by_contact', done(PEOPLE[1] ?? null));
    const { user } = open(api);

    await user.type(await screen.findByRole('searchbox'), 'x@correo.example');

    expect(await screen.findByRole('button', { name: 'Irene Vallejo' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Mateo Ibarra' })).toBeNull();
    await waitFor(() => {
      expect(sent(api, '/synchronisation/get_person_by_contact').at(-1)).toEqual({
        coordinator: COORDINATOR,
        contact: 'x@correo.example',
      });
    });
  });
});

describe('the invitation', () => {
  async function fill(user: UserEvent): Promise<void> {
    await press(user, 'Invitar persona');
    await user.type(screen.getByLabelText('Nombre completo'), 'Gabriel Ramos');
    await user.type(
      screen.getByLabelText('Correo de su cuenta de almacenamiento'),
      'gabriel@correo.example',
    );
  }

  it('asks for the name and the contact before it sends anything (E5)', async () => {
    const { api, user } = open();

    await press(user, 'Invitar persona');
    await confirm(user, 'Invitar');

    expect(screen.getByText('Escribe el nombre completo.')).toBeVisible();
    expect(screen.getByText('Escribe el correo de su cuenta.')).toBeVisible();
    expect(sent(api, '/synchronisation/create_person')).toEqual([]);
  });

  it('creates the person and shows her join code', async () => {
    const { api, user } = open();

    await fill(user);
    await confirm(user, 'Invitar');

    expect(await screen.findByDisplayValue(JOIN_CODE)).toBeVisible();
    expect(asked(api, '/synchronisation/get_person_by_full_name')).toEqual({
      coordinator: COORDINATOR,
      full_name: 'Gabriel Ramos',
    });
    expect(asked(api, '/synchronisation/get_person_invitation')).toEqual({
      coordinator: COORDINATOR,
      contact: 'gabriel@correo.example',
    });
    expect(
      screen.getByText(/No compartió la de campos restringidos ni la de coordinación/u),
    ).toBeVisible();
    expect(sent(api, '/synchronisation/create_person')).toEqual([
      {
        coordinator: COORDINATOR,
        person: {
          full_name: 'Gabriel Ramos',
          contact: 'gabriel@correo.example',
          roles: ['annotator'],
          specialty: [],
        },
      },
    ]);
  });

  it('shows no join code on a network drive (V11)', async () => {
    const api = peopleApi();
    api.answer(
      '/synchronisation/get_person_invitation',
      done({
        person: IRENE,
        full_name: 'Gabriel Ramos',
        roles: ['annotator'],
        status: 'Active',
        shared_folders: [],
        join_code: null,
      }),
    );
    api.answer('/synchronisation/get_storage_client', done(null));
    const { user } = open(api);

    await press(user, 'Invitar persona');
    await user.type(screen.getByLabelText('Nombre completo'), 'Gabriel Ramos');
    await user.type(await screen.findByLabelText('Correo o teléfono'), '099 000 0000');
    await confirm(user, 'Invitar');

    const registered = await screen.findByRole('dialog', { name: 'Registraste a Gabriel Ramos' });
    expect(registered).toHaveTextContent('La organización usa una unidad de red');
    expect(within(registered).queryByLabelText('Código de unión')).toBeNull();
    expect(registered).not.toHaveTextContent('PACHA compartió');
  });

  it('warns of a repeated full name and goes on once confirmed (V7)', async () => {
    const api = peopleApi();
    const other = listed(IRENE, 'Irene Vallejo', { roles: [], status: 'Inactive' });
    api.answer('/synchronisation/get_person_by_full_name', done(other));
    const { user } = open(api);

    await fill(user);
    await confirm(user, 'Invitar');
    const warned = sent(api, '/synchronisation/create_person').length;
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Ya hay un miembro llamado Irene Vallejo: espera un rol, inactivo.',
    );
    await confirm(user, 'Es otra persona');

    await screen.findByDisplayValue(JOIN_CODE);
    expect(warned).toBe(0);
    expect(sent(api, '/synchronisation/create_person')).toHaveLength(1);
  });

  it('names the record that holds a repeated contact (E1)', async () => {
    const api = peopleApi();
    api
      .answer('/synchronisation/create_person', refused(409, 'ContactAlreadyRegistered'))
      .answer(
        '/synchronisation/get_person_by_contact',
        done(listed(IRENE, 'Irene Vallejo', { roles: ['expert'], status: 'Inactive' })),
      );
    const { user } = open(api);

    await fill(user);
    await confirm(user, 'Invitar');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Ya existe una persona con esa cuenta de almacenamiento. ' +
        'Es Irene Vallejo: experto, inactivo, con gabriel@correo.example.',
    );
    expect(screen.getByLabelText('Correo de su cuenta de almacenamiento')).toHaveAttribute(
      'type',
      'email',
    );
    expect(asked(api, '/synchronisation/get_person_by_contact')).toEqual({
      coordinator: COORDINATOR,
      contact: 'gabriel@correo.example',
    });
    await user.type(screen.getByLabelText('Correo de su cuenta de almacenamiento'), 'x');
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('changes nothing when the coordinator withdraws (V1)', async () => {
    const { api, user } = open();

    await fill(user);
    await confirm(user, 'Cancelar');

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(sent(api, '/synchronisation/create_person')).toEqual([]);
  });
});

describe('the roles of a person', () => {
  const changes = (api: PeopleApi): unknown[] => sent(api, '/synchronisation/update_person');

  it('grants a role with the switch', async () => {
    const { api, user } = await openPerson('Mateo Ibarra');

    await user.click(screen.getByRole('switch', { name: 'Coordinador' }));
    await press(user, 'Guardar cambios');

    await waitFor(() => {
      expect(changes(api)).toEqual([
        {
          coordinator: COORDINATOR,
          person: MATEO,
          changes: {
            roles_to_grant: [
              {
                role: 'coordinator',
                ends_on: null,
                escalation_days: null,
                review_batch_days: null,
                specialty: [],
              },
            ],
            roles_to_remove: [],
            specialty: null,
            status: null,
          },
        },
      ]);
    });
  });

  it('asks a new specialist for an end date and both time limits (V2)', async () => {
    const { api, user } = await openPerson('Mateo Ibarra');
    expect(screen.queryByLabelText('Fecha de fin')).toBeNull();
    await user.click(screen.getByRole('switch', { name: 'Especialista' }));
    await press(user, 'Guardar cambios');
    const refusedHere = screen.getByRole('alert').textContent;

    await user.type(screen.getByLabelText('Fecha de fin'), '2026-12-31');
    await user.type(screen.getByLabelText('Días para cada escalamiento'), '5');
    await user.type(screen.getByLabelText('Días para cada lote de revisión'), '10');
    await press(user, 'Guardar cambios');

    expect(refusedHere).toBe('Escribe la fecha de fin y los dos plazos en días.');
    await waitFor(() => {
      expect(changes(api)).toMatchObject([
        {
          changes: {
            roles_to_grant: [
              {
                role: 'specialist',
                ends_on: '2026-12-31',
                escalation_days: 5,
                review_batch_days: 10,
              },
            ],
          },
        },
      ]);
    });
  });

  it('previews the fields that would leave Final and excludes on request (V12)', async () => {
    const { api, user } = await openPerson('Irene Vallejo');

    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    await press(user, 'Guardar cambios');
    await screen.findByText(/2 campos en 1 secuencia dejan de ser Final y piden/u);
    expect(asked(api, '/annotation/list_fields_leaving_final')).toEqual({
      coordinator: COORDINATOR,
      person: IRENE,
      role: 'expert',
    });
    await confirm(user, 'Excluir sus respuestas');

    await waitFor(() => {
      expect(sent(api, '/annotation/exclude_person_answers')).toEqual([
        { coordinator: COORDINATOR, person: IRENE, role: 'expert' },
      ]);
    });
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
  });

  it('records who recovers each backup of a former coordinator (V9)', async () => {
    const api = peopleApi();
    api.details.set(MATEO, {
      ...MATEO_DETAIL,
      roles: [...(api.details.get(COORDINATOR)?.roles ?? [])],
    });
    api.answer('/media/list_backups_kept', done([BACKUP]));
    const { user } = await openPerson('Mateo Ibarra', api);

    await user.click(screen.getByRole('switch', { name: 'Coordinador' }));
    await press(user, 'Guardar cambios');
    await choose(user, 'Quién guarda COPIA-B7', 'Nora Salcedo');
    await confirm(user, 'Anotar quién la guarda');

    await waitFor(() => {
      expect(sent(api, '/media/record_backup_keeper')).toEqual([
        { coordinator: COORDINATOR, backup_place: BACKUP.backup, keeper: COORDINATOR },
      ]);
    });
    expect(asked(api, '/media/list_backups_kept')).toEqual({
      coordinator: COORDINATOR,
      person: MATEO,
    });
    expect(asked(api, '/synchronisation/list_active_coordinators')).toEqual({
      coordinator: COORDINATOR,
    });
    expect(within(dialog()).getByText('COPIA-B7: LOM03, del 12 nov 2025')).toBeVisible();
    expect(await within(dialog()).findByRole('button', { name: 'Anotado' })).toBeDisabled();
  });

  it.each([
    ['LastActiveCoordinator', /quedaría sin un coordinador activo/u],
    ['AnonymisedStaysInactive', /sigue inactiva/u],
  ])('says why the core refused: %s', async (refusal, words) => {
    const api = peopleApi();
    api.answer('/synchronisation/update_person', refused(409, refusal));
    const { user } = await openPerson('Mateo Ibarra', api);

    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    await press(user, 'Guardar cambios');

    expect(await screen.findByRole('alert')).toHaveTextContent(words);
  });

  it('shows the person as she is now when someone else changed her (E8)', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/update_person', refused(409, 'PersonChangedMeanwhile'));
    const { user } = await openPerson('Mateo Ibarra', api);
    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    api.details.set(MATEO, {
      ...MATEO_DETAIL,
      full_name: 'Mateo Ibarra Ruiz',
      roles: granted('annotator', 'coordinator'),
    });

    await press(user, 'Guardar cambios');

    expect(await screen.findByRole('heading', { name: 'Mateo Ibarra Ruiz' })).toBeVisible();
    expect(screen.getByRole('alert')).toHaveTextContent('Otra persona cambió este registro.');
    expect(screen.getByRole('switch', { name: 'Coordinador' })).toBeChecked();
  });
});

describe('leaving', () => {
  it('lists the open assignment that stops the deactivation (E3)', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/update_person', refused(409, 'PersonHoldsOpenAssignment'));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Desactivar');
    await confirm(user, 'Desactivar');
    await screen.findByText('Mateo Ibarra tiene una asignación abierta');

    expect(await within(dialog()).findByText('RIV25-1002-7f3a')).toBeVisible();
    expect(sent(api, '/annotation/list_open_assignments')).toEqual([
      { holder: MATEO, member: COORDINATOR },
    ]);
  });

  it('warns of the media that only her computer holds before the act (V10)', async () => {
    const api = peopleApi();
    api.answer('/media/list_unsent_media', done([{ card: 'RIV07_R1', media_count: 12 }]));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Desactivar');

    expect(await screen.findByText('RIV07_R1: 12 archivos')).toBeVisible();
    expect(sent(api, '/synchronisation/update_person')).toEqual([]);
    expect(asked(api, '/media/list_unsent_media')).toEqual({
      coordinator: COORDINATOR,
      person: MATEO,
    });
  });

  it('revokes one computer (V4)', async () => {
    const { api, user } = await openPerson('Mateo Ibarra');

    await press(user, `Revocar ${LAPTOP_NAME}`);
    expect(screen.getByRole('dialog', { name: `Revocar «${LAPTOP_NAME}»` })).toBeVisible();
    await confirm(user, 'Revocar');

    await waitFor(() => {
      expect(sent(api, '/synchronisation/revoke_computer_key')).toEqual([
        { coordinator: COORDINATOR, person: MATEO, computer: LAPTOP.computer },
      ]);
    });
  });

  it('offers no revocation of a computer that someone else revoked meanwhile', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/get_connected_device', done({ ...LAPTOP, revoked: true }));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, `Revocar ${LAPTOP_NAME}`);

    expect(await screen.findByText('Otra persona ya revocó esta computadora.')).toBeVisible();
    expect(within(dialog()).queryByRole('button', { name: 'Revocar' })).toBeNull();
  });

  it('anonymises only an inactive person, after the warning (E7)', async () => {
    const { api, user } = open();
    await user.type(await screen.findByRole('searchbox'), 'hugo');
    await press(user, 'Hugo Salas');

    await press(user, 'Anonimizar');
    await screen.findByText('No se puede deshacer.');
    expect(asked(api, '/synchronisation/get_anonymisation_warning')).toEqual({
      coordinator: COORDINATOR,
      person: HUGO,
    });
    await confirm(user, 'Anonimizar');

    await waitFor(() => {
      expect(sent(api, '/synchronisation/anonymise_person')).toEqual([
        { coordinator: COORDINATOR, person: HUGO },
      ]);
    });
  });

  it('offers no anonymising of an active person (E7)', async () => {
    await openPerson('Mateo Ibarra');

    expect(screen.getByRole('button', { name: 'Anonimizar' })).toBeDisabled();
  });

  it('keeps a person whom something points at (E2)', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/delete_person', refused(409, 'PersonHoldsRecords'));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Borrar');
    await confirm(user, 'Borrar');

    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(
      'Desactívala para retirarla.',
    );
    // The dialog says the refusal once, and the page behind it stays silent.
    expect(screen.getAllByRole('alert', { hidden: true })).toHaveLength(1);
  });

  it('says what a deletion withdrew', async () => {
    const { api, user } = await openPerson('Elisa Cordero');
    const readings = sent(api, '/synchronisation/get_people_listing').length;

    await press(user, 'Borrar');
    await confirm(user, 'Borrar');

    expect(await screen.findByText(/Elisa Cordero fue borrado/u)).toHaveTextContent(
      'dejó de compartirle la carpeta compartida.',
    );
    expect(sent(api, '/synchronisation/delete_person')).toEqual([
      { coordinator: COORDINATOR, person: ELISA },
    ]);
    expect(sent(api, '/synchronisation/get_people_listing').length).toBeGreaterThan(readings);
    expect(asked(api, '/synchronisation/get_person_removal')).toEqual({
      coordinator: COORDINATOR,
      person: ELISA,
    });
    await press(user, 'Mateo Ibarra');
    await press(user, 'Volver a personas');
    await screen.findByRole('heading', { name: 'Personas' });
    expect(screen.queryByText(/fue borrado/u)).toBeNull();
  });
});

describe('what each role may do (V5)', () => {
  it('draws the part of a use case that a role may do', async () => {
    const { user } = open();

    await press(user, 'Qué puede hacer cada rol');
    const taking = await screen.findByRole('row', { name: /Tomar un lote y anotar/u });
    const cells = within(taking).getAllByRole('cell');

    expect(cells[0]).toHaveTextContent('Sí');
    expect(cells[1]).toHaveTextContent('En partesolo lotes de revisión');
    expect(cells[3]).toHaveTextContent('No');
  });
});

describe('her own record', () => {
  it('disconnects another computer of hers, never the one in use (V6, E11)', async () => {
    const { api, user } = open(annotatorApi());

    await press(user, `Desconectar ${LAPTOP_NAME}`);
    expect(screen.getByRole('dialog', { name: `Desconectar «${LAPTOP_NAME}»` })).toBeVisible();
    await confirm(user, 'Desconectar');

    expect(screen.queryByRole('button', { name: 'Desconectar Esta computadora' })).toBeNull();
    expect(screen.getByText(/Desconéctala desde otra computadora o pide/u)).toBeVisible();
    await waitFor(() => {
      expect(sent(api, '/synchronisation/disconnect_computer')).toEqual([
        {
          person: MARIO.person,
          computer: LAPTOP.computer,
          this_computer: MARIO.this_computer,
        },
      ]);
    });
    expect(asked(api, '/synchronisation/list_connected_devices')).toEqual({
      person: MARIO.person,
      this_computer: MARIO.this_computer,
    });
    expect(asked(api, '/synchronisation/get_language')).toEqual({ person: MARIO.person });
  });

  it('records the language she chooses (V8)', async () => {
    const { api, user } = open(annotatorApi());

    await choose(user, 'Idioma', 'Inglés');

    await waitFor(() => {
      expect(sent(api, '/synchronisation/change_language')).toEqual([
        { person: MARIO.person, language: 'English' },
      ]);
    });
  });
});

describe('what the screen says besides', () => {
  it('reads the listing again when the core did not answer', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/get_people_listing', { outcome: 'core-unavailable' });
    const { user } = open(api);
    await screen.findByText('PACHA todavía no responde. Espera un momento y reintenta.');
    api.answer(
      '/synchronisation/get_people_listing',
      done({ people: PEOPLE, coordinators_folder_holders: 2, only_active_coordinator: false }),
    );

    await press(user, 'Reintentar');

    expect(await screen.findByText(/2 personas tienen/u)).toBeVisible();
    expect(screen.queryByText(/único coordinador/u)).toBeNull();
  });

  it('says that a full cloud stops an act that is no security act (E12)', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/update_person', refused(507, 'CloudStoreFull'));
    const { user } = await openPerson('Mateo Ibarra', api);

    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    await press(user, 'Guardar cambios');

    expect(await screen.findByRole('alert')).toHaveTextContent('La nube está llena.');
  });

  it('keeps her answers when the coordinator chooses so (V12)', async () => {
    const { api, user } = await openPerson('Irene Vallejo');
    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    await press(user, 'Guardar cambios');

    await confirm(user, 'Conservar sus respuestas');

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(sent(api, '/annotation/exclude_person_answers')).toEqual([]);
  });

  it('takes the coordinator to her assignments from the warning (E3)', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/update_person', refused(409, 'PersonHoldsOpenAssignment'));
    const { user } = await openPerson('Mateo Ibarra', api);
    await press(user, 'Desactivar');
    await confirm(user, 'Desactivar');

    await confirm(user, 'Ver sus asignaciones');

    await waitFor(() => {
      expect(screen.getByRole('region', { name: 'Asignaciones' })).toHaveFocus();
    });
  });

  it('shows who revoked a computer and signed the last act, by display name', async () => {
    const api = peopleApi();
    api.details.set(MATEO, {
      ...MATEO_DETAIL,
      devices: [
        {
          ...LAPTOP,
          revoked: true,
          revoked_at: '2026-11-12T15:00:00Z',
          revoked_by: AUTHOR,
        },
      ],
    });
    api.answer(
      '/synchronisation/get_latest_security_act',
      done({
        act: 'ComputerKeyRevoked',
        counts_from: '2026-11-12T15:00:00Z',
        made_by: AUTHOR,
      }),
    );

    await openPerson('Mateo Ibarra', api);

    expect(screen.getByText('revocada hace 2 h por Nora S.')).toBeVisible();
    expect(screen.queryByRole('button', { name: /Revocar/u })).toBeNull();
    expect(
      await screen.findByText(
        'Último cambio de acceso, por Nora S., hace 2 h: se revocó una computadora.',
      ),
    ).toBeVisible();
    expect(asked(api, '/synchronisation/get_latest_security_act')).toEqual({
      member: COORDINATOR,
      person: MATEO,
    });
  });

  it('names the backups that still keep a deleted person', async () => {
    const api = peopleApi();
    api.answer(
      '/synchronisation/get_person_removal',
      done({
        person: ELISA,
        withdrawn_folders: ['SharedFolder'],
        backups_not_cleaned: [BACKUP],
      }),
    );
    const { user } = await openPerson('Elisa Cordero', api);

    await press(user, 'Borrar');
    await confirm(user, 'Borrar');

    expect(await screen.findByText(/todavía guardan sus archivos: COPIA-B7/u)).toBeVisible();
  });

  it('opens the coordinator her own record and brings her back', async () => {
    const { user } = open();

    await press(user, 'Tu registro');
    await screen.findByRole('heading', { name: 'Tu registro' });
    await press(user, 'Volver a personas');

    expect(await screen.findByRole('heading', { name: 'Personas' })).toBeVisible();
  });
});

describe('the acts that follow one another', () => {
  it('reactivates an inactive person who keeps her roles (V3)', async () => {
    const { api, user } = open();
    await user.type(await screen.findByRole('searchbox'), 'hugo');
    await press(user, 'Hugo Salas');

    await press(user, 'Reactivar');

    await waitFor(() => {
      expect(sent(api, '/synchronisation/update_person')).toMatchObject([
        { changes: { status: 'Active', roles_to_grant: [], roles_to_remove: [] } },
      ]);
    });
  });

  it('asks about each role it removes, then about the backups (V9, V12)', async () => {
    const api = peopleApi();
    const held = {
      granted_at: '2026-10-01T15:00:00Z',
      granted_by: COORDINATOR,
      ends_on: null,
      escalation_days: null,
      review_batch_days: null,
    };
    const roles = (['expert', 'specialist', 'coordinator'] as const).map((role) => ({
      ...held,
      role,
    }));
    api.details.set(MATEO, { ...MATEO_DETAIL, roles });
    api.answer('/media/list_backups_kept', done([BACKUP]));
    const { user } = await openPerson('Mateo Ibarra', api);
    for (const name of ['Experto', 'Especialista', 'Coordinador']) {
      await user.click(screen.getByRole('switch', { name }));
    }
    await press(user, 'Guardar cambios');

    await screen.findByRole('dialog', { name: '¿Excluir sus respuestas como experto?' });
    await confirm(user, 'Conservar sus respuestas');
    await screen.findByRole('dialog', { name: '¿Excluir sus respuestas como especialista?' });
    await confirm(user, 'Conservar sus respuestas');

    expect(
      await screen.findByRole('dialog', { name: 'Otro coordinador debe recuperar cada copia' }),
    ).toBeVisible();
  });

  it('says that a person with no counted answer has none to exclude (V12)', async () => {
    const api = peopleApi();
    api.answer('/annotation/exclude_person_answers', refused(422, 'InvalidInput'));
    const { user } = await openPerson('Irene Vallejo', api);
    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    await press(user, 'Guardar cambios');

    await confirm(user, 'Excluir sus respuestas');

    expect(await screen.findByRole('alert')).toHaveTextContent('no hay nada que excluir');
  });
});

describe('what each act leaves behind', () => {
  const readsOfTheListing = (api: PeopleApi): number =>
    sent(api, '/synchronisation/get_people_listing').length;

  it('invites with no specialist role and reads the listing again', async () => {
    const { api, user } = open();
    const invite = await screen.findByRole('button', { name: 'Invitar persona' });
    const before = readsOfTheListing(api);
    await user.click(invite);
    expect(within(dialog()).queryByRole('button', { name: 'Especialista' })).toBeNull();

    await user.type(screen.getByLabelText('Nombre completo'), 'Gabriel Ramos');
    await user.type(screen.getByLabelText('Correo de su cuenta de almacenamiento'), 'g@x.example');
    await confirm(user, 'Invitar');
    await confirm(user, 'Entendido');

    expect(readsOfTheListing(api)).toBeGreaterThan(before);
    expect(screen.getByRole('button', { name: 'Invitar persona' })).toHaveFocus();
  });

  it('reads the listing again after a change on a person', async () => {
    const { api, user } = await openPerson('Mateo Ibarra');
    const before = readsOfTheListing(api);

    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    await press(user, 'Guardar cambios');

    await waitFor(() => {
      expect(readsOfTheListing(api)).toBeGreaterThan(before);
    });
    // She keeps no role that judges and was no coordinator, so nothing follows the change.
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('asks a coordinator set inactive for her backups, never for a keeper of herself', async () => {
    const api = peopleApi();
    api.details.set(MATEO, {
      ...MATEO_DETAIL,
      roles: [...(api.details.get(COORDINATOR)?.roles ?? [])],
    });
    api
      .answer('/synchronisation/list_active_coordinators', done([...PEOPLE.slice(0, 3)]))
      .answer('/media/list_backups_kept', done([BACKUP]));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Desactivar');
    await confirm(user, 'Desactivar');
    (await screen.findByRole('combobox', { name: 'Quién guarda COPIA-B7' })).focus();
    await user.keyboard('{Enter}');

    expect(await screen.findByRole('option', { name: 'Irene Vallejo' })).toBeVisible();
    expect(screen.queryByRole('option', { name: 'Mateo Ibarra' })).toBeNull();
  });

  it('asks nothing about backups when a plain member is set inactive', async () => {
    const api = peopleApi().answer('/media/list_backups_kept', done([BACKUP]));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Desactivar');
    await confirm(user, 'Desactivar');

    await screen.findByText('Cambios guardados');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it.each([`Revocar ${LAPTOP_NAME}`, 'Desactivar', 'Borrar'])(
    'warns of the unsent media before «%s» (V10)',
    async (act) => {
      const api = peopleApi();
      api.answer('/media/list_unsent_media', done([{ card: 'RIV07_R1', media_count: 12 }]));
      const { user } = await openPerson('Mateo Ibarra', api);

      await press(user, act);

      expect(await within(dialog()).findByText('RIV07_R1: 12 archivos')).toBeVisible();
    },
  );

  it('says that it could not read the backups of a former coordinator (V9)', async () => {
    const api = peopleApi();
    api.details.set(MATEO, {
      ...MATEO_DETAIL,
      roles: [...(api.details.get(COORDINATOR)?.roles ?? [])],
    });
    api.answer('/media/list_backups_kept', { outcome: 'core-unavailable' });
    const { user } = await openPerson('Mateo Ibarra', api);
    await press(user, 'Desactivar');
    api.details.set(MATEO, { ...MATEO_DETAIL, roles: granted('coordinator'), status: 'Inactive' });

    await confirm(user, 'Desactivar');

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA todavía no responde.');
    expect(screen.getAllByRole('alert')).toHaveLength(1);
  });

  it('opens no dialog for a former coordinator who keeps no backup (V9)', async () => {
    const api = peopleApi();
    api.details.set(MATEO, { ...MATEO_DETAIL, roles: granted('coordinator') });
    const { user } = await openPerson('Mateo Ibarra', api);

    await user.click(screen.getByRole('switch', { name: 'Coordinador' }));
    await press(user, 'Guardar cambios');

    await screen.findByText('Cambios guardados');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('starts each page at its top, with the focus on it', async () => {
    await openPerson('Mateo Ibarra');

    const page = screen.getByRole('heading', { name: 'Mateo Ibarra' }).closest('.people');

    expect(page).toHaveFocus();
    expect(scrolled).toHaveBeenCalledWith({ block: 'start' });
  });

  it('offers no deactivation of an inactive person', async () => {
    const { user } = open();
    await user.type(await screen.findByRole('searchbox'), 'hugo');

    await press(user, 'Hugo Salas');
    await screen.findByRole('heading', { level: 1, name: 'Hugo Salas' });

    expect(screen.queryByRole('button', { name: 'Desactivar' })).toBeNull();
  });

  it('counts no revoked computer in the listing', async () => {
    const api = peopleApi();
    api.details.set(MATEO, { ...MATEO_DETAIL, devices: [{ ...LAPTOP, revoked: true }] });

    open(api);

    expect(await screen.findByText('mateo.ibarra@correo.example')).toBeVisible();
    expect(screen.queryByText('0 computadoras')).toBeNull();
    expect(screen.getAllByText('1 computadora')).toHaveLength(2);
  });
});

describe('what a state does not offer', () => {
  it('offers no reactivation of an active person', async () => {
    await openPerson('Mateo Ibarra');

    expect(screen.queryByRole('button', { name: 'Reactivar' })).toBeNull();
  });

  it('shows her revoked computer as revoked, with nothing to disconnect (V6)', async () => {
    const api = annotatorApi();
    api.answer(
      '/synchronisation/list_connected_devices',
      done([{ ...LAPTOP, revoked: true, revoked_at: '2026-11-12T15:00:00Z' }]),
    );

    open(api);

    expect(await screen.findByText('revocada hace 2 h')).toBeVisible();
    expect(screen.queryByRole('button', { name: /Desconectar/u })).toBeNull();
  });
});

// The grants of a page, as the core gives them, with the author's display name (D-580).
const granted = (...roles: readonly Role[]): PersonDetail['roles'] =>
  roles.map((role) => ({
    role,
    granted_at: '2026-10-01T15:00:00Z',
    granted_by: AUTHOR,
    ends_on: null,
    escalation_days: null,
    review_batch_days: null,
  }));

const listed = (person: string, full_name: string, extra?: object): PersonListItem => ({
  person,
  full_name,
  roles: ['annotator'],
  status: 'Active',
  open_load: 0,
  ...extra,
});

function withListing(people: PersonListItem[]): PeopleApi {
  return peopleApi().answer(
    '/synchronisation/get_people_listing',
    done({ people, coordinators_folder_holders: 1, only_active_coordinator: true }),
  );
}

async function inviting(api: PeopleApi = peopleApi()): Promise<ReturnType<typeof open>> {
  const opened = open(api);
  await press(opened.user, 'Invitar persona');
  await opened.user.type(screen.getByLabelText('Nombre completo'), '  Gabriel Ramos ');
  await opened.user.type(
    screen.getByLabelText('Correo de su cuenta de almacenamiento'),
    'gabriel@correo.example',
  );
  return opened;
}

describe('the rules of the listing', () => {
  it('finds a name that carries an accent', async () => {
    const { user } = open(withListing([listed(IRENE, 'Sofía Paz')]));

    await user.type(await screen.findByRole('searchbox'), 'sofia');

    expect(screen.getByRole('button', { name: 'Sofía Paz' })).toBeVisible();
  });

  it('shows nobody for a contact that no person holds', async () => {
    const { user } = open();

    await user.type(await screen.findByRole('searchbox'), 'nadie@correo.example');

    expect(await screen.findByText('Ninguna persona coincide con lo que buscas.')).toBeVisible();
  });

  it('shows the sixth person on a second page, and a search returns to the first', async () => {
    const { user } = open();

    await press(user, 'Página siguiente');
    const second = screen.getByRole('button', { name: 'Hugo Salas' });
    await user.type(screen.getByRole('searchbox'), 'a');

    expect(second).toBeDefined();
    expect(screen.getByText('1–5 de 6')).toBeVisible();
  });

  it.each([
    ['Rol', 'Experto', 'Irene Vallejo'],
    ['Estado', 'Inactivo', 'Hugo Salas'],
  ])('narrows by %s', async (filter, choice, kept) => {
    const { user } = open();

    await press(user, filter);
    await user.click(await screen.findByRole('menuitemcheckbox', { name: choice }));
    await user.keyboard('{Escape}');

    expect(screen.getByRole('button', { name: kept })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Mateo Ibarra' })).toBeNull();
  });

  it('names an anonymised person and never says that she awaits a role (E13)', async () => {
    const api = withAnonymised(peopleApi());
    const { user } = open(api);
    await screen.findByRole('button', { name: 'Persona anonimizada' });
    const awaiting = screen.queryByText('Espera un rol');
    expect(screen.getByText('PA')).toBeInTheDocument();
    await user.type(screen.getByRole('searchbox'), 'anonimizada');
    expect(screen.queryByRole('button', { name: 'Mateo Ibarra' })).toBeNull();

    await press(user, 'Persona anonimizada');

    expect(awaiting).toBeNull();
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Persona anonimizada' }),
    ).toBeVisible();
    expect(sent(api, '/synchronisation/get_person')).toContainEqual({
      coordinator: COORDINATOR,
      person: ANONYMISED,
    });
  });

  it('says that a member with no role awaits one (V11)', async () => {
    open(withListing([listed(IRENE, 'Irene Vallejo', { roles: [] })]));

    expect(await screen.findByText('Espera un rol')).toBeVisible();
  });

  it('names the active coordinator as the only one', async () => {
    const coordinator = { roles: ['coordinator'] };
    open(
      withListing([
        listed(HUGO, 'Hugo Salas', { ...coordinator, status: 'Inactive' }),
        listed(COORDINATOR, 'Nora Salcedo', coordinator),
      ]),
    );

    expect(await screen.findByText(/Nora Salcedo es el único coordinador/u)).toBeVisible();
  });
});

describe('the rules of the invitation', () => {
  it('sends the chosen roles and trims the texts', async () => {
    const { api, user } = await inviting();
    await press(user, 'Experto');
    await press(user, 'Anotador');

    await confirm(user, 'Invitar');

    await screen.findByDisplayValue(JOIN_CODE);
    expect(sent(api, '/synchronisation/create_person')).toMatchObject([
      { person: { full_name: 'Gabriel Ramos', roles: ['expert'] } },
    ]);
  });

  it('asks for at least one role', async () => {
    const { api, user } = await inviting();
    await press(user, 'Anotador');

    await confirm(user, 'Invitar');

    expect(screen.getByText('Elige al menos un rol.')).toBeVisible();
    expect(sent(api, '/synchronisation/create_person')).toEqual([]);
  });

  it.each([
    [
      'V7',
      () => peopleApi().answer('/synchronisation/get_person_by_full_name', done(PEOPLE[1] ?? null)),
    ],
    [
      'E1',
      () =>
        peopleApi()
          .answer('/synchronisation/create_person', refused(409, 'ContactAlreadyRegistered'))
          .answer('/synchronisation/get_person_by_contact', done(PEOPLE[1] ?? null)),
    ],
  ])('opens the other record from the warning of %s', async (_flow, fake) => {
    const { user } = await inviting(fake());
    await confirm(user, 'Invitar');

    await confirm(user, 'Abrir su registro');

    expect(await screen.findByRole('heading', { level: 1, name: 'Irene Vallejo' })).toBeVisible();
  });

  it('copies the join code', async () => {
    const { user } = await inviting();
    await confirm(user, 'Invitar');

    await confirm(user, 'Copiar');

    expect(await screen.findByText('Código copiado')).toBeVisible();
    await expect(navigator.clipboard.readText()).resolves.toBe(JOIN_CODE);
  });

  it('keeps the dialog open to read again a join code that it could not read', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/get_person_invitation', { outcome: 'core-unavailable' });
    const { user } = await inviting(api);
    await confirm(user, 'Invitar');
    const said = await screen.findByRole('alert');
    const words = said.textContent;
    api.answer(
      '/synchronisation/get_person_invitation',
      done({
        person: IRENE,
        full_name: 'Gabriel Ramos',
        roles: ['annotator'],
        status: 'Active',
        shared_folders: ['SharedFolder'],
        join_code: JOIN_CODE,
      }),
    );

    await confirm(user, 'Leer otra vez');

    expect(words).toBe('PACHA registró a la persona, pero no pudo leer su código de unión.');
    expect(asked(api, '/synchronisation/get_person_invitation')).toEqual({
      coordinator: COORDINATOR,
      contact: 'gabriel@correo.example',
    });
    expect(await screen.findByDisplayValue(JOIN_CODE)).toBeVisible();
  });

  it('says that it could not look for the same name, and creates nobody', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/get_person_by_full_name', { outcome: 'core-unavailable' });
    const { user } = await inviting(api);

    await confirm(user, 'Invitar');

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA todavía no responde.');
    expect(sent(api, '/synchronisation/create_person')).toEqual([]);
  });

  it('drops the warning once the name changes', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/get_person_by_full_name', done(PEOPLE[1] ?? null));
    const { user } = await inviting(api);
    await confirm(user, 'Invitar');
    await screen.findByRole('alert');

    await user.type(screen.getByLabelText('Nombre completo'), 's');

    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('the facts of a person', () => {
  it('shows who granted each role, the specialist limits and the folders', async () => {
    const api = peopleApi();
    api.details.set(MATEO, {
      ...MATEO_DETAIL,
      roles: granted('specialist').map((one) => ({
        ...one,
        ends_on: '2027-04-19',
        escalation_days: 7,
        review_batch_days: 10,
      })),
      shared_folders: ['SharedFolder', 'ThirdFolder'],
      imported: 3,
      started: 2,
      accepted: 1,
    });

    await openPerson('Mateo Ibarra', api);

    expect(screen.getByText('Dado por Nora S. el 1 oct.')).toBeVisible();
    expect(screen.getByText('Especialista hasta el 19 abr 2027.')).toBeVisible();
    expect(
      screen.getByText('Plazos en días: 7 por escalamiento y 10 por lote de revisión.'),
    ).toBeVisible();
    expect(screen.getByText('la carpeta compartida y la de campos restringidos')).toBeVisible();
    expect(screen.getByText('Importados: 3. Empezados: 2. Aceptados: 1.')).toBeVisible();
    // A specialist who holds the role already is asked for no new end date.
    expect(screen.queryByLabelText('Fecha de fin')).toBeNull();
  });

  it('says that a person with no act has done nothing, and saves nothing unchanged', async () => {
    const { api, user } = await openPerson('Mateo Ibarra');

    await press(user, 'Guardar cambios');

    expect(screen.getByRole('alert')).toHaveTextContent('No hay cambios que guardar.');
    expect(screen.getByText('No ha importado, empezado ni aceptado nada.')).toBeVisible();
    expect(sent(api, '/synchronisation/update_person')).toEqual([]);
    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('shows the display name apart from the full one, and «Ninguna» with no folder', async () => {
    const api = peopleApi();
    api.details.set(MATEO, { ...MATEO_DETAIL, display_name: 'Mateo I.', shared_folders: [] });

    await openPerson('Mateo Ibarra', api);

    expect(screen.getByText('Mateo I.')).toBeVisible();
    expect(screen.getByText('Ninguna')).toBeVisible();
  });

  it('leaves out an author whom the core does not name (D-580)', async () => {
    const api = peopleApi();
    api.details.set(MATEO, {
      ...MATEO_DETAIL,
      roles: granted('annotator').map((one) => ({ ...one, granted_by: '' })),
      devices: [{ ...LAPTOP, revoked: true, revoked_at: '2026-11-12T15:00:00Z', revoked_by: '' }],
    });
    api.answer(
      '/synchronisation/get_latest_security_act',
      done({ act: 'ComputerKeyRevoked', counts_from: '2026-11-12T15:00:00Z', made_by: '' }),
    );

    await openPerson('Mateo Ibarra', api);

    expect(screen.getByText('Dado el 1 oct.')).toBeVisible();
    expect(screen.getByText('revocada hace 2 h')).toBeVisible();
    expect(
      await screen.findByText('Último cambio de acceso, hace 2 h: se revocó una computadora.'),
    ).toBeVisible();
  });

  it('removes the roles switched off, and asks about no answer of an annotator', async () => {
    const api = peopleApi();
    api.details.set(MATEO, { ...MATEO_DETAIL, roles: granted('annotator', 'ML practitioner') });
    const { user } = await openPerson('Mateo Ibarra', api);

    await user.click(screen.getByRole('switch', { name: 'Practicante de ML' }));
    await user.click(screen.getByRole('switch', { name: 'Anotador' }));
    await press(user, 'Guardar cambios');

    await screen.findByText('Cambios guardados');
    expect(sent(api, '/synchronisation/update_person')).toMatchObject([
      { changes: { roles_to_remove: ['annotator', 'ML practitioner'], roles_to_grant: [] } },
    ]);
    // Only the answers of an expert or a specialist can be excluded (V12).
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('words each computer apart and hands the name of the person to the top bar', async () => {
    const onBar = vi.fn();
    const api = peopleApi();
    render(
      <SignInProvider api={api}>
        <LocalApiProvider api={api}>
          <ScreenBarHost onBar={onBar}>
            <People now={NOW} />
          </ScreenBarHost>
        </LocalApiProvider>
      </SignInProvider>,
    );

    await press(userEvent.setup(), 'Mateo Ibarra');
    await screen.findByRole('heading', { level: 1, name: 'Mateo Ibarra' });

    const computers = screen.getAllByRole('button', { name: /^Revocar / });
    expect(new Set(computers.map((one) => one.getAttribute('aria-label'))).size).toBe(2);
    expect(onBar).toHaveBeenLastCalledWith({ crumbs: [{ label: 'Mateo Ibarra' }] });
  });

  it('gives no time to a revocation that has not arrived (D-603)', async () => {
    const api = peopleApi();
    api.details.set(MATEO, {
      ...MATEO_DETAIL,
      devices: [{ ...LAPTOP, revoked: true, revoked_by: '' }],
    });

    await openPerson('Mateo Ibarra', api);

    expect(screen.getByText('revocada; cuenta cuando llegue a la nube')).toBeVisible();
  });

  it('reads the page again after a revocation, and says which computer asks', async () => {
    const { api, user } = await openPerson('Mateo Ibarra');
    const own = (): number =>
      sent(api, '/synchronisation/get_person').filter(
        (input) => (input as { person: string }).person === MATEO,
      ).length;
    const before = own();

    await press(user, `Revocar ${LAPTOP_NAME}`);
    await confirm(user, 'Revocar');

    await waitFor(() => {
      expect(own()).toBeGreaterThan(before);
    });
    expect(sent(api, '/synchronisation/get_connected_device')).toEqual([
      {
        member: COORDINATOR,
        person: MATEO,
        computer: LAPTOP.computer,
        this_computer: NORA.this_computer,
      },
    ]);
  });

  it('closes the dialog when someone else changed her meanwhile (E8)', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/update_person', refused(409, 'PersonChangedMeanwhile'));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Desactivar');
    await confirm(user, 'Desactivar');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(screen.getByRole('alert')).toHaveTextContent('Otra persona cambió este registro.');
  });

  it('names the coordinator who must change her own record (E6)', async () => {
    const api = peopleApi();
    api
      .answer('/synchronisation/update_person', refused(409, 'OwnChangeNeedsAnotherCoordinator'))
      .answer('/synchronisation/delete_person', refused(409, 'OwnChangeNeedsAnotherCoordinator'))
      .answer(
        '/synchronisation/list_active_coordinators',
        done([listed(COORDINATOR, 'Nora Salcedo'), listed(IRENE, 'Celia Ríos')]),
      );
    const { user } = await openPerson('Nora Salcedo', api);
    const words = 'No puedes hacer este cambio sobre tu propio registro: Celia Ríos debe hacerlo.';

    await user.click(screen.getByRole('switch', { name: 'Coordinador' }));
    await press(user, 'Guardar cambios');
    const changing = (await screen.findByRole('alert')).textContent;
    await press(user, 'Borrar');
    await confirm(user, 'Borrar');

    expect(changing).toBe(words);
    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(words);
  });

  it('asks for another coordinator when it cannot read who they are (E6)', async () => {
    const api = peopleApi();
    api
      .answer('/synchronisation/update_person', refused(409, 'OwnChangeNeedsAnotherCoordinator'))
      .answer('/synchronisation/list_active_coordinators', { outcome: 'core-unavailable' });
    const { user } = await openPerson('Nora Salcedo', api);

    await user.click(screen.getByRole('switch', { name: 'Coordinador' }));
    await press(user, 'Guardar cambios');

    expect(await screen.findByRole('alert')).toHaveTextContent('Debe hacerlo otro coordinador.');
  });

  it('says that an inactive person is retired already (E2)', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/delete_person', refused(409, 'PersonHoldsRecords'));
    const { user } = open(api);
    await user.type(await screen.findByRole('searchbox'), 'hugo');
    await press(user, 'Hugo Salas');

    await press(user, 'Borrar');
    await confirm(user, 'Borrar');

    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(
      'Ya está retirada, porque está inactiva.',
    );
  });

  it('lets a coordinator name the keeper of the backups she still keeps (V9)', async () => {
    const api = peopleApi();
    api.answer('/media/list_backups_kept', done([BACKUP]));
    const { user } = await openPerson('Mateo Ibarra', api);
    const readings = sent(api, '/media/list_backups_kept').length;
    expect(asked(api, '/media/list_backups_kept')).toEqual({
      coordinator: COORDINATOR,
      person: MATEO,
    });

    await press(user, 'Anotar quién las guarda');
    const keepers = await screen.findByRole('dialog', {
      name: 'Otro coordinador debe recuperar cada copia',
    });
    await confirm(user, 'Entendido');

    expect(keepers).toBeDefined();
    // The card reads again what she still keeps once the dialog closes.
    await waitFor(() => {
      expect(sent(api, '/media/list_backups_kept').length).toBeGreaterThan(readings);
    });
  });

  it('lists the backups of an inactive coordinator, and says a failed read (V9)', async () => {
    const api = peopleApi();
    api.details.set(MATEO, { ...MATEO_DETAIL, roles: granted('coordinator'), status: 'Inactive' });
    api.answer('/media/list_backups_kept', done([BACKUP]));
    const { user } = await openPerson('Mateo Ibarra', api);
    const card = await screen.findByRole('region', {
      name: 'Copias de respaldo que todavía guarda',
    });
    api.answer('/media/list_backups_kept', { outcome: 'core-unavailable' });
    await press(user, 'Anotar quién las guarda');

    await confirm(user, 'Entendido');

    expect(card).toHaveTextContent('COPIA-B7: LOM03');
    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA todavía no responde.');
  });
});

describe('what the dialogs wait for and say', () => {
  it.each([
    [`Revocar ${LAPTOP_NAME}`, 'Revocar'],
    ['Desactivar', 'Desactivar'],
    ['Borrar', 'Borrar'],
  ])('holds «%s» until the unsent media are read (V10)', async (act, confirming) => {
    const api = peopleApi();
    api.pending.add('/media/list_unsent_media');
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, act);

    expect(within(dialog()).getByRole('button', { name: confirming })).toBeDisabled();
    expect(within(dialog()).getByRole('status')).toHaveTextContent('PACHA está leyendo');
  });

  it.each([
    [`Revocar ${LAPTOP_NAME}`, 'Revocar'],
    ['Desactivar', 'Desactivar'],
    ['Borrar', 'Borrar'],
  ])('cannot tell what «%s» would lose, and lets her go on (V10, E12)', async (act, confirming) => {
    const api = peopleApi();
    api.answer('/media/list_unsent_media', { outcome: 'core-unavailable' });
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, act);

    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(
      'Si sigues, no sabrás qué medios se pierden.',
    );
    expect(within(dialog()).getByRole('button', { name: confirming })).toBeEnabled();
  });

  it('asks to wait for the unsent media (V10)', async () => {
    const api = peopleApi();
    api.answer('/media/list_unsent_media', done([{ card: 'RIV07_R1', media_count: 1 }]));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Desactivar');

    expect(await screen.findByText('RIV07_R1: 1 archivo')).toBeVisible();
    expect(screen.getByText(/Espera a que PACHA los envíe/u)).toBeVisible();
  });

  // The two decisions that wait for a warning of what they destroy.
  const WARNINGS = [
    ['/synchronisation/get_anonymisation_warning', 'Hugo Salas', 'Anonimizar'],
    ['/annotation/list_fields_leaving_final', 'Irene Vallejo', 'Excluir sus respuestas'],
  ] as const;

  async function deciding(api: PeopleApi, name: string, decision: string): Promise<void> {
    const { user } = open(api);
    await user.type(await screen.findByRole('searchbox'), name);
    await press(user, name);
    await screen.findByRole('heading', { level: 1, name });
    if (decision === 'Anonimizar') {
      await press(user, 'Anonimizar');
    } else {
      await user.click(screen.getByRole('switch', { name: 'Experto' }));
      await press(user, 'Guardar cambios');
    }
  }

  it.each(WARNINGS)('offers no decision while %s is being read', async (path, name, decision) => {
    const api = peopleApi();
    api.pending.add(path);

    await deciding(api, name, decision);

    expect(await screen.findByRole('dialog')).toHaveTextContent('Leyendo');
    expect(within(dialog()).queryByRole('button', { name: decision })).toBeNull();
  });

  it.each(WARNINGS)('offers no decision when %s fails (D-770)', async (path, name, decision) => {
    const api = peopleApi();
    api.answer(path, { outcome: 'core-unavailable' });

    await deciding(api, name, decision);

    expect(await within(await screen.findByRole('dialog')).findByRole('alert')).toHaveTextContent(
      'PACHA todavía no responde.',
    );
    expect(dialog()).not.toHaveTextContent('Leyendo');
    expect(within(dialog()).queryByRole('button', { name: decision })).toBeNull();
  });

  it('lists the backups and says why the core refused to anonymise', async () => {
    const api = peopleApi();
    api
      .answer(
        '/synchronisation/get_anonymisation_warning',
        done({ effects: ['CannotBeUndone'], backups_holding_files: [BACKUP] }),
      )
      .answer('/synchronisation/anonymise_person', refused(403, 'ActOutsideRole'));
    const { user } = open(api);
    await user.type(await screen.findByRole('searchbox'), 'hugo');
    await press(user, 'Hugo Salas');
    await press(user, 'Anonimizar');
    const backup = await within(dialog()).findByText('COPIA-B7: LOM03, del 12 nov 2025');

    await confirm(user, 'Anonimizar');

    expect(backup).toBeDefined();
    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(
      'Tu rol no permite este acto.',
    );
  });

  it('returns to the listing once a person is anonymised', async () => {
    const { user } = open();
    await user.type(await screen.findByRole('searchbox'), 'hugo');
    await press(user, 'Hugo Salas');
    await press(user, 'Anonimizar');

    await confirm(user, 'Anonimizar');

    expect(await screen.findByRole('heading', { name: 'Personas' })).toBeVisible();
  });

  it('says why a keeper was not recorded', async () => {
    const api = peopleApi();
    api
      .answer('/media/list_backups_kept', done([BACKUP]))
      .answer('/media/record_backup_keeper', { outcome: 'not-sent', reason: 'unknown' } as never);
    const { user } = await openPerson('Mateo Ibarra', api);
    await press(user, 'Anotar quién las guarda');
    const unchosen = await within(dialog()).findByRole('button', {
      name: 'Anotar quién la guarda',
    });
    expect(unchosen).toBeDisabled();
    await choose(user, 'Quién guarda COPIA-B7', 'Nora Salcedo');

    await confirm(user, 'Anotar quién la guarda');

    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(
      'PACHA no pudo completar el acto.',
    );
    expect(within(dialog()).queryByRole('button', { name: 'Anotado' })).toBeNull();
  });

  it('says that it could not read the coordinators who may keep a backup', async () => {
    const api = peopleApi();
    api
      .answer('/media/list_backups_kept', done([BACKUP]))
      .answer('/synchronisation/list_active_coordinators', { outcome: 'core-unavailable' });
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Anotar quién las guarda');

    expect(await within(dialog()).findByRole('alert')).toHaveTextContent('todavía no responde');
  });

  it('says that it could not read her open assignments (E3)', async () => {
    const api = peopleApi();
    api
      .answer('/synchronisation/update_person', refused(409, 'PersonHoldsOpenAssignment'))
      .answer('/annotation/list_open_assignments', { outcome: 'core-unavailable' });
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Desactivar');
    await confirm(user, 'Desactivar');

    expect(await screen.findByRole('dialog', { name: /asignación abierta/u })).toBeVisible();
    expect(await within(dialog()).findByRole('alert')).toHaveTextContent('todavía no responde');
  });
});

describe('the rules of her own record and of the matrix', () => {
  it.each([
    ['/synchronisation/list_connected_devices', 'alert'],
    ['/synchronisation/get_language', 'alert'],
  ] as const)('says that it could not read %s', async (path, role) => {
    const api = annotatorApi();
    api.answer(path, { outcome: 'core-unavailable' });

    open(api);

    expect(await screen.findByRole(role)).toHaveTextContent('PACHA todavía no responde.');
  });

  it('says why a disconnection or a language was refused', async () => {
    const api = annotatorApi();
    api
      .answer('/synchronisation/disconnect_computer', refused(403, 'ActOutsideRole'))
      .answer('/synchronisation/change_language', { outcome: 'core-unavailable' });
    const { user } = open(api);

    await press(user, `Desconectar ${LAPTOP_NAME}`);
    await confirm(user, 'Desconectar');
    const disconnecting = (await screen.findByRole('alert')).textContent;
    await choose(user, 'Idioma', 'Inglés');

    expect(disconnecting).toBe('Tu rol no permite este acto.');
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('PACHA todavía no responde.');
    });
  });

  it.each([
    ['disconnection', '/synchronisation/list_connected_devices'],
    ['change of language', '/synchronisation/get_language'],
  ] as const)('reads her record again after a %s', async (act, path) => {
    const { api, user } = open(annotatorApi());
    await screen.findByRole('combobox', { name: 'Idioma' });
    const before = sent(api, path).length;

    if (act === 'disconnection') {
      await press(user, `Desconectar ${LAPTOP_NAME}`);
      await confirm(user, 'Desconectar');
    } else {
      await choose(user, 'Idioma', 'Inglés');
    }

    await waitFor(() => {
      expect(sent(api, path).length).toBeGreaterThan(before);
    });
  });

  it('gives no time to a revocation of hers that has not arrived (D-603)', async () => {
    const api = annotatorApi();
    api.answer('/synchronisation/list_connected_devices', done([{ ...LAPTOP, revoked: true }]));

    open(api);

    expect(await screen.findByText('revocada; cuenta cuando llegue a la nube')).toBeVisible();
  });

  it('says that it could not read the role matrix', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/list_role_permissions', { outcome: 'core-unavailable' });
    const { user } = open(api);

    await press(user, 'Qué puede hacer cada rol');

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA todavía no responde.');
  });

  it('hands the title of the matrix to the top bar', async () => {
    const onBar = vi.fn();
    const api = peopleApi();
    render(
      <SignInProvider api={api}>
        <LocalApiProvider api={api}>
          <ScreenBarHost onBar={onBar}>
            <People now={NOW} />
          </ScreenBarHost>
        </LocalApiProvider>
      </SignInProvider>,
    );

    await press(userEvent.setup(), 'Qué puede hacer cada rol');

    await waitFor(() => {
      expect(onBar).toHaveBeenLastCalledWith({ crumbs: [{ label: 'Qué puede hacer cada rol' }] });
    });
  });

  it('puts each action and folder beside the roles that the core allows', async () => {
    const { api, user } = open();

    await press(user, 'Qué puede hacer cada rol');
    const people = await screen.findByRole('row', { name: /Gestionar personas y roles/u });
    expect(asked(api, '/synchronisation/list_role_permissions')).toEqual({
      coordinator: COORDINATOR,
    });
    const folder = screen.getByRole('row', { name: /Carpeta de coordinación/u });

    expect(within(people).getAllByRole('cell')[3]).toHaveTextContent('Sí');
    expect(within(people).getAllByRole('cell')[0]).toHaveTextContent('En partesolo su registro');
    expect(
      within(folder)
        .getAllByRole('cell')
        .map((one) => one.textContent),
    ).toEqual(['—No', '—No', '—No', 'Sí', '—No']);
  });
});

describe('the rules that follow one another on a page', () => {
  it.each([
    ['Rol', 'Anotador'],
    ['Estado', 'Activo'],
  ])('returns to the first page with a new filter by %s', async (filter, choice) => {
    const many = Array.from({ length: 12 }, (_, at) =>
      listed(`bbbbbbbb-0000-4000-8000-0000000000${String(at + 10)}`, `Persona ${String(at)}`),
    );
    const { user } = open(withListing(many));
    await press(user, 'Página siguiente');

    await press(user, filter);
    await user.click(await screen.findByRole('menuitemcheckbox', { name: choice }));
    await user.keyboard('{Escape}');

    expect(screen.getByText('1–5 de 12')).toBeVisible();
  });

  it('closes anonymising when someone else changed her meanwhile (E8)', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/anonymise_person', refused(409, 'PersonChangedMeanwhile'));
    const { user } = open(api);
    await user.type(await screen.findByRole('searchbox'), 'hugo');
    await press(user, 'Hugo Salas');
    await press(user, 'Anonimizar');

    await confirm(user, 'Anonimizar');

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(screen.getByRole('alert')).toHaveTextContent('Otra persona cambió este registro.');
  });

  it('says a refused deactivation once, in its dialog', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/update_person', refused(409, 'LastActiveCoordinator'));
    const { user } = await openPerson('Mateo Ibarra', api);
    await press(user, 'Desactivar');

    await confirm(user, 'Desactivar');

    await within(dialog()).findByRole('alert');
    expect(screen.getAllByRole('alert', { hidden: true })).toHaveLength(1);
  });

  it('joins three folders that it did not share with commas and «ni»', async () => {
    const api = peopleApi();
    api.answer(
      '/synchronisation/get_person_invitation',
      done({
        person: IRENE,
        full_name: 'Gabriel Ramos',
        roles: ['annotator'],
        status: 'Active',
        shared_folders: [],
        join_code: JOIN_CODE,
      }),
    );
    const { user } = await inviting(api);

    await confirm(user, 'Invitar');

    expect(
      await screen.findByText(
        /No compartió la carpeta compartida, la de campos restringidos ni la de coordinación/u,
      ),
    ).toBeVisible();
  });

  it('says that a search by contact got no answer, and never that nobody matches', async () => {
    const api = peopleApi();
    api.answer('/synchronisation/get_person_by_contact', { outcome: 'core-unavailable' });
    const { user } = open(api);

    await user.type(await screen.findByRole('searchbox'), 'x@correo.example');

    expect(await screen.findByRole('alert')).toHaveTextContent('PACHA todavía no responde.');
    expect(screen.queryByText('Ninguna persona coincide con lo que buscas.')).toBeNull();
  });
});

// A second coordinator reads no full name of a person whom the first one invited until an exchange
// of her computer reads the person file (D-770).
describe('a person whose person file no exchange has read yet', () => {
  function elsewhere(person: string, display_name: string): PeopleApi {
    const api = peopleApi();
    const detail = api.details.get(person) ?? MATEO_DETAIL;
    api.details.set(person, { ...detail, full_name: '', display_name });
    return api;
  }

  it('reads her display name, finds her by it and never calls her anonymised', async () => {
    const api = elsewhere(HUGO, 'Hugo S.').answer(
      '/synchronisation/get_people_listing',
      done({
        people: [...PEOPLE.slice(0, 2), listed(HUGO, '', { status: 'Inactive' })],
        coordinators_folder_holders: 1,
        only_active_coordinator: true,
      }),
    );
    const { user } = open(api);
    await screen.findByRole('button', { name: 'Hugo S.' });
    await user.type(screen.getByRole('searchbox'), 'hugo s');

    await press(user, 'Hugo S.');

    expect(await screen.findByRole('heading', { level: 1, name: 'Hugo S.' })).toBeVisible();
    expect(screen.getByText('No está en esta computadora')).toBeVisible();
    expect(screen.queryByText('Persona anonimizada')).toBeNull();
  });

  it('names by it the coordinator who must change her own record (E6)', async () => {
    const api = elsewhere(IRENE, 'Irene V.')
      .answer('/synchronisation/update_person', refused(409, 'OwnChangeNeedsAnotherCoordinator'))
      .answer('/synchronisation/list_active_coordinators', done([listed(IRENE, '')]));
    const { user } = await openPerson('Nora Salcedo', api);

    await user.click(screen.getByRole('switch', { name: 'Coordinador' }));
    await press(user, 'Guardar cambios');

    expect(await screen.findByRole('alert')).toHaveTextContent('registro: Irene V. debe hacerlo.');
  });

  it('offers her by it as the keeper of a backup (V9)', async () => {
    const api = elsewhere(IRENE, 'Irene V.')
      .answer('/media/list_backups_kept', done([BACKUP]))
      .answer('/synchronisation/list_active_coordinators', done([listed(IRENE, '')]));
    const { user } = await openPerson('Mateo Ibarra', api);

    await press(user, 'Anotar quién las guarda');
    (await screen.findByRole('combobox', { name: 'Quién guarda COPIA-B7' })).focus();
    await user.keyboard('{Enter}');

    expect(await screen.findByRole('option', { name: 'Irene V.' })).toBeVisible();
  });

  it('names by it the record that holds a repeated contact (E1)', async () => {
    const api = elsewhere(IRENE, 'Irene V.')
      .answer('/synchronisation/create_person', refused(409, 'ContactAlreadyRegistered'))
      .answer('/synchronisation/get_person_by_contact', done(listed(IRENE, '')));
    const { user } = await inviting(api);

    await confirm(user, 'Invitar');

    expect(await screen.findByRole('alert')).toHaveTextContent('Es Irene V.: anotador, activo');
  });
});

// A chip of one rank's row, which is a pressed or released button (D-1106).
const chip = async (rank: string, name: string): Promise<HTMLElement> =>
  within(await screen.findByRole('toolbar', { name: rank })).getByRole('button', { name });

// Every word that promises what only a cloud storage has: a code, an account or a shared folder.
const CLOUD_WORDS = /código de unión|cuenta|carpeta/u;

async function openInvitation(api: PeopleApi): Promise<UserEvent> {
  const { user } = open(api);
  await press(user, 'Invitar persona');
  await user.type(screen.getByLabelText('Nombre completo'), 'Gabriel Ramos');
  return user;
}

const createdWith = (api: PeopleApi): unknown => sent(api, '/synchronisation/create_person');

describe('the invitation on each kind of storage (UC-36 V11, D-812)', () => {
  it('asks how to reach the person on a network drive and takes a telephone number', async () => {
    const api = peopleApi().answer('/synchronisation/get_storage_client', done(null));
    const user = await openInvitation(api);
    await screen.findByText(/Dale acceso con los permisos de la unidad/u);
    const words = dialog().textContent;

    const field = screen.getByLabelText('Correo o teléfono');
    await user.type(field, '099 000 0000');
    const form = field.getAttribute('type');
    await confirm(user, 'Invitar');

    // A telephone number has no e-mail form to check. The lead says that no code exists and
    // promises neither an account nor a shared folder.
    expect(form).toBe('text');
    expect(words).toContain('así que no hay código de unión');
    expect(words).not.toMatch(/cuenta|carpeta|te muestra/u);
    expect(screen.queryByLabelText('Correo de su cuenta de almacenamiento')).toBeNull();
    expect(createdWith(api)).toMatchObject([{ person: { contact: '099 000 0000' } }]);
    expect(asked(api, '/synchronisation/get_storage_client')).toEqual({
      coordinator: COORDINATOR,
    });
  });

  it.each([
    ['fails', { outcome: 'core-unavailable' } as const],
    ['never ends', undefined],
  ])('promises nothing and still invites while the read of the storage %s', async (_, answer) => {
    const api = peopleApi();
    if (answer === undefined) {
      api.pending.add('/synchronisation/get_storage_client');
    } else {
      api.answer('/synchronisation/get_storage_client', answer);
    }
    const user = await openInvitation(api);
    await user.type(screen.getByLabelText('Correo o teléfono'), 'gabriel@correo.example');
    const words = dialog().textContent;

    await confirm(user, 'Invitar');

    expect(words).not.toMatch(CLOUD_WORDS);
    await screen.findByDisplayValue(JOIN_CODE);
    expect(createdWith(api)).toHaveLength(1);
  });

  it('words the registration without a gender', async () => {
    const api = peopleApi();
    const user = await openInvitation(api);
    await user.type(
      screen.getByLabelText('Correo de su cuenta de almacenamiento'),
      'gabriel@correo.example',
    );

    await confirm(user, 'Invitar');

    expect(
      await screen.findByRole('dialog', { name: 'Registraste a Gabriel Ramos' }),
    ).toBeVisible();
  });
});

// A storage that was not read takes the words of a network drive, which promise no account and
// no code (UC-36 V11).
describe.each([
  [
    'on a network drive',
    (api: PeopleApi) => api.answer('/synchronisation/get_storage_client', done(null)),
  ],
  [
    'after the read of the storage failed',
    (api: PeopleApi) =>
      api.answer('/synchronisation/get_storage_client', { outcome: 'core-unavailable' }),
  ],
])('the words about the contact %s', (_, storage) => {
  const without = (): PeopleApi => storage(peopleApi());

  async function invite(api: PeopleApi): Promise<void> {
    const user = await openInvitation(api);
    await user.type(await screen.findByLabelText('Correo o teléfono'), '099 000 0000');
    await confirm(user, 'Invitar');
  }

  it('asks for the e-mail or the telephone of an empty field', async () => {
    const api = without();
    const user = await openInvitation(api);
    const field = await screen.findByLabelText('Correo o teléfono');

    await confirm(user, 'Invitar');

    expect(screen.getByText('Escribe su correo o su teléfono.')).toBeVisible();
    expect(field).toHaveAttribute('type', 'text');
    expect(createdWith(api)).toEqual([]);
  });

  it('names no account when a repeated contact stops the invitation', async () => {
    await invite(
      without().answer('/synchronisation/create_person', refused(409, 'ContactAlreadyRegistered')),
    );

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Ya existe una persona con ese contacto.');
    expect(alert).not.toHaveTextContent('cuenta');
  });

  it('names no join code when it cannot read the invitation', async () => {
    await invite(
      without().answer('/synchronisation/get_person_invitation', { outcome: 'core-unavailable' }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'PACHA registró a la persona, pero no pudo leer la invitación.',
    );
  });
});

describe('the specialty in the invitation (UC-36 Create, D-768)', () => {
  async function expert(api: PeopleApi = peopleApi()): Promise<UserEvent> {
    const user = await openInvitation(api);
    await user.type(
      screen.getByLabelText('Correo de su cuenta de almacenamiento'),
      'gabriel@correo.example',
    );
    await press(user, 'Experto');
    return user;
  }

  it('sends the groups that she picks for an expert', async () => {
    const api = peopleApi();
    const user = await expert(api);

    await user.click(await chip('Clase', 'Mammalia'));
    await user.click(await chip('Orden', 'Carnivora'));
    await confirm(user, 'Invitar');

    await screen.findByDisplayValue(JOIN_CODE);
    expect(createdWith(api)).toMatchObject([
      { person: { specialty: [MAMMALIA.group, CARNIVORA.group] } },
    ]);
    expect(asked(api, '/annotation/list_taxonomic_groups')).toEqual({ member: COORDINATOR });
    expect(screen.queryByRole('textbox', { name: 'Especialidad' })).toBeNull();
  });

  it('asks nothing of an annotator and sends no specialty of a dropped expert role', async () => {
    const api = peopleApi();
    const user = await expert(api);
    await user.click(await chip('Clase', 'Mammalia'));

    await press(user, 'Experto');
    const field = screen.queryByRole('toolbar', { name: 'Clase' });
    await confirm(user, 'Invitar');

    expect(field).toBeNull();
    await screen.findByDisplayValue(JOIN_CODE);
    expect(createdWith(api)).toMatchObject([{ person: { specialty: [] } }]);
  });

  it('says that the species list has no group and lets the invitation go on', async () => {
    const api = peopleApi().answer('/annotation/list_taxonomic_groups', done([]));
    const user = await expert(api);
    const said = await screen.findByText(/todavía no tiene clases, órdenes ni familias/u);

    await confirm(user, 'Invitar');

    expect(said).toHaveTextContent(
      'La lista de especies todavía no tiene clases, órdenes ni familias. Registra su ' +
        'especialidad después, desde su página.',
    );
    await screen.findByDisplayValue(JOIN_CODE);
    expect(createdWith(api)).toMatchObject([{ person: { specialty: [] } }]);
  });

  it('says that it could not read the species list and lets the invitation go on', async () => {
    const api = peopleApi().answer('/annotation/list_taxonomic_groups', {
      outcome: 'core-unavailable',
    });
    const user = await expert(api);
    await screen.findByText('PACHA todavía no responde. Espera un momento y reintenta.');

    await confirm(user, 'Invitar');

    await screen.findByDisplayValue(JOIN_CODE);
    expect(createdWith(api)).toMatchObject([{ person: { specialty: [] } }]);
  });

  it('says that it is reading the species list while the list has not arrived', async () => {
    const api = peopleApi();
    api.pending.add('/annotation/list_taxonomic_groups');

    await expert(api);

    expect(screen.getByRole('status')).toHaveTextContent('Leyendo la lista de especies');
  });

  it('reads the species list again on «Reintentar» and keeps the focus in the field', async () => {
    const api = peopleApi().answer('/annotation/list_taxonomic_groups', {
      outcome: 'core-unavailable',
    });
    const user = await expert(api);
    // The first retry fails too, and the next one must still read.
    await press(user, 'Reintentar');
    api.answer('/annotation/list_taxonomic_groups', done(GROUPS));

    await press(user, 'Reintentar');

    await chip('Clase', 'Mammalia');
    expect(screen.getByRole('group', { name: 'Especialidad' })).toHaveFocus();
  });

  it('draws no row for a rank that has no group', async () => {
    const api = peopleApi().answer('/annotation/list_taxonomic_groups', done([MAMMALIA]));

    await expert(api);

    await chip('Clase', 'Mammalia');
    expect(screen.queryByRole('toolbar', { name: 'Orden' })).toBeNull();
    expect(screen.queryByRole('toolbar', { name: 'Familia' })).toBeNull();
  });

  it('keeps the picked groups when the core refuses the invitation', async () => {
    const api = peopleApi().answer(
      '/synchronisation/create_person',
      refused(409, 'ContactAlreadyRegistered'),
    );
    const user = await expert(api);
    await user.click(await chip('Clase', 'Mammalia'));

    await confirm(user, 'Invitar');

    await screen.findByRole('alert');
    expect(await chip('Clase', 'Mammalia')).toHaveAttribute('aria-pressed', 'true');
  });
});

// Irene, an expert who holds these groups.
const irene = (...specialty: string[]): PeopleApi => withSpecialty(peopleApi(), IRENE, specialty);

const changesSent = (api: PeopleApi): unknown =>
  sent(api, '/synchronisation/update_person').map(
    (input) => (input as { changes: unknown }).changes,
  );

describe('the specialty on a page (UC-36 Update and V2, D-768)', () => {
  it('shows her groups by name and saves a change with her whole specialty', async () => {
    // Held in the other order, so the sentence shows that it follows the order of the list.
    const api = irene(CARNIVORA.group, MAMMALIA.group);
    const { user } = await openPerson('Irene Vallejo', api);
    await screen.findByText('Registrada: Mammalia y Carnivora.');

    await user.click(await chip('Orden', 'Carnivora'));
    await user.click(await chip('Familia', 'Felidae'));
    // The sentence names what is recorded, so a choice that is not saved leaves it as it was.
    expect(screen.getByText('Registrada: Mammalia y Carnivora.')).toBeVisible();
    await press(user, 'Guardar cambios');

    await screen.findByText('Cambios guardados');
    expect(changesSent(api)).toEqual([
      {
        roles_to_grant: [],
        roles_to_remove: [],
        specialty: [MAMMALIA.group, FELIDAE.group],
        status: null,
      },
    ]);
  });

  it('empties her specialty when she releases every group', async () => {
    const api = irene(MAMMALIA.group);
    const { user } = await openPerson('Irene Vallejo', api);

    await user.click(await chip('Clase', 'Mammalia'));
    await press(user, 'Guardar cambios');

    await screen.findByText('Cambios guardados');
    expect(changesSent(api)).toMatchObject([{ specialty: [] }]);
  });

  it.each([
    [1, '1 grupo que la lista de especies no nombra'],
    [2, '2 grupos que la lista de especies no nombra'],
  ])('counts and keeps %i of her groups that the list does not name', async (count, words) => {
    const unnamed = [
      'dddddddd-0000-4000-8000-000000000001',
      'dddddddd-0000-4000-8000-000000000002',
    ].slice(0, count);
    const api = irene(...unnamed);
    const { user } = await openPerson('Irene Vallejo', api);
    await screen.findByText(`Registrada: ${words}.`);

    await user.click(await chip('Familia', 'Felidae'));
    await press(user, 'Guardar cambios');

    await screen.findByText('Cambios guardados');
    expect(changesSent(api)).toMatchObject([{ specialty: [...unnamed, FELIDAE.group] }]);
  });

  it('keeps the focus on «Guardar cambios» once the saved specialty is read back', async () => {
    const api = irene(MAMMALIA.group);
    const { user } = await openPerson('Irene Vallejo', api);
    await user.click(await chip('Familia', 'Felidae'));
    withSpecialty(api, IRENE, [MAMMALIA.group, FELIDAE.group]);

    await press(user, 'Guardar cambios');

    await screen.findByText('Registrada: Mammalia y Felidae.');
    expect(screen.getByRole('button', { name: 'Guardar cambios' })).toHaveFocus();
  });

  it('drops the message of the page once she picks a group', async () => {
    const { user } = await openPerson('Irene Vallejo', irene(MAMMALIA.group));
    await press(user, 'Guardar cambios');
    await screen.findByRole('alert');

    await user.click(await chip('Familia', 'Felidae'));

    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('saves nothing when the groups are as they were', async () => {
    const api = irene(MAMMALIA.group);
    const { user } = await openPerson('Irene Vallejo', api);
    const mammalia = await chip('Clase', 'Mammalia');
    await user.click(mammalia);
    await user.click(mammalia);

    await press(user, 'Guardar cambios');

    expect(await screen.findByRole('alert')).toHaveTextContent('No hay cambios que guardar.');
    expect(changesSent(api)).toEqual([]);
  });

  it('sends no specialty with a role removed, which a full cloud still takes (E12)', async () => {
    const api = irene(MAMMALIA.group);
    const { user } = await openPerson('Irene Vallejo', api);
    await user.click(await chip('Familia', 'Felidae'));

    await user.click(screen.getByRole('switch', { name: 'Experto' }));
    const field = screen.queryByRole('toolbar', { name: 'Clase' });
    await press(user, 'Guardar cambios');

    await waitFor(() => {
      expect(changesSent(api)).toMatchObject([{ roles_to_remove: ['expert'], specialty: null }]);
    });
    expect(field).toBeNull();
  });

  it('shows the specialty that someone else recorded meanwhile (E8)', async () => {
    const api = irene(MAMMALIA.group).answer(
      '/synchronisation/update_person',
      refused(409, 'PersonChangedMeanwhile'),
    );
    const { user } = await openPerson('Irene Vallejo', api);
    await user.click(await chip('Familia', 'Felidae'));
    withSpecialty(api, IRENE, [CARNIVORA.group]);

    await press(user, 'Guardar cambios');

    expect(await screen.findByText('Registrada: Carnivora.')).toBeVisible();
    expect(await chip('Orden', 'Carnivora')).toHaveAttribute('aria-pressed', 'true');
    expect(await chip('Familia', 'Felidae')).toHaveAttribute('aria-pressed', 'false');
  });

  it('drops her unsaved choices when someone else set her inactive meanwhile (E8)', async () => {
    const api = irene(MAMMALIA.group).answer(
      '/synchronisation/update_person',
      refused(409, 'PersonChangedMeanwhile'),
    );
    const { user } = await openPerson('Irene Vallejo', api);
    await user.click(await chip('Familia', 'Felidae'));
    const detail = api.details.get(IRENE);
    if (detail !== undefined) {
      api.details.set(IRENE, { ...detail, status: 'Inactive' });
    }

    await press(user, 'Guardar cambios');

    await screen.findByRole('button', { name: 'Reactivar' });
    expect(await chip('Familia', 'Felidae')).toHaveAttribute('aria-pressed', 'false');
  });

  it('asks a new specialist for the specialty too', async () => {
    const { api, user } = await openPerson('Mateo Ibarra');
    const before = screen.queryByRole('toolbar', { name: 'Clase' });

    await user.click(screen.getByRole('switch', { name: 'Especialista' }));
    await user.type(screen.getByLabelText('Fecha de fin'), '2027-04-19');
    await user.type(screen.getByLabelText('Días para cada escalamiento'), '7');
    await user.type(screen.getByLabelText('Días para cada lote de revisión'), '10');
    await user.click(await chip('Orden', 'Carnivora'));
    await press(user, 'Guardar cambios');

    expect(before).toBeNull();
    await waitFor(() => {
      expect(changesSent(api)).toMatchObject([
        { roles_to_grant: [{ role: 'specialist' }], specialty: [CARNIVORA.group] },
      ]);
    });
  });

  it('says that it could not read the species list and still saves a role', async () => {
    const api = irene(MAMMALIA.group).answer('/annotation/list_taxonomic_groups', {
      outcome: 'core-unavailable',
    });
    const { user } = await openPerson('Irene Vallejo', api);
    await screen.findByText('PACHA todavía no responde. Espera un momento y reintenta.');

    // A list that was not read names no group, so the page must not count hers as unnamed.
    expect(screen.queryByText(/^Registrada/u)).toBeNull();
    await user.click(screen.getByRole('switch', { name: 'Practicante de ML' }));
    await press(user, 'Guardar cambios');

    await waitFor(() => {
      expect(changesSent(api)).toMatchObject([{ specialty: null }]);
    });
  });
});

describe('the specialty in her own record (D-768)', () => {
  // The listing reads each person's devices too, so only the reads of «Tu registro» count.
  async function ownRecord(api: PeopleApi): Promise<unknown[]> {
    const { user } = open(api);
    await screen.findByText('mateo.ibarra@correo.example');
    const before = sent(api, '/synchronisation/get_person').length;
    await press(user, 'Tu registro');
    await screen.findByRole('heading', { name: 'Tu registro' });
    return sent(api, '/synchronisation/get_person').slice(before);
  }

  // «Tu registro» on its own address, which the card of her name opens (UC-36 V6).
  function openOwnAddress(api: PeopleApi): void {
    render(
      <SignInProvider api={api}>
        <LocalApiProvider api={api}>
          <OwnRecordScreen now={NOW} />
        </LocalApiProvider>
      </SignInProvider>,
    );
  }

  const specialtyCard = (): Promise<HTMLElement> =>
    screen.findByRole('region', { name: 'Tu especialidad' });

  it('shows her groups at the address that the card of her name opens', async () => {
    openOwnAddress(withSpecialty(peopleApi(), COORDINATOR, [MAMMALIA.group]));

    expect(await screen.findByText('Registrada: Mammalia.')).toBeVisible();
  });

  it('says that it is reading while her record has not arrived', async () => {
    const api = peopleApi();
    api.pending.add('/synchronisation/get_person');

    openOwnAddress(api);

    expect(within(await specialtyCard()).getByRole('status')).toHaveTextContent('Leyendo');
  });

  it.each([
    ['her record', (api: PeopleApi) => api.details.delete(COORDINATOR)],
    [
      'the species list',
      (api: PeopleApi) =>
        api.answer('/annotation/list_taxonomic_groups', { outcome: 'core-unavailable' }),
    ],
  ])('says why no specialty shows when %s cannot be read', async (_, fail) => {
    const api = peopleApi();
    fail(api);

    openOwnAddress(api);

    expect(await within(await specialtyCard()).findByRole('alert')).toBeVisible();
  });

  it('shows a coordinator who is an expert her groups by name', async () => {
    const api = withSpecialty(peopleApi(), COORDINATOR, [MAMMALIA.group]);

    const reads = await ownRecord(api);

    expect(await screen.findByText('Registrada: Mammalia.')).toBeVisible();
    expect(screen.getByRole('region', { name: 'Tu especialidad' })).toBeVisible();
    expect(reads).toContainEqual({ coordinator: COORDINATOR, person: COORDINATOR });
  });

  it('says that none is recorded yet', async () => {
    await ownRecord(peopleApi());

    expect(await screen.findByText('Todavía no está registrada.')).toBeVisible();
  });

  it('reads no person for a coordinator who judges no species', async () => {
    const reads = await ownRecord(peopleApi({ ...NORA, roles: ['coordinator'] }));

    expect(reads).toEqual([]);
    expect(screen.queryByRole('region', { name: 'Tu especialidad' })).toBeNull();
  });

  // get_person is the coordinators' read, so no other person can ask it (D-190).
  it('reads no person for an expert who is no coordinator', async () => {
    const api = peopleApi({ ...MARIO, roles: ['expert'] });
    open(api);

    await screen.findByRole('heading', { name: 'Tu registro' });

    expect(sent(api, '/synchronisation/get_person')).toEqual([]);
    expect(screen.queryByRole('region', { name: 'Tu especialidad' })).toBeNull();
  });
});
