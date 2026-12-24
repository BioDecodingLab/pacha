/**
 * The conversation of one sequence: its heading, media and messages, and the acts on them
 * (UC-45).
 *
 * The core decides who reads which field, so the card draws only what `get_conversation` gives.
 */

import { type ReactNode, useMemo, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Avatar, AvatarTone } from '../../components/Avatar.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { CONTRACT_REFUSAL, loadedOf, OUTSIDE_ROLE } from './calls.ts';
import { Composer, type FieldChoice, type Replied } from './Composer.tsx';
import { EraseDialog, ShowDialog } from './dialogs.tsx';
import { SequenceMedia } from './SequenceMedia.tsx';
import { ROLE_NAMES, spanishList, TEXTS } from './texts.ts';
import {
  citedMedia,
  dayOf,
  inSentence,
  namedMedia,
  type NamedMedium,
  referenceName,
  type Schemas,
  whenWritten,
} from './view.ts';

/** What the person who reads the conversation may do there, by her roles. */
export interface Reader {
  readonly person: PersonId;
  /** She writes messages: an expert, a specialist or a coordinator (D-275). */
  readonly writes: boolean;
  /**
   * The core gives her the fields with their identifiers, so she can write: an expert or a
   * coordinator, and no specialist (UC-43).
   */
  readonly readsFields: boolean;
  /** She erases texts and names people (D-957). */
  readonly coordinates: boolean;
  /** She shows the messages of an open field: a coordinator who is also an expert (D-744). */
  readonly showsFields: boolean;
}

type Read =
  | { readonly kind: 'conversation'; readonly view: Schemas['ConversationView'] }
  | { readonly kind: 'not-readable' };

const TONES: Readonly<Record<Schemas['Role'], AvatarTone>> = {
  annotator: AvatarTone.Amber,
  expert: AvatarTone.Violet,
  specialist: AvatarTone.Leaf,
  coordinator: AvatarTone.Leaf,
  'ML practitioner': AvatarTone.Blue,
};

/** What the card takes. */
export interface ConversationCardProps {
  readonly reader: Reader;
  readonly sequence: string;
  readonly now: () => Date;
}

/**
 * Reads and draws the conversation of a sequence.
 *
 * @param props - The reader, the sequence and the clock that dates the messages.
 * @returns The card, its empty state or its refusal (E1).
 */
export function ConversationCard({ reader, sequence, now }: ConversationCardProps): ReactNode {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const member = reader.person;
  const conversation = useLoaded<Read>(
    async () => {
      const result = await api.call('/annotation/get_conversation', { member, sequence });
      if (
        result.outcome === CallOutcome.Refused &&
        (result.refusal.status === CONTRACT_REFUSAL || result.refusal.status === OUTSIDE_ROLE)
      ) {
        return { kind: 'ready', value: { kind: 'not-readable' } };
      }
      return loadedOf(result, (view): Read => ({ kind: 'conversation', view }));
    },
    `${member}/${sequence}/${String(revision)}`,
  );
  // The core lists the media to the roles that write, and refuses an annotator (D-190).
  const media = useLoaded<readonly NamedMedium[]>(
    async () => {
      if (!reader.writes) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/media/list_sequence_media', { member, sequence });
      return loadedOf(result, namedMedia);
    },
    `${member}/${sequence}/${String(revision)}`,
  );
  // The core refuses the list to an annotator and to a specialist, so the card never asks for them.
  const fields = useLoaded<readonly FieldChoice[]>(
    async () => {
      if (!reader.readsFields) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/annotation/list_observation_fields', { member });
      return loadedOf(result, (list) => list.filter((each) => !each.hidden));
    },
    `${member}/${String(revision)}`,
  );

  const station =
    conversation.kind === 'ready' && conversation.value.kind === 'conversation'
      ? conversation.value.view.sequence.station_code
      : undefined;
  const bar = useMemo(
    () => (station === undefined ? undefined : { crumbs: [{ label: station }] }),
    [station],
  );
  useScreenBar(bar);

  if (conversation.kind !== 'ready') {
    return (
      <ConversationWait
        loaded={conversation}
        onRetry={() => {
          setRevision((n) => n + 1);
        }}
      />
    );
  }
  if (conversation.value.kind === 'not-readable') {
    return (
      <section className="conversation-card">
        <EmptyState
          icon={<Glyph name="eye-slash" />}
          title={TEXTS.notReadableTitle}
          headingLevel={2}
        >
          {TEXTS.notReadable}
        </EmptyState>
      </section>
    );
  }
  return (
    <Conversation
      reader={reader}
      sequence={sequence}
      now={now}
      view={conversation.value.view}
      media={media}
      fields={fields}
      onChanged={() => {
        setRevision((n) => n + 1);
      }}
    />
  );
}

