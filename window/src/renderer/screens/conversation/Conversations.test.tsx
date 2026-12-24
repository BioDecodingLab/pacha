import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome, type OperationPath } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { SignInProvider } from '../../api/sign-in.tsx';
import { ScreenBarHost } from '../../shell/screen-bar.tsx';
import { installBrowserStandIns } from '../../testing/import-harness.tsx';
import { PICTURE } from '../individuals/fixtures.ts';
import { conversationHash } from './address.ts';
import { Conversations } from './Conversations.tsx';
import {
  ANNOTATOR,
  CELIA,
  CLIP,
  conversation,
  conversationApi,
  COUNT,
  DOUBT,
  DOUBT_ROW,
  EXPERT,
  IRENE,
  message,
  NOW,
  PHOTO_1,
  PHOTO_2,
  REPLY,
  REVIEWING_CELIA,
  SARA,
  SEQUENCE,
  SPECIALIST,
  SPECIES,
} from './fixtures.ts';
import { TEXTS } from './texts.ts';

const WRITE = '/annotation/write_message';
const READ = '/annotation/get_conversation';

installBrowserStandIns();

afterEach(() => {
  window.location.hash = '';
});

function open(api: FakeLocalApi = conversationApi(), address = conversationHash(SEQUENCE)) {
  window.location.hash = address;
  const user = userEvent.setup();
  render(
    <SignInProvider api={api}>
      <LocalApiProvider api={api}>
        <Conversations now={() => NOW} />
      </LocalApiProvider>
    </SignInProvider>,
  );
  return { api, user };
}

const called = (api: FakeLocalApi, path: OperationPath) =>
  api.calls.filter((call) => call.path === path).map((call) => call.input);

const refused = (status: number, exception: string) =>
  ({
    outcome: CallOutcome.Refused,
    refusal: { status, body: { exception } },
  }) as never;

// Holds one operation's answers back, so a test acts while the call is on its way.
function hold(api: FakeLocalApi, path: OperationPath, held: (input: unknown) => boolean) {
  const answer = api.call.bind(api);
  let release = (): void => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  api.call = (async (asked: OperationPath, input: never) => {
    const result = await answer(asked, input);
    if (asked === path && held(input)) {
      await gate;
    }
    return result;
  }) as FakeLocalApi['call'];
  return release;
}

const OTHER = '6f1a3d2c-8b7e-4c19-a0d5-92e4f7b13c28';
const EXPERT_AND_ANNOTATOR = { ...ANNOTATOR, roles: ['annotator' as const, 'expert' as const] };

const box = () => screen.findByRole('textbox', { name: TEXTS.messageLabel });
const press = async (user: ReturnType<typeof userEvent.setup>, name: string | RegExp) => {
  await user.click(await screen.findByRole('button', { name }));
};
const choose = async (user: ReturnType<typeof userEvent.setup>, label: string, option: string) => {
  await user.click(await screen.findByRole('combobox', { name: label }));
  await user.click(await screen.findByRole('option', { name: option }));
};

