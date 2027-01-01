import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { CurrentPersonProvider } from '../../api/current-person.tsx';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type LocalApi,
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { BriefNoticeProvider } from '../../components/BriefNotices.tsx';
import { COMMITMENT_STEP } from './commitment.ts';
import { CommitmentDialog } from './CommitmentDialog.tsx';
import { factLines, factsIntro, folderNameOf, RequiredDetail } from './founding.ts';
import {
  ACCOUNT,
  AUDIENCES,
  COMMITMENT,
  DRIVE_REACH,
  foundingApi,
  FOUNDER,
  GOOGLE_GUIDE,
  GOOGLE_PERSONAL_FACTS,
  ORGANISATION,
  PLACES,
  SHARED_DRIVE,
  SHARED_DRIVE_WARNINGS,
  SUMMARY,
} from './founding.fixtures.ts';
import {
  AccessDeclinedCard,
  ClientProblemsCard,
  DetailsCard,
  FactsCard,
  FolderInvalidCard,
  FolderTakenCard,
  GuideCard,
  NetworkLoginCard,
  PlaceCard,
  ReadyCard,
  StorageCard,
  SummaryUnreadCard,
} from './FoundingCards.tsx';
import { FoundingLayout } from './FoundingLayout.tsx';
import { FoundOrganisation } from './FoundOrganisation.tsx';
import { COMMITMENT_TEXTS, FOUNDING_TEXTS, PLACE_WARNINGS } from './texts.ts';

// The cards report their acts to spies, since each story shows one state alone; the stories
// whose names start with «Journey» run the whole flow against a fake core.
const act = fn();

function Screen({
  stage,
  children,
}: {
  readonly stage: number;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <BriefNoticeProvider>
      <FoundingLayout stage={stage}>
        <div className="founding__slot">{children}</div>
      </FoundingLayout>
    </BriefNoticeProvider>
  );
}

const meta = {
  title: 'Screens/FoundOrganisation',
  component: FoundOrganisation,
  parameters: { layout: 'fullscreen' },
  args: { onDone: fn() },
} satisfies Meta<typeof FoundOrganisation>;

export default meta;

type Story = StoryObj<typeof meta>;

// The advice that the screen words from the core's four warnings for a shared drive.
const SHARED_ADVICE = SHARED_DRIVE_WARNINGS.map(
  (key) => PLACE_WARNINGS[key]?.(SHARED_DRIVE.name) ?? key,
);

const DRAFT = {
  organisationName: ORGANISATION,
  fullName: 'Valeria Montes',
  displayName: 'Valeria Montes',
  contact: ACCOUNT,
};

/** The whole flow against a fake core, which the keyboard journey drives (UC-46 main flow). */
export const Journey: Story = {
  render: ({ onDone }) => (
    <LocalApiProvider api={foundingApi()}>
      <CurrentPersonProvider person={FOUNDER}>
        <FoundOrganisation onDone={onDone} />
      </CurrentPersonProvider>
    </LocalApiProvider>
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole('heading', { level: 1, name: 'Empieza con PACHA' }),
    ).toBeVisible();
  },
};

/**
 * Makes a fake core that gives the first call to one operation the result of an exception and
 * answers every other call as the main flow does, so that a journey runs the exception and then
 * its way back (E9.2, E11.2).
 *
 * @param path - The operation whose first call meets the exception.
 * @param first - The result of that first call.
 * @returns A maker of the fake, for a journey to call once.
 */
