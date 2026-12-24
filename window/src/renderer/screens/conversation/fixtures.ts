/**
 * A fake core of a conversation for the stories and the component tests, with invented people,
 * stations and sequences (D-1082).
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { PICTURE } from '../individuals/fixtures.ts';
import type { Schemas } from './view.ts';

export const SEQUENCE = '5e0c2a7b-1d3f-4b68-9a2c-6f1e8d4b0c11';
export const SPECIES = '8a1d4c52-2f6e-4a10-b7c3-0d9e5f214a22';
export const COUNT = 'c4b7e019-7a2d-4f83-95e1-3b6a8c0d5e33';
export const IRENE = 'f2a90c6d-4e17-4b52-8d30-a1c7b9e64f44';
export const SARA = '1b6e3f84-9c05-4d27-a8b1-5e2f7a0c9d55';
export const PHOTO_1 = '2d9f1a36-0b4c-4e89-bf72-c65a1e8d3a66';
export const PHOTO_2 = '7c3b8e50-6a1f-4c04-9d18-e4f2b0a57b77';
export const CLIP = '9e5a0d18-3c72-4f9b-a046-17b8d2c6ec88';
/** The present of the fixtures, so every date reads the same in each run. */
export const NOW = new Date('2026-03-16T15:00:00-05:00');

const signedIn = (name: string, roles: Schemas['Role'][]): Schemas['SignedInPerson'] => ({
  person: '0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90',
  organisation: '7d2e41c8-5b3a-4f19-a6c0-91e8d4b25f37',
  organisation_name: 'Grupo Bosque Nublado',
  display_name: name,
  roles,
  this_computer: 'b3c1f0a7d94e2685',
});

export const CELIA = signedIn('Celia Ríos', ['coordinator']);
/** A coordinator who is also an expert, the one who may show an open field (D-744). */
export const REVIEWING_CELIA = signedIn('Celia Ríos', ['coordinator', 'expert']);
export const EXPERT = signedIn('Irene Paz', ['expert']);
export const SPECIALIST = signedIn('Nuria Gil', ['specialist']);
export const ANNOTATOR = signedIn('Alba Ferrer', ['annotator']);

/** One message of the fixtures, on the species unless the test says otherwise. */
export function message(change: Partial<Schemas['MessageView']>): Schemas['MessageView'] {
  return {
    message: '3f8b2c91-5d40-4a7e-b613-8c9e0f1a2b99',
    author: 'Celia Ríos',
    author_role: 'coordinator',
    field: 'Especie',
    text: 'La trompa de la foto 2 es de un tapir.',
    text_erased: false,
    written_at: '2026-03-16T09:00:00-05:00',
    addressed_to_me: false,
    reference: null,
    waiting_to_be_sent: false,
    ...change,
  };
}

export const DOUBT = message({
  message: 'a7d40e12-8b93-4c5f-a2d6-04e1b7c9f3aa',
  author: 'Alba Ferrer',
  author_role: 'annotator',
  text: '¿Tapir o pecarí?',
  written_at: '2026-03-14T10:00:00-05:00',
});

export const REPLY = message({ reference: { medium: PHOTO_2, instant: null } });

/** A conversation of the sequence, with the doubt and one reply unless the test changes it. */
export function conversation(
  change: Partial<Schemas['ConversationView']> = {},
): Schemas['ConversationView'] {
  return {
    sequence: {
      station_code: 'RIO03',
      date: '2026-03-14',
      time: '05:12:00',
      locality_name: 'Loma Verde',
    },
    messages: [DOUBT, REPLY],
    hidden_message_counts: [],
    ...change,
  };
}

const MEDIA: Schemas['MediaSummary'][] = [
  { medium: PHOTO_1, kind: 'still', duration: null, taken_at: null, status: null },
  { medium: PHOTO_2, kind: 'still', duration: null, taken_at: null, status: null },
  { medium: CLIP, kind: 'clip', duration: 'PT15S', taken_at: null, status: null },
];

export const DOUBT_ROW: Schemas['FlaggedDoubt'] = {
  sequence: SEQUENCE,
  field: 'Especie',
  station_code: 'RIO03',
};

const done = <T>(answer: T) => ({ outcome: CallOutcome.Done, answer });

const OUTSIDE_ROLE = {
  outcome: CallOutcome.Refused,
  refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
} as const;

/**
 * Makes the fake core of one person's conversation.
 *
 * As the core does, it names the locality to a coordinator only (D-874), and refuses the list of
 * fields and the list of media to the roles that it does not admit (D-190).
 *
 * @param person - Who is signed in.
 * @param view - What `get_conversation` answers.
 * @returns The fake, whose answers a test changes.
 */
export function conversationApi(
  person: Schemas['SignedInPerson'] = CELIA,
  view: Schemas['ConversationView'] = conversation(),
): FakeLocalApi {
  const admits = (...roles: Schemas['Role'][]): boolean =>
    person.roles.some((role) => roles.includes(role));
  const sequence = admits('coordinator')
    ? view.sequence
    : { ...view.sequence, locality_name: null };
  const field = (id: string, name: string) => ({
    field: id,
    name,
    hidden: false,
    current_values: 3,
    retired_values: 0,
  });
  return new FakeLocalApi()
    .answer('/synchronisation/get_signed_in_person', done(person))
    .answer('/annotation/get_conversation', done({ ...view, sequence }))
    .answer(
      '/annotation/list_observation_fields',
      admits('expert', 'coordinator')
        ? done([field(SPECIES, 'Especie'), field(COUNT, 'Conteo')])
        : OUTSIDE_ROLE,
    )
    .answer(
      '/media/list_sequence_media',
      admits('expert', 'specialist', 'coordinator') ? done(MEDIA) : OUTSIDE_ROLE,
    )
    .answer(
      '/media/get_medium',
      done({ medium: PHOTO_1, kind: 'still', content: PICTURE, opens: true }),
    )
    .answer(
      '/annotation/list_ready_replies',
      done([{ text: 'Necesito ver el video' }, { text: 'Lo escalo a una especialista' }]),
    )
    .answer(
      '/synchronisation/get_people_listing',
      done({
        coordinators_folder_holders: 1,
        only_active_coordinator: true,
        people: [
          {
            person: IRENE,
            full_name: 'Irene Paz',
            roles: ['expert'],
            status: 'Active',
            open_load: 0,
          },
          {
            person: SARA,
            full_name: 'Sara Luz',
            roles: ['specialist'],
            status: 'Active',
            open_load: 0,
          },
        ],
      }),
    )
    .answer('/annotation/list_people_who_may_read', done(['Irene Paz', 'Nuria Gil']))
    .answer('/annotation/write_message', done(undefined))
    .answer('/annotation/get_last_message', done(message({ waiting_to_be_sent: true })))
    .answer('/annotation/get_addressee_notice', done(null))
    .answer('/annotation/list_answered_doubts', done([DOUBT_ROW]))
    .answer('/annotation/list_unreplied_final_doubts', done([]))
    .answer('/annotation/open_reply', done(undefined))
    .answer('/annotation/open_field_messages', done(undefined))
    .answer('/annotation/erase_message_text', done(undefined))
    .answer('/media/list_backups_not_cleaned', done(['Disco de la sede']));
}