describe('the conversation a coordinator reads', () => {
  it('shows the sequence and each message with its author, role, date and field', async () => {
    open(
      conversationApi(
        undefined,
        conversation({
          messages: [DOUBT, message({ addressed_to_me: true, waiting_to_be_sent: true })],
        }),
      ),
    );

    const [doubt, reply] = await screen.findAllByRole('listitem');
    // The reply buttons arrive with the fields, which name the field that a reply takes.
    expect(await screen.findByRole('button', { name: /^Responder a Alba/u })).toBeVisible();

    expect(screen.getByRole('heading', { name: 'RIO03 · conversación' })).toBeVisible();
    expect(screen.getByText('14 mar 2026, 05:12 · Loma Verde')).toBeVisible();
    expect(doubt).toHaveTextContent('Alba Ferrer');
    expect(doubt).toHaveTextContent('anotadora o anotador · hace 2 días');
    expect(doubt).toHaveTextContent('duda en especie');
    expect(reply).toHaveTextContent('coordinación · hoy');
    expect(reply).toHaveTextContent('campo: especie');
    expect(reply).toHaveTextContent(TEXTS.forYou);
    expect(reply).toHaveTextContent(TEXTS.waiting);
    expect(doubt).not.toHaveTextContent(TEXTS.forYou);
    expect(doubt).not.toHaveTextContent(TEXTS.waiting);
  });

  it('hands the top bar the station of the sequence on view', async () => {
    const onBar = vi.fn();
    window.location.hash = conversationHash(SEQUENCE);
    const api = conversationApi();

    render(
      <ScreenBarHost onBar={onBar}>
        <SignInProvider api={api}>
          <LocalApiProvider api={api}>
            <Conversations now={() => NOW} />
          </LocalApiProvider>
        </SignInProvider>
      </ScreenBarHost>,
    );

    await waitFor(() => {
      expect(onBar).toHaveBeenLastCalledWith({ crumbs: [{ label: 'RIO03' }] });
    });
  });

  it('counts the messages that cite one medium, and lists no backup when none holds a text', async () => {
    const erased = message({ message: DOUBT.message, text: null, text_erased: true });
    const api = conversationApi(
      undefined,
      conversation({ messages: [REPLY, { ...REPLY, message: null }, erased] }),
    ).answer('/media/list_backups_not_cleaned', { outcome: CallOutcome.Done, answer: [] });

    open(api);

    expect(await screen.findByRole('button', { name: 'foto 2 · 2 mensajes' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'foto 1' })).toBeVisible();
    await waitFor(() => {
      expect(called(api, '/media/list_backups_not_cleaned')).toHaveLength(1);
    });
    expect(screen.queryByText(TEXTS.backups(''))).toBeNull();
    expect(screen.queryByText(TEXTS.readOnly(['especie']))).toBeNull();
  });

  it('keeps the mark of an erased text and lists the backups that still hold it (V7)', async () => {
    const api = conversationApi(
      undefined,
      conversation({ messages: [message({ text: null, text_erased: true })] }),
    );

    open(api);

    expect(await screen.findByText(TEXTS.erased)).toBeVisible();
    expect(await screen.findByText(TEXTS.backups('Disco de la sede'))).toBeVisible();
    expect(screen.queryByRole('button', { name: /^Borrar el texto/u })).toBeNull();
  });

  it('erases a text with its reason, after warning that a doubt leaves the review (V7)', async () => {
    const { api, user } = open();

    await press(user, 'Borrar el texto de Alba Ferrer, hace 2 días');
    const dialog = await screen.findByRole('dialog');
    // A reason of spaces says nothing, so it counts as none.
    await user.type(within(dialog).getByRole('textbox'), '  ');
    await press(user, TEXTS.erase);

    expect(within(dialog).getByText(/Duda de Alba Ferrer/u)).toBeVisible();
    expect(dialog).toHaveTextContent(TEXTS.eraseFirst);
    expect(within(dialog).getByRole('alert')).toHaveTextContent(TEXTS.eraseReasonMissing);
    expect(called(api, '/annotation/erase_message_text')).toEqual([]);

    await user.type(within(dialog).getByRole('textbox'), ' un teléfono ');
    await press(user, TEXTS.erase);

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(called(api, '/annotation/erase_message_text')).toMatchObject([
      { message: DOUBT.message, reason: 'un teléfono' },
    ]);
    await waitFor(() => {
      expect(called(api, READ)).toHaveLength(2);
    });
  });

  const hugo = (change: Parameters<typeof message>[0]) =>
    message({ ...DOUBT, message: REPLY.message, author: 'Hugo Luna', ...change });

  it('names a later message of an annotator as her doubt (D-275)', async () => {
    const { user } = open(
      conversationApi(undefined, conversation({ messages: [REPLY, hugo({})] })),
    );

    await press(user, 'Borrar el texto de Hugo Luna, hace 2 días');

    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(TEXTS.eraseDoubt('Hugo Luna', 'especie'))).toBeVisible();
  });

  it.each([
    ['a later doubt', [REPLY, hugo({})], TEXTS.eraseLaterDoubt],
    ['an opening escalation', [hugo({ author_role: 'expert' })], TEXTS.eraseMaybeEscalation],
    ['a later message of an expert', [REPLY, hugo({ author_role: 'expert' })], undefined],
    ['an opening message of another role', [hugo({ author_role: 'coordinator' })], undefined],
  ])('says whether the text of %s leaves the review screen (V7)', async (_case, messages, line) => {
    const { user } = open(conversationApi(undefined, conversation({ messages })));

    await press(user, 'Borrar el texto de Hugo Luna, hace 2 días');

    const dialog = await screen.findByRole('dialog');
    const warned = within(dialog).queryByText(/sale también de la pantalla/u);
    expect(warned?.textContent).toBe(line === undefined ? undefined : `${line} ${TEXTS.eraseKept}`);
  });

  it('says that the text is still there when the core cannot erase it (V7)', async () => {
    const api = conversationApi().answer('/annotation/erase_message_text', refused(500, 'Fault'));
    const { user } = open(api);
    await press(user, 'Borrar el texto de Alba Ferrer, hace 2 días');
    await user.type(within(await screen.findByRole('dialog')).getByRole('textbox'), 'un teléfono');

    await press(user, TEXTS.erase);

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.notErased);
  });

  it.each([
    ['the erasure (V7)', 'Borrar el texto de Alba Ferrer, hace 2 días'],
    ['the warning (V8)', 'Mostrar los de conteo · 3'],
    ['the citation (V5)', TEXTS.cite],
  ])('closes the dialog of %s with «Cancelar», and does nothing else', async (_case, opener) => {
    const hidden = { hidden_message_counts: [{ field: COUNT, messages: 3 }] };
    const { api, user } = open(conversationApi(REVIEWING_CELIA, conversation(hidden)));
    await press(user, opener);
    const before = api.calls.length;

    await press(user, TEXTS.cancel);

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(api.calls).toHaveLength(before);
  });

  it('offers no hidden field to a coordinator who is no expert (V8, D-744)', async () => {
    open(
      conversationApi(
        CELIA,
        conversation({ hidden_message_counts: [{ field: COUNT, messages: 3 }] }),
      ),
    );

    expect(await screen.findByText(TEXTS.hiddenUntilSequence('conteo (3)'))).toBeVisible();
    expect(screen.queryByRole('button', { name: /Mostrar los de/u })).toBeNull();
  });

  it('shows an open field only after a warning, and reads the conversation again (V8)', async () => {
    const api = conversationApi(
      REVIEWING_CELIA,
      conversation({
        hidden_message_counts: [
          { field: COUNT, messages: 3 },
          { field: 'Especie', messages: 0 },
        ],
      }),
    );
    const { user } = open(api);

    await screen.findByRole('button', { name: 'Mostrar los de conteo · 3' });
    expect(screen.queryByRole('button', { name: /Mostrar los de especie/u })).toBeNull();
    await press(user, 'Mostrar los de conteo · 3');
    expect(await screen.findByRole('dialog')).toHaveTextContent(TEXTS.showDescription);
    expect(called(api, '/annotation/open_field_messages')).toEqual([]);
    expect(screen.queryByText(new RegExp(TEXTS.lockedNote, 'u'))).toBeNull();
    expect(screen.getByText(TEXTS.hiddenUntilShown('conteo (3)'))).toBeVisible();
    await press(user, TEXTS.show);

    await waitFor(() => {
      expect(called(api, READ)).toHaveLength(2);
    });
    expect(called(api, '/annotation/open_field_messages')).toMatchObject([
      { field: COUNT, sequence: SEQUENCE },
    ]);
  });
});

describe('a field that cannot be shown', () => {
  it('says so, keeps the messages hidden and forgets it at a later success (V8)', async () => {
    const api = conversationApi(
      REVIEWING_CELIA,
      conversation({ hidden_message_counts: [{ field: COUNT, messages: 3 }] }),
    ).answer('/annotation/open_field_messages', refused(500, 'CoreFault'));
    const { user } = open(api);

    await press(user, 'Mostrar los de conteo · 3');
    await press(user, TEXTS.show);

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.notShown);
    expect(called(api, READ)).toHaveLength(1);
    api.answer('/annotation/open_field_messages', { outcome: CallOutcome.Done, answer: undefined });
    await press(user, 'Mostrar los de conteo · 3');
    await press(user, TEXTS.show);

    await waitFor(() => {
      expect(screen.queryByRole('alert')).toBeNull();
    });
  });
});