function ConversationWait({
  loaded,
  onRetry,
}: {
  readonly loaded: Loaded<unknown>;
  readonly onRetry: () => void;
}): ReactNode {
  return (
    <section className="conversation-card">
      {loaded.kind === 'failed' ? (
        <>
          <p className="conversation-error" role="alert">
            {loaded.message}
          </p>
          <Button variant={ButtonVariant.Soft} onClick={onRetry}>
            {TEXTS.retry}
          </Button>
        </>
      ) : (
        <p className="conversation-note" role="status">
          {TEXTS.loading}
        </p>
      )}
    </section>
  );
}

type Message = Schemas['MessageView'];

type Act =
  | { readonly kind: 'erase'; readonly message: Message & { message: string }; first: boolean }
  | { readonly kind: 'show'; readonly field: FieldChoice };

function Conversation({
  reader,
  sequence,
  now,
  view,
  media: mediaLoad,
  fields: fieldsLoad,
  onChanged,
}: {
  readonly reader: Reader;
  readonly sequence: string;
  readonly now: () => Date;
  readonly view: Schemas['ConversationView'];
  readonly media: Loaded<readonly NamedMedium[]>;
  readonly fields: Loaded<readonly FieldChoice[]>;
  readonly onChanged: () => void;
}): ReactNode {
  const api = useLocalApi();
  const listed = mediaLoad.kind === 'ready' ? mediaLoad.value : [];
  const media = reader.writes ? listed : citedMedia(view.messages);
  const fields = fieldsLoad.kind === 'ready' ? fieldsLoad.value : [];
  const [shownMedium, setShownMedium] = useState<Schemas['MediaReference']>();
  const [replied, setReplied] = useState<Replied>();
  const [act, setAct] = useState<Act>();
  const [failure, setFailure] = useState<string>();
  const { station_code: station, date, time, locality_name: locality } = view.sequence;
  const taken = `${dayOf(date)}, ${time.slice(0, 5)}`;
  // The fields that she reads: an annotator with several flagged fields reads each once Final.
  const fieldsOnView = [...new Set(view.messages.map((each) => inSentence(each.field ?? '')))];
  const fieldNamed = (name: string | null): string | undefined =>
    fields.find((each) => each.name === name)?.field;
  const held = view.hidden_message_counts.filter((each) => each.messages > 0);
  // The core names a hidden field by its identifier, and only the list of fields gives its name.
  const hidden = held.flatMap(({ field, messages }) => {
    const choice = fields.find((each) => each.field === field);
    return choice === undefined ? [] : [{ choice, messages }];
  });
  // A message that she reads locks her answer on its field, and a hidden one does not (UC-45
  // main.2).
  const locked = reader.writes && !reader.coordinates && view.messages.length > 0;
  const notes = [
    ...(locked ? [TEXTS.lockedNote] : []),
    ...(held.length > 0 ? [hiddenUntil(reader)(spanishList(hiddenCounts(held, hidden)))] : []),
  ];
  const citations = new Map<string, number>();
  for (const { reference } of view.messages) {
    if (reference !== null) {
      citations.set(reference.medium, (citations.get(reference.medium) ?? 0) + 1);
    }
  }

  const show = async (field: FieldChoice): Promise<void> => {
    setAct(undefined);
    const result = await api.call('/annotation/open_field_messages', {
      coordinator: reader.person,
      sequence,
      field: field.field,
    });
    if (result.outcome !== CallOutcome.Done) {
      setFailure(TEXTS.notShown);
      return;
    }
    setFailure(undefined);
    onChanged();
  };

  return (
    <section className="conversation-card">
      <CardHeader
        title={
          reader.writes
            ? `${station} · ${TEXTS.conversation}`
            : TEXTS.fieldTitle(station, fieldsOnView)
        }
        subtitle={[taken, locality ?? (reader.writes ? undefined : TEXTS.openedWithDoubt)]
          .filter((part) => part !== undefined)
          .join(' · ')}
        icon={<Glyph name="flag" />}
        iconTone="warning"
        {...(reader.writes ? {} : { note: TEXTS.readOnly(fieldsOnView) })}
      />
      {mediaLoad.kind !== 'ready' ? (
        <p className="conversation-note" role="status">
          {mediaLoad.kind === 'failed' ? TEXTS.mediaUnread : TEXTS.opening}
        </p>
      ) : reader.writes || media.length > 0 ? (
        <SequenceMedia
          member={reader.person}
          media={media}
          view={shownMedium}
          onView={setShownMedium}
          citations={citations}
        />
      ) : null}
      {view.messages.length === 0 ? (
        // A hidden message is written too, and the note below counts it (UC-45 V8.1).
        held.length > 0 ? null : (
          <p className="conversation-note">{TEXTS.noMessages}</p>
        )
      ) : (
        <ol className="conversation-messages" aria-label={TEXTS.messages}>
          {view.messages.map((message, index) => {
            const id = message.message;
            // A reply takes the field of the message it answers, so none is offered without it.
            const answered = fieldNamed(message.field);
            return (
              <MessageLine
                key={id ?? `${message.written_at}/${message.author}`}
                message={message}
                when={whenWritten(message.written_at, now())}
                media={media}
                onOpen={setShownMedium}
                coordinator={reader.coordinates ? reader.person : undefined}
                onReply={
                  id !== null && answered !== undefined
                    ? () => {
                        setReplied({ message: id, author: message.author, field: answered });
                      }
                    : undefined
                }
                onErase={
                  reader.coordinates && id !== null && !message.text_erased
                    ? () => {
                        setAct({
                          kind: 'erase',
                          message: { ...message, message: id },
                          first: index === 0,
                        });
                      }
                    : undefined
                }
              />
            );
          })}
        </ol>
      )}
      {notes.length === 0 || fieldsLoad.kind === 'loading' ? null : (
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
          {notes.join(' ')}
        </Notice>
      )}
      {reader.showsFields && hidden.length > 0 ? (
        <div className="conversation-row">
          {hidden.map(({ choice, messages }) => (
            <Button
              key={choice.field}
              variant={ButtonVariant.Soft}
              icon={<Glyph name="eye" />}
              onClick={() => {
                setAct({ kind: 'show', field: choice });
              }}
            >
              {TEXTS.showHidden(inSentence(choice.name), messages)}
            </Button>
          ))}
        </div>
      ) : null}
      {fieldsLoad.kind === 'failed' ? (
        <p className="conversation-error" role="alert">
          {TEXTS.fieldsUnread}
        </p>
      ) : null}
      {failure === undefined ? null : (
        <p className="conversation-error" role="alert">
          {failure}
        </p>
      )}
      {reader.writes && !reader.readsFields ? (
        <p className="conversation-note">{TEXTS.cannotWriteYet}</p>
      ) : null}
      {reader.readsFields ? (
        <Composer
          author={reader.person}
          mayName={reader.coordinates}
          sequence={sequence}
          fields={fields}
          media={media}
          suggestedField={fieldNamed(view.messages.at(-1)?.field ?? null)}
          replied={replied}
          onCancelReply={() => {
            setReplied(undefined);
          }}
          onSaved={onChanged}
        />
      ) : null}
      {act?.kind === 'erase' ? (
        <EraseDialog
          coordinator={reader.person}
          message={act.message}
          first={act.first}
          onClose={() => {
            setAct(undefined);
          }}
          onErased={() => {
            setAct(undefined);
            onChanged();
          }}
        />
      ) : null}
      {act?.kind === 'show' ? (
        <ShowDialog
          field={act.field.name}
          onClose={() => {
            setAct(undefined);
          }}
          onShow={() => {
            void show(act.field);
          }}
        />
      ) : null}
    </section>
  );
}

