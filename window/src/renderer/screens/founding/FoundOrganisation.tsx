/**
 * The founding screens: the founder enters her storage, picks the place of the folder, gives the
 * organisation's data and founds it (UC-46 main flow, V1, V2, V4, E2, E3, E4, E9 to E13).
 *
 * The screen keeps the flow and the founder's input; the cards of `FoundingCards.tsx` draw each
 * step. Every act reaches the core through the client of the local API, one address per
 * operation of the catalog (S1 of D-1061), and nothing is recorded before `found_organisation`.
 */

import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type OperationAnswer,
  type OperationInput,
  type OperationPath,
} from '../../api/local-api.ts';
import { BriefNoticeProvider, useBriefNotices } from '../../components/BriefNotices.tsx';
import {
  type AccessReach,
  type AccountKind,
  type AudienceOption,
  type ClientAudience,
  type ClientGuideStep,
  type ClientProblem,
  type DetailsDraft,
  EMPTY_DETAILS,
  type ExistingOrganisation,
  factLines,
  factsIntro,
  factsTitle,
  folderNameOf,
  FoundingStep,
  type GuideChoice,
  guideKeyOf,
  isDeclinedAccess,
  type FoundingSummary,
  missingDetails,
  needsAudience,
  pageThatMends,
  publishedConfirmed,
  refusedClientIn,
  requiresSecret,
  secretParts,
  type RequiredDetail,
  stageOf,
  type StorageAccess,
  type StorageClient,
  type StorageFacts,
  type StorageKind,
  type StoragePlace,
} from './founding.ts';
import {
  AccessDeclinedCard,
  ClientProblemsCard,
  DetailsCard,
  FactsCard,
  FolderInvalidCard,
  FolderTakenCard,
  type FoundingFailure,
  GuideCard,
  NetworkLoginCard,
  PlaceCard,
  StorageCard,
  SummaryUnreadCard,
} from './FoundingCards.tsx';
import { FoundingLayout } from './FoundingLayout.tsx';
import { ReadyStep } from './ReadyStep.tsx';
import { FOUNDING_TEXTS, PLACE_WARNINGS, STORAGE_IN_SENTENCE } from './texts.ts';

/** What the founding screens report to the window. */
export interface FoundOrganisationProps {
  /** Opens the application's start screen once the organisation is ready. */
  readonly onDone: () => void;
  /**
   * Hears that the core wrote the organisation, so the window can ask who the founder is before
   * her first act on the ready card, such as saving the commitment (UC-46 main.4, UC-50 V3.1).
   */
  readonly onFounded?: (() => void) | undefined;
}

/**
 * Draws the founding screens, with their own brief notices.
 *
 * @param props - What the window does when the organisation exists and when the founder leaves
 *     for the start screen.
 * @returns The brand panel and the card of the current step.
 */
export function FoundOrganisation({ onDone, onFounded }: FoundOrganisationProps): ReactNode {
  return (
    <BriefNoticeProvider>
      <FoundingFlow onDone={onDone} onFounded={onFounded} />
    </BriefNoticeProvider>
  );
}

// The result of a call that the act cannot use: the call failed, and the flow worded the failure,
// or its answer is no longer wanted.
const NO_ANSWER = Symbol('no answer');

