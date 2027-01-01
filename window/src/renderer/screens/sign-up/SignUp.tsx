/**
 * The sign-up of a person whom the organisation invited: she pastes her join code, signs in,
 * confirms her organisation, writes her names and learns what PACHA did (UC-44 main, V2 to V8,
 * E2 to E7 and E10 to E12).
 *
 * The flow keeps her input and the current card, calls the core for each step and words each
 * refusal. Nothing reaches a record before «Entrar a PACHA» or «Ya me registré en otra
 * computadora», so leaving earlier records nothing (V2).
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { BriefNoticeProvider, useBriefNotices } from '../../components/BriefNotices.tsx';
import { isDeclinedAccess, refusedClientIn } from '../founding/founding.ts';
import { FoundingLayout } from '../founding/FoundingLayout.tsx';
import {
  type AccountStorage,
  clientOfCode,
  type DiskLockAdvice,
  type Failure,
  isComplete,
  missingOf,
  type OrganisationFound,
  readActRefusal,
  readJoinCode,
  readRefusal,
  type Refusal,
  type Role,
  type SharedFolder,
  type SignUpForm,
  storageOfClient,
} from './sign-up.ts';
import {
  ConfirmCard,
  DetailsCard,
  JoinCard,
  type JoinCardProps,
  type JoinProblem,
  NetworkCard,
  ReadyCard,
  StopCard,
} from './SignUpCards.tsx';
import { LaterPart, useIsLater } from '../../shell/later-parts.ts';
import { SIGN_UP_TEXTS } from './texts.ts';

type Prefill = components['schemas']['SignUpPrefill'];

/** What the ready card shows of one sign-up, beyond what the core's summary says. */
interface Entry {
  readonly returning: boolean;
  readonly recorded: boolean;
  readonly displayName?: string | undefined;
}

// The queue holds the organisation in hand first and those she still has to join after it (V5).
type Queue = readonly [OrganisationFound, ...OrganisationFound[]];

type Stage =
  | { readonly kind: 'join' }
  | { readonly kind: 'confirm'; readonly organisations: readonly OrganisationFound[] }
  | { readonly kind: 'network' }
  | {
      readonly kind: 'details';
      readonly queue: Queue;
      readonly prefill: Prefill;
      /** The organisation that already holds her record from this flow (V5). */
      readonly joined?: OrganisationFound | undefined;
    }
  | { readonly kind: 'not-joined'; readonly queue: Queue; readonly joined: OrganisationFound }
  | {
      readonly kind: 'ready';
      readonly queue: Queue;
      readonly entry: Entry;
      readonly roles: readonly Role[];
      readonly lock: DiskLockAdvice | null | undefined;
    }
  | { readonly kind: 'unread'; readonly queue: Queue; readonly entry: Entry }
  | { readonly kind: 'no-organisation'; readonly account: string }
  | { readonly kind: 'unsigned'; readonly folders: readonly SharedFolder[] }
  | { readonly kind: 'mismatch'; readonly folders: readonly SharedFolder[] }
  | { readonly kind: 'login-in-use' };

// The brand panel counts three stages (frame 49:1861): the sign-in, the names and the end.
const STAGE_OF_KIND: Readonly<Record<Stage['kind'], number>> = {
  join: 0,
  confirm: 0,
  network: 0,
  'no-organisation': 0,
  unsigned: 0,
  mismatch: 0,
  'login-in-use': 0,
  details: 1,
  'not-joined': 2,
  ready: 2,
  unread: 2,
};

const EMPTY_NETWORK = { folder: '', user: '', password: '' };

/** What the flow takes. */
export interface SignUpProps {
  /** Leaves for the start screen once her sign-up ends. */
  readonly onDone: () => void;
  /** Opens the founding, for a person without a code, a shared folder or a founding record (V3). */
  readonly onFoundInstead: () => void;
  /** Tells the window that the core now knows her. */
  readonly onRegistered?: (() => void) | undefined;
  /**
   * Set for a person who already signed up and was offered another organisation (V6); it
   * declines the offer.
   */
  readonly onDecline?: (() => void) | undefined;
}

/**
 * Draws the sign-up flow with its brief notices.
 *
 * @param props - The ways out of the flow.
 * @returns The brand panel with the current card.
 */
export function SignUp(props: SignUpProps): ReactNode {
  return (
    <BriefNoticeProvider>
      <SignUpFlow {...props} />
    </BriefNoticeProvider>
  );
}

