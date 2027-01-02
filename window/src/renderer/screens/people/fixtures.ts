/**
 * Invented people for the stories and the component tests of «Personas».
 *
 * Every name, address, code and batch is invented, and none comes from the organisation's
 * documents (D-1082, C32 of D-1070).
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import {
  CallOutcome,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { MARIO, NORA } from '../../api/sign-in-fixtures.ts';
import type { components } from '../../../shared/api/schema.ts';
import { PERMISSIONS } from './role-fixtures.ts';

type Schemas = components['schemas'];

/** The present in every story and test, so «hace 2 h» never moves with the clock. */
export const NOW = new Date('2026-11-12T17:00:00Z');

/** The invented coordinator who acts. */
export const COORDINATOR = NORA.person;

/** Her display name, which the core gives as the author of an act (D-580). */
export const AUTHOR = 'Nora S.';

const id = (digit: string): string =>
  `${digit.repeat(8)}-${digit.repeat(4)}-4${digit.repeat(3)}-8${digit.repeat(3)}-${digit.repeat(12)}`;

export const IRENE = id('1');
export const MATEO = id('2');
export const HUGO = id('3');
export const ELISA = id('4');
export const BRUNO = id('5');

/** The join code of the invented invitation. */
export const JOIN_CODE = 'BOSQUE-7K3M-Q9TD';

function device(computer: string, synchronised: string, inUse = false): Schemas['ConnectedDevice'] {
  return {
    computer,
    // The core keeps no name for a computer and always answers an empty one.
    name: '',
    last_synchronised: synchronised,
    in_use: inUse,
    revoked: false,
    revoked_at: null,
    revoked_by: null,
  };
}

/** The computer that the tests revoke and disconnect. */
export const LAPTOP = device('aaaaaaaa-0000-4000-8000-000000000001', '2026-11-12T12:50:00Z');

/** The computers of the person whose page the stories open. */
export const DEVICES: Schemas['ConnectedDevice'][] = [
  LAPTOP,
  device('aaaaaaaa-0000-4000-8000-000000000002', '2026-11-12T16:58:00Z'),
];

function held(role: Schemas['Role']): Schemas['RoleHeld'] {
  return {
    role,
    granted_at: '2026-10-01T15:00:00Z',
    granted_by: AUTHOR,
    ends_on: null,
    escalation_days: null,
    review_batch_days: null,
  };
}

function detail(
  person: string,
  name: string,
  roles: readonly Schemas['Role'][],
  status: Schemas['PersonStatus'],
  devices: Schemas['ConnectedDevice'][],
): Schemas['PersonDetail'] {
  const address = name.toLocaleLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
  return {
    person,
    full_name: name,
    display_name: name,
    contact: `${address.replace(' ', '.')}@correo.example`,
    roles: roles.map(held),
    status,
    specialty: [],
    shared_folders: ['SharedFolder'],
    devices,
    assignments: [],
    imported: 0,
    started: 0,
    accepted: 0,
  };
}

const annotator = detail(MATEO, 'Mateo Ibarra', ['annotator'], 'Active', DEVICES);

/** The person whose page the stories open, with one assignment under way and one done. */
export const MATEO_DETAIL: Schemas['PersonDetail'] = {
  ...annotator,
  assignments: [
    {
      assignment: id('a'),
      batch: id('b'),
      code: 'RIV25-1002-7f3a',
      holder: MATEO,
      kind: 'annotation',
      media_size: 1000,
      sequence_count: 50,
      sequences_left: 44,
      state: 'Being worked',
    },
    {
      assignment: id('c'),
      batch: id('d'),
      code: 'RIV25-0918-3a6e',
      holder: MATEO,
      kind: 'annotation',
      media_size: 1000,
      sequence_count: 40,
      sequences_left: 0,
      state: 'Complete',
    },
  ],
};

/** Everyone, by identifier. */
export const DETAILS: ReadonlyMap<string, Schemas['PersonDetail']> = new Map(
  [
    detail(COORDINATOR, 'Nora Salcedo', ['coordinator'], 'Active', [
      device('aaaaaaaa-0000-4000-8000-000000000003', '2026-11-12T16:59:00Z'),
    ]),
    detail(IRENE, 'Irene Vallejo', ['expert'], 'Active', [
      device('aaaaaaaa-0000-4000-8000-000000000004', '2026-11-12T15:00:00Z'),
    ]),
    MATEO_DETAIL,
    detail(ELISA, 'Elisa Cordero', ['specialist'], 'Active', []),
    detail(BRUNO, 'Bruno Paz', ['ML practitioner'], 'Active', []),
    detail(HUGO, 'Hugo Salas', ['annotator'], 'Inactive', []),
  ].map((one) => [one.person, one]),
);

/** The listing that matches the details. */
export const PEOPLE: Schemas['PersonListItem'][] = [...DETAILS.values()].map((one) => ({
  person: one.person,
  full_name: one.full_name,
  roles: one.roles.map((role) => role.role),
  status: one.status,
  open_load: one.person === MATEO ? 1 : 0,
}));