function FoundingFlow({ onDone, onFounded }: FoundOrganisationProps): ReactNode {
  const api = useLocalApi();
  const notices = useBriefNotices();
  const [step, setStep] = useState<FoundingStep>(FoundingStep.Storage);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<FoundingFailure>();
  const [storage, setStorage] = useState<StorageKind>('GoogleDrive');
  const [accountKind, setAccountKind] = useState<AccountKind>('Personal');
  const [guideSteps, setGuideSteps] = useState<readonly ClientGuideStep[]>([]);
  const [publishConfirmed, setPublishConfirmed] = useState(false);
  const [clientId, setClientId] = useState('');
  const [secret, setSecret] = useState('');
  const [secretExpiry, setSecretExpiry] = useState('');
  const [clientIdMissing, setClientIdMissing] = useState(false);
  const [secretMissing, setSecretMissing] = useState(false);
  const [publishMissing, setPublishMissing] = useState(false);
  const [audiences, setAudiences] = useState<readonly AudienceOption[]>([]);
  const [audience, setAudience] = useState<ClientAudience>();
  const [audienceMissing, setAudienceMissing] = useState(false);
  const [problems, setProblems] = useState<readonly ClientProblem[]>([]);
  const [reach, setReach] = useState<AccessReach | null>(null);
  const [pageToOpen, setPageToOpen] = useState<string | null>(null);
  const [clientReady, setClientReady] = useState(false);
  const [facts, setFacts] = useState<StorageFacts>();
  const [account, setAccount] = useState<string | null>(null);
  const [userName, setUserName] = useState('');
  const [password, setPassword] = useState('');
  const [loginMissing, setLoginMissing] = useState(false);
  const [places, setPlaces] = useState<readonly StoragePlace[]>([]);
  const [chosenPlace, setChosenPlace] = useState<string>();
  const [advice, setAdvice] = useState<readonly string[]>([]);
  const [nonePicked, setNonePicked] = useState(false);
  const [draft, setDraft] = useState<DetailsDraft>(EMPTY_DETAILS);
  const [missing, setMissing] = useState<readonly RequiredDetail[]>([]);
  const [existing, setExisting] = useState<ExistingOrganisation | null>(null);
  const [summary, setSummary] = useState<FoundingSummary>();
  const [summaryFailures, setSummaryFailures] = useState(0);

  // Each new card gives its heading the focus, so a keyboard or screen-reader user starts at
  // the top of the step instead of on a control that is gone (WCAG 2.2 criterion 2.4.3, D-1106).
  const headingRef = useRef<HTMLHeadingElement>(null);
  const mainRef = useRef<HTMLDivElement>(null);
  // The place whose advice the card waits for. The arrow keys of the radio group change the
  // choice at each press, and the answers may arrive in any order, so only the answer for the
  // place still chosen reaches the card (D-779).
  const adviceFor = useRef<string | undefined>(undefined);
  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    headingRef.current?.focus();
  }, [step]);
  // The form that says what is missing sends the focus to the first missing field (E10).
  useEffect(() => {
    if (missing.length > 0) {
      mainRef.current?.querySelector<HTMLInputElement>('input[aria-invalid="true"]')?.focus();
    }
  }, [missing]);

  // The guide and the client carry the audience she picked, and only a Workspace account picks
  // one (P1 of list_client_guide_steps, UC-46 V4.2).
  const guideChoice: GuideChoice = {
    storage,
    account_kind: accountKind,
    audience: needsAudience(storage, accountKind) ? (audience ?? null) : null,
  };
  const client: StorageClient = {
    client_id: clientId.trim(),
    ...secretParts(storage, secret, secretExpiry),
    audience: guideChoice.audience,
    published_confirmed: publishedConfirmed(guideSteps, publishConfirmed),
  };
  // She can change these three choices while the core lists the guide's steps. Only the answer
  // for the choices still made reaches the card, so Google's guide never opens under OneDrive
  // (planner's ruling under D-1114, which the project lead may reopen). The effect follows the
  // choices themselves, so no setter can forget the reference. A layout effect writes it, because
  // React runs that effect in the step that draws the new choice, before any answer can arrive.
  const guideKey = guideKeyOf(guideChoice);
  const chosenGuide = useRef(guideKey);
  useLayoutEffect(() => {
    chosenGuide.current = guideKey;
  }, [guideKey]);

  const network = storage === 'NetworkDrive';
  const access: StorageAccess = {
    storage,
    client: network ? null : client,
    account: network ? null : account,
    login: network ? { user_name: userName, password } : null,
  };
  const place = places.find((candidate) => candidate.place === chosenPlace);

  const open = (next: FoundingStep): void => {
    setFailure(undefined);
    setStep(next);
  };

  // Calls one operation and words every way it can fail, so each act below reads only the
  // answer of a call that went through. An answer that is no longer wanted is dropped whole: the
  // card shows neither what it lists nor why it failed.
  async function attempt<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
    wanted: () => boolean = () => true,
  ): Promise<OperationAnswer<P> | typeof NO_ANSWER> {
    const result = await api.call(path, input);
    if (!wanted()) {
      return NO_ANSWER;
    }
    switch (result.outcome) {
      case CallOutcome.Done:
        return result.answer;
      case CallOutcome.CoreUnavailable:
      case CallOutcome.NotSent:
        setFailure({ kind: 'message', text: FOUNDING_TEXTS.failure.noCore });
        return NO_ANSWER;
      case CallOutcome.Refused:
        await explainRefusal(result.refusal);
        return NO_ANSWER;
    }
  }

  async function explainRefusal(refusal: {
    readonly status: number;
    readonly body: unknown;
  }): Promise<void> {
    const exception = (refusal.body as { readonly exception?: unknown } | null)?.exception;
    if (refusal.status === 503 && exception === 'CloudStoreUnavailable') {
      // The founder sees whether her network or her storage stopped answering (UC-46 E3).
      const state = await api.call('/synchronisation/get_connection_state', { storage });
      setFailure(
        state.outcome === CallOutcome.Done
          ? { kind: 'unreachable', connection: state.answer }
          : { kind: 'unreachable' },
      );
      return;
    }
    setFailure({ kind: 'message', text: FOUNDING_TEXTS.failure.refused });
  }

  async function busyWhile(act: () => Promise<void>): Promise<void> {
    setBusy(true);
    setFailure(undefined);
    try {
      await act();
    } finally {
      setBusy(false);
    }
  }

  // Unlike the place's advice, the clients need no guard against a late answer. Only a Google
  // Workspace account reads them (P1 of list_client_audiences), the core lists them from one
  // fixed table (D-772), and the card shows them for that account alone.
  const readAudiences = (nextStorage: StorageKind, nextKind: AccountKind): void => {
    setAudiences([]);
    if (!needsAudience(nextStorage, nextKind)) {
      return;
    }
    void busyWhile(async () => {
      const options = await attempt('/synchronisation/list_client_audiences', {
        storage: nextStorage,
        account_kind: nextKind,
      });
      if (options !== NO_ANSWER) {
        setAudiences(options);
      }
    });
  };

  const continueFromStorage = (): void => {
    if (network) {
      // A network drive has no accounts, so founding skips the guide that creates a client
      // (UC-46 E2, D-812).
      open(FoundingStep.NetworkLogin);
      return;
    }
    if (needsAudience(storage, accountKind)) {
      // The guide creates the client she picks, so it waits for her choice (UC-46 V4.2). A list
      // that failed to arrive is read again first, since she cannot choose from nothing.
      if (audiences.length === 0) {
        readAudiences(storage, accountKind);
        return;
      }
      if (audience === undefined) {
        setAudienceMissing(true);
        return;
      }
    }
    void busyWhile(async () => {
      const steps = await attempt(
        '/synchronisation/list_client_guide_steps',
        guideChoice,
        () => chosenGuide.current === guideKey,
      );
      if (steps !== NO_ANSWER) {
        setGuideSteps(steps);
        open(FoundingStep.Guide);
      }
    });
  };

  const readFacts = async (): Promise<void> => {
    const answer = await attempt('/synchronisation/get_storage_facts', {
      storage,
      account_kind: accountKind,
    });
    if (answer !== NO_ANSWER) {
      setFacts(answer);
      open(FoundingStep.Facts);
    }
  };

  const checkClient = (): void => {
    // The check takes only a client with its identifier and, when the guide publishes it, her
    // confirmation of the publishing (P1 of get_client_check, UC-46 main.1). A Google client
    // also needs its secret (D-1114). The card marks whichever is missing and calls nothing.
    const idMissing = client.client_id === '';
    const secretLacking = requiresSecret(storage) && client.secret === null;
    const confirmationMissing = !client.published_confirmed;
    setClientIdMissing(idMissing);
    setSecretMissing(secretLacking);
    setPublishMissing(confirmationMissing);
    if (idMissing || secretLacking || confirmationMissing) {
      return;
    }
    void busyWhile(async () => {
      const check = await attempt('/synchronisation/get_client_check', { storage, client });
      if (check === NO_ANSWER) {
        return;
      }
      setProblems(check.problems);
      setPageToOpen(check.page_to_open);
      // Nothing is recorded before the check passes (UC-46 E11).
      if (check.problems.length > 0) {
        open(FoundingStep.ClientProblems);
        return;
      }
      setClientReady(true);
      await readFacts();
    });
  };

  const readPlaces = async (signedIn: StorageAccess): Promise<void> => {
    const answer = await attempt('/synchronisation/list_storage_places', { access: signedIn });
    if (answer !== NO_ANSWER) {
      setPlaces(answer);
      setChosenPlace(undefined);
      adviceFor.current = undefined;
      setAdvice([]);
      setNonePicked(false);
      open(FoundingStep.Place);
    }
  };

  const signIn = (): void => {
    void busyWhile(async () => {
      const result = await api.call('/synchronisation/get_storage_account', { storage, client });
      if (result.outcome === CallOutcome.Done) {
        setAccount(result.answer);
        await readPlaces({ ...access, account: result.answer });
        return;
      }
      if (result.outcome !== CallOutcome.Refused) {
        setFailure({ kind: 'message', text: FOUNDING_TEXTS.failure.noCore });
        return;
      }
      const { refusal } = result;
      const exception = (refusal.body as { readonly exception?: unknown } | null)?.exception;
      if (refusal.status === 409 && exception === 'ComputerLoginInUse') {
        // A login holds one storage account, so the founding ends here (UC-46 E13.2).
        open(FoundingStep.LoginInUse);
        return;
      }
      if (isDeclinedAccess(refusal)) {
        // The card words what the access reaches, and says so only when the storage told it
        // (UC-46 E9.1).
        const reached = await api.call('/synchronisation/get_access_reach', { storage });
        setReach(reached.outcome === CallOutcome.Done ? reached.answer : null);
        open(FoundingStep.AccessDeclined);
        return;
      }
      const refused = refusedClientIn(refusal);
      if (refused !== undefined) {
        // The check before the sign-in cannot show every problem of a client. Once she mends this
        // one, the check runs again before the next sign-in (UC-46 E11.2).
        setClientReady(false);
        setProblems([refused]);
        setPageToOpen(pageThatMends(guideSteps, refused));
        open(FoundingStep.ClientProblems);
        return;
      }
      await explainRefusal(refusal);
    });
  };

  const continueFromLogin = (): void => {
    if (userName.trim() === '' || password === '') {
      setLoginMissing(true);
      return;
    }
    setLoginMissing(false);
    void busyWhile(() => readPlaces(access));
  };

  const choosePlace = (chosen: string): void => {
    setChosenPlace(chosen);
    setNonePicked(false);
    adviceFor.current = chosen;
    setAdvice([]);
    const kind = places.find((candidate) => candidate.place === chosen);
    if (kind === undefined) {
      return;
    }
    void (async () => {
      const answer = await attempt('/synchronisation/get_place_advice', { place_kind: kind.kind });
      if (answer !== NO_ANSWER && adviceFor.current === chosen) {
        setAdvice(answer.warnings.map((key) => PLACE_WARNINGS[key]?.(kind.name) ?? key));
      }
    })();
  };

  const usePlace = (): void => {
    if (place === undefined) {
      setNonePicked(true);
      return;
    }
    open(FoundingStep.Details);
  };

  const withdraw = (): void => {
    // Nothing reached the core yet, so going back records nothing (UC-46 V2).
    if (draft.organisationName.trim() !== '') {
      notices.show({ text: FOUNDING_TEXTS.details.withdrawn });
    }
    setMissing([]);
    open(FoundingStep.Place);
  };

  const found = (): void => {
    const lacking = missingDetails(draft);
    setMissing(lacking);
    if (lacking.length > 0 || place === undefined) {
      return;
    }
    const organisationName = draft.organisationName.trim();
    void busyWhile(async () => {
      // The founding writes nothing into a folder of that name that already exists (V1, E12).
      const check = await attempt('/synchronisation/get_folder_check', {
        founder: access,
        place: place.place,
        organisation_name: organisationName,
      });
      if (check === NO_ANSWER) {
        return;
      }
      if (check.state !== 'Free') {
        setExisting(check.existing);
        open(
          check.state === 'OrganisationExists' && check.existing !== null
            ? FoundingStep.FolderTaken
            : FoundingStep.FolderInvalid,
        );
        return;
      }
      const founded = await api.call('/synchronisation/found_organisation', {
        founder: access,
        place: place.place,
        details: {
          organisation_name: organisationName,
          full_name: draft.fullName.trim(),
          display_name: draft.displayName.trim(),
          contact: draft.contact.trim(),
        },
      });
      if (founded.outcome === CallOutcome.Refused) {
        await explainFoundingRefusal(founded.refusal);
        return;
      }
      if (founded.outcome !== CallOutcome.Done) {
        setFailure({ kind: 'message', text: FOUNDING_TEXTS.failure.noCore });
        return;
      }
      // The founder now exists in the core, which names her only once the window asks.
      onFounded?.();
      setSummaryFailures(0);
      await readSummary(organisationName);
    });
  };

  // A refused write and a lost connection during step 4 both reach the window as the 503 of a
  // cloud store that does not answer, so the card names both cases of UC-46 E4.1.
  const explainFoundingRefusal = async (refusal: {
    readonly status: number;
    readonly body: unknown;
  }): Promise<void> => {
    const exception = (refusal.body as { readonly exception?: unknown } | null)?.exception;
    if (refusal.status === 503 && exception === 'CloudStoreUnavailable') {
      setFailure({
        kind: 'message',
        text: FOUNDING_TEXTS.failure.interrupted(STORAGE_IN_SENTENCE[storage]),
      });
      return;
    }
    await explainRefusal(refusal);
  };

  // Once found_organisation answered, the organisation exists, so a failed read keeps the
  // founding and calls only get_founding_summary again (planner's ruling of 25 November 2026).
  // The core takes the recovery code last, so a failed read leaves the code to the next one.
  const readSummary = async (organisationName: string): Promise<void> => {
    if (place === undefined) {
      return;
    }
    const written = await api.call('/synchronisation/get_founding_summary', {
      founder: access,
      place: place.place,
      organisation_name: organisationName,
    });
    if (written.outcome === CallOutcome.Done) {
      setSummary(written.answer);
      open(FoundingStep.Ready);
      return;
    }
    setSummaryFailures((count) => count + 1);
    open(FoundingStep.SummaryUnread);
  };

  const copyCode = (): void => {
    const code = summary?.join_code;
    if (code === null || code === undefined) {
      return;
    }
    navigator.clipboard.writeText(code).then(
      () => {
        notices.show({ text: FOUNDING_TEXTS.ready.codeCopied });
      },
      () => {
        notices.show({ text: FOUNDING_TEXTS.ready.codeNotCopied });
      },
    );
  };

  // A check passes for one client, so any change to the client, its storage or its kind of
  // account asks for a new check before the founder signs in. Otherwise she could found with a
  // client that no check passed (UC-46 E11, P1 of get_storage_account).
  const forgetCheck = (): void => {
    setClientReady(false);
    setProblems([]);
  };

  // Wraps the setter of one part of the client, so that each edit forgets the last check.
  const editClient =
    <T,>(set: (value: T) => void) =>
    (value: T): void => {
      set(value);
      forgetCheck();
    };

  const changeStorage = (next: StorageKind): void => {
    // A client belongs to one storage, so a new storage starts the guide again. The secret and
    // its day are emptied, so that a secret of Azure never travels to Google.
    setStorage(next);
    setSecret('');
    setSecretExpiry('');
    forgetCheck();
    setClientIdMissing(false);
    setSecretMissing(false);
    setPublishMissing(false);
    setAudienceMissing(false);
    setFailure(undefined);
    readAudiences(next, accountKind);
  };

  const changeAccountKind = (next: AccountKind): void => {
    setAccountKind(next);
    forgetCheck();
    setAudienceMissing(false);
    readAudiences(storage, next);
  };

  const changeAudience = (next: ClientAudience): void => {
    setAudience(next);
    forgetCheck();
    setAudienceMissing(false);
  };

  const card = ((): ReactNode => {
    switch (step) {
      case FoundingStep.Storage:
        return (
          <StorageCard
            storage={storage}
            accountKind={accountKind}
            clientReady={clientReady}
            audiences={needsAudience(storage, accountKind) ? audiences : null}
            audience={audience}
            audienceMissing={audienceMissing}
            busy={busy}
            failure={failure}
            headingRef={headingRef}
            onStorageChange={changeStorage}
            onAccountKindChange={changeAccountKind}
            onAudienceChange={changeAudience}
            onContinue={continueFromStorage}
            onSignIn={() => {
              void busyWhile(readFacts);
            }}
          />
        );
      case FoundingStep.LoginInUse:
        return (
          <StorageCard
            storage={storage}
            accountKind={accountKind}
            clientReady={clientReady}
            loginInUse
            busy={busy}
            headingRef={headingRef}
            onStorageChange={changeStorage}
            onAccountKindChange={changeAccountKind}
            onContinue={continueFromStorage}
            onSignIn={signIn}
            onUnderstood={() => {
              open(FoundingStep.Storage);
            }}
          />
        );
      case FoundingStep.Guide:
        return (
          <GuideCard
            storage={storage}
            steps={guideSteps}
            publishConfirmed={publishConfirmed}
            clientId={clientId}
            secret={secret}
            secretExpiry={secretExpiry}
            clientIdMissing={clientIdMissing}
            secretMissing={secretMissing}
            publishMissing={publishMissing}
            busy={busy}
            failure={failure}
            headingRef={headingRef}
            onPublishConfirmedChange={editClient(setPublishConfirmed)}
            onClientIdChange={editClient(setClientId)}
            onSecretChange={editClient(setSecret)}
            onSecretExpiryChange={editClient(setSecretExpiry)}
            onBack={() => {
              open(FoundingStep.Storage);
            }}
            onCheck={checkClient}
          />
        );
      case FoundingStep.ClientProblems:
        return (
          <ClientProblemsCard
            storage={storage}
            problems={problems}
            pageToOpen={pageToOpen}
            headingRef={headingRef}
            onBack={() => {
              open(FoundingStep.Guide);
            }}
          />
        );
      case FoundingStep.AccessDeclined:
        return (
          <AccessDeclinedCard
            storage={storage}
            reach={reach}
            busy={busy}
            failure={failure}
            headingRef={headingRef}
            onSignInAgain={signIn}
          />
        );
      case FoundingStep.Facts:
        return (
          <FactsCard
            title={factsTitle(storage, accountKind)}
            intro={factsIntro(storage, accountKind)}
            storage={storage}
            lines={facts === undefined ? [] : factLines(facts)}
            busy={busy}
            failure={failure}
            headingRef={headingRef}
            onBack={() => {
              open(FoundingStep.Storage);
            }}
            onSignIn={signIn}
          />
        );
      case FoundingStep.NetworkLogin:
        return (
          <NetworkLoginCard
            userName={userName}
            password={password}
            showMissing={loginMissing}
            busy={busy}
            failure={failure}
            headingRef={headingRef}
            onUserNameChange={setUserName}
            onPasswordChange={setPassword}
            onBack={() => {
              open(FoundingStep.Storage);
            }}
            onContinue={continueFromLogin}
          />
        );
      case FoundingStep.Place:
        return (
          <PlaceCard
            storage={storage}
            account={network ? null : account}
            places={places}
            chosen={chosenPlace}
            advice={advice}
            showNonePicked={nonePicked}
            failure={failure}
            headingRef={headingRef}
            onChoose={choosePlace}
            onBack={() => {
              open(network ? FoundingStep.NetworkLogin : FoundingStep.Facts);
            }}
            onUse={usePlace}
          />
        );
      case FoundingStep.Details:
        return (
          <DetailsCard
            folder={`${place?.name ?? ''} / ${folderNameOf(draft.organisationName)}`}
            draft={draft}
            missing={missing}
            busy={busy}
            failure={failure}
            storage={storage}
            headingRef={headingRef}
            onChange={(next) => {
              setDraft(next);
            }}
            onBack={withdraw}
            onFound={found}
          />
        );
      case FoundingStep.FolderTaken:
        return existing === null ? null : (
          <FolderTakenCard
            existing={existing}
            headingRef={headingRef}
            onOtherName={() => {
              open(FoundingStep.Details);
            }}
          />
        );
      case FoundingStep.FolderInvalid:
        return (
          <FolderInvalidCard
            storage={storage}
            account={network ? null : account}
            places={places}
            chosen={chosenPlace ?? ''}
            folderName={folderNameOf(draft.organisationName)}
            headingRef={headingRef}
            onOtherPlace={() => {
              open(FoundingStep.Place);
            }}
            onOtherName={() => {
              open(FoundingStep.Details);
            }}
          />
        );
      case FoundingStep.SummaryUnread:
        return (
          <SummaryUnreadCard
            failures={summaryFailures}
            busy={busy}
            headingRef={headingRef}
            onReadAgain={() => {
              void busyWhile(() => readSummary(draft.organisationName.trim()));
            }}
          />
        );
      case FoundingStep.Ready:
        return summary === undefined ? null : (
          <ReadyStep
            summary={summary}
            storage={storage}
            placeName={place?.name ?? ''}
            founderName={draft.fullName.trim()}
            headingRef={headingRef}
            onCopyCode={copyCode}
            onGoHome={onDone}
          />
        );
    }
  })();

  return (
    <FoundingLayout stage={stageOf(step)}>
      <div ref={mainRef} className="founding__slot">
        {card}
      </div>
    </FoundingLayout>
  );
}