// When the hidden messages will show, which the core's rule for her roles decides (D-1018).
function hiddenUntil(reader: Reader): (fields: string) => string {
  if (reader.showsFields) {
    return TEXTS.hiddenUntilShown;
  }
  return reader.coordinates ? TEXTS.hiddenUntilSequence : TEXTS.hiddenUntilAnswered;
}

// Each hidden field with its count, or one count of them all where a field has no name.
function hiddenCounts(
  held: readonly Schemas['HiddenMessageCount'][],
  named: readonly { readonly choice: FieldChoice; readonly messages: number }[],
): readonly string[] {
  if (named.length === held.length) {
    return named.map(({ choice, messages }) =>
      TEXTS.hiddenCount(inSentence(choice.name), messages),
    );
  }
  const total = held.reduce((sum, each) => sum + each.messages, 0);
  return [TEXTS.hiddenCount(TEXTS.otherFields, total)];
}

function MessageLine({
  message,
  when,
  media,
  coordinator,
  onOpen,
  onReply,
  onErase,
}: {
  readonly message: Message;
  readonly when: string;
  readonly media: readonly NamedMedium[];
  /** Set for a coordinator, who sees which backups still hold an erased text. */
  readonly coordinator: PersonId | undefined;
  readonly onOpen: (reference: Schemas['MediaReference']) => void;
  readonly onReply: (() => void) | undefined;
  readonly onErase: (() => void) | undefined;
}): ReactNode {
  const { author, author_role: role, field, reference, text } = message;
  const name = inSentence(field ?? '');
  return (
    <li className="conversation-message">
      <Avatar name={author} tone={TONES[role ?? 'annotator']} decorative />
      <div className="conversation-message__body">
        <p className="conversation-message__head">
          <strong>{author}</strong>
          <span className="conversation-message__meta">
            {role === null ? when : `${ROLE_NAMES[role]} · ${when}`}
          </span>
          {field === null ? null : (
            <Badge tone={role === 'annotator' ? BadgeTone.Warning : BadgeTone.Neutral}>
              {role === 'annotator' ? TEXTS.doubtTag(name) : TEXTS.fieldTag(name)}
            </Badge>
          )}
          {reference === null ? null : (
            <button
              type="button"
              className="conversation-chip"
              onClick={() => {
                onOpen(reference);
              }}
            >
              {referenceName(reference, media)}
            </button>
          )}
          {message.addressed_to_me ? <Badge tone={BadgeTone.Info}>{TEXTS.forYou}</Badge> : null}
          {message.waiting_to_be_sent ? (
            <Badge tone={BadgeTone.Warning}>{TEXTS.waiting}</Badge>
          ) : null}
          {onReply === undefined && onErase === undefined ? null : (
            <span className="conversation-message__acts">
              {onReply === undefined ? null : (
                <Button
                  variant={ButtonVariant.Text}
                  aria-label={TEXTS.replyLabel(author, when)}
                  onClick={onReply}
                >
                  {TEXTS.reply}
                </Button>
              )}
              {onErase === undefined ? null : (
                <Button
                  variant={ButtonVariant.Text}
                  aria-label={TEXTS.eraseLabel(author, when)}
                  onClick={onErase}
                >
                  {TEXTS.erase}
                </Button>
              )}
            </span>
          )}
        </p>
        <p className={`conversation-message__text${message.text_erased ? ' is-erased' : ''}`}>
          {message.text_erased ? TEXTS.erased : text}
        </p>
        {message.text_erased && coordinator !== undefined && message.message !== null ? (
          <Backups coordinator={coordinator} message={message.message} />
        ) : null}
      </div>
    </li>
  );
}

// The backups drop an erased text at their next run, and until then PACHA lists them (V7, D-958).
function Backups({
  coordinator,
  message,
}: {
  readonly coordinator: PersonId;
  readonly message: string;
}): ReactNode {
  const api = useLocalApi();
  const backups = useLoaded(async () => {
    const result = await api.call('/media/list_backups_not_cleaned', { coordinator, message });
    return loadedOf(result, (names) => names);
  }, message);
  return backups.kind === 'ready' && backups.value.length > 0 ? (
    <p className="conversation-note">{TEXTS.backups(spanishList(backups.value))}</p>
  ) : null;
}
