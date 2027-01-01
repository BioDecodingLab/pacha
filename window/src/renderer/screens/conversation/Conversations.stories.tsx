/**
 * The states of «Conversaciones» inside the application frame, with a fake core that answers as
 * UC-45's scenarios do. The journeys of `e2e/conversation.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { userEvent, within } from 'storybook/test';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { SignInProvider } from '../../api/sign-in.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { CONVERSATIONS_SCREEN, conversationHash } from './address.ts';
import { Conversations } from './Conversations.tsx';
import {
  ANNOTATOR,
  CELIA,
  conversation,
  conversationApi,
  COUNT,
  DOUBT,
  DOUBT_ROW,
  EXPERT,
  message,
  NOW,
  REPLY,
  REVIEWING_CELIA,
  SEQUENCE,
  SPECIALIST,
} from './fixtures.ts';
import { TEXTS } from './texts.ts';

interface StoryProps {
  /** The fake core of the story, made for each opening, so one story never sees another's acts. */
  readonly makeApi: () => FakeLocalApi;
  /** Who the sidebar names. */
  readonly name: string;
  readonly role: string;
}

const routes = new RouteTable(
  storyRows(CONVERSATIONS_SCREEN).map((route) =>
    route.id === CONVERSATIONS_SCREEN
      ? { ...route, Screen: () => <Conversations now={() => NOW} /> }
      : route,
  ),
);

function ConversationsInFrame({ makeApi, name, role }: StoryProps): ReactNode {
  const [api] = useState(makeApi);
  return (
    <SignInProvider api={api}>
      <LocalApiProvider api={api}>
        <ApplicationFrame
          routes={routes}
          api={api}
          person={{ name, roles: role, tone: AvatarTone.Amber }}
        />
      </LocalApiProvider>
    </SignInProvider>
  );
}

const meta = {
  title: 'Screens/Conversations',
  component: ConversationsInFrame,
  parameters: { layout: 'fullscreen' },
  args: { makeApi: () => conversationApi(), name: 'Celia Ríos', role: 'Coordinadora' },
  beforeEach: () => {
    window.location.hash = conversationHash(SEQUENCE);
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ConversationsInFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

// The dialogs render in a portal at the end of the page, outside the story's canvas.
const page = () => within(document.body);

const press = async (name: string | RegExp): Promise<void> => {
  await userEvent.click(await page().findByRole('button', { name }));
};

/** The coordinator's view: the doubt and a reply that cites a photo (frame 193:15599). */
export const Coordinator: Story = {};

const expert = { name: 'Irene Paz', role: 'Experta' } as const;

/** An expert who answered the species and not the count (frame 51:2216). */
export const Expert: Story = {
  args: {
    ...expert,
    makeApi: () =>
      conversationApi(
        EXPERT,
        conversation({ hidden_message_counts: [{ field: COUNT, messages: 2 }] }),
      ),
  },
};

/** A specialist reads the field she answered and cannot write from here (frame 193:15408). */
export const Specialist: Story = {
  args: {
    name: 'Nuria Gil',
    role: 'Especialista',
    makeApi: () =>
      conversationApi(
        SPECIALIST,
        conversation({ hidden_message_counts: [{ field: COUNT, messages: 2 }] }),
      ),
  },
};

/** The annotator reads that opening the reply closes her answers (V3). */
export const AnnotatorBeforeOpening: Story = {
  args: { name: 'Alba Ferrer', role: 'Anotadora', makeApi: () => conversationApi(ANNOTATOR) },
};

/** The annotator reads the reply, read only (frame 193:15222). */
export const Annotator: Story = {
  ...AnnotatorBeforeOpening,
  play: async () => {
    await press(TEXTS.openReplyConfirm);
  },
};

/** The field became Final and nobody replied (E5). */
export const Unreplied: Story = {
  args: {
    name: 'Alba Ferrer',
    role: 'Anotadora',
    makeApi: () =>
      conversationApi(ANNOTATOR)
        .answer('/annotation/list_answered_doubts', { outcome: CallOutcome.Done, answer: [] })
        .answer('/annotation/list_unreplied_final_doubts', {
          outcome: CallOutcome.Done,
          answer: [DOUBT_ROW],
        }),
  },
};

/** A coordinator who is also an expert sees how many messages an open field holds (V8). */
export const HiddenField: Story = {
  args: {
    makeApi: () =>
      conversationApi(
        REVIEWING_CELIA,
        conversation({ hidden_message_counts: [{ field: COUNT, messages: 3 }] }),
      ),
  },
};

/** The warning before the messages of an open field show (frame 961:183766). */
export const ShowWarning: Story = {
  ...HiddenField,
  play: async () => {
    // The press focuses the button, and the browser scrolls a focused button into view. The
    // picture above it has no height until the browser decodes it, so an earlier press can find
    // the button in view and leave the page behind the dialog unscrolled, which changes the
    // screenshot from run to run (D-1119).
    const picture = await page().findByRole<HTMLImageElement>('img', { name: 'foto 1' });
    await picture.decode();
    await press('Mostrar los de conteo · 3');
  },
};

/** The dialog that erases a doubt's text (frame 961:183451). */
export const EraseDoubt: Story = {
  play: async () => {
    await press('Borrar el texto de Alba Ferrer, hace 2 días');
  },
};

/** An erased text, a message that waits and one addressed to her (V7, E2, V1). */
export const Marks: Story = {
  args: {
    makeApi: () =>
      conversationApi(
        CELIA,
        conversation({
          messages: [
            { ...DOUBT, text: null, text_erased: true },
            { ...REPLY, addressed_to_me: true },
            message({
              message: null,
              field: 'Conteo',
              text: 'Veo dos en la foto 2.',
              written_at: NOW.toISOString(),
              waiting_to_be_sent: true,
            }),
          ],
        }),
      ),
  },
};

/** A message with coordinates is not saved (E6). */
export const PrivateData: Story = {
  args: {
    makeApi: () =>
      conversationApi().answer('/annotation/write_message', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'MessageCarriesPrivateData' } },
      }),
  },
  play: async () => {
    await userEvent.type(
      await page().findByRole('textbox', { name: TEXTS.messageLabel }),
      'Lo vi en -0.1234, -78.5678.',
    );
    await press(TEXTS.send);
  },
};