/** A backup as the core gives it: `backup` holds the identifier and `place` the name. */
export const BACKUP: Schemas['BackupHeld'] = {
  backup: 'bbbbbbbb-0000-4000-8000-000000000001',
  place: 'COPIA-B7',
  holds: 'LOM03',
  backed_up_on: '2025-11-12',
};

/** An anonymised person as the core gives her: no name, no contact and inactive (UC-36 E13). */
export const ANONYMISED = id('6');

const anonymised: Schemas['PersonDetail'] = {
  ...detail(ANONYMISED, '', [], 'Inactive', []),
  display_name: null,
  contact: null,
  shared_folders: [],
};

/**
 * Makes the result of a call that succeeded.
 *
 * @param answer - The operation's answer.
 * @returns The result that a fake gives.
 */
export function done<P extends OperationPath>(
  answer: Extract<OperationResult<P>, { outcome: 'done' }>['answer'],
): OperationResult<P> {
  return { outcome: CallOutcome.Done, answer };
}

/**
 * Makes the result of a refused call.
 *
 * @param status - The HTTP status of the refusal.
 * @param exception - The contract's name of the refusal.
 * @returns The result that a fake gives.
 */
export function refused<P extends OperationPath>(
  status: number,
  exception: string,
): OperationResult<P> {
  return { outcome: 'refused', refusal: { status, body: { exception } } } as OperationResult<P>;
}

const group = (
  last: string,
  rank: Schemas['TaxonRank'],
  name: string,
): Schemas['TaxonomicGroupListItem'] => ({
  group: `cccccccc-0000-4000-8000-0000000000${last}`,
  rank,
  name,
});

export const MAMMALIA = group('01', 'class', 'Mammalia');
export const CARNIVORA = group('02', 'order', 'Carnivora');
export const FELIDAE = group('03', 'family', 'Felidae');

/** The classes, orders and families of an invented species list, in the core's order. */
export const GROUPS: Schemas['TaxonomicGroupListItem'][] = [
  group('04', 'class', 'Aves'),
  MAMMALIA,
  CARNIVORA,
  group('05', 'order', 'Rodentia'),
  group('06', 'family', 'Canidae'),
  FELIDAE,
];

/** The client in force of an organisation on Google Drive. */
export const CLOUD_CLIENT: Schemas['ClientInForce'] = {
  storage: 'GoogleDrive',
  client_id: 'cliente-inventado',
  audience: 'External',
  secret_expiry: null,
};

/** A fake core whose answer about one person depends on whom the screen asks for. */
export class PeopleApi extends FakeLocalApi {
  /** The details as this fake answers them, which a test replaces for one person. */
  readonly details = new Map(DETAILS);

  /** The operations whose answer never comes, for what a screen does while it reads. */
  readonly pending = new Set<OperationPath>();

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const result = await super.call(path, input);
    if (this.pending.has(path)) {
      return new Promise(() => undefined);
    }
    if (path !== '/synchronisation/get_person') {
      return result;
    }
    const found = this.details.get((input as { person: string }).person);
    // A copy, so a new reading is a new object, as the core's answers are.
    return found === undefined
      ? refused(404, 'PersonNotFound')
      : ({
          outcome: CallOutcome.Done,
          answer: structuredClone(found),
        } as unknown as OperationResult<P>);
  }
}

/**
 * Makes the fake core of a coordinator, or of an annotator for her own record.
 *
 * @param signedIn - Who uses PACHA.
 * @returns A fake that answers every read and accepts every act.
 */
