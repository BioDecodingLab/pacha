import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, fn, within } from 'storybook/test';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { BriefNoticeProvider } from '../../components/BriefNotices.tsx';
import {
  AUDIENCES,
  COORDINATOR,
  GOOGLE_GUIDE,
  MICROSOFT_GUIDE,
  NEW_JOIN_CODE,
  replaceClientApi,
} from './founding.fixtures.ts';
import { FoundingLayout } from './FoundingLayout.tsx';
import { ReplaceFact } from './replace-client.ts';
import { ReplaceClient } from './ReplaceClient.tsx';
import {
  NoPersonCard,
  ReplaceClientCard,
  type ReplaceClientCardProps,
} from './ReplaceClientCard.tsx';

// The cards report their acts to spies, since each story shows one state alone; the stories
// whose names start with «Journey» run the whole flow against a fake core.
const act = fn();

// Today is 2 October 2028, the day of the Figma's scenario, so the line on the new expiry counts
// the same 24 months in every run.
const TODAY = new Date(2028, 9, 2, 12);

const BASE: ReplaceClientCardProps = {
  renewalDay: '2028-12-01',
  storage: undefined,
  accountKind: undefined,
  audiences: null,
  audience: undefined,
  steps: undefined,
  publishConfirmed: false,
  clientId: '',
  secret: '',
  secretExpiry: '',
  today: '2028-10-02',
  missing: [],
  problems: [],
  pageToOpen: null,
  signed: undefined,
  busy: false,
  onStorageChange: act,
  onAccountKindChange: act,
  onAudienceChange: act,
  onPublishConfirmedChange: act,
  onClientIdChange: act,
  onSecretChange: act,
  onSecretExpiryChange: act,
  onBack: act,
  onReplace: act,
  onCopyCode: act,
  onReadCodeAgain: act,
};

const ONEDRIVE: Partial<ReplaceClientCardProps> = {
  storage: 'OneDrive',
  accountKind: 'Organisation',
  steps: MICROSOFT_GUIDE,
  clientId: 'app-5e1d-azure',
  secret: 'secreto-nuevo-inventado',
  secretExpiry: '2030-10-02',
};

const GOOGLE: Partial<ReplaceClientCardProps> = {
  storage: 'GoogleDrive',
  accountKind: 'Personal',
  steps: GOOGLE_GUIDE,
  publishConfirmed: true,
  clientId: '1234-abcd.apps.googleusercontent.com',
  secret: 'secreto-de-google-inventado',
};

function Card(props: Partial<ReplaceClientCardProps>): ReactNode {
  return (
    <BriefNoticeProvider>
      <FoundingLayout>
        <div className="founding__slot">
          <ReplaceClientCard {...BASE} {...props} />
        </div>
      </FoundingLayout>
    </BriefNoticeProvider>
  );
}

const meta = {
  title: 'Screens/ReplaceClient',
  component: ReplaceClientCard,
  parameters: { layout: 'fullscreen' },
  args: BASE,
} satisfies Meta<typeof ReplaceClientCard>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The card as it opens: the reminder's day, no storage and no kind of account chosen. */
export const Start: Story = { render: () => <Card /> };

/** The card in the dark mode. */
export const StartDark: Story = { ...Start, globals: { mode: 'oscuro' } };

/** The card when PACHA holds no reminder: the notice keeps its second sentence. */
export const StartWithoutReminder: Story = { render: () => <Card renewalDay={undefined} /> };

/** OneDrive: the Azure guide, the identifier, the new secret and its day, with the line on it. */
export const OneDrive: Story = { render: () => <Card {...ONEDRIVE} /> };

/** Google Drive with a personal account: the guide, the publishing confirmed and the client. */
export const GoogleDrive: Story = { render: () => <Card {...GOOGLE} /> };

/** A Google Workspace account: the External client is chosen, and the guide follows (V4). */
export const GoogleWorkspace: Story = {
  render: () => (
    <Card
      {...GOOGLE}
      accountKind="Organisation"
      audiences={AUDIENCES}
      audience="External"
      publishConfirmed={false}
    />
  ),
};

/** She asked to replace with nothing given: the storage, the account and the identifier. */
export const FactMissing: Story = {
  render: () => (
    <Card missing={[ReplaceFact.Storage, ReplaceFact.AccountKind, ReplaceFact.ClientId]} />
  ),
};

/** A Google client whose publishing she did not confirm, and whose identifier is missing. */
export const ConfirmationMissing: Story = {
  render: () => (
    <Card
      {...GOOGLE}
      publishConfirmed={false}
      clientId=""
      missing={[ReplaceFact.Publishing, ReplaceFact.ClientId]}
    />
  ),
};

/** A Google client without its secret, which the card requires before it checks anything. */
export const SecretMissing: Story = {
  render: () => <Card {...GOOGLE} secret="" missing={[ReplaceFact.ClientSecret]} />,
};

/** The check found the client unpublished, with the console page that fixes it (E11). */
export const ClientProblems: Story = {
  render: () => (
    <Card
      {...GOOGLE}
      problems={['ClientNotPublished']}
      pageToOpen="https://console.cloud.google.com/apis/credentials/consent"
    />
  ),
};

