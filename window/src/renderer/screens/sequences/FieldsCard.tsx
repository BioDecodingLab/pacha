/**
 * The fields of one sequence with their answers (UC-52 step 4). Answers that the core hides, and
 * a Final field's answers for an expert, appear only after a warning, since showing them changes
 * what she may review (D-744, D-782, D-1018).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Avatar, AvatarTone } from '../../components/Avatar.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ConfirmDialog, DialogTone } from '../../components/ConfirmDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { ROLE_NAMES } from '../conversation/texts.ts';
import type { Names } from './calls.ts';
import { FIELDS, STATES, UNNAMED } from './texts.ts';
import {
  dayOf,
  notCountedWords,
  openingAct,
  peopleWords,
  reasonInSentence,
  type Schemas,
} from './view.ts';

const STATE_TONES: Readonly<Record<Schemas['FieldState'], BadgeTone>> = {
  Unannotated: BadgeTone.Neutral,
  Open: BadgeTone.Info,
  Final: BadgeTone.Success,
};

/** Who reads, and what her roles and batches let her see at once. */
export interface Reader {
  readonly person: PersonId;
  readonly isExpert: boolean;
  /** Whether the sequence may still be hers to answer in a batch she holds. */
  readonly holdsNow: boolean;
}

/** Writes a person's name with her role. */
export function nameWithRole(names: Names, person: string): string {
  const found = names.people.get(person);
  if (found === undefined) {
    return UNNAMED.person;
  }
  return `${found.full_name} (${found.roles.map((role) => ROLE_NAMES[role]).join(', ')})`;
}

function Answer({
  line,
  names,
}: {
  readonly line: Schemas['AnswerLine'];
  readonly names: Names;
}): ReactNode {
  return (
    <li className="seq-answer">
      <Avatar
        name={names.people.get(line.author)?.full_name ?? UNNAMED.person}
        tone={AvatarTone.Violet}
        size={22}
        decorative
      />
      <span className="seq-answer__who">{nameWithRole(names, line.author)}</span>
      <span className="seq-answer__value">{line.value}</span>
      <span className="seq-answer__when">{dayOf(line.arrived_at)}</span>
      {line.counted ? null : (
        <span className="seq-note">{notCountedWords(line.not_counted_reason)}</span>
      )}
      {line.not_blind ? <Badge tone={BadgeTone.Neutral}>{FIELDS.notBlind}</Badge> : null}
    </li>
  );
}

function agreement(field: Schemas['FieldView']): string {
  if (field.answers_agree === null) {
    return '';
  }
  return field.answers_agree ? FIELDS.agree : FIELDS.disagree;
}

interface FieldProps {
  readonly sequence: string;
  readonly field: Schemas['FieldView'];
  readonly names: Names;
  readonly reader: Reader;
  readonly marked: boolean;
  /** Whether the answers stay closed although the core sent them (D-782). */
  readonly closedFinal: boolean;
  readonly onShown: () => void;
}

// The act on the whole sequence takes every field out of an expert's review work too (D-744).
function warningOfSequence(isExpert: boolean): string {
  return isExpert ? `${FIELDS.warnAnswer} ${FIELDS.warnAnswerExpert}` : FIELDS.warnAnswer;
}