export function peopleApi(signedIn: Schemas['SignedInPerson'] = NORA): PeopleApi {
  const api = new PeopleApi();
  api
    .answer('/synchronisation/get_signed_in_person', done(signedIn))
    .answer(
      '/synchronisation/get_people_listing',
      done({ people: PEOPLE, coordinators_folder_holders: 1, only_active_coordinator: true }),
    )
    .answer('/synchronisation/list_active_coordinators', done(PEOPLE.slice(0, 1)))
    .answer('/synchronisation/list_role_permissions', done(PERMISSIONS))
    .answer('/synchronisation/get_person_by_contact', done(null))
    .answer('/synchronisation/get_person_by_full_name', done(null))
    .answer('/synchronisation/create_person', done(undefined))
    .answer('/synchronisation/get_storage_client', done(CLOUD_CLIENT))
    .answer('/synchronisation/get_join_code', done(JOIN_CODE))
    .answer('/annotation/list_taxonomic_groups', done(GROUPS))
    .answer(
      '/synchronisation/get_person_invitation',
      done({
        person: id('9'),
        full_name: 'Gabriel Ramos',
        roles: ['annotator'],
        status: 'Active',
        shared_folders: ['SharedFolder'],
        join_code: JOIN_CODE,
      }),
    )
    .answer('/synchronisation/update_person', done(undefined))
    .answer('/synchronisation/delete_person', done(undefined))
    .answer('/synchronisation/anonymise_person', done(undefined))
    .answer('/synchronisation/revoke_computer_key', done(undefined))
    .answer('/synchronisation/disconnect_computer', done(undefined))
    .answer('/synchronisation/change_language', done(undefined))
    .answer('/synchronisation/get_language', done('Spanish'))
    .answer(
      '/synchronisation/list_connected_devices',
      done([
        device('aaaaaaaa-0000-4000-8000-000000000003', '2026-11-12T16:59:00Z', true),
        ...DEVICES,
      ]),
    )
    .answer('/synchronisation/get_connected_device', done(LAPTOP))
    .answer('/synchronisation/get_latest_security_act', refused(404, 'SecurityActNotFound'))
    .answer(
      '/synchronisation/get_person_removal',
      done({ person: ELISA, withdrawn_folders: ['SharedFolder'], backups_not_cleaned: [] }),
    )
    .answer(
      '/synchronisation/get_anonymisation_warning',
      done({
        effects: ['NameAndContactErased', 'ReturnsAsNewPerson', 'CannotBeUndone'],
        backups_holding_files: [],
      }),
    )
    .answer('/annotation/list_open_assignments', done(MATEO_DETAIL.assignments.slice(0, 1)))
    .answer('/media/list_unsent_media', done([]))
    .answer('/media/list_backups_kept', done([]))
    .answer('/media/record_backup_keeper', done(undefined))
    .answer(
      '/annotation/list_fields_leaving_final',
      done([
        { sequence: id('e'), field: id('f') },
        { sequence: id('e'), field: id('7') },
      ]),
    )
    .answer('/annotation/exclude_person_answers', done(undefined));
  return api;
}

/**
 * Gives one person of a fake a specialty.
 *
 * @param api - The fake that answers.
 * @param person - Whose specialty it is.
 * @param specialty - Her groups by identifier.
 * @returns The same fake.
 */
export function withSpecialty(
  api: PeopleApi,
  person: string,
  specialty: readonly string[],
): PeopleApi {
  const detail = api.details.get(person);
  if (detail !== undefined) {
    api.details.set(person, { ...detail, specialty: [...specialty] });
  }
  return api;
}

/** A person who signed up on a network drive, and whom no coordinator has confirmed (V11). */
export const SIGN_UP = id('8');

/** The entry that a coordinator recorded for her, with the same full name and no accent. */
export const ENTRY = id('9');

/** The entry of somebody else, whom a coordinator recorded before her. */
export const OTHER_ENTRY = id('0');

const signUp: Schemas['PersonDetail'] = {
  ...detail(SIGN_UP, 'Lidia Cárdenas', [], 'Active', []),
  display_name: 'Lidia C.',
  contact: null,
};

const entry: Schemas['PersonDetail'] = {
  ...detail(ENTRY, 'Lidia Cardenas', ['annotator', 'specialist'], 'Active', []),
  display_name: null,
  specialty: [MAMMALIA.group],
};

const otherEntry: Schemas['PersonDetail'] = {
  ...detail(OTHER_ENTRY, 'Jaime Solís', ['expert'], 'Active', []),
  display_name: null,
};

/**
 * Puts a fake's organisation on a network drive, where a sign-up waits beside two entries.
 *
 * @param api - The fake that answers.
 * @returns The same fake.
 */
export function withSignUp(api: PeopleApi): PeopleApi {
  const specialist = { ends_on: '2027-03-31', escalation_days: 5, review_batch_days: 10 };
  const roles = entry.roles.map((one) =>
    one.role === 'specialist' ? { ...one, ...specialist } : one,
  );
  const added = [signUp, otherEntry, { ...entry, roles }];
  for (const one of added) {
    api.details.set(one.person, one);
  }
  const [first, ...entries] = added.map((one) => ({
    person: one.person,
    full_name: one.full_name,
    roles: one.roles.map((held) => held.role),
    status: one.status,
    open_load: 0,
  }));
  return api.answer('/synchronisation/get_join_code', done('')).answer(
    '/synchronisation/get_people_listing',
    done({
      // The sign-up comes first, so the first page of the table shows her.
      people: [...(first === undefined ? [] : [first]), ...PEOPLE, ...entries],
      coordinators_folder_holders: 1,
      only_active_coordinator: true,
    }),
  );
}

/**
 * Adds the anonymised person to a fake's listing and details.
 *
 * @param api - The fake that answers.
 * @returns The same fake.
 */
export function withAnonymised(api: PeopleApi): PeopleApi {
  api.details.set(ANONYMISED, anonymised);
  api.answer(
    '/synchronisation/get_people_listing',
    done({
      people: [
        { person: ANONYMISED, full_name: '', roles: [], status: 'Inactive', open_load: 0 },
        ...PEOPLE,
      ],
      coordinators_folder_holders: 1,
      only_active_coordinator: true,
    }),
  );
  return api;
}

/** An annotator's fake core, for her own record. */
export const annotatorApi = (): PeopleApi => peopleApi(MARIO);