/** PACHA signed the client record and shows the new join code, as the Figma draws it. */
export const Replaced: Story = {
  render: () => <Card {...ONEDRIVE} signed={{ code: NEW_JOIN_CODE }} />,
};

/** PACHA signed a Google client, so the text says how long the old secret keeps working. */
export const ReplacedGoogle: Story = {
  render: () => <Card {...GOOGLE} signed={{ code: NEW_JOIN_CODE }} />,
};

/** The block after the replacement in the dark mode. */
export const ReplacedDark: Story = { ...Replaced, globals: { mode: 'oscuro' } };

/** The record is signed, but PACHA could not read the code: «Leer el código otra vez». */
export const CodeNotRead: Story = {
  render: () => <Card {...ONEDRIVE} signed={{ code: undefined }} />,
};

/** The cloud store does not answer: nothing was recorded (B1). */
export const Unreachable: Story = {
  render: () => <Card {...ONEDRIVE} failure={{ kind: 'unreachable' }} />,
};

/** The window holds no person, so the card says so and offers only the way back. */
export const NoPerson: Story = {
  render: () => (
    <BriefNoticeProvider>
      <FoundingLayout>
        <div className="founding__slot">
          <NoPersonCard onBack={act} />
        </div>
      </FoundingLayout>
    </BriefNoticeProvider>
  ),
};

const GUIDE_PATH = '/synchronisation/list_client_guide_steps';

/**
 * Makes the journey's core: the fake of the whole replacement, whose guide follows the storage
 * that the coordinator picks, so one journey runs on either storage.
 *
 * @returns The fake, with the answer of `list_client_guide_steps` chosen per call.
 */
function guidedApi(): LocalApi & { answer: FakeLocalApi['answer'] } {
  const fake = replaceClientApi();
  return {
    answer: (path, result) => fake.answer(path, result),
    call: (path, input) => {
      if (path === GUIDE_PATH) {
        const { storage } = input as OperationInput<typeof GUIDE_PATH>;
        fake.answer(GUIDE_PATH, {
          outcome: CallOutcome.Done,
          answer: [...(storage === 'GoogleDrive' ? GOOGLE_GUIDE : MICROSOFT_GUIDE)],
        });
      }
      return fake.call(path, input);
    },
    onListChanged: (listener) => fake.onListChanged(listener),
  };
}

/**
 * Makes a fake core that gives the first call to one operation the result of a failure and
 * answers every other call as the whole replacement does, so that a journey runs the failure
 * and then its way back.
 *
 * @param path - The operation whose first call fails.
 * @param first - The result of that first call.
 * @returns A maker of the fake, for a journey to call once.
 */
function failingFirst<P extends OperationPath>(path: P, first: OperationResult<P>): () => LocalApi {
  return () => {
    const failing = guidedApi();
    failing.answer(path, first);
    const answering = guidedApi();
    const failingPath: OperationPath = path;
    let failed = false;
    return {
      call: <Q extends OperationPath>(
        called: Q,
        input: OperationInput<Q>,
      ): Promise<OperationResult<Q>> => {
        if (called === failingPath && !failed) {
          failed = true;
          return failing.call(called, input);
        }
        return answering.call(called, input);
      },
      onListChanged: (listener) => answering.onListChanged(listener),
    };
  };
}

function Journey({ makeApi }: { readonly makeApi: () => LocalApi }): ReactNode {
  // The fake remembers whether its first call failed, so it lives as long as the story does.
  const [api] = useState(makeApi);
  return (
    <LocalApiProvider api={api}>
      <CurrentPersonProvider person={COORDINATOR}>
        <ReplaceClient onLeave={act} now={() => TODAY} />
      </CurrentPersonProvider>
    </LocalApiProvider>
  );
}

const play: Story['play'] = async ({ canvasElement }) => {
  await expect(
    within(canvasElement).getByRole('heading', {
      level: 1,
      name: 'Reemplazar el cliente de la organización',
    }),
  ).toBeVisible();
};

/** The whole replacement against a fake core, which the keyboard journey drives (UC-46 V3). */
export const JourneyReplace: Story = {
  render: () => <Journey makeApi={guidedApi} />,
  play,
};

/** The journey of E11: the first check finds the client unpublished, the next passes. */
export const JourneyClientProblems: Story = {
  render: () => (
    <Journey
      makeApi={failingFirst('/synchronisation/get_client_check', {
        outcome: CallOutcome.Done,
        answer: {
          problems: ['ClientNotPublished'],
          page_to_open: 'https://console.cloud.google.com/apis/credentials/consent',
        },
      })}
    />
  ),
  play,
};

/** The journey of a code that cannot be read once: the record stays signed, and she reads again. */
export const JourneyCodeNotRead: Story = {
  render: () => (
    <Journey
      makeApi={failingFirst('/synchronisation/get_join_code', {
        outcome: CallOutcome.CoreUnavailable,
      })}
    />
  ),
  play,
};
