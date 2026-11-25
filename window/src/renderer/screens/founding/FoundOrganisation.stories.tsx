import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, fn, within } from 'storybook/test';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { BriefNoticeProvider } from '../../components/BriefNotices.tsx';
import { factLines, factsIntro, folderNameOf, RequiredDetail } from './founding.ts';
import {
  ACCOUNT,
  foundingApi,
  GOOGLE_GUIDE,
  GOOGLE_PERSONAL_FACTS,
  ORGANISATION,
  PLACES,
  SHARED_DRIVE,
  SHARED_DRIVE_WARNINGS,
  SUMMARY,
} from './founding.fixtures.ts';
import {
  DetailsCard,
  FactsCard,
  FolderTakenCard,
  GuideCard,
  NetworkLoginCard,
  PlaceCard,
  ReadyCard,
  StorageCard,
} from './FoundingCards.tsx';
import { FoundingLayout } from './FoundingLayout.tsx';
import { FoundOrganisation } from './FoundOrganisation.tsx';
import { PLACE_WARNINGS } from './texts.ts';

// The cards report their acts to spies, since each story shows one state alone; the story
// «Journey» runs the whole flow against a fake core.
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
      <FoundOrganisation onDone={onDone} />
    </LocalApiProvider>
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole('heading', { level: 1, name: 'Empieza con PACHA' }),
    ).toBeVisible();
  },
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

/** The guide that creates the Google client, with its publishing confirmed (D-772). */
export const Guide: Story = {
  render: () => (
    <Screen stage={0}>
      <GuideCard
        storage="GoogleDrive"
        steps={GOOGLE_GUIDE}
        publishConfirmed
        clientId="1234-abcd.apps.googleusercontent.com"
        secret=""
        secretExpiry=""
        clientIdMissing={false}
        publishMissing={false}
        problems={[]}
        pageToOpen={null}
        busy={false}
        onPublishConfirmedChange={act}
        onClientIdChange={act}
        onSecretChange={act}
        onSecretExpiryChange={act}
        onBack={act}
        onCheck={act}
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

/** «Tu organización está lista», on a shared drive (UC-46 main.4). */
export const Ready: Story = {
  render: () => (
    <Screen stage={3}>
      <ReadyCard summary={SUMMARY} placeName={SHARED_DRIVE.name} onCopyCode={act} onGoHome={act} />
    </Screen>
  ),
};

/** The last card in the dark mode. */
export const ReadyDark: Story = { ...Ready, globals: { mode: 'oscuro' } };