function SignUpFlow({ onDone, onFoundInstead, onRegistered, onDecline }: SignUpProps): ReactNode {
  const api = useLocalApi();
  const notices = useBriefNotices();
  const secondOrganisationIsLater = useIsLater(LaterPart.SecondOrganisation);
  const [stage, setStage] = useState<Stage>({ kind: 'join' });
  const [codes, setCodes] = useState<readonly string[]>(['']);
  const [problem, setProblem] = useState<JoinProblem | undefined>(undefined);
  const [declined, setDeclined] = useState<JoinCardProps['declined']>(undefined);
  // The storage confirmed this account; none on a network drive.
  const [account, setAccount] = useState<string | null>(null);
  const [storage, setStorage] = useState<AccountStorage>('GoogleDrive');
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  const [noneChosen, setNoneChosen] = useState(false);
  const [network, setNetwork] = useState(EMPTY_NETWORK);
  const [shared, setShared] = useState<OrganisationFound | undefined>(undefined);
  // Counts the presses that found something missing, so each one moves the focus again.
  const [networkTried, setNetworkTried] = useState(0);
  const [form, setForm] = useState<SignUpForm>({
    fullName: '',
    displayName: '',
    commitment: false,
    computer: true,
  });
  const [tried, setTried] = useState(0);
  const [nameInUse, setNameInUse] = useState(false);
  // The organisations where an act ended that PACHA could not confirm, so it may hold her
  // record there.
  const [unconfirmed, setUnconfirmed] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const running = useRef(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const firstRender = useRef(true);

  // The offer of another organisation appears over the window, so its heading takes the focus
  // as soon as it opens (V6, D-1106).
  const offered = onDecline !== undefined;
  useEffect(() => {
    const opened = firstRender.current;
    firstRender.current = false;
    if (!opened || offered) {
      headingRef.current?.focus();
    }
  }, [stage.kind, offered]);
  // A card that says what is missing sends the focus to the first wrong field (E6, E11).
  useEffect(() => {
    rootRef.current?.querySelector<HTMLInputElement>('input[aria-invalid="true"]')?.focus();
  }, [problem, tried, nameInUse, networkTried]);

  // A second press while an act runs sends nothing, so one press records one thing.
  const act = (work: () => Promise<void>): void => {
    if (running.current) {
      return;
    }
    running.current = true;
    setBusy(true);
    setFailure(undefined);
    void work().finally(() => {
      running.current = false;
      setBusy(false);
    });
  };

  const open = (next: Stage): void => {
    setFailure(undefined);
    setStage(next);
  };

  const explain = (result: Failure, read: (failure: Failure) => Refusal = readRefusal): void => {
    const refusal = read(result);
    switch (refusal.kind) {
      case 'login-in-use':
        open({ kind: 'login-in-use' });
        return;
      case 'name-in-use':
        setNameInUse(true);
        return;
      case 'no-record':
      case 'fault':
        setFailure(SIGN_UP_TEXTS.failure.fault);
        return;
      case 'message':
        setFailure(refusal.text);
    }
  };

  // Once the card says that PACHA could not confirm an act, neither «Cancelar» nor the card of
  // V5 may say that nothing was saved, since the core may have written her record before it
  // failed (V2).
  const explainAct = (organisation: string, result: Failure): void => {
    const { kind } = readActRefusal(result);
    if (kind === 'fault' || kind === 'no-record') {
      setUnconfirmed((before) => new Set(before).add(organisation));
    }
    explain(result, readActRefusal);
  };

  // Only the sign-in and the reading of the organisations reach her account, so only their plain
  // 500 is a refused access (E10, B1 of both contracts); any other one is a fault of PACHA.
  const explainAccess = async (result: Failure, at: AccountStorage): Promise<void> => {
    if (result.outcome !== CallOutcome.Refused || !isDeclinedAccess(result.refusal)) {
      explain(result);
      return;
    }
    // The card words what the access reaches only when the storage told it.
    const reach = await api.call('/synchronisation/get_access_reach', { storage: at });
    setDeclined({
      storage: at,
      reach: reach.outcome === CallOutcome.Done ? reach.answer : undefined,
    });
    open({ kind: 'join' });
  };

  // When no folder opens, the core tells why, from the narrowest reason to the widest: a
  // forged founding record (E5), folders of other organisations (E12) or none at all (E4).
  const explainNoFolder = async (found: string, entered: string[]): Promise<void> => {
    const forged = await api.call('/synchronisation/list_folders_failing_check', {
      join_codes: entered,
      storage_account: found,
    });
    if (forged.outcome !== CallOutcome.Done) {
      explain(forged);
      return;
    }
    if (forged.answer.length > 0) {
      open({ kind: 'unsigned', folders: forged.answer });
      return;
    }
    const others = await api.call('/synchronisation/list_folders_with_founding_record', {
      storage_account: found,
    });
    if (others.outcome !== CallOutcome.Done) {
      explain(others);
      return;
    }
    open(
      others.answer.length > 0
        ? { kind: 'mismatch', folders: others.answer }
        : { kind: 'no-organisation', account: found },
    );
  };

  const signIn = (): void => {
    const contents = codes.map((code) => (code.trim() === '' ? null : readJoinCode(code)));
    const broken = contents.indexOf(undefined);
    setDeclined(undefined);
    if (broken >= 0) {
      setProblem({ kind: 'invalid', field: broken });
      return;
    }
    // Each code stays beside the number of its field, which a refused client marks (E11).
    const readable = contents.flatMap((content, field) =>
      content === null || content === undefined ? [] : [{ content, field }],
    );
    if (readable.length === 0) {
      setProblem({ kind: 'missing' });
      return;
    }
    setProblem(undefined);
    const entered = codes.map((code) => code.trim()).filter((code) => code !== '');
    act(async () => {
      // Each organisation has its own client, so she signs in through each one.
      const clients = new Map(readable.map((code) => [code.content.clientId, code]));
      const accounts = new Set<string>();
      let at = storage;
      for (const { content, field } of clients.values()) {
        at = storageOfClient(content.clientId);
        setStorage(at);
        const result = await api.call('/synchronisation/get_storage_account', {
          storage: at,
          client: clientOfCode(content),
        });
        if (
          result.outcome === CallOutcome.Refused &&
          refusedClientIn(result.refusal) !== undefined
        ) {
          // Only the coordinator can mend the client, so both names get the same words.
          setProblem({ kind: 'refused-client', field });
          return;
        }
        if (result.outcome !== CallOutcome.Done) {
          await explainAccess(result, at);
          return;
        }
        accounts.add(result.answer);
      }
      const [signedIn, another] = accounts;
      if (signedIn === undefined || another !== undefined) {
        setFailure(SIGN_UP_TEXTS.join.mixedAccounts);
        return;
      }
      setAccount(signedIn);
      const found = await api.call('/synchronisation/list_organisations_found', {
        join_codes: entered,
        storage_account: signedIn,
      });
      if (found.outcome !== CallOutcome.Done) {
        await explainAccess(found, at);
        return;
      }
      if (found.answer.length === 0) {
        await explainNoFolder(signedIn, entered);
        return;
      }
      setChosen(new Set(found.answer.map((organisation) => organisation.organisation)));
      setNoneChosen(false);
      open({ kind: 'confirm', organisations: found.answer });
    });
  };

  const openDetails = async (
    queue: Queue,
    signedIn: string | null,
    joined?: OrganisationFound,
  ): Promise<void> => {
    const prefill = await api.call('/synchronisation/get_sign_up_prefill', {
      organisation: queue[0].organisation,
      storage_account: signedIn,
    });
    if (prefill.outcome !== CallOutcome.Done) {
      explain(prefill);
      return;
    }
    setForm({
      fullName: prefill.answer.suggested_full_name ?? '',
      displayName: '',
      commitment: false,
      computer: true,
    });
    setTried(0);
    setNameInUse(false);
    open({ kind: 'details', queue, prefill: prefill.answer, joined });
  };

  const joinChosen = (organisations: readonly OrganisationFound[]): void => {
    const [first, ...rest] = organisations.filter((found) => chosen.has(found.organisation));
    if (first === undefined) {
      setNoneChosen(true);
      return;
    }
    act(() => openDetails([first, ...rest], account));
  };

  const readSummary = async (queue: Queue, entry: Entry): Promise<void> => {
    const summary = await api.call('/synchronisation/get_sign_up_result', {
      organisation: queue[0].organisation,
      storage_account: account,
    });
    if (summary.outcome !== CallOutcome.Done) {
      open({ kind: 'unread', queue, entry });
      return;
    }
    const lock = await api.call('/synchronisation/get_disk_lock_advice', {
      this_computer: summary.answer.computer_key,
    });
    open({
      kind: 'ready',
      queue,
      entry,
      roles: summary.answer.roles,
      lock: lock.outcome === CallOutcome.Done ? lock.answer : undefined,
    });
  };

  // A network drive has no account, so her user name and password prove who she is (D-812).
  const credentials =
    account === null ? { user_name: network.user.trim(), password: network.password } : null;

  const enter = (queue: Queue, recorded: boolean): void => {
    setNameInUse(false);
    if (!isComplete(missingOf(form))) {
      setTried(tried + 1);
      return;
    }
    act(async () => {
      const displayName = form.displayName.trim();
      const result = await api.call('/synchronisation/sign_up', {
        storage_account: account,
        request: {
          organisation: queue[0].organisation,
          full_name: form.fullName.trim(),
          display_name: displayName,
          commitment_accepted: true,
          // PACHA's screens have Spanish texts only, so she signs up in Spanish (D-775).
          language: 'Spanish',
          credentials,
        },
      });
      if (result.outcome !== CallOutcome.Done) {
        explainAct(queue[0].organisation, result);
        return;
      }
      onRegistered?.();
      await readSummary(queue, { returning: false, recorded, displayName });
    });
  };

  const addComputer = (queue: Queue): void => {
    act(async () => {
      const result = await api.call('/synchronisation/register_computer_key', {
        organisation: queue[0].organisation,
        storage_account: account,
        credentials,
      });
      if (result.outcome !== CallOutcome.Done) {
        if (readRefusal(result).kind === 'no-record') {
          // On a drive the core cannot find her yet, and the form would record her twice.
          setFailure(
            account === null
              ? SIGN_UP_TEXTS.network.cannotAdd
              : SIGN_UP_TEXTS.details.notRegistered,
          );
          return;
        }
        explainAct(queue[0].organisation, result);
        return;
      }
      onRegistered?.();
      await readSummary(queue, { returning: true, recorded: true });
    });
  };

  // Leaving before any act records nothing, and the notice says so (V2), unless PACHA could not
  // confirm an act. Once an organisation of V5 holds her record, a card names the one she did
  // not join instead.
  const withdraw = (queue: Queue, joined: OrganisationFound | undefined): void => {
    if (joined !== undefined) {
      open({ kind: 'not-joined', queue, joined });
      return;
    }
    const texts = SIGN_UP_TEXTS.details;
    notices.show({
      text: unconfirmed.has(queue[0].organisation) ? texts.unconfirmed : texts.nothingSaved,
    });
    open({ kind: 'join' });
  };

  const toJoin = (): void => {
    open({ kind: 'join' });
  };

  // The card asks for the folder, the user name and the password before any call, since the
  // query of the folder expects her login (P1 of get_organisation_in_folder, UC-44 E3.2).
  const lacksOnNetwork = (): boolean => {
    const lacks =
      network.folder.trim() === '' || network.user.trim() === '' || network.password === '';
    setNetworkTried(lacks ? networkTried + 1 : 0);
    return lacks;
  };

  const openFolder = (): void => {
    if (lacksOnNetwork()) {
      return;
    }
    act(async () => {
      const result = await api.call('/synchronisation/get_organisation_in_folder', {
        drive_folder: network.folder.trim(),
      });
      if (result.outcome !== CallOutcome.Done) {
        explain(result);
        return;
      }
      if (result.answer === null) {
        setFailure(SIGN_UP_TEXTS.network.noOrganisation);
        return;
      }
      setShared(result.answer);
    });
  };

  const enterFolder = (found: OrganisationFound): void => {
    if (lacksOnNetwork()) {
      return;
    }
    setAccount(null);
    act(() => openDetails([found], null));
  };

  const goOn = (queue: Queue, joined: OrganisationFound): void => {
    const [, next, ...after] = queue;
    if (next === undefined) {
      onDone();
    } else {
      act(() => openDetails([next, ...after], account, joined));
    }
  };

  // Before a code names its client, the sign-in button names Google, as frame 49:1861 draws it.
  const first = readJoinCode(codes[0] ?? '');
  const shownStorage =
    declined?.storage ?? (first === undefined ? 'GoogleDrive' : storageOfClient(first.clientId));

  // These two cards fail only when the core refuses the next organisation, which it may do
  // again and again, so she then gets a way to the start screen (V5).
  const wayOut = failure === undefined ? undefined : onDone;

  const card = (): ReactNode => {
    const common = { headingRef, failure, busy };
    switch (stage.kind) {
      case 'join':
        return (
          <JoinCard
            {...common}
            variant={onDecline === undefined ? 'join' : 'offered'}
            codes={codes}
            storage={shownStorage}
            problem={problem}
            declined={declined}
            onCode={(field, code) => {
              setProblem(undefined);
              setCodes(codes.map((before, index) => (index === field ? code : before)));
            }}
            onSubmit={signIn}
            onAddCode={
              // Until a computer holds two organisations, she joins one with one code.
              !secondOrganisationIsLater && onDecline === undefined
                ? () => {
                    setCodes([...codes, '']);
                  }
                : undefined
            }
            // A member who is offered another organisation has one already (V6).
            onFound={onDecline === undefined ? onFoundInstead : undefined}
            onNetworkDrive={() => {
              setShared(undefined);
              setNetworkTried(0);
              open({ kind: 'network' });
            }}
            onDecline={onDecline}
          />
        );
      case 'confirm':
        return (
          <ConfirmCard
            {...common}
            organisations={stage.organisations}
            chosen={chosen}
            storage={storage}
            noneChosen={noneChosen}
            onToggle={(organisation) => {
              const next = new Set(chosen);
              if (!next.delete(organisation)) {
                next.add(organisation);
              }
              setNoneChosen(false);
              setChosen(next);
            }}
            onBack={toJoin}
            onJoin={() => {
              joinChosen(stage.organisations);
            }}
          />
        );
      case 'network':
        return (
          <NetworkCard
            {...common}
            {...network}
            found={shared}
            tried={networkTried > 0}
            onFolder={(folder) => {
              // Another folder may hold another organisation, so PACHA reads it again.
              setShared(undefined);
              setNetwork({ ...network, folder });
            }}
            onUser={(user) => {
              setNetwork({ ...network, user });
            }}
            onPassword={(password) => {
              setNetwork({ ...network, password });
            }}
            onOpen={openFolder}
            onNext={() => {
              if (shared !== undefined) {
                enterFolder(shared);
              }
            }}
            onBack={toJoin}
            onFound={onFoundInstead}
          />
        );
      case 'details': {
        const { queue, prefill, joined } = stage;
        return (
          <DetailsCard
            {...common}
            organisation={queue[0]}
            recorded={prefill.recorded_by_coordinator}
            commitment={prefill.commitment_text}
            form={form}
            missing={tried > 0 ? missingOf(form) : undefined}
            nameInUse={nameInUse}
            onForm={(next) => {
              setNameInUse(false);
              setForm(next);
            }}
            onCancel={() => {
              withdraw(queue, joined);
            }}
            onSubmit={() => {
              enter(queue, prefill.recorded_by_coordinator);
            }}
            // A drive has no account to match, so any member there may say so (UC-44 E3.4).
            onAlready={
              prefill.recorded_by_coordinator || account === null
                ? () => {
                    addComputer(queue);
                  }
                : undefined
            }
          />
        );
      }
      case 'ready': {
        const [current, next] = stage.queue;
        return (
          <ReadyCard
            {...common}
            {...stage.entry}
            fullName={form.fullName.trim()}
            organisation={current}
            roles={stage.roles}
            lock={stage.lock}
            networkDrive={account === null}
            next={next?.name}
            onContinue={() => {
              goOn(stage.queue, current);
            }}
            onLeave={wayOut}
          />
        );
      }
      case 'not-joined': {
        const [left, next] = stage.queue;
        return (
          <StopCard
            {...common}
            kind="not-joined"
            organisation={left.name}
            joined={stage.joined.name}
            next={next?.name}
            unconfirmed={unconfirmed.has(left.organisation)}
            onContinue={() => {
              goOn(stage.queue, stage.joined);
            }}
            onLeave={wayOut}
          />
        );
      }
      case 'unread':
        return (
          <StopCard
            {...common}
            kind="unread"
            onRetry={() => {
              act(() => readSummary(stage.queue, stage.entry));
            }}
            // The core may refuse the summary until a later exchange, so she can go on.
            onLeave={onDone}
          />
        );
      case 'no-organisation':
        return (
          <StopCard
            {...common}
            kind="no-organisation"
            account={stage.account}
            onFound={onFoundInstead}
            onBack={toJoin}
          />
        );
      case 'unsigned':
        return (
          <StopCard
            {...common}
            kind="unsigned"
            folders={stage.folders}
            storage={storage}
            onBack={() => {
              setCodes(['']);
              toJoin();
            }}
          />
        );
      case 'mismatch':
        return <StopCard {...common} kind="mismatch" folders={stage.folders} onBack={toJoin} />;
      case 'login-in-use':
        return <StopCard {...common} kind="login-in-use" onBack={toJoin} />;
    }
  };

  return (
    <div ref={rootRef}>
      <FoundingLayout
        stage={STAGE_OF_KIND[stage.kind]}
        stages={{ label: SIGN_UP_TEXTS.stagesLabel, names: SIGN_UP_TEXTS.stages }}
      >
        <div className="founding__slot">{card()}</div>
      </FoundingLayout>
    </div>
  );
}
