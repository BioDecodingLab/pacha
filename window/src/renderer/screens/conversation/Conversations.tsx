/**
 * The screen «Conversaciones» (UC-45, frame 51:2216): the list of her doubts beside the
 * conversation of the sequence that the address names.
 *
 * An annotator opens a reply only after she accepts that opening it closes her answers, so the
 * screen records the opening before it reads the conversation (D-717).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Role, useSignedInPerson } from '../../api/sign-in.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { conversationHash, useAddressedSequence } from './address.ts';
import { loadedOf } from './calls.ts';
import { ConversationCard, type Reader } from './ConversationCard.tsx';
import { TEXTS } from './texts.ts';
import { inSentence, type Schemas } from './view.ts';
import './conversation.css';

// The roles that write in a conversation and read more than their own flagged field (D-275).
const WRITING_ROLES: readonly Role[] = ['expert', 'specialist', 'coordinator'];

/** The flagged fields of an annotator that are Final, with a reply or without one. */
interface Doubts {
  /** Whose lists these are, or undefined for a person who flags nothing. */
  readonly of: PersonId | undefined;
  /** The read that gave them, which names the address it was made for. */
  readonly read: string;
  readonly replied: readonly Schemas['FlaggedDoubt'][];
  readonly unreplied: readonly Schemas['FlaggedDoubt'][];
}

/** Her lists as the screen last read them, and as they stand for the address on view. */
interface DoubtReads {
  /** What the list card shows, which keeps its rows while they are read again. */
  readonly listed: Loaded<Doubts>;
  /** What opens or holds back a conversation: loading until read for this address. */
  readonly current: Loaded<Doubts>;
}

// Reads the lists again at each address, so a reply that arrived meanwhile is not opened unasked.
function useDoubts(
  annotator: PersonId | undefined,
  address: string | undefined,
  revision: number,
): DoubtReads {
  const api = useLocalApi();
  const read = `${annotator ?? ''}/${address ?? ''}/${String(revision)}`;
  const loaded = useLoaded<Doubts>(async () => {
    if (annotator === undefined) {
      return { kind: 'ready', value: { of: annotator, read, replied: [], unreplied: [] } };
    }
    const [answered, waiting] = await Promise.all([
      api.call('/annotation/list_answered_doubts', { annotator }),
      api.call('/annotation/list_unreplied_final_doubts', { annotator }),
    ]);
    const replied = loadedOf(answered, (list) => list);
    const unreplied = loadedOf(waiting, (list) => list);
    if (replied.kind !== 'ready') {
      return replied;
    }
    if (unreplied.kind !== 'ready') {
      return unreplied;
    }
    const value = { of: annotator, read, replied: replied.value, unreplied: unreplied.value };
    return { kind: 'ready', value };
  }, read);
  // While her lists load, the state still holds those read before: of nobody, or of another
  // address. Either could miss a reply and open it without the warning (D-717).
  const listed: Loaded<Doubts> =
    loaded.kind === 'ready' && loaded.value.of !== annotator ? { kind: 'loading' } : loaded;
  const current: Loaded<Doubts> =
    listed.kind === 'ready' && listed.value.read !== read ? { kind: 'loading' } : listed;
  return { listed, current };
}

/** What the screen takes besides the core, which a test or a story replaces. */
export interface ConversationsProps {
  /** The present, against which the messages are dated. */
  readonly now?: (() => Date) | undefined;
}

const present = (): Date => new Date();

/**
 * Draws the screen.
 *
 * @param props - The clock; the computer's by default.
 * @returns The list and the conversation, or what stands in their place.
 */
export function Conversations({ now = present }: ConversationsProps): ReactNode {
  const signedIn = useSignedInPerson();
  const sequence = useAddressedSequence();
  const annotator = signedIn?.roles.includes('annotator') === true ? signedIn.person : undefined;
  const [revision, setRevision] = useState(0);
  const doubts = useDoubts(annotator, sequence, revision);
  if (signedIn === undefined) {
    return (
      <EmptyState icon={<Glyph name="user" />} title={TEXTS.noPersonTitle} headingLevel={2}>
        {TEXTS.noPerson}
      </EmptyState>
    );
  }
  const expert = signedIn.roles.includes('expert');
  const coordinates = signedIn.roles.includes('coordinator');
  const reader: Reader = {
    person: signedIn.person,
    writes: signedIn.roles.some((role) => WRITING_ROLES.includes(role)),
    readsFields: expert || coordinates,
    coordinates,
    showsFields: expert && coordinates,
  };
  return (
    <div className="conversations">
      <DoubtList
        annotates={annotator !== undefined}
        doubts={doubts.listed}
        sequence={sequence}
        onRetry={() => {
          setRevision((n) => n + 1);
        }}
      />
      {sequence === undefined ? (
        <section className="conversation-card">
          <EmptyState icon={<Glyph name="info" />} title={TEXTS.chooseTitle} headingLevel={2}>
            {TEXTS.choose}
          </EmptyState>
        </section>
      ) : (
        <Gate
          key={sequence}
          reader={reader}
          sequence={sequence}
          doubts={doubts.current}
          now={now}
        />
      )}
    </div>
  );
}