function Field(props: FieldProps): ReactNode {
  const { sequence, field, names, reader, marked, closedFinal, onShown } = props;
  const api = useLocalApi();
  const [warning, setWarning] = useState(false);
  const [failed, setFailed] = useState(false);
  const name = names.fields.get(field.field) ?? UNNAMED.field;
  const hidden = field.answers === null;
  const act = hidden ? openingAct(reader.isExpert, reader.holdsNow) : 'field';
  const warned = act === 'sequence' ? warningOfSequence(reader.isExpert) : FIELDS.warnReview;

  const show = async (): Promise<void> => {
    setWarning(false);
    const result =
      act === 'sequence'
        ? await api.call('/annotation/open_sequence_answers', {
            coordinator: reader.person,
            sequence,
          })
        : await api.call('/annotation/open_field_answers', {
            coordinator: reader.person,
            fields_of_a_sequence: field.fields_of_a_sequence,
          });
    setFailed(result.outcome !== CallOutcome.Done);
    if (result.outcome === CallOutcome.Done) {
      onShown();
    }
  };

  return (
    <section className={marked ? 'seq-field seq-field--marked' : 'seq-field'} aria-label={name}>
      <p className="seq-field__head">
        <span className="seq-field__name">{name}</span>
        <Badge tone={STATE_TONES[field.state]}>{STATES[field.state]}</Badge>
        {field.restricted ? <Badge tone={BadgeTone.Neutral}>{FIELDS.restricted}</Badge> : null}
        {field.reasons.length === 0 ? null : (
          <span className="seq-note">
            {FIELDS.queued(field.reasons.map(reasonInSentence).join(', '))}
          </span>
        )}
      </p>
      {marked ? <p className="seq-note">{FIELDS.marked}</p> : null}
      {hidden || closedFinal ? (
        <div className="seq-field__hidden">
          <p>
            {hidden
              ? FIELDS.hidden(field.answer_count, agreement(field))
              : FIELDS.finalClosed(field.answer_count)}
          </p>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="eye" />}
            aria-label={hidden ? FIELDS.showOf(name) : FIELDS.seeOf(name)}
            onClick={() => {
              setWarning(true);
            }}
          >
            {hidden ? FIELDS.show : FIELDS.see}
          </Button>
        </div>
      ) : (
        <ul className="seq-answers">
          {(field.answers ?? []).map((line, index) => (
            // A person may answer a field once for each animal, so the place keeps the key apart.
            <Answer key={`${line.author}-${String(index)}`} line={line} names={names} />
          ))}
        </ul>
      )}
      {failed ? (
        <p className="seq-warning" role="alert">
          {FIELDS.failed}
        </p>
      ) : null}
      <ConfirmDialog
        open={warning}
        onOpenChange={setWarning}
        tone={DialogTone.Plain}
        icon={<Glyph name="eye" />}
        title={FIELDS.warnTitle}
        description={closedFinal ? FIELDS.warnFinal : warned}
        confirmLabel={FIELDS.confirm}
        confirmIcon={<Glyph name="eye" />}
        onConfirm={() => {
          void show();
        }}
      />
    </section>
  );
}

// Only a field for which the core sent no answer line, and which carries no mark of its own, has
// nothing to show. A discarded answer stays visible with its reason (D-967), and hidden answers
// may hold one, so such a field keeps its own row.
function isBare(field: Schemas['FieldView'], marked: string | undefined): boolean {
  return (
    field.state === 'Unannotated' &&
    field.answers?.length === 0 &&
    field.reasons.length === 0 &&
    !field.restricted &&
    field.field !== marked
  );
}

// The bare fields read as one line, as the frame draws them (976:187118).
function Unanswered({
  fields,
  names,
}: {
  readonly fields: readonly Schemas['FieldView'][];
  readonly names: Names;
}): ReactNode {
  const words = peopleWords(
    fields.map((each, index) => {
      const name = names.fields.get(each.field) ?? UNNAMED.field;
      return index === 0 ? name : name.toLocaleLowerCase('es');
    }),
  );
  return (
    <section className="seq-field" aria-label={words}>
      <p className="seq-field__head">
        <span className="seq-field__name">{words}</span>
        <Badge tone={STATE_TONES.Unannotated}>{STATES.Unannotated}</Badge>
      </p>
    </section>
  );
}

/**
 * Draws the fields of a sequence.
 *
 * @param props - The sequence, its names, who reads, the field she came for, the fields whose
 *   answers stay closed and what to do after she shows a field's answers.
 * @returns The card.
 */
export function FieldsCard({
  view,
  names,
  reader,
  marked,
  closed,
  onShown,
}: {
  readonly view: Schemas['SequenceView'];
  readonly names: Names;
  readonly reader: Reader;
  readonly marked: string | undefined;
  readonly closed: ReadonlySet<string>;
  readonly onShown: (field: string) => void;
}): ReactNode {
  const bare = view.fields.filter((field) => isBare(field, marked));
  return (
    <section className="seq-card" aria-label={FIELDS.title}>
      <h2 className="seq-card__title">{FIELDS.title}</h2>
      {view.fields
        .filter((field) => !isBare(field, marked))
        .map((field) => (
          <Field
            key={field.field}
            sequence={view.sequence}
            field={field}
            names={names}
            reader={reader}
            marked={field.field === marked}
            closedFinal={closed.has(field.field)}
            onShown={() => {
              onShown(field.field);
            }}
          />
        ))}
      {bare.length === 0 ? null : <Unanswered fields={bare} names={names} />}
    </section>
  );
}
