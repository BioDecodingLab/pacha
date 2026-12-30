/**
 * The screen that replaces the organisation's client: the coordinator picks her storage, creates
 * the new client or secret with the guide, pastes what the console gives, and reads the new join
 * code to send to a member whose computer was refused (UC-46 V3).
 *
 * The screen keeps the flow and the coordinator's input; `ReplaceClientCard.tsx` draws it. Every
 * act reaches the core through the client of the local API, one address per operation of the
 * catalog (S1 of D-1061). The command leaves only after the check found no problem in the same
 * storage and client (P3 of replace_storage_client), and it never leaves twice.
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import {
  CallOutcome,
  type OperationAnswer,
  type OperationInput,
  type OperationPath,
} from '../../api/local-api.ts';
import { BriefNoticeProvider, useBriefNotices } from '../../components/BriefNotices.tsx';
import type { FoundingFailure } from './CardFrame.tsx';
import { copyJoinCode } from './ClientParts.tsx';
import {
  type AccountKind,
  type AudienceOption,
  type ClientAudience,
  type ClientGuideStep,
  type ClientProblem,
  needsAudience,
  publishedConfirmed,
  secretParts,
  type StorageClient,
  type StorageKind,
} from './founding.ts';
import { FoundingLayout } from './FoundingLayout.tsx';
import {
  type GuideChoice,
  guideChoiceOf,
  localDayOf,
  missingFacts,
  type ReplaceDraft,
  ReplaceFact,
  renewalDay,
} from './replace-client.ts';
import { NoPersonCard, ReplaceClientCard, type SignedClient } from './ReplaceClientCard.tsx';
import { FOUNDING_TEXTS } from './texts.ts';

/** What the screen reports to the window and takes from it. */
export interface ReplaceClientProps {
  /** Opens the application's start screen when the coordinator leaves. */
  readonly onLeave: () => void;
  /** The clock; a test fixes the day that the line on the new expiry counts from. */
  readonly now?: (() => Date) | undefined;
}

/**
 * Draws the screen that replaces the client, with its own brief notices.
 *
 * @param props - What the window does when she leaves, and the clock.
 * @returns The brand panel and the card, or the card that says nobody is known.
 */
export function ReplaceClient({ onLeave, now }: ReplaceClientProps): ReactNode {
  return (
    <BriefNoticeProvider>
      <ReplaceScreen onLeave={onLeave} now={now ?? (() => new Date())} />
    </BriefNoticeProvider>
  );
}

function ReplaceScreen({
  onLeave,
  now,
}: {
  readonly onLeave: () => void;
  readonly now: () => Date;
}): ReactNode {
  const person = useCurrentPerson();
  return (
    <FoundingLayout>
      <div className="founding__slot">
        {person === undefined ? (
          <NoPersonCard onBack={onLeave} />
        ) : (
          <ReplaceFlow person={person} onLeave={onLeave} now={now} />
        )}
      </div>
    </FoundingLayout>
  );
}

// A call that did not go through, which the flow already worded as a failure.
const FAILED = Symbol('failed');

// The guide that a choice reads. The answer of an earlier choice reaches the card only while
// its key is still the current one, so a late answer never shows another storage's pages.
interface ReadGuide {
  readonly key: string;
  readonly steps: readonly ClientGuideStep[];
}

// The key of the pair that reads the audiences: empty for an account that has none to choose.
function audienceKey(storage: StorageKind | undefined, kind: AccountKind | undefined): string {
  return storage !== undefined && kind !== undefined && needsAudience(storage, kind)
    ? `${storage}|${kind}`
    : '';
}

function keyOf(choice: GuideChoice): string {
  return `${choice.storage}|${choice.account_kind}|${choice.audience ?? ''}`;
}

