import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { fn } from 'storybook/test';

import type { PersonId } from '../../api/current-person.tsx';
import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { FoundingLayout } from '../founding/FoundingLayout.tsx';
import { FollowUps } from './FollowUps.tsx';
import {
  ACCOUNT,
  AZURE_CLIENT,
  COMMITMENT,
  done,
  invitedApi,
  joinCode,
  NUBE,
  PARAMO,
} from './sign-up.fixtures.ts';
import type { SignUpForm } from './sign-up.ts';
import { SignUp } from './SignUp.tsx';
import {
  ClashCard,
  ConfirmCard,
  DetailsCard,
  JoinCard,
  type JoinCardProps,
  NetworkCard,
  type NetworkCardProps,
  ReadyCard,
  type ReadyCardProps,
  StopCard,
} from './SignUpCards.tsx';
import { SIGN_UP_TEXTS } from './texts.ts';

const meta = {
  title: 'Screens/SignUp',
  parameters: { layout: 'fullscreen' },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

const nothing = fn();

function framed(stage: number, card: ReactNode): ReactNode {
  return (
    <FoundingLayout
      stage={stage}
      stages={{ label: SIGN_UP_TEXTS.stagesLabel, names: SIGN_UP_TEXTS.stages }}
    >
      <div className="founding__slot">{card}</div>
    </FoundingLayout>
  );
}

function join(props: Partial<JoinCardProps>): ReactNode {
  return framed(
    0,
    <JoinCard
      variant="join"
      codes={['']}
      storage="GoogleDrive"
      onCode={nothing}
      onSubmit={nothing}
      onAddCode={nothing}
      onFound={nothing}
      onNetworkDrive={nothing}
      {...props}
    />,
  );
}

/** Step 1, frame 49:1861: the code and the sign-in. */
export const Start: Story = { render: () => <>{join({})}</> };

/** A person without a code may found an organisation instead (V3). */
export const MissingCode: Story = { render: () => <>{join({ problem: { kind: 'missing' } })}</> };

/** A cut code (E11). */
export const InvalidCode: Story = {
  render: () => (
    <>{join({ codes: ['pacha-join-1.eyJj'], problem: { kind: 'invalid', field: 0 } })}</>
  ),
};

/** A code whose client the storage does not accept (E11). */
export const RefusedClient: Story = {
  render: () => <>{join({ codes: [joinCode()], problem: { kind: 'refused-client', field: 0 } })}</>,
};

/** Joins with a sign-in that gave no account, for the reason that the marks of its reach give. */
function refusedSignIn(marks: { blocked: boolean; mayBeFull: boolean }): ReactNode {
  return join({
    codes: [joinCode()],
    declined: {
      storage: 'GoogleDrive',
      reach: {
        wording: 'Los archivos de Google Drive que usas con PACHA',
        blocked_by_administrator: marks.blocked,
        client_may_be_full: marks.mayBeFull,
      },
    },
  });
}

/** A refused access, with what it reaches and the administrator who blocks it (E10). */
export const Declined: Story = {
  render: () => <>{refusedSignIn({ blocked: true, mayBeFull: false })}</>,
};

/** A sign-in that Google never answered, as when the organisation's client is full (E14). */
export const ClientMayBeFull: Story = {
  render: () => <>{refusedSignIn({ blocked: false, mayBeFull: true })}</>,
};

function confirm(organisations: (typeof PARAMO)[]): ReactNode {
  return framed(
    0,
    <ConfirmCard
      organisations={organisations}
      chosen={new Set(organisations.map((found) => found.organisation))}
      storage="GoogleDrive"
      onToggle={nothing}
      onBack={nothing}
      onJoin={nothing}
    />,
  );
}

/** Step 2, frame 959:174336: the organisation whose folder matches the code. */
export const Confirm: Story = { render: () => <>{confirm([PARAMO])}</> };

/** Two codes, two organisations (V5). */
export const ConfirmTwo: Story = { render: () => <>{confirm([PARAMO, NUBE])}</> };

/** A folder whose sharer the storage does not name, such as one of a shared drive. */
export const ConfirmNoSharer: Story = {
  render: () => <>{confirm([{ ...PARAMO, shared_by: '' }])}</>,
};

const FILLED: SignUpForm = {
  fullName: 'Sara Ortiz',
  displayName: 'Sara O.',
  commitment: true,
  computer: true,
};

function Form({
  start,
  shown,
}: {
  readonly start: SignUpForm;
  readonly shown: boolean;
}): ReactNode {
  const [form, setForm] = useState(start);
  return framed(
    1,
    <DetailsCard
      organisation={PARAMO}
      recorded
      commitment={COMMITMENT}
      form={form}
      missing={
        shown ? { fullName: true, displayName: false, commitment: true, computer: true } : undefined
      }
      nameInUse={shown}
      onForm={setForm}
      onCancel={nothing}
      onSubmit={nothing}
      onAlready={nothing}
    />,
  );
}

/** Step 3, frame 49:1893: her names, the commitment and this computer. */
export const Details: Story = { render: () => <Form start={FILLED} shown={false} /> };

/** What the form lacks, and a taken display name (E6, V2). */
export const DetailsMissing: Story = {
  render: () => (
    <Form start={{ fullName: '', displayName: 'Noa', commitment: false, computer: false }} shown />
  ),
};

function ready(props: Partial<ReadyCardProps>): ReactNode {
  return framed(
    2,
    <ReadyCard
      organisation={PARAMO}
      displayName="Sara O."
      fullName="Sara Ortiz"
      roles={['annotator']}
      recorded
      returning={false}
      networkDrive={false}
      lock={null}
      onContinue={nothing}
      {...props}
    />,
  );
}

/** Step 4, frame 959:174431: what PACHA did. */
export const Ready: Story = { render: () => <>{ready({})}</> };

/** An unlocked disk warns and stops nothing (V7). */
export const ReadyUnlocked: Story = { render: () => <>{ready({ lock: 'DeviceEncryption' })}</> };

/** A coordinator's three folders (V8). */
export const ReadyCoordinator: Story = {
  render: () => <>{ready({ roles: ['coordinator'] })}</>,
};

/** Another computer of a member who signed up (V4). */
export const ReadyReturning: Story = {
  render: () => <>{ready({ returning: true, displayName: undefined, roles: ['expert'] })}</>,
};

/** A member who awaits a role (E2). */
export const ReadyAwaiting: Story = {
  render: () => <>{ready({ roles: [], recorded: false, networkDrive: true })}</>,
};

function network(found: boolean, props: Partial<NetworkCardProps> = {}): ReactNode {
  return framed(
    0,
    <NetworkCard
      folder={found ? 'PACHA · Grupo Nube' : ''}
      user={found ? 'jparedes' : ''}
      password={found ? 'clave-inventada' : ''}
      found={found ? NUBE : undefined}
      onFolder={nothing}
      onUser={nothing}
      onPassword={nothing}
      onOpen={nothing}
      onNext={nothing}
      onBack={nothing}
      onFound={nothing}
      {...props}
    />,
  );
}

/** A storage without accounts, before PACHA reads the folder (E3). */
export const Network: Story = { render: () => <>{network(false)}</> };

/** The folder's organisation and PACHA's own login (E3). */
export const NetworkFound: Story = { render: () => <>{network(true)}</> };

/** A folder without a signed founding record, which may be the founder's own (E3, V3.1). */
export const NetworkNoOrganisation: Story = {
  render: () => <>{network(false, { failure: SIGN_UP_TEXTS.network.noOrganisation })}</>,
};

const FOLDERS = [{ folder: 'PACHA · Fundación Páramo Vivo', shared_by: 'Mateo Lara' }];

/** No organisation's folder for the account (E4). */
export const NoOrganisation: Story = {
  render: () => (
    <>
      {framed(
        0,
        <StopCard kind="no-organisation" account={ACCOUNT} onFound={nothing} onBack={nothing} />,
      )}
    </>
  ),
};

/** A founding record without its founder's signature (E5). */
export const Unsigned: Story = {
  render: () => (
    <>
      {framed(
        0,
        <StopCard kind="unsigned" folders={FOLDERS} storage="GoogleDrive" onBack={nothing} />,
      )}
    </>
  ),
};

/** Folders that match no code (E12). */
export const Mismatch: Story = {
  render: () => <>{framed(0, <StopCard kind="mismatch" folders={FOLDERS} onBack={nothing} />)}</>,
};

const NO_SHARER = [{ folder: 'PACHA · Fundación Páramo Vivo', shared_by: '' }];

/** The same refusal for a folder whose sharer the storage does not name (E5). */
export const UnsignedNoSharer: Story = {
  render: () => (
    <>
      {framed(
        0,
        <StopCard kind="unsigned" folders={NO_SHARER} storage="GoogleDrive" onBack={nothing} />,
      )}
    </>
  ),
};

/** A folder without a sharer that matches no code (E12). */
export const MismatchNoSharer: Story = {
  render: () => <>{framed(0, <StopCard kind="mismatch" folders={NO_SHARER} onBack={nothing} />)}</>,
};

/** Another person uses this computer login (E7). */
export const LoginInUse: Story = {
  render: () => <>{framed(0, <StopCard kind="login-in-use" onBack={nothing} />)}</>,
};

/** The sign-up is saved and its summary did not come. */
export const Unread: Story = {
  render: () => <>{framed(2, <StopCard kind="unread" onRetry={nothing} onLeave={nothing} />)}</>,
};

/** Another organisation shared its folder (V6). */
export const Offered: Story = {
  // The flow gives the offer no other code and no other way, as frame 960:184106 draws it (V6).
  render: () => (
    <>
      {join({
        variant: 'offered',
        onDecline: nothing,
        onAddCode: undefined,
        onFound: undefined,
        onNetworkDrive: undefined,
      })}
    </>
  ),
};

/** The organisation that she left after she joined another (V5, V2). */
export const NotJoined: Story = {
  render: () => (
    <>
      {framed(
        2,
        <StopCard
          kind="not-joined"
          organisation={NUBE.name}
          joined={PARAMO.name}
          onContinue={nothing}
        />,
      )}
    </>
  ),
};

/** She left an organisation after an act that PACHA could not confirm there (V5, V2). */
export const NotJoinedUnconfirmed: Story = {
  render: () => (
    <>
      {framed(
        2,
        <StopCard
          kind="not-joined"
          organisation={NUBE.name}
          joined={PARAMO.name}
          unconfirmed
          onContinue={nothing}
        />,
      )}
    </>
  ),
};

/** The core refused the next organisation that she chose (V5). */
export const NextRefused: Story = {
  render: () => (
    <>{ready({ next: NUBE.name, failure: SIGN_UP_TEXTS.failure.fault, onLeave: nothing })}</>
  ),
};

/** An earlier member took her display name (E13). */
export const Clash: Story = {
  render: () => (
    <>
      {framed(
        1,
        <ClashCard
          member={{ organisationName: PARAMO.name, displayName: 'Pilar', roles: ['annotator'] }}
          taken="Pilar"
          name="Pilar M."
          onName={nothing}
          onSave={nothing}
        />,
      )}
    </>
  ),
};

const MEMBER = {
  person: 'persona-inventada' as PersonId,
  organisation: PARAMO.organisation,
  organisationName: PARAMO.name,
  displayName: 'Pilar',
  roles: ['annotator' as const],
  thisComputer: 'llave-inventada',
};

/** What a member sees at a start when an earlier member took her name (E13). */
export const AtStart: Story = {
  render: () => (
    <LocalApiProvider
      api={new FakeLocalApi()
        .answer('/synchronisation/get_display_name_conflict', done(MEMBER.displayName))
        .answer('/synchronisation/list_organisations_offered', done([]))}
    >
      <FollowUps
        member={MEMBER}
        onChanged={nothing}
        onFoundInstead={nothing}
        offerAnswered={false}
        onOfferAnswered={nothing}
      >
        {null}
      </FollowUps>
    </LocalApiProvider>
  ),
};

/** The whole flow against a fake core, for the keyboard path. */
export const Journey: Story = {
  render: () => (
    <LocalApiProvider api={invitedApi()}>
      <SignUp onDone={nothing} onFoundInstead={nothing} />
    </LocalApiProvider>
  ),
};

/** The join code of a Microsoft client names Microsoft on the sign-in. */
export const Microsoft: Story = {
  render: () => <>{join({ codes: [joinCode(AZURE_CLIENT)], storage: 'OneDrive' })}</>,
};