describe('what an expert reads', () => {
  it('says which hidden messages wait for her answer, and offers no act of a coordinator', async () => {
    open(
      conversationApi(
        EXPERT,
        conversation({ hidden_message_counts: [{ field: COUNT, messages: 2 }] }),
      ),
    );

    await box();

    const note = `${TEXTS.lockedNote} ${TEXTS.hiddenUntilAnswered('conteo (2)')}`;
    expect(await screen.findByText(note)).toBeVisible();
    expect(screen.queryByRole('button', { name: /Mostrar los de|^Borrar el texto/u })).toBeNull();
    expect(screen.queryByRole('combobox', { name: TEXTS.addresseeLabel })).toBeNull();
    expect(screen.queryByText(TEXTS.cannotWriteYet)).toBeNull();
    expect(screen.getByText(TEXTS.noList)).toBeVisible();
  });

  it.each([
    ['a coordinator who is also an expert', REVIEWING_CELIA, TEXTS.hiddenUntilShown('conteo (1)')],
    ['an expert', EXPERT, TEXTS.hiddenUntilAnswered('conteo (1)')],
  ])(
    'tells %s only the count where every message is hidden (main.2, V8.1)',
    async (_reader, person, note) => {
      const hidden = { messages: [], hidden_message_counts: [{ field: COUNT, messages: 1 }] };

      open(conversationApi(person, conversation(hidden)));

      // The whole note: no lock stands beside the count, since she reads no message.
      expect(await screen.findByText(note)).toBeVisible();
      expect(screen.queryByText(TEXTS.noMessages)).toBeNull();
    },
  );

  it('says that nobody has written where no field holds a message', async () => {
    open(conversationApi(EXPERT, conversation({ messages: [] })));

    await box();

    expect(screen.getByText(TEXTS.noMessages)).toBeVisible();
    expect(screen.queryByText(TEXTS.lockedNote)).toBeNull();
  });

  it('says that her answer is locked when no field is hidden from her (main.2)', async () => {
    open(conversationApi(EXPERT));

    expect(await screen.findByText(TEXTS.lockedNote)).toBeVisible();
  });

  it('gives its note once the fields that name the hidden ones have loaded', async () => {
    const hidden_message_counts = [{ field: COUNT, messages: 2 }];
    const api = conversationApi(EXPERT, conversation({ hidden_message_counts }));
    const release = hold(api, '/annotation/list_observation_fields', () => true);
    open(api);
    await screen.findByText('¿Tapir o pecarí?');
    expect(screen.queryByText(new RegExp(TEXTS.lockedNote, 'u'))).toBeNull();

    release();

    const note = `${TEXTS.lockedNote} ${TEXTS.hiddenUntilAnswered('conteo (2)')}`;
    expect(await screen.findByText(note)).toBeVisible();
  });

  it('counts the hidden messages together where one of their fields has no name', async () => {
    const hidden_message_counts = [
      { field: COUNT, messages: 2 },
      { field: OTHER, messages: 1 },
    ];

    open(conversationApi(EXPERT, conversation({ hidden_message_counts })));

    const note = `${TEXTS.lockedNote} ${TEXTS.hiddenUntilAnswered('otros campos (3)')}`;
    expect(await screen.findByText(note)).toBeVisible();
  });

  it('asks for no backup list, which only a coordinator reads', async () => {
    const erased = conversation({ messages: [message({ text: null, text_erased: true })] });
    const { api } = open(conversationApi(EXPERT, erased));

    expect(await screen.findByText(TEXTS.erased)).toBeVisible();
    expect(called(api, '/media/list_backups_not_cleaned')).toEqual([]);
  });

  it.each([
    [409, 'ConversationNotReadable'],
    [403, 'ActOutsideRole'],
  ])('says whose the conversation is when the core refuses with %i (E1)', async (status, name) => {
    open(conversationApi(EXPERT).answer(READ, refused(status, name)));

    expect(await screen.findByText(TEXTS.notReadable)).toBeVisible();
    expect(screen.queryByRole('textbox')).toBeNull();
  });

  it('reads again when she asks after a failed read', async () => {
    const api = conversationApi(EXPERT).answer(READ, { outcome: CallOutcome.CoreUnavailable });
    const { user } = open(api);
    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.unreachable);

    api.answer(READ, { outcome: CallOutcome.Done, answer: conversation() });
    await press(user, TEXTS.retry);

    expect(await screen.findByText('¿Tapir o pecarí?')).toBeVisible();
  });
});

describe('what a specialist reads', () => {
  it('reads and counts the hidden messages, and calls no operation that refuses her', async () => {
    const hidden_message_counts = [
      { field: COUNT, messages: 2 },
      { field: SPECIES, messages: 1 },
    ];
    const { api } = open(conversationApi(SPECIALIST, conversation({ hidden_message_counts })));

    expect(await screen.findByText(TEXTS.cannotWriteYet)).toBeVisible();
    const hidden = TEXTS.hiddenUntilAnswered('otros campos (3)');
    expect(screen.getByText(`${TEXTS.lockedNote} ${hidden}`)).toBeVisible();
    expect(screen.queryByRole('textbox')).toBeNull();
    expect(screen.queryByRole('button', { name: /^Responder/u })).toBeNull();
    expect(screen.queryByText(new RegExp(TEXTS.openedWithDoubt, 'u'))).toBeNull();
    expect(called(api, '/annotation/list_observation_fields')).toEqual([]);
  });
});

describe('a core that refuses one part', () => {
  it('says that the part is not built yet', async () => {
    open(conversationApi(EXPERT).answer(READ, refused(501, 'NotBuilt')));

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.notBuilt);
  });

  it('says that her role no longer lets her erase', async () => {
    const api = conversationApi().answer(
      '/annotation/erase_message_text',
      refused(403, 'ActOutsideRole'),
    );
    const { user } = open(api);
    await press(user, 'Borrar el texto de Alba Ferrer, hace 2 días');
    await user.type(within(await screen.findByRole('dialog')).getByRole('textbox'), 'un teléfono');

    await press(user, TEXTS.erase);

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.outsideRole);
  });

  it('says that it could not check a citation when the core fails', async () => {
    const { user } = open(
      conversationApi().answer('/media/get_media_reference', refused(500, 'CoreFault')),
    );
    await press(user, TEXTS.cite);

    await press(user, TEXTS.citeConfirm);

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.citeFailed);
  });
});