function ReplaceFlow({
  person,
  onLeave,
  now,
}: {
  readonly person: PersonId;
  readonly onLeave: () => void;
  readonly now: () => Date;
}): ReactNode {
  const api = useLocalApi();
  const notices = useBriefNotices();
  const [storage, setStorage] = useState<StorageKind>();
  const [accountKind, setAccountKind] = useState<AccountKind>();
  const [audiences, setAudiences] = useState<readonly AudienceOption[]>([]);
  const [audience, setAudience] = useState<ClientAudience>();
  const [guide, setGuide] = useState<ReadGuide>();
  const [publishConfirmed, setPublishConfirmed] = useState(false);
  const [clientId, setClientId] = useState('');
  const [secret, setSecret] = useState('');
  const [secretExpiry, setSecretExpiry] = useState('');
  const [missing, setMissing] = useState<readonly ReplaceFact[]>([]);
  const [problems, setProblems] = useState<readonly ClientProblem[]>([]);
  const [pageToOpen, setPageToOpen] = useState<string | null>(null);
  const [signed, setSigned] = useState<SignedClient>();
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<FoundingFailure>();
  const [renewal, setRenewal] = useState<string>();

  const headingRef = useRef<HTMLHeadingElement>(null);
  const signedRef = useRef<HTMLDivElement>(null);
  const mainRef = useRef<HTMLDivElement>(null);
  // The key of the choice whose guide the card waits for, so an answer for a choice that she
  // changed since reaches neither the card nor its failure banner.
  const waitedKey = useRef('');
  // The storage and kind of account for which the audiences were last read.
  const audiencesFor = useRef('');

  const draft: ReplaceDraft = {
    storage,
    accountKind,
    audience,
    publishConfirmed,
    clientId,
    secret,
  };
  const choice = guideChoiceOf(draft);
  const steps = choice !== undefined && guide?.key === keyOf(choice) ? guide.steps : undefined;
  const workspace =
    storage !== undefined && accountKind !== undefined && needsAudience(storage, accountKind);

  // The reminder tells her the day her current secret expires (UC-51 main.2). Without it the
  // notice keeps its second sentence, so a failed read asks nothing of her.
  useEffect(() => {
    let current = true;
    void api.call('/desktop_shell/get_pending_work', { member: person }).then((result) => {
      if (current && result.outcome === CallOutcome.Done) {
        setRenewal(renewalDay(result.answer));
      }
    });
    return () => {
      current = false;
    };
  }, [api, person]);

  // After the replacement the block takes the focus, so a keyboard or screen-reader user lands
  // on what PACHA signed instead of on a button that is gone (WCAG 2.2 criterion 2.4.3).
  useEffect(() => {
    if (signed !== undefined) {
      signedRef.current?.focus();
    }
  }, [signed]);
  // A form that says what is missing sends the focus to the first missing field.
  useEffect(() => {
    if (missing.length > 0) {
      mainRef.current
        ?.querySelector<HTMLElement>(
          'input[aria-invalid="true"], [role="radiogroup"][aria-invalid="true"] [role="radio"]',
        )
        ?.focus();
    }
  }, [missing]);

  // Calls one operation and words every way it can fail, so each act below reads only the
  // answer of a call that went through. A call that is no longer wanted fails silently.
  async function attempt<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
    wanted: () => boolean = () => true,
  ): Promise<OperationAnswer<P> | typeof FAILED> {
    const result = await api.call(path, input);
    if (result.outcome === CallOutcome.Done) {
      return result.answer;
    }
    if (wanted()) {
      setFailure(failureOf(result));
    }
    return FAILED;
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

  const readGuide = async (wanted: GuideChoice): Promise<void> => {
    const key = keyOf(wanted);
    waitedKey.current = key;
    const answer = await attempt(
      '/synchronisation/list_client_guide_steps',
      wanted,
      () => waitedKey.current === key,
    );
    // The card keeps one guide, so a late answer for a choice she left must not replace it.
    if (answer !== FAILED && waitedKey.current === key) {
      setGuide({ key, steps: answer });
    }
  };

  // Only a Google Workspace account reads the clients (P1 of list_client_audiences), and the
  // core lists them from one fixed table (D-772), so a late answer shows the same list.
  const readAudiences = async (
    nextStorage: StorageKind | undefined,
    nextKind: AccountKind | undefined,
  ): Promise<void> => {
    audiencesFor.current = audienceKey(nextStorage, nextKind);
    if (nextStorage === undefined || nextKind === undefined || audiencesFor.current === '') {
      setAudiences([]);
      return;
    }
    const options = await attempt('/synchronisation/list_client_audiences', {
      storage: nextStorage,
      account_kind: nextKind,
    });
    if (options !== FAILED) {
      setAudiences(options);
    }
  };

  const unmark = (...facts: readonly ReplaceFact[]): void => {
    setMissing((marked) => marked.filter((fact) => !facts.includes(fact)));
  };

  // A check passes for one client, so any change to the client, its storage or its kind of
  // account drops the problems of the last check and asks for a new one before the command.
  const forgetCheck = (): void => {
    setProblems([]);
    setPageToOpen(null);
  };

  const choose = (next: {
    readonly storage: StorageKind | undefined;
    readonly accountKind: AccountKind | undefined;
    readonly audience: ClientAudience | undefined;
  }): void => {
    // A secret belongs to one storage, so a new storage empties it, its day and its mark, and
    // a secret of Azure never travels to Google.
    if (next.storage !== storage) {
      setSecret('');
      setSecretExpiry('');
      unmark(ReplaceFact.ClientSecret);
    }
    setStorage(next.storage);
    setAccountKind(next.accountKind);
    setAudience(next.audience);
    // The confirmation concerns the client of the earlier choice, which the guide creates anew.
    setPublishConfirmed(false);
    forgetCheck();
    setFailure(undefined);
    unmark(
      ReplaceFact.Storage,
      ReplaceFact.AccountKind,
      ReplaceFact.Audience,
      ReplaceFact.Publishing,
    );
    if (audiencesFor.current !== audienceKey(next.storage, next.accountKind)) {
      void readAudiences(next.storage, next.accountKind);
    }
    const wanted = guideChoiceOf(next);
    waitedKey.current = wanted === undefined ? '' : keyOf(wanted);
    if (wanted !== undefined) {
      void readGuide(wanted);
    }
  };

  const editClient =
    <T,>(set: (value: T) => void, ...facts: readonly ReplaceFact[]) =>
    (value: T): void => {
      set(value);
      forgetCheck();
      unmark(...facts);
    };

  const readCode = async (): Promise<void> => {
    // Once replace_storage_client answered, the client record exists. A failed read of the code
    // therefore never says that nothing was recorded, and it never sends the command again.
    const result = await api.call('/synchronisation/get_join_code', { coordinator: person });
    const code =
      result.outcome === CallOutcome.Done && result.answer !== '' ? result.answer : undefined;
    setSigned({ code });
  };

  const replace = (): void => {
    const lacking = missingFacts(draft, steps);
    setMissing(lacking);
    // She cannot choose from a list that failed to arrive, nor confirm a publishing that she
    // cannot see, so the card reads again what it lacks and sends nothing.
    if (workspace && audiences.length === 0) {
      void readAudiences(storage, accountKind);
    }
    if (choice !== undefined && steps === undefined) {
      void readGuide(choice);
    }
    if (lacking.length > 0 || choice === undefined || steps === undefined) {
      return;
    }
    const client: StorageClient = {
      client_id: clientId.trim(),
      ...secretParts(choice.storage, secret, secretExpiry),
      audience: choice.audience,
      published_confirmed: publishedConfirmed(steps, publishConfirmed),
    };
    void busyWhile(async () => {
      const check = await attempt('/synchronisation/get_client_check', {
        storage: choice.storage,
        client,
      });
      if (check === FAILED) {
        return;
      }
      if (check.problems.length > 0) {
        // Nothing is recorded before the check passes (UC-46 E11).
        setProblems(check.problems);
        setPageToOpen(check.page_to_open);
        return;
      }
      const replaced = await attempt('/synchronisation/replace_storage_client', {
        coordinator: person,
        client,
      });
      if (replaced === FAILED) {
        return;
      }
      // The form stays locked, and the button busy, until the read of the code ends.
      await readCode();
    });
  };

  return (
    <div ref={mainRef} className="replace">
      <ReplaceClientCard
        renewalDay={renewal}
        storage={storage}
        accountKind={accountKind}
        audiences={workspace ? audiences : null}
        audience={audience}
        steps={steps}
        publishConfirmed={publishConfirmed}
        clientId={clientId}
        secret={secret}
        secretExpiry={secretExpiry}
        today={localDayOf(now())}
        missing={missing}
        problems={problems}
        pageToOpen={pageToOpen}
        signed={signed}
        busy={busy}
        failure={failure}
        headingRef={headingRef}
        signedRef={signedRef}
        onStorageChange={(next) => {
          choose({ storage: next, accountKind, audience });
        }}
        onAccountKindChange={(next) => {
          choose({ storage, accountKind: next, audience });
        }}
        onAudienceChange={(next) => {
          choose({ storage, accountKind, audience: next });
        }}
        onPublishConfirmedChange={editClient(setPublishConfirmed, ReplaceFact.Publishing)}
        onClientIdChange={editClient(setClientId, ReplaceFact.ClientId)}
        onSecretChange={editClient(setSecret, ReplaceFact.ClientSecret)}
        onSecretExpiryChange={editClient(setSecretExpiry)}
        onBack={onLeave}
        onReplace={replace}
        onCopyCode={() => {
          if (signed?.code !== undefined) {
            copyJoinCode(signed.code, notices);
          }
        }}
        onReadCodeAgain={() => {
          void busyWhile(readCode);
        }}
      />
    </div>
  );
}

// Words the way a call failed. A cloud store that does not answer is the boundary failure B1 of
// replace_storage_client, and the local API answers it with 503 and the reason
// `CloudStoreUnavailable`; no operation here records anything before it answers.
function failureOf(result: {
  readonly outcome: string;
  readonly refusal?: { readonly status: number; readonly body: unknown };
}): FoundingFailure {
  if (result.outcome === CallOutcome.Refused && result.refusal !== undefined) {
    const exception = (result.refusal.body as { readonly exception?: unknown } | null)?.exception;
    if (result.refusal.status === 503 && exception === 'CloudStoreUnavailable') {
      return { kind: 'unreachable' };
    }
    return { kind: 'message', text: FOUNDING_TEXTS.failure.refused };
  }
  return { kind: 'message', text: FOUNDING_TEXTS.failure.noCore };
}