function failingFirst<P extends OperationPath>(path: P, first: OperationResult<P>): () => LocalApi {
  return () => {
    const failing = foundingApi().answer(path, first);
    const answering = foundingApi();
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

/** The founding flow against the fake core of one exception. */
function ExceptionJourney({
  makeApi,
  onDone,
}: {
  readonly makeApi: () => LocalApi;
  readonly onDone: () => void;
}): ReactNode {
  // The fake remembers whether its first call failed, so it lives as long as the story does.
  const [api] = useState(makeApi);
  return (
    <LocalApiProvider api={api}>
      <FoundOrganisation onDone={onDone} />
    </LocalApiProvider>
  );
}

// The local API names no refusal for a declined sign-in, so the core's server answers 500 with
// its own plain text. The generated type gives a 500 only the body of CoreFault, so the reply is
// built through unknown, as in the component tests.
const DECLINED_SIGN_IN: unknown = {
  outcome: CallOutcome.Refused,
  refusal: { status: 500, body: 'Internal Server Error' },
};

/** The journey of E11: the first check finds Drive's interface switched off, the next passes. */
export const JourneyClientProblems: Story = {
  ...Journey,
  render: ({ onDone }) => (
    <ExceptionJourney
      makeApi={failingFirst('/synchronisation/get_client_check', {
        outcome: CallOutcome.Done,
        answer: {
          problems: ['ProgramInterfaceNotSwitchedOn'],
          page_to_open: 'https://console.cloud.google.com/apis/library/drive.googleapis.com',
        },
      })}
      onDone={onDone}
    />
  ),
};

/** The journey of E11 at the sign-in: Google does not accept the client, and then it does. */
export const JourneyClientRefused: Story = {
  ...Journey,
  render: ({ onDone }) => (
    <ExceptionJourney
      makeApi={failingFirst('/synchronisation/get_storage_account', {
        outcome: CallOutcome.Refused,
        refusal: { status: 503, body: { exception: 'ClientNotRecognised' } },
      })}
      onDone={onDone}
    />
  ),
};

/** The journey of E9: she declines the access at the first sign-in and allows it at the next. */
export const JourneyAccessDeclined: Story = {
  ...Journey,
  render: ({ onDone }) => (
    <ExceptionJourney
      makeApi={failingFirst(
        '/synchronisation/get_storage_account',
        DECLINED_SIGN_IN as OperationResult<'/synchronisation/get_storage_account'>,
      )}
      onDone={onDone}
    />
  ),
};

/** The journey of E13: her computer login already holds another storage account. */
export const JourneyLoginInUse: Story = {
  ...Journey,
  render: ({ onDone }) => (
    <ExceptionJourney
      makeApi={() =>
        foundingApi().answer('/synchronisation/get_storage_account', {
          outcome: CallOutcome.Refused,
          refusal: { status: 409, body: { exception: 'ComputerLoginInUse' } },
        })
      }
      onDone={onDone}
    />
  ),
};

/** The journey of E4: Google Drive stops answering while PACHA writes the founding. */
export const JourneyInterrupted: Story = {
  ...Journey,
  render: ({ onDone }) => (
    <ExceptionJourney
      makeApi={() =>
        foundingApi().answer('/synchronisation/found_organisation', {
          outcome: CallOutcome.Refused,
          refusal: { status: 503, body: { exception: 'CloudStoreUnavailable' } },
        })
      }
      onDone={onDone}
    />
  ),
};

/** The journey of E12: the folder of that name in «Fauna» holds no valid founding record. */
export const JourneyFolderInvalid: Story = {
  ...Journey,
  render: ({ onDone }) => (
    <ExceptionJourney
      makeApi={() =>
        foundingApi().answer('/synchronisation/get_folder_check', {
          outcome: CallOutcome.Done,
          answer: { state: 'NoValidFoundingRecord', existing: null },
        })
      }
      onDone={onDone}
    />
  ),
};

/** «Empieza con PACHA»: Google Drive and a personal account, the sign-in waiting for the client. */
export const Start: Story = {
  render: () => (
    <Screen stage={0}>
      <StorageCard
        storage="GoogleDrive"
        accountKind="Personal"
        clientReady={false}
        busy={false}
        onStorageChange={act}
        onAccountKindChange={act}
        onContinue={act}
        onSignIn={act}
      />
    </Screen>
  ),
};

/** The first card in the dark mode. */
export const StartDark: Story = { ...Start, globals: { mode: 'oscuro' } };

/** A network drive: no accounts, no client, no join code (E2). */
export const StartNetworkDrive: Story = {
  render: () => (
    <Screen stage={0}>
      <StorageCard
        storage="NetworkDrive"
        accountKind="Personal"
        clientReady={false}
        busy={false}
        onStorageChange={act}
        onAccountKindChange={act}
        onContinue={act}
        onSignIn={act}
      />
    </Screen>
  ),
};

/** A Google Workspace account chooses the External client the guide creates (V4, D-772). */
export const StartWorkspace: Story = {
  render: () => (
    <Screen stage={0}>
      <StorageCard
        storage="GoogleDrive"
        accountKind="Organisation"
        clientReady={false}
        audiences={AUDIENCES}
        audience="External"
        busy={false}
        onStorageChange={act}
        onAccountKindChange={act}
        onAudienceChange={act}
        onContinue={act}
        onSignIn={act}
      />
    </Screen>
  ),
};

/** Her computer login already holds another storage account, which ends the founding (E13). */
export const LoginInUse: Story = {
  render: () => (
    <Screen stage={0}>
      <StorageCard
        storage="OneDrive"
        accountKind="Personal"
        clientReady
        loginInUse
        busy={false}
        onStorageChange={act}
        onAccountKindChange={act}
        onContinue={act}
        onSignIn={act}
        onUnderstood={act}
      />
    </Screen>
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('alert')).toBeVisible();
  },
};

// The guide of the Google client, with the client pasted as the given secret says.
function GoogleGuide({
  secret,
  secretMissing,
}: {
  readonly secret: string;
  readonly secretMissing: boolean;
}): ReactNode {
  return (
    <Screen stage={0}>
      <GuideCard
        storage="GoogleDrive"
        steps={GOOGLE_GUIDE}
        publishConfirmed
        clientId="1234-abcd.apps.googleusercontent.com"
        secret={secret}
        secretExpiry=""
        clientIdMissing={false}
        secretMissing={secretMissing}
        publishMissing={false}
        busy={false}
        onPublishConfirmedChange={act}
        onClientIdChange={act}
        onSecretChange={act}
        onSecretExpiryChange={act}
        onBack={act}
        onCheck={act}
      />
    </Screen>
  );
}

/** The guide that creates the Google client, with its publishing confirmed (D-772). */
export const Guide: Story = {
  render: () => <GoogleGuide secret="secreto-de-google-inventado" secretMissing={false} />,
};

/** She asked for the check without the secret, which Google requires (D-1114). */
export const GuideSecretMissing: Story = {
  render: () => <GoogleGuide secret="" secretMissing />,
};

/** The check found Drive's interface for programs switched off, with its console page (E11). */
export const ClientProblems: Story = {
  render: () => (
    <Screen stage={0}>
      <ClientProblemsCard
        storage="GoogleDrive"
        problems={['ProgramInterfaceNotSwitchedOn']}
        pageToOpen="https://console.cloud.google.com/apis/library/drive.googleapis.com"
        onBack={act}
      />
    </Screen>
  ),
};

/** The founder declined the access to Drive on the consent page (E9). */
export const AccessDeclined: Story = {
  render: () => (
    <Screen stage={0}>
      <AccessDeclinedCard
        storage="GoogleDrive"
        reach={DRIVE_REACH}
        busy={false}
        onSignInAgain={act}
      />
    </Screen>
  ),
};

/** An administrator of her Workspace blocks the access (E9). */
export const AccessBlocked: Story = {
  render: () => (
    <Screen stage={0}>
      <AccessDeclinedCard
        storage="GoogleDrive"
        reach={{ ...DRIVE_REACH, blocked_by_administrator: true }}
        busy={false}
        onSignInAgain={act}
      />
    </Screen>
  ),
};

/** «Antes de fundar»: what a personal Google account means (D-781). */
export const Facts: Story = {
  render: () => (
    <Screen stage={0}>
      <FactsCard
        title="Antes de fundar: tu cuenta personal de Google"
        intro={factsIntro('GoogleDrive', 'Personal')}
        storage="GoogleDrive"
        lines={factLines(GOOGLE_PERSONAL_FACTS)}
        busy={false}
        onBack={act}
        onSignIn={act}
      />
    </Screen>
  ),
};

/** «Tu unidad de red»: the login that PACHA keeps (E2). */
export const NetworkLogin: Story = {
  render: () => (
    <Screen stage={0}>
      <NetworkLoginCard
        userName="epaz"
        password="clave-inventada"
        showMissing={false}
        busy={false}
        onUserNameChange={act}
        onPasswordChange={act}
        onBack={act}
        onContinue={act}
      />
    </Screen>
  ),
};

/** The place: the shared drive «Fauna» chosen, with its advice (D-779, D-955). */
export const Place: Story = {
  render: () => (
    <Screen stage={1}>
      <PlaceCard
        storage="GoogleDrive"
        account={ACCOUNT}
        places={PLACES}
        chosen={SHARED_DRIVE.place}
        advice={SHARED_ADVICE}
        showNonePicked={false}
        onChoose={act}
        onBack={act}
        onUse={act}
      />
    </Screen>
  ),
};

/** «Funda tu organización», filled in (UC-46 main.3). */
export const Details: Story = {
  render: () => (
    <Screen stage={2}>
      <DetailsCard
        folder={`${SHARED_DRIVE.name} / ${folderNameOf(ORGANISATION)}`}
        draft={DRAFT}
        missing={[]}
        busy={false}
        storage="GoogleDrive"
        onChange={act}
        onBack={act}
        onFound={act}
      />
    </Screen>
  ),
};

/** The form that says what is missing (E10). */
export const DetailsMissing: Story = {
  render: () => (
    <Screen stage={2}>
      <DetailsCard
        folder={`${SHARED_DRIVE.name} / ${folderNameOf('')}`}
        draft={{ ...DRAFT, organisationName: '', fullName: '' }}
        missing={[RequiredDetail.OrganisationName, RequiredDetail.FullName]}
        busy={false}
        storage="GoogleDrive"
        onChange={act}
        onBack={act}
        onFound={act}
      />
    </Screen>
  ),
};

/** The cloud storage does not answer, with the connection state (E3). */
export const Unreachable: Story = {
  render: () => (
    <Screen stage={2}>
      <DetailsCard
        folder={`${SHARED_DRIVE.name} / ${folderNameOf(ORGANISATION)}`}
        draft={DRAFT}
        missing={[]}
        busy={false}
        failure={{
          kind: 'unreachable',
          connection: { network_answers: true, storage_answers: false },
        }}
        storage="GoogleDrive"
        onChange={act}
        onBack={act}
        onFound={act}
      />
    </Screen>
  ),
};

/** A write of the founding was refused, or the connection dropped, and PACHA kept nothing (E4). */
export const Interrupted: Story = {
  render: () => (
    <Screen stage={2}>
      <DetailsCard
        folder={`${SHARED_DRIVE.name} / ${folderNameOf(ORGANISATION)}`}
        draft={DRAFT}
        missing={[]}
        busy={false}
        failure={{
          kind: 'message',
          text: FOUNDING_TEXTS.failure.interrupted('Google Drive'),
        }}
        storage="GoogleDrive"
        onChange={act}
        onBack={act}
        onFound={act}
      />
    </Screen>
  ),
};

/** A folder of that name in «Fauna» holds no valid founding record (E12). */
export const FolderInvalid: Story = {
  render: () => (
    <Screen stage={1}>
      <FolderInvalidCard
        storage="GoogleDrive"
        account={ACCOUNT}
        places={PLACES}
        chosen={SHARED_DRIVE.place}
        folderName={folderNameOf(ORGANISATION)}
        onOtherPlace={act}
        onOtherName={act}
      />
    </Screen>
  ),
};

/** The organisation is founded, and the read of its summary failed (UC-46 main.4). */
export const SummaryUnread: Story = {
  render: () => (
    <Screen stage={3}>
      <SummaryUnreadCard failures={1} busy={false} onReadAgain={act} />
    </Screen>
  ),
};

/** The place already holds the organisation, checked against its founding record (V1). */
export const FolderTaken: Story = {
  render: () => (
    <Screen stage={2}>
      <FolderTakenCard
        existing={{ organisation_name: ORGANISATION, founder: 'Elisa Paz' }}
        onOtherName={act}
      />
    </Screen>
  ),
};

// The acts of the checklist's steps that the window can already do: the first step opens the
// dialog of the commitment, which the stories of the dialog open at once.
const STEP_ACTIONS = { [COMMITMENT_STEP]: act };

/** «Tu organización está lista», on a shared drive, with its first step as a button (UC-46 main.4). */
export const Ready: Story = {
  render: () => (
    <Screen stage={3}>
      <ReadyCard
        summary={SUMMARY}
        storage="GoogleDrive"
        placeName={SHARED_DRIVE.name}
        founderName="Valeria Montes"
        stepActions={STEP_ACTIONS}
        onCopyCode={act}
        onGoHome={act}
      />
    </Screen>
  ),
};

/** The last card in the dark mode. */
export const ReadyDark: Story = { ...Ready, globals: { mode: 'oscuro' } };

/** The last card in her own drive, where Drive kept «editores pueden compartir» on (UC-46 main.4). */
export const ReadySharingOn: Story = {
  render: () => (
    <Screen stage={3}>
      <ReadyCard
        summary={{ ...SUMMARY, sharing_lock: 'On' }}
        storage="GoogleDrive"
        placeName="Mi unidad"
        founderName="Valeria Montes"
        stepActions={STEP_ACTIONS}
        onCopyCode={act}
        onGoHome={act}
      />
    </Screen>
  ),
};

/** The checklist once the founder saved the commitment: the first step shows marked. */
export const ReadyCommitmentSaved: Story = {
  render: () => (
    <Screen stage={3}>
      <ReadyCard
        summary={{
          ...SUMMARY,
          checklist: SUMMARY.checklist.map((item) => ({
            ...item,
            marked: item.step === COMMITMENT_STEP,
          })),
        }}
        storage="GoogleDrive"
        placeName={SHARED_DRIVE.name}
        founderName="Valeria Montes"
        stepActions={STEP_ACTIONS}
        onCopyCode={act}
        onGoHome={act}
      />
    </Screen>
  ),
};

// A core that never answers, so that the dialog stays in the state of a save that runs.
const SILENT_CORE: LocalApi = {
  call: () => new Promise(() => undefined),
  onListChanged: () => () => undefined,
};

// The dialog of the commitment over the ready card, which it veils, as the founder sees it after
// she presses the first step. The dialog opens in a portal at the end of the page.
function CommitmentOverTheCard({ api }: { readonly api: LocalApi }): ReactNode {
  return (
    <LocalApiProvider api={api}>
      <Screen stage={3}>
        <ReadyCard
          summary={SUMMARY}
          storage="GoogleDrive"
          placeName={SHARED_DRIVE.name}
          founderName="Valeria Montes"
          stepActions={STEP_ACTIONS}
          onCopyCode={act}
          onGoHome={act}
        />
      </Screen>
      <CommitmentDialog person={FOUNDER} saved={false} onSaved={act} onClose={act} />
    </LocalApiProvider>
  );
}

// Types the commitment into the open dialog, which sits in a portal outside the story's canvas.
async function writeTheCommitment(canvasElement: HTMLElement): Promise<HTMLElement> {
  const page = within(canvasElement.ownerDocument.body);
  await userEvent.type(
    await page.findByRole('textbox', { name: COMMITMENT_TEXTS.field }),
    COMMITMENT,
  );
  return page.findByRole('button', { name: COMMITMENT_TEXTS.save });
}

/** The dialog before the founder writes: the field is empty and the amber action is off. */
export const Commitment: Story = {
  render: () => <CommitmentOverTheCard api={foundingApi()} />,
};

/** The dialog in the dark mode. */
export const CommitmentDark: Story = { ...Commitment, globals: { mode: 'oscuro' } };

/** The dialog with a text: the action is on. */
export const CommitmentWritten: Story = {
  render: () => <CommitmentOverTheCard api={foundingApi()} />,
  play: async ({ canvasElement }) => {
    await expect(await writeTheCommitment(canvasElement)).toBeEnabled();
  },
};

/** The dialog while the core saves: the action shows its spinner and ignores clicks. */
export const CommitmentSaving: Story = {
  render: () => <CommitmentOverTheCard api={SILENT_CORE} />,
  play: async ({ canvasElement }) => {
    await userEvent.click(await writeTheCommitment(canvasElement));
    await expect(
      within(canvasElement.ownerDocument.body).getByRole('button', { name: COMMITMENT_TEXTS.save }),
    ).toHaveAttribute('aria-busy', 'true');
  },
};

/** The dialog after the core refused: the reason shows above the buttons and the text stays. */
export const CommitmentRefused: Story = {
  render: () => (
    <CommitmentOverTheCard
      api={foundingApi().answer('/synchronisation/write_confidentiality_commitment', {
        outcome: CallOutcome.Refused,
        refusal: { status: 403, body: { exception: 'ActOutsideRole' } },
      })}
    />
  ),
  play: async ({ canvasElement }) => {
    await userEvent.click(await writeTheCommitment(canvasElement));
    await expect(
      await within(canvasElement.ownerDocument.body).findByRole('alert'),
    ).toHaveTextContent(COMMITMENT_TEXTS.failure.role);
  },
};
