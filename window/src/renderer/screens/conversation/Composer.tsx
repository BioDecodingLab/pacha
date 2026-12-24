/**
 * The box where she writes a message on a field of the sequence (UC-45 main.3, V1 to V6, V9).
 *
 * Nothing is saved before she sends, so discarding records nothing (V4), and a refused message
 * stays in the box for her to correct (E3, E6).
 */

import { type ReactNode, type SyntheticEvent, useId, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { CONTRACT_REFUSAL, loadedOf, OUTSIDE_ROLE, UNKNOWN_IDENTIFIER } from './calls.ts';
import { CiteDialog } from './dialogs.tsx';
import { BARRIERS, spanishList, TEXTS } from './texts.ts';
import { inSentence, type NamedMedium, referenceName, type Schemas } from './view.ts';

/** A field that a message may concern. */
export interface FieldChoice {
  readonly field: string;
  readonly name: string;
}

/** The message that a reply answers, with the field that the reply takes. */
export interface Replied {
  readonly message: string;
  readonly author: string;
  readonly field: string;
}

/** What the box takes. */
export interface ComposerProps {
  readonly author: PersonId;
  /** Whether she may name a person, which needs the list of people that coordinators read. */
  readonly mayName: boolean;
  readonly sequence: string;
  readonly fields: readonly FieldChoice[];
  readonly media: readonly NamedMedium[];
  /** The field of the conversation's last message, which a new message starts with. */
  readonly suggestedField: string | undefined;
  readonly replied: Replied | undefined;
  readonly onCancelReply: () => void;
  /** Called once a message is saved. */
  readonly onSaved: () => void;
}

interface Outcome {
  readonly kind: 'saved' | 'refused';
  readonly text: string;
}

/**
 * Draws the box of the message.
 *
 * @param props - The author, the sequence, its fields and media and the message replied to.
 * @returns The ready replies, the form and the outcome of the last send.
 */
export function Composer({
  author,
  mayName,
  sequence,
  fields,
  media,
  suggestedField,
  replied,
  onCancelReply,
  onSaved,
}: ComposerProps): ReactNode {
  const api = useLocalApi();
  const textId = useId();
  const [text, setText] = useState('');
  const [chosenField, setChosenField] = useState<string>();
  const [addressee, setAddressee] = useState('');
  const [reference, setReference] = useState<Schemas['MediaReference']>();
  const [citing, setCiting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>();
  // A reply takes the field of the message that it answers (main.3).
  const field = replied?.field ?? chosenField ?? suggestedField;

  const ready = useLoaded(
    async () =>
      loadedOf(await api.call('/annotation/list_ready_replies', { author }), (list) => list),
    author,
  );
  const people = useLoaded(
    async () => {
      if (!mayName) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/synchronisation/get_people_listing', {
        coordinator: author,
        role: null,
        status: 'Active',
      });
      return loadedOf(result, (listing) => listing.people.filter((each) => each.person !== author));
    },
    `${author}/${String(mayName)}`,
  );
  const readers = useLoaded(
    async () => {
      if (addressee === '' || field === undefined) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/annotation/list_people_who_may_read', {
        author,
        sequence,
        field,
      });
      return loadedOf(result, (names) => names);
    },
    `${addressee}/${field ?? ''}`,
  );

  const fieldName = inSentence(fields.find((each) => each.field === field)?.name ?? '');
  const named = people.kind === 'ready' ? people.value : [];

  const refusal = async (
    result: OperationResult<'/annotation/write_message'>,
    chosen: string,
  ): Promise<string> => {
    if (result.outcome !== CallOutcome.Refused) {
      return TEXTS.notSaved;
    }
    if (result.refusal.status === OUTSIDE_ROLE) {
      return TEXTS.outsideRole;
    }
    // The list holds every field of the organisation, and the sequence may lack the chosen one.
    if (result.refusal.status === UNKNOWN_IDENTIFIER) {
      return TEXTS.noSuchField;
    }
    if (result.refusal.status !== CONTRACT_REFUSAL) {
      return TEXTS.notSaved;
    }
    if (result.refusal.body.exception === 'MessageCarriesPrivateData') {
      return TEXTS.privateData;
    }
    const barrier = await api.call('/annotation/get_reading_barrier', {
      author,
      person: addressee,
      sequence,
      field: chosen,
    });
    if (barrier.outcome !== CallOutcome.Done) {
      return TEXTS.cannotReadUnknown;
    }
    const { person, reason } = barrier.answer;
    const why = TEXTS.cannotRead(person, BARRIERS[reason]);
    return reason === 'SpecialistNotEscalatedOrNamed' ? `${why} ${TEXTS.askToEscalate}` : why;
  };

  const confirmed = async (chosen: string): Promise<string> => {
    const [last, notice] = await Promise.all([
      api.call('/annotation/get_last_message', { author, sequence }),
      addressee === ''
        ? undefined
        : api.call('/annotation/get_addressee_notice', {
            author,
            sequence,
            field: chosen,
            person: addressee,
          }),
    ]);
    const parts: string[] = [];
    if (last.outcome === CallOutcome.Done) {
      parts.push(TEXTS.saved(last.answer.author));
      if (last.answer.waiting_to_be_sent) {
        parts.push(TEXTS.savedWaiting);
      }
    }
    if (notice?.outcome === CallOutcome.Done && notice.answer?.reads_after_answering === true) {
      parts.push(TEXTS.readsLater(notice.answer.person, fieldName));
    }
    return parts.join(' ');
  };

  const send = async (event: SyntheticEvent): Promise<void> => {
    event.preventDefault();
    if (text.trim() === '') {
      return;
    }
    if (field === undefined) {
      setOutcome({ kind: 'refused', text: TEXTS.needsField });
      return;
    }
    setBusy(true);
    setOutcome(undefined);
    const result = await api.call('/annotation/write_message', {
      author,
      draft: {
        sequence,
        field,
        text: text.trim(),
        addressed_to: addressee === '' ? null : addressee,
        reply_to: replied?.message ?? null,
        reference: reference ?? null,
      },
    });
    if (result.outcome !== CallOutcome.Done) {
      setOutcome({ kind: 'refused', text: await refusal(result, field) });
      setBusy(false);
      return;
    }
    setOutcome({ kind: 'saved', text: await confirmed(field) });
    discard();
    setBusy(false);
    onSaved();
  };

  function discard(): void {
    setText('');
    setReference(undefined);
    setAddressee('');
    onCancelReply();
  }

  return (
    <div className="conversation-composer">
      <div className="conversation-composer__ready" role="group" aria-label={TEXTS.readyReplies}>
        {(ready.kind === 'ready' ? ready.value : []).map((each) => (
          <button
            key={each.text}
            type="button"
            className="conversation-chip"
            onClick={() => {
              setText(each.text);
              document.getElementById(textId)?.focus();
            }}
          >
            <Glyph name="chat" />
            {each.text}
          </button>
        ))}
        {media.length === 0 ? null : (
          <button
            type="button"
            className="conversation-chip conversation-composer__cite"
            onClick={() => {
              setCiting(true);
            }}
          >
            <Glyph name="image" />
            {TEXTS.cite}
          </button>
        )}
      </div>
      {/* The screen checks the field itself, so the browser's own bubble never stands in. */}
      <form
        noValidate
        className="conversation-composer__form"
        onSubmit={(event) => {
          void send(event);
        }}
      >
        {replied === undefined ? null : (
          <p className="conversation-composer__context">
            {TEXTS.replyTo(replied.author)}
            <Button variant={ButtonVariant.Text} onClick={onCancelReply}>
              {TEXTS.cancelReply}
            </Button>
          </p>
        )}
        <div className="conversation-composer__row">
          <label className="conversation-hidden" htmlFor={textId}>
            {TEXTS.messageLabel}
          </label>
          <textarea
            id={textId}
            className="conversation-composer__text"
            rows={1}
            placeholder={TEXTS.messagePlaceholder}
            value={text}
            // The box empties when the message is saved, so words typed meanwhile would be lost.
            readOnly={busy}
            onChange={(event) => {
              setText(event.target.value);
              setOutcome(undefined);
            }}
          />
          <SelectField
            label={TEXTS.fieldLabel}
            labelHidden
            placeholder={TEXTS.fieldPlaceholder}
            options={fields.map((each) => ({
              value: each.field,
              label: TEXTS.fieldTag(inSentence(each.name)),
            }))}
            value={field}
            // Radix reports an empty value while its options arrive, which is no choice.
            onValueChange={(value) => {
              if (value !== '') {
                setChosenField(value);
                setOutcome(undefined);
              }
            }}
            disabled={replied !== undefined}
          />
          {named.length === 0 ? null : (
            <SelectField
              label={TEXTS.addresseeLabel}
              labelHidden
              options={[
                { value: 'nobody', label: TEXTS.nobody },
                ...named.map((each) => ({ value: each.person, label: each.full_name })),
              ]}
              value={addressee === '' ? 'nobody' : addressee}
              onValueChange={(value) => {
                setAddressee(value === 'nobody' ? '' : value);
                setOutcome(undefined);
              }}
            />
          )}
          <span className="conversation-composer__end">
            {text === '' && reference === undefined ? null : (
              <Button
                variant={ButtonVariant.Text}
                onClick={() => {
                  discard();
                  setOutcome(undefined);
                }}
              >
                {TEXTS.discard}
              </Button>
            )}
            <Button
              variant={ButtonVariant.Primary}
              type="submit"
              busy={busy}
              icon={<Glyph name="arrow-right" />}
            >
              {TEXTS.send}
            </Button>
          </span>
        </div>
        {reference === undefined ? null : (
          <p className="conversation-composer__context">
            {TEXTS.citing(referenceName(reference, media))}
            <Button
              variant={ButtonVariant.Text}
              onClick={() => {
                setReference(undefined);
              }}
            >
              {TEXTS.removeCitation}
            </Button>
          </p>
        )}
        {readers.kind === 'ready' && readers.value.length > 0 ? (
          <p className="conversation-note">{TEXTS.readers(spanishList(readers.value))}</p>
        ) : null}
      </form>
      {/* The region stays in the page while empty, so a screen reader hears what appears in it. */}
      <p
        className={outcome?.kind === 'refused' ? 'conversation-error' : 'conversation-note'}
        role="status"
      >
        {outcome?.text ?? ''}
      </p>
      {citing ? (
        <CiteDialog
          member={author}
          sequence={sequence}
          media={media}
          onClose={() => {
            setCiting(false);
          }}
          onCite={(cited) => {
            setReference(cited);
            setCiting(false);
          }}
        />
      ) : null}
    </div>
  );
}