/** The list of her doubts, before she opens one. */
export const List: Story = {
  ...AnnotatorBeforeOpening,
  beforeEach: () => {
    window.location.hash = `#/${CONVERSATIONS_SCREEN}`;
  },
};

/** A person who may read no message of the sequence (E1). */
export const NotReadable: Story = {
  args: {
    ...expert,
    makeApi: () =>
      conversationApi(EXPERT).answer('/annotation/get_conversation', {
        outcome: CallOutcome.Refused,
        refusal: { status: 409, body: { exception: 'ConversationNotReadable' } },
      }),
  },
};

/** A moment outside the clip that she cites (V5, E4). */
export const CiteMoment: Story = {
  args: {
    makeApi: () =>
      conversationApi().answer('/media/get_media_reference', {
        outcome: CallOutcome.Refused,
        refusal: { status: 422, body: { exception: 'InvalidInput', problems: [] } },
      }),
  },
  play: async () => {
    await press(TEXTS.cite);
    await userEvent.click(await page().findByRole('combobox', { name: TEXTS.citeMedium }));
    await userEvent.click(await page().findByRole('option', { name: 'video' }));
    await userEvent.type(await page().findByRole('textbox', { name: TEXTS.citeInstant }), '0:21');
    await press(TEXTS.citeConfirm);
  },
};

/** The person named cannot read the message (E3). */
export const NotNamed: Story = {
  args: {
    makeApi: () =>
      conversationApi()
        .answer('/annotation/write_message', {
          outcome: CallOutcome.Refused,
          refusal: { status: 409, body: { exception: 'AddresseeCannotRead' } },
        })
        .answer('/annotation/get_reading_barrier', {
          outcome: CallOutcome.Done,
          answer: { person: 'Sara Luz', reason: 'SpecialistNotEscalatedOrNamed' },
        }),
  },
  play: async () => {
    await userEvent.click(await page().findByRole('combobox', { name: TEXTS.addresseeLabel }));
    await userEvent.click(await page().findByRole('option', { name: 'Sara Luz' }));
    await userEvent.type(
      await page().findByRole('textbox', { name: TEXTS.messageLabel }),
      '¿La ves?',
    );
    await press(TEXTS.send);
  },
};

/** The conversation could not be read, and she may try again. */
export const ReadFailed: Story = {
  args: {
    makeApi: () =>
      conversationApi().answer('/annotation/get_conversation', {
        outcome: CallOutcome.CoreUnavailable,
      }),
  },
};