describe('writing a message', () => {
  it('saves it on the field of the last message and says that it waits to leave', async () => {
    const fields = [DOUBT, message({ field: 'Conteo' })];
    const { api, user } = open(conversationApi(undefined, conversation({ messages: fields })));

    await user.type(await box(), '  Veo dos.  ');
    await press(user, TEXTS.send);

    expect(
      await screen.findByText(`${TEXTS.saved('Celia Ríos')} ${TEXTS.savedWaiting}`),
    ).toBeVisible();
    expect(called(api, WRITE)).toMatchObject([
      {
        draft: {
          sequence: SEQUENCE,
          field: COUNT,
          text: 'Veo dos.',
          addressed_to: null,
          reply_to: null,
          reference: null,
        },
      },
    ]);
    expect(await box()).toHaveValue('');
    expect(called(api, '/annotation/get_addressee_notice')).toEqual([]);
    expect(called(api, '/annotation/list_people_who_may_read')).toEqual([]);
    await waitFor(() => {
      expect(called(api, READ)).toHaveLength(2);
    });
  });

  it('says nothing of waiting or of a later reading when neither holds', async () => {
    const api = conversationApi()
      .answer('/annotation/get_last_message', {
        outcome: CallOutcome.Done,
        answer: message({}),
      })
      .answer('/annotation/get_addressee_notice', {
        outcome: CallOutcome.Done,
        answer: { person: 'Irene Paz', reads_after_answering: false },
      });
    const { user } = open(api);

    await choose(user, TEXTS.addresseeLabel, 'Irene Paz');
    await user.type(await box(), '¿La ves?');
    await press(user, TEXTS.send);

    expect(await screen.findByText(TEXTS.saved('Celia Ríos'))).toBeVisible();
  });

  it('never offers her own name as the person a message is for', async () => {
    const api = conversationApi().answer('/synchronisation/get_people_listing', {
      outcome: CallOutcome.Done,
      answer: {
        coordinators_folder_holders: 1,
        only_active_coordinator: true,
        people: [
          {
            person: CELIA.person,
            full_name: 'Celia Ríos',
            roles: ['coordinator'],
            status: 'Active',
            open_load: 0,
          },
          {
            person: IRENE,
            full_name: 'Irene Paz',
            roles: ['expert'],
            status: 'Active',
            open_load: 0,
          },
        ],
      },
    });
    const { user } = open(api);

    await user.click(await screen.findByRole('combobox', { name: TEXTS.addresseeLabel }));

    expect(await screen.findByRole('option', { name: 'Irene Paz' })).toBeVisible();
    expect(screen.queryByRole('option', { name: 'Celia Ríos' })).toBeNull();
    expect(called(api, '/synchronisation/get_people_listing')).toMatchObject([
      { role: null, status: 'Active' },
    ]);
  });

  it('says that the media and the fields could not be read, and keeps the messages', async () => {
    const down = { outcome: CallOutcome.CoreUnavailable } as const;
    open(
      conversationApi()
        .answer('/media/list_sequence_media', down)
        .answer('/annotation/list_observation_fields', down),
    );

    expect(await screen.findByText(TEXTS.mediaUnread)).toBeVisible();
    expect(screen.getByRole('alert')).toHaveTextContent(TEXTS.fieldsUnread);
    expect(screen.getByText('¿Tapir o pecarí?')).toBeVisible();
    expect(screen.queryByRole('button', { name: /^Responder/u })).toBeNull();
  });

  it('sends nothing while the box holds only spaces', async () => {
    const { api, user } = open();

    await user.type(await box(), '   ');
    await press(user, TEXTS.send);

    expect(called(api, WRITE)).toEqual([]);
  });

  it('asks for the field when the conversation gives none', async () => {
    const { api, user } = open(conversationApi(undefined, conversation({ messages: [] })));
    expect(await screen.findByText(TEXTS.noMessages)).toBeVisible();

    await user.type(await box(), 'Veo dos.');
    await press(user, TEXTS.send);
    expect(await screen.findByText(TEXTS.needsField)).toBeVisible();

    await choose(user, TEXTS.fieldLabel, 'campo: conteo');
    await press(user, TEXTS.send);
    await waitFor(() => {
      expect(called(api, WRITE)).toMatchObject([{ draft: { field: COUNT } }]);
    });
  });

  it('sends the field she chooses, and keeps the words she types while it leaves', async () => {
    const api = conversationApi();
    const release = hold(api, WRITE, () => true);
    const { user } = open(api);

    await choose(user, TEXTS.fieldLabel, 'campo: conteo');
    await user.type(await box(), 'Veo dos.');
    await press(user, TEXTS.send);
    expect(await box()).toHaveAttribute('readonly');
    // A second message could never be deleted (IFR-5), so a second press sends nothing.
    await press(user, TEXTS.send);
    release();

    expect(await screen.findByText(new RegExp(TEXTS.saved('Celia Ríos'), 'u'))).toBeVisible();
    expect(await box()).not.toHaveAttribute('readonly');
    expect(called(api, WRITE)).toMatchObject([{ draft: { field: COUNT } }]);
  });

  it('starts the next message clean once one is saved', async () => {
    const api = conversationApi().answer('/media/get_media_reference', {
      outcome: CallOutcome.Done,
      answer: { medium: PHOTO_2, instant: null },
    });
    const { user } = open(api);
    await press(user, 'Responder a Alba Ferrer, hace 2 días');
    await choose(user, TEXTS.addresseeLabel, 'Irene Paz');
    await press(user, TEXTS.cite);
    await press(user, TEXTS.citeConfirm);
    await user.type(await box(), 'Es un tapir.');
    await press(user, TEXTS.send);
    const saved = new RegExp(TEXTS.saved('Celia Ríos'), 'u');
    expect(await screen.findByText(saved)).toBeVisible();

    await user.type(await box(), 'Gracias.');
    expect(screen.queryByText(saved)).toBeNull();
    await press(user, TEXTS.send);

    await waitFor(() => {
      expect(called(api, WRITE)).toHaveLength(2);
    });
    expect(called(api, WRITE).at(-1)).toMatchObject({
      draft: { text: 'Gracias.', addressed_to: null, reply_to: null, reference: null },
    });
  });

  it('lets her send again after the core refuses a message', async () => {
    const api = conversationApi().answer(WRITE, refused(500, 'CoreFault'));
    const { user } = open(api);
    await user.type(await box(), 'Veo dos.');
    await press(user, TEXTS.send);
    expect(await screen.findByText(TEXTS.notSaved)).toBeVisible();

    await press(user, TEXTS.send);

    await waitFor(() => {
      expect(called(api, WRITE)).toHaveLength(2);
    });
  });

  it('discards a citation that has no words yet (V4)', async () => {
    const api = conversationApi().answer('/media/get_media_reference', {
      outcome: CallOutcome.Done,
      answer: { medium: PHOTO_2, instant: null },
    });
    const { user } = open(api);
    await press(user, TEXTS.cite);
    await press(user, TEXTS.citeConfirm);
    expect(await screen.findByText(TEXTS.citing('foto 2'))).toBeVisible();

    await press(user, TEXTS.discard);

    expect(screen.queryByText(TEXTS.citing('foto 2'))).toBeNull();
    // A photo has no instant, and the core refuses one that carries it.
    expect(called(api, '/media/get_media_reference')).toMatchObject([
      { medium: PHOTO_1, instant: null },
    ]);
  });

  it('takes the reply, the citation and the person out of the draft when she says so', async () => {
    const api = conversationApi().answer('/media/get_media_reference', {
      outcome: CallOutcome.Done,
      answer: { medium: PHOTO_2, instant: null },
    });
    const { user } = open(api);
    await press(user, 'Responder a Alba Ferrer, hace 2 días');
    await choose(user, TEXTS.addresseeLabel, 'Irene Paz');
    await press(user, TEXTS.cite);
    await press(user, TEXTS.citeConfirm);

    await press(user, TEXTS.cancelReply);
    await press(user, TEXTS.removeCitation);
    await choose(user, TEXTS.addresseeLabel, TEXTS.nobody);
    await user.type(await box(), 'Es un tapir.');
    await press(user, TEXTS.send);

    await waitFor(() => {
      expect(called(api, WRITE)).toMatchObject([
        { draft: { reply_to: null, reference: null, addressed_to: null } },
      ]);
    });
  });

  it('says that the sequence lacks the field, until she chooses another', async () => {
    const api = conversationApi().answer(WRITE, refused(404, 'UnknownIdentifier'));
    const { user } = open(api);
    await user.type(await box(), 'Veo dos.');
    await press(user, TEXTS.send);
    expect(await screen.findByText(TEXTS.noSuchField)).toBeVisible();

    await choose(user, TEXTS.fieldLabel, 'campo: conteo');

    expect(screen.queryByText(TEXTS.noSuchField)).toBeNull();
  });

  it('offers no citation without media, and no field that she may not see', async () => {
    const field = { current_values: 3, retired_values: 0 };
    const api = conversationApi()
      .answer('/media/list_sequence_media', { outcome: CallOutcome.Done, answer: [] })
      .answer('/annotation/list_observation_fields', {
        outcome: CallOutcome.Done,
        answer: [
          { ...field, field: SPECIES, name: 'Especie', hidden: false },
          { ...field, field: COUNT, name: 'Conteo', hidden: true },
        ],
      });
    const { user } = open(api);
    expect(await screen.findByText(TEXTS.noMedia)).toBeVisible();
    expect(screen.queryByRole('button', { name: TEXTS.cite })).toBeNull();

    await user.click(await screen.findByRole('combobox', { name: TEXTS.fieldLabel }));

    expect(await screen.findByRole('option', { name: 'campo: especie' })).toBeVisible();
    expect(screen.queryByRole('option', { name: 'campo: conteo' })).toBeNull();
  });

  it('advises no escalation where the reason is not that of a specialist (E3)', async () => {
    const api = conversationApi()
      .answer(WRITE, refused(409, 'AddresseeCannotRead'))
      .answer('/annotation/get_reading_barrier', {
        outcome: CallOutcome.Done,
        answer: { person: 'Sara Luz', reason: 'InactiveOrAccessEnded' },
      });
    const { user } = open(api);

    await choose(user, TEXTS.addresseeLabel, 'Sara Luz');
    await user.type(await box(), '¿La ves?');
    await press(user, TEXTS.send);

    const why = TEXTS.cannotRead('Sara Luz', 'está inactiva o su acceso terminó');
    expect(await screen.findByText(why)).toBeVisible();

    await choose(user, TEXTS.addresseeLabel, TEXTS.nobody);

    expect(screen.queryByText(why)).toBeNull();
  });

  it('says that the person cannot read it when the core gives no reason (E3)', async () => {
    const api = conversationApi()
      .answer(WRITE, refused(409, 'AddresseeCannotRead'))
      .answer('/annotation/get_reading_barrier', { outcome: CallOutcome.CoreUnavailable });
    const { user } = open(api);

    await choose(user, TEXTS.addresseeLabel, 'Sara Luz');
    await user.type(await box(), '¿La ves?');
    await press(user, TEXTS.send);

    expect(await screen.findByText(TEXTS.cannotReadUnknown)).toBeVisible();
  });

  it('gives a reply the field of the message that it answers', async () => {
    const { api, user } = open(
      conversationApi(undefined, conversation({ messages: [DOUBT, message({ field: 'Conteo' })] })),
    );

    // The box starts on the last message's field, so she first chooses the other one.
    await choose(user, TEXTS.fieldLabel, 'campo: especie');
    await press(user, 'Responder a Celia Ríos, hoy');
    expect(screen.getByRole('combobox', { name: TEXTS.fieldLabel })).toBeDisabled();
    await user.type(await box(), 'Es un tapir.');
    await press(user, TEXTS.send);

    await waitFor(() => {
      expect(called(api, WRITE)).toMatchObject([
        { draft: { field: COUNT, reply_to: message({}).message } },
      ]);
    });
  });

  it('lets her edit a ready reply, and discards a message without recording it (V6, V4)', async () => {
    const { api, user } = open();

    await press(user, 'Necesito ver el video');
    expect(await box()).toHaveFocus();
    await user.type(await box(), ' desde 0:05');
    expect(await box()).toHaveValue('Necesito ver el video desde 0:05');
    await press(user, TEXTS.discard);

    expect(await box()).toHaveValue('');
    expect(called(api, WRITE)).toEqual([]);
  });

  it('names a person, shows who may read and says that she reads it later (V1, V9)', async () => {
    const api = conversationApi().answer('/annotation/get_addressee_notice', {
      outcome: CallOutcome.Done,
      answer: { person: 'Irene Paz', reads_after_answering: true },
    });
    const { user } = open(api);
    await box();
    expect(screen.queryByText(new RegExp(TEXTS.readers(''), 'u'))).toBeNull();

    await choose(user, TEXTS.addresseeLabel, 'Irene Paz');
    expect(await screen.findByText(TEXTS.readers('Irene Paz y Nuria Gil'))).toBeVisible();
    await user.type(await box(), '¿La ves?');
    await press(user, TEXTS.send);

    expect(
      await screen.findByText(new RegExp(TEXTS.readsLater('Irene Paz', 'especie'), 'u')),
    ).toBeVisible();
    expect(called(api, WRITE)).toMatchObject([{ draft: { addressed_to: IRENE } }]);
  });

  it('asks who may read, and what the person named is told, on the field she picks (V9)', async () => {
    const { api, user } = open();
    await choose(user, TEXTS.addresseeLabel, 'Irene Paz');
    await screen.findByText(TEXTS.readers('Irene Paz y Nuria Gil'));
    api.answer('/annotation/list_people_who_may_read', {
      outcome: CallOutcome.Done,
      answer: ['Nuria Gil'],
    });

    await choose(user, TEXTS.fieldLabel, 'campo: conteo');
    expect(await screen.findByText(TEXTS.readers('Nuria Gil'))).toBeVisible();
    await user.type(await box(), '¿Cuántos?');
    await press(user, TEXTS.send);

    await waitFor(() => {
      expect(called(api, '/annotation/get_addressee_notice')).toMatchObject([
        { field: COUNT, person: IRENE },
      ]);
    });
    expect(called(api, '/annotation/list_people_who_may_read').at(-1)).toMatchObject({
      field: COUNT,
    });
  });

  it('says who cannot read it and why, and keeps the message to correct (E3)', async () => {
    const api = conversationApi()
      .answer(WRITE, refused(409, 'AddresseeCannotRead'))
      .answer('/annotation/get_reading_barrier', {
        outcome: CallOutcome.Done,
        answer: { person: 'Sara Luz', reason: 'SpecialistNotEscalatedOrNamed' },
      });
    const { user } = open(api);

    await choose(user, TEXTS.addresseeLabel, 'Sara Luz');
    await choose(user, TEXTS.fieldLabel, 'campo: conteo');
    await user.type(await box(), '¿La ves?');
    await press(user, TEXTS.send);

    expect(
      await screen.findByText(/^Sara Luz no puede leer el mensaje: una o un especialista/u),
    ).toBeVisible();
    expect(screen.getByText(new RegExp(TEXTS.askToEscalate, 'u'))).toBeVisible();
    expect(await box()).toHaveValue('¿La ves?');
    expect(called(api, '/annotation/get_reading_barrier')).toMatchObject([
      { person: SARA, field: COUNT },
    ]);
    expect(called(api, READ)).toHaveLength(1);
  });

  it.each([
    ['private data (E6)', refused(409, 'MessageCarriesPrivateData'), TEXTS.privateData],
    ['a role that ended', refused(403, 'ActOutsideRole'), TEXTS.outsideRole],
    ['a fault', refused(500, 'CoreFault'), TEXTS.notSaved],
    ['no core', { outcome: CallOutcome.CoreUnavailable } as const, TEXTS.notSaved],
  ])('keeps the message when the core refuses it for %s', async (_case, result, words) => {
    const { user } = open(conversationApi().answer(WRITE, result));

    await user.type(await box(), 'Está en -0.1, -78.5');
    await press(user, TEXTS.send);

    expect(await screen.findByText(words)).toBeVisible();
    expect(await box()).toHaveValue('Está en -0.1, -78.5');
    await press(user, TEXTS.discard);
    expect(screen.queryByText(words)).toBeNull();
  });

  it('cites a moment of the clip and sends the reference (V5)', async () => {
    const api = conversationApi().answer('/media/get_media_reference', {
      outcome: CallOutcome.Done,
      answer: { medium: CLIP, instant: 'PT7S' },
    });
    const { user } = open(api);

    await press(user, TEXTS.cite);
    expect(screen.queryByRole('textbox', { name: TEXTS.citeInstant })).toBeNull();
    await choose(user, TEXTS.citeMedium, 'video');
    await press(user, TEXTS.citeConfirm);
    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.citeBadClock);
    await user.type(screen.getByRole('textbox', { name: TEXTS.citeInstant }), '0:07');
    await press(user, TEXTS.citeConfirm);

    expect(await screen.findByText(TEXTS.citing('video en 0:07'))).toBeVisible();
    expect(called(api, '/media/get_media_reference')).toMatchObject([
      { medium: CLIP, instant: 'PT7S', sequence: SEQUENCE },
    ]);
    await user.type(await box(), 'Mira aquí.');
    await press(user, TEXTS.send);
    await waitFor(() => {
      expect(called(api, WRITE)).toMatchObject([
        { draft: { reference: { medium: CLIP, instant: 'PT7S' } } },
      ]);
    });
  });

  it('gives the range of the clip that she cites, not of another (E4)', async () => {
    const clip = (medium: string, duration: string) => ({
      medium,
      kind: 'clip' as const,
      duration,
      taken_at: null,
      status: null,
    });
    const api = conversationApi()
      .answer('/media/list_sequence_media', {
        outcome: CallOutcome.Done,
        answer: [clip(PHOTO_1, 'PT15S'), clip(CLIP, 'PT30S'), clip(PHOTO_2, 'PT8S')],
      })
      .answer('/media/get_media_reference', refused(422, 'InvalidInput'));
    const { user } = open(api);

    await press(user, TEXTS.cite);
    await choose(user, TEXTS.citeMedium, 'video 2');
    const instant = await screen.findByRole('textbox', { name: TEXTS.citeInstant });
    await user.type(instant, '0:45');
    await press(user, TEXTS.citeConfirm);

    expect(await screen.findByRole('alert')).toHaveTextContent('entre 0:00 y 0:30');
    // The reason answers what she sent, so it goes once she changes the moment or the medium.
    await user.type(instant, '0');
    expect(screen.queryByRole('alert')).toBeNull();
    await press(user, TEXTS.citeConfirm);
    await screen.findByRole('alert');
    await choose(user, TEXTS.citeMedium, 'video 1');
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('opens a clip at the moment that a message cites (V5)', async () => {
    const cited = message({ reference: { medium: CLIP, instant: 'PT7S' } });
    const api = conversationApi(undefined, conversation({ messages: [cited] })).answer(
      '/media/get_medium',
      {
        outcome: CallOutcome.Done,
        answer: { medium: CLIP, kind: 'clip', content: PICTURE, opens: true },
      },
    );
    const { user } = open(api);

    await press(user, 'video en 0:07');

    await waitFor(() => {
      expect(screen.getByLabelText('video').getAttribute('src')).toMatch(/#t=7$/u);
    });
    // The clip's own button opens it from its start.
    await press(user, 'video · 1 mensaje');
    expect(screen.getByLabelText('video').getAttribute('src')).not.toContain('#t');
  });

  it('plays a clip that a message cites without a moment (V5)', async () => {
    const cited = message({ reference: { medium: CLIP, instant: null } });
    const api = conversationApi(ANNOTATOR, conversation({ messages: [cited] })).answer(
      '/media/get_medium',
      {
        outcome: CallOutcome.Done,
        answer: { medium: CLIP, kind: 'clip', content: PICTURE, opens: true },
      },
    );
    const { user } = open(api);

    await press(user, TEXTS.openReplyConfirm);

    // Her screen knows a medium by its citation alone, which gives no moment here.
    expect(await screen.findByLabelText(TEXTS.citedMedium)).toBeInstanceOf(HTMLVideoElement);
  });

  it('opens the first clip from its start when a message cites a medium that the list lacks', async () => {
    const cited = message({ reference: { medium: SARA, instant: 'PT7S' } });
    const still = { taken_at: null, status: null };
    const api = conversationApi(undefined, conversation({ messages: [cited] }))
      .answer('/media/list_sequence_media', {
        outcome: CallOutcome.Done,
        answer: [{ ...still, medium: CLIP, kind: 'clip', duration: 'PT15S' }],
      })
      .answer('/media/get_medium', {
        outcome: CallOutcome.Done,
        answer: { medium: CLIP, kind: 'clip', content: PICTURE, opens: true },
      });
    const { user } = open(api);

    await press(user, 'un medio en 0:07');

    await waitFor(() => {
      expect(screen.getByLabelText('video').getAttribute('src')).not.toContain('#t');
    });
  });

  it('offers no reply on a message that the core has given no identifier yet', async () => {
    open(
      conversationApi(undefined, conversation({ messages: [DOUBT, { ...REPLY, message: null }] })),
    );

    await screen.findByRole('button', { name: /^Responder a Alba/u });

    expect(screen.queryByRole('button', { name: /^Responder a Celia/u })).toBeNull();
    expect(screen.queryByRole('button', { name: /^Borrar el texto de Celia/u })).toBeNull();
    expect(screen.getByRole('button', { name: /^Borrar el texto de Alba/u })).toBeVisible();
  });

  it('says that a medium whose file does not open could not be opened', async () => {
    open(
      conversationApi().answer('/media/get_medium', {
        outcome: CallOutcome.Done,
        answer: { medium: PHOTO_2, kind: 'still', content: PICTURE, opens: false },
      }),
    );

    expect(await screen.findByText(TEXTS.unopened)).toBeVisible();
  });

  it('shows no other medium while the one she chose is on its way', async () => {
    const api = conversationApi();
    hold(api, '/media/get_medium', (input) => (input as { medium: string }).medium === PHOTO_2);
    const { user } = open(api);
    await screen.findByRole('img', { name: 'foto 1' });

    await press(user, 'foto 2 · 1 mensaje');

    expect(screen.getByText(TEXTS.opening)).toBeVisible();
    expect(screen.queryByRole('img')).toBeNull();
  });

  it('drops a medium that arrives after she moved to another', async () => {
    const api = conversationApi();
    const release = hold(
      api,
      '/media/get_medium',
      (input) => (input as { medium: string }).medium !== PHOTO_2,
    );
    const { user } = open(api);

    await press(user, 'foto 2 · 1 mensaje');
    expect(await screen.findByRole('img', { name: 'foto 2' })).toBeVisible();
    // act() waits for the held answer and for what it would redraw.
    await act(async () => {
      release();
      await Promise.resolve();
    });

    expect(screen.getByRole('img', { name: 'foto 2' })).toBeVisible();
  });

  it('opens the medium that a message points to (V5)', async () => {
    const { api, user } = open();
    expect(await screen.findByRole('img', { name: 'foto 1' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'foto 2 · 1 mensaje' })).toBeVisible();

    const revoked = vi.spyOn(URL, 'revokeObjectURL');
    await press(user, 'foto 2');

    expect(await screen.findByRole('img', { name: 'foto 2' })).toBeVisible();
    expect(revoked).toHaveBeenCalledOnce();
    revoked.mockRestore();
    expect(screen.getByRole('button', { name: 'foto 2 · 1 mensaje' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(called(api, '/media/get_medium').at(-1)).toMatchObject({
      medium: REPLY.reference?.medium,
    });
    expect(REPLY.reference?.medium).toBe(PHOTO_2);
  });
});

describe('an annotator and her doubt', () => {
  it('reads nothing until she accepts that opening closes her answers (V3, D-717)', async () => {
    const { api, user } = open(conversationApi(ANNOTATOR));

    expect(await screen.findByText(new RegExp(TEXTS.openReply, 'u'))).toBeVisible();
    expect(called(api, READ)).toEqual([]);
    await press(user, TEXTS.openReplyConfirm);

    expect(await screen.findByText(TEXTS.readOnly(['especie']))).toBeVisible();
    expect(screen.getByRole('heading', { name: 'RIO03 · campo especie' })).toBeVisible();
    expect(screen.getByText(`14 mar 2026, 05:12 · ${TEXTS.openedWithDoubt}`)).toBeVisible();
    // The reply cites a photo, which the core lets her open and not list (D-190).
    expect(await screen.findByRole('img', { name: 'medio citado' })).toBeVisible();
    expect(called(api, '/media/list_sequence_media')).toEqual([]);
    expect(called(api, '/annotation/list_observation_fields')).toEqual([]);
    const paths = api.calls.map((call) => call.path);
    expect(paths.indexOf('/annotation/open_reply')).toBeLessThan(paths.indexOf(READ));
    expect(screen.queryByRole('textbox')).toBeNull();
    expect(screen.queryByRole('button', { name: /Responder|Borrar/u })).toBeNull();
    expect(screen.queryByText(new RegExp(TEXTS.lockedNote, 'u'))).toBeNull();
    expect(screen.queryByText(TEXTS.cannotWriteYet)).toBeNull();
  });

  it('names every field that she reads after opening, when she flagged several (D-276)', async () => {
    const { user } = open(
      conversationApi(ANNOTATOR, conversation({ messages: [DOUBT, message({ field: 'Conteo' })] })),
    );

    await press(user, TEXTS.openReplyConfirm);

    expect(
      await screen.findByRole('heading', { name: 'RIO03 · campos especie y conteo' }),
    ).toBeVisible();
    expect(screen.getByText(TEXTS.readOnly(['especie', 'conteo']))).toBeVisible();
  });

  it('draws no viewer where no message that she reads cites a medium', async () => {
    const { user } = open(conversationApi(ANNOTATOR, conversation({ messages: [DOUBT] })));

    await press(user, TEXTS.openReplyConfirm);

    expect(await screen.findByText('¿Tapir o pecarí?')).toBeVisible();
    expect(screen.queryByText(TEXTS.noMedia)).toBeNull();
    expect(screen.queryByRole('img')).toBeNull();
  });

  it('asks an annotator who also writes before her reply opens (D-717)', async () => {
    const { api } = open(conversationApi(EXPERT_AND_ANNOTATOR));

    expect(await screen.findByRole('button', { name: TEXTS.openReplyConfirm })).toBeVisible();
    expect(called(api, READ)).toEqual([]);
  });

  it('asks nothing on a sequence that holds no reply to her doubt', async () => {
    const api = conversationApi(ANNOTATOR).answer('/annotation/list_answered_doubts', {
      outcome: CallOutcome.Done,
      answer: [{ ...DOUBT_ROW, sequence: OTHER }],
    });

    open(api);

    await waitFor(() => {
      expect(called(api, READ)).toHaveLength(1);
    });
    expect(screen.queryByRole('button', { name: TEXTS.openReplyConfirm })).toBeNull();
  });

  it('says that it reads her lists until they arrive, and counts no doubt before', async () => {
    const api = conversationApi(ANNOTATOR);
    const release = hold(api, '/annotation/list_answered_doubts', () => true);
    open(api, '#/conversaciones');

    expect(await screen.findByText(TEXTS.listLoading)).toBeVisible();
    expect(screen.queryByRole('radio')).toBeNull();
    release();

    expect(await screen.findByRole('link', { name: /^RIO03/u })).toBeVisible();
  });

  it('reads her lists again at another address, before it reads that conversation', async () => {
    const none = { outcome: CallOutcome.Done, answer: [] } as const;
    const api = conversationApi(ANNOTATOR).answer('/annotation/list_answered_doubts', {
      ...none,
      answer: [],
    });
    open(api, '#/conversaciones');
    await screen.findByText(TEXTS.noReplied);
    // A reply arrives while the screen is open, and the new lists take a while.
    api.answer('/annotation/list_answered_doubts', {
      outcome: CallOutcome.Done,
      answer: [DOUBT_ROW],
    });
    const release = hold(api, '/annotation/list_answered_doubts', () => true);

    await act(async () => {
      window.location.hash = conversationHash(SEQUENCE);
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(called(api, READ)).toEqual([]);
    // The lists read before stay on view while the new ones are on their way.
    expect(screen.getByRole('radio', { name: TEXTS.repliedTab(0) })).toBeVisible();
    release();

    expect(await screen.findByRole('button', { name: TEXTS.openReplyConfirm })).toBeVisible();
    expect(called(api, READ)).toEqual([]);
  });

  it('reads her two lists again when she asks after a failed read', async () => {
    const down = { outcome: CallOutcome.CoreUnavailable } as const;
    const api = conversationApi(ANNOTATOR).answer('/annotation/list_answered_doubts', down);
    const { user } = open(api, '#/conversaciones');
    await screen.findByRole('alert');
    api.answer('/annotation/list_answered_doubts', {
      outcome: CallOutcome.Done,
      answer: [DOUBT_ROW],
    });

    await press(user, TEXTS.retry);

    expect(await screen.findByRole('link', { name: /^RIO03/u })).toBeVisible();
    expect(called(api, '/annotation/list_unreplied_final_doubts')).toHaveLength(2);
  });

  it('keeps the reply closed when the core cannot record the opening', async () => {
    const api = conversationApi(ANNOTATOR).answer('/annotation/open_reply', {
      outcome: CallOutcome.CoreUnavailable,
    });
    const { user } = open(api);

    await press(user, TEXTS.openReplyConfirm);

    expect(await screen.findByRole('alert')).toHaveTextContent(TEXTS.openFailed);
    expect(called(api, READ)).toEqual([]);
  });

  it.each(['/annotation/list_answered_doubts', '/annotation/list_unreplied_final_doubts'] as const)(
    'reads no conversation while %s cannot be read',
    async (list) => {
      const api = conversationApi(ANNOTATOR).answer(list, { outcome: CallOutcome.CoreUnavailable });

      open(api);

      expect(await screen.findAllByText(TEXTS.unreachable)).toHaveLength(2);
      expect(called(api, READ)).toEqual([]);
    },
  );

  it('says that nobody replied, and records nothing (E5)', async () => {
    const api = conversationApi(ANNOTATOR)
      .answer('/annotation/list_answered_doubts', { outcome: CallOutcome.Done, answer: [] })
      .answer('/annotation/list_unreplied_final_doubts', {
        outcome: CallOutcome.Done,
        answer: [DOUBT_ROW],
      });

    open(api);

    expect(await screen.findByText(TEXTS.unreplied(['especie']))).toBeVisible();
    expect(screen.getByRole('radio', { name: TEXTS.unrepliedTab(1) })).toBeChecked();
    expect(called(api, READ)).toEqual([]);
    expect(called(api, '/annotation/open_reply')).toEqual([]);
    await userEvent.click(screen.getByRole('radio', { name: TEXTS.repliedTab(0) }));
    expect(screen.getByText(TEXTS.noReplied)).toBeVisible();
  });

  it('names each of her fields of the sequence that had no reply (E5, D-276)', async () => {
    const api = conversationApi(ANNOTATOR)
      .answer('/annotation/list_answered_doubts', { outcome: CallOutcome.Done, answer: [] })
      .answer('/annotation/list_unreplied_final_doubts', {
        outcome: CallOutcome.Done,
        answer: [
          DOUBT_ROW,
          { ...DOUBT_ROW, field: 'Conteo' },
          { ...DOUBT_ROW, field: 'Sexo', sequence: OTHER },
        ],
      });

    open(api);

    expect(await screen.findByText(TEXTS.unreplied(['especie', 'conteo']))).toBeVisible();
    expect(screen.getByRole('heading', { name: TEXTS.unrepliedTitle(2) })).toBeVisible();
  });

  it('shows the reply, and not E5, when another of her fields had none', async () => {
    const api = conversationApi(ANNOTATOR).answer('/annotation/list_unreplied_final_doubts', {
      outcome: CallOutcome.Done,
      answer: [{ ...DOUBT_ROW, field: 'Conteo' }],
    });
    const { user } = open(api);

    await press(user, TEXTS.openReplyConfirm);

    expect(await screen.findByText('¿Tapir o pecarí?')).toBeVisible();
  });

  it('lets the core judge an annotator who also writes, where nobody replied', async () => {
    const both = { ...ANNOTATOR, roles: ['annotator', 'expert'] as const };
    const api = conversationApi({ ...both, roles: [...both.roles] })
      .answer('/annotation/list_answered_doubts', { outcome: CallOutcome.Done, answer: [] })
      .answer('/annotation/list_unreplied_final_doubts', {
        outcome: CallOutcome.Done,
        answer: [DOUBT_ROW],
      });

    open(api);

    expect(await screen.findByText('¿Tapir o pecarí?')).toBeVisible();
    expect(screen.queryByText(TEXTS.unrepliedTitle(1))).toBeNull();
  });

  it('asks again before it opens the reply of another sequence', async () => {
    const api = conversationApi(ANNOTATOR).answer('/annotation/list_answered_doubts', {
      outcome: CallOutcome.Done,
      answer: [DOUBT_ROW, { ...DOUBT_ROW, sequence: OTHER, station_code: 'RIO04' }],
    });
    const { user } = open(api);
    await press(user, TEXTS.openReplyConfirm);
    expect(await screen.findByText('¿Tapir o pecarí?')).toBeVisible();

    await user.click(screen.getByRole('link', { name: /^RIO04/u }));

    expect(await screen.findByRole('button', { name: TEXTS.openReplyConfirm })).toBeVisible();
    expect(called(api, READ)).toHaveLength(1);
  });

  it('opens on the list that holds the sequence on view, and marks its row', async () => {
    const api = conversationApi(ANNOTATOR)
      .answer('/annotation/list_answered_doubts', {
        outcome: CallOutcome.Done,
        answer: [DOUBT_ROW, { ...DOUBT_ROW, sequence: OTHER, station_code: 'RIO04' }],
      })
      .answer('/annotation/list_unreplied_final_doubts', {
        outcome: CallOutcome.Done,
        answer: [{ ...DOUBT_ROW, sequence: OTHER, field: 'Sexo' }],
      });

    open(api);

    const row = await screen.findByRole('link', { name: /^RIO03/u });
    expect(screen.getByRole('radio', { name: TEXTS.repliedTab(2) })).toBeChecked();
    expect(row).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: /^RIO04/u })).not.toHaveAttribute('aria-current');
  });

  it('lists her doubts, each a link to its conversation', async () => {
    const { user } = open(conversationApi(ANNOTATOR), '#/conversaciones');

    const row = await screen.findByRole('link', { name: 'RIO03 · tu duda en especie' });
    expect(row).toHaveAttribute('href', conversationHash(SEQUENCE));
    expect(screen.getByText(TEXTS.chooseTitle)).toBeVisible();
    await user.click(screen.getByRole('radio', { name: TEXTS.unrepliedTab(0) }));
    expect(screen.getByText(TEXTS.noUnreplied)).toBeVisible();
  });
});

it('asks to sign in when nobody has', async () => {
  const api = conversationApi().answer('/synchronisation/get_signed_in_person', {
    outcome: CallOutcome.Done,
    answer: null,
  });

  open(api);

  expect(await screen.findByText(TEXTS.noPerson)).toBeVisible();
  expect(called(api, READ)).toEqual([]);
});