// Which of an annotator's two cards is on view.
type Tab = 'replied' | 'unreplied';

function DoubtList({
  annotates,
  doubts,
  sequence,
  onRetry,
}: {
  readonly annotates: boolean;
  readonly doubts: Loaded<Doubts>;
  readonly sequence: string | undefined;
  readonly onRetry: () => void;
}): ReactNode {
  const [chosen, setChosen] = useState<Tab>();
  const value = doubts.kind === 'ready' ? doubts.value : { replied: [], unreplied: [] };
  // The tab of the sequence on view opens first, until she chooses one.
  const tab =
    chosen ??
    (value.unreplied.some((each) => each.sequence === sequence) ? 'unreplied' : 'replied');
  const rows = value[tab];
  return (
    <section className="conversation-card conversation-list" aria-label={TEXTS.title}>
      <CardHeader title={TEXTS.title} icon={<Glyph name="chat" />} iconTone="info" />
      {!annotates ? (
        <p className="conversation-note">{TEXTS.noList}</p>
      ) : doubts.kind === 'failed' ? (
        <>
          <p className="conversation-error" role="alert">
            {doubts.message}
          </p>
          <Button variant={ButtonVariant.Soft} onClick={onRetry}>
            {TEXTS.retry}
          </Button>
        </>
      ) : doubts.kind === 'loading' ? (
        // No count shows before the lists arrive, since a 0 could be false.
        <p className="conversation-note" role="status">
          {TEXTS.listLoading}
        </p>
      ) : (
        <>
          <SegmentedControl<Tab>
            label={TEXTS.listTabs}
            value={tab}
            onValueChange={setChosen}
            options={[
              { value: 'replied', label: TEXTS.repliedTab(value.replied.length) },
              { value: 'unreplied', label: TEXTS.unrepliedTab(value.unreplied.length) },
            ]}
          />
          {rows.length === 0 ? (
            <p className="conversation-note">
              {tab === 'replied' ? TEXTS.noReplied : TEXTS.noUnreplied}
            </p>
          ) : (
            <ul className="conversation-list__rows">
              {rows.map((each) => (
                <li key={`${each.sequence}/${each.field}`}>
                  <a
                    className="conversation-list__row"
                    href={conversationHash(each.sequence)}
                    aria-current={each.sequence === sequence ? 'page' : undefined}
                  >
                    {TEXTS.doubtRow(each.station_code, inSentence(each.field))}
                  </a>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

// Holds an annotator's reply back until she opens it, and shows E5 where nobody replied.
function Gate({
  reader,
  sequence,
  doubts,
  now,
}: {
  readonly reader: Reader;
  readonly sequence: string;
  readonly doubts: Loaded<Doubts>;
  readonly now: () => Date;
}): ReactNode {
  const api = useLocalApi();
  const [opened, setOpened] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const card = <ConversationCard reader={reader} sequence={sequence} now={now} />;
  // Without her lists the screen cannot tell an unopened reply, so it reads no conversation.
  if (doubts.kind !== 'ready') {
    return (
      <section className="conversation-card">
        <p className="conversation-note" role="status">
          {doubts.kind === 'loading' ? TEXTS.loading : doubts.message}
        </p>
      </section>
    );
  }
  const replied = doubts.value.replied.some((each) => each.sequence === sequence);
  // She may have flagged several fields of one sequence, and each that had no reply is named.
  const unreplied = doubts.value.unreplied
    .filter((each) => each.sequence === sequence)
    .map((each) => inSentence(each.field));
  if (replied && !opened) {
    const open = async (): Promise<void> => {
      setBusy(true);
      const result = await api.call('/annotation/open_reply', {
        annotator: reader.person,
        sequence,
      });
      setBusy(false);
      setFailed(result.outcome !== CallOutcome.Done);
      setOpened(result.outcome === CallOutcome.Done);
    };
    return (
      <section className="conversation-card">
        <EmptyState
          icon={<Glyph name="lock" />}
          title={TEXTS.openReplyTitle}
          headingLevel={2}
          action={
            <Button
              variant={ButtonVariant.Primary}
              busy={busy}
              icon={<Glyph name="eye" />}
              onClick={() => {
                void open();
              }}
            >
              {TEXTS.openReplyConfirm}
            </Button>
          }
        >
          {`${TEXTS.openReply} ${TEXTS.openReplyMore}`}
        </EmptyState>
        {failed ? (
          <p className="conversation-error" role="alert">
            {TEXTS.openFailed}
          </p>
        ) : null}
      </section>
    );
  }
  // A person who also writes may read the field in that role, so the core judges her.
  if (unreplied.length > 0 && !replied && !reader.writes) {
    return (
      <section className="conversation-card">
        <EmptyState
          icon={<Glyph name="info" />}
          title={TEXTS.unrepliedTitle(unreplied.length)}
          headingLevel={2}
        >
          {TEXTS.unreplied(unreplied)}
        </EmptyState>
      </section>
    );
  }
  return card;
}
