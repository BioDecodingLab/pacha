/**
 * The dialogs that replace a person, cancel her assignment and discard her answers (frames
 * 61:6129, 61:6006 and 563:92835; UC-07 V1, V2 and V5).
 *
 * All three show how her answers compare with the others', field by field, so that the
 * coordinator decides what to keep. PACHA only suggests, and the answers that stay are kept
 * unless she says otherwise (D-549, D-967).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { failureText } from '../batches/calls.ts';
import { listWords } from '../batches/texts.ts';
import { ROLE_NAMES } from '../people/texts.ts';
import { actFailureText, exceptionOf, type Person } from './reads.ts';
import { ACT, ASSIGN, PEOPLE, REFUSALS } from './texts.ts';
import { dayWord, discardedFields, percent } from './view.ts';
import './assign.css';

type Schemas = components['schemas'];

/** What she does to one person's assignment. */
export type Act = 'replace' | 'cancel' | 'discard';

/** What an act needs of the assignment, which a row of either list of assignments gives. */
export type ActedAssignment = Pick<Schemas['AssignmentSummary'], 'assignment' | 'holder'>;

interface Picture {
  readonly summary: Schemas['AnswerSummary'];
  readonly answers: readonly Schemas['AnswerComparison'][];
  /** When the person last answered, which only a replacement reads. */
  readonly last: Schemas['LastAnswer'] | null;
  readonly candidates: readonly Schemas['AssignablePerson'][];
  readonly fieldNames: ReadonlyMap<string, string>;
  /** The sequences that wait in an annotation batch that the coordinator holds. */
  readonly waiting: readonly Schemas['WaitingSequence'][];
  /** The fields of a review batch, which a coordinator who is also an expert opens. */
  readonly reviewFields: readonly Schemas['BatchFieldNeed'][];
}

async function readPicture(
  api: LocalApi,
  coordinator: PersonId,
  batch: Schemas['BatchSummary'],
  act: Act,
  assignment: ActedAssignment,
): Promise<Loaded<Picture>> {
  const id = assignment.assignment;
  // Each kind of batch hides its own unit: a review batch doubtful fields, which the
  // coordinator opens whether she holds it or not, and an annotation batch that she holds the
  // sequences she has still to answer (D-744, D-1018).
  const review = batch.kind === 'Review';
  const holdsIt = batch.holders.includes(coordinator);
  const [summary, answers, last, candidates, observed, waiting, doubts] = await Promise.all([
    api.call('/annotation/get_answer_summary', {
      coordinator,
      assignment: id,
    }),
    api.call('/annotation/list_person_answers', {
      coordinator,
      person: assignment.holder ?? '',
      assignment: id,
    }),
    act === 'replace'
      ? api.call('/annotation/get_last_answer', {
          coordinator,
          assignment: id,
        })
      : null,
    act === 'replace'
      ? api.call('/annotation/list_assignable_people', {
          coordinator,
          batches: [batch.batch],
        })
      : null,
    api.call('/annotation/list_observation_fields', { member: coordinator }),
    !review && holdsIt
      ? api.call('/annotation/list_waiting_sequences', {
          coordinator,
          batch: batch.batch,
        })
      : null,
    review
      ? api.call('/annotation/list_batch_field_needs', {
          coordinator,
          batch: batch.batch,
        })
      : null,
  ]);
  if (summary.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(summary) };
  }
  if (answers.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(answers) };
  }
  // Without her last answer the screen could not warn before a replacement (UC-07 V1).
  if (last !== null && last.outcome !== CallOutcome.Done) {
    return { kind: 'failed', message: failureText(last) };
  }
  if (candidates !== null && candidates.outcome !== CallOutcome.Done) {
    const nobody = exceptionOf(candidates) === 'NobodyCanTakeBatches';
    return { kind: 'failed', message: nobody ? ASSIGN.nobody : failureText(candidates) };
  }
  return {
    kind: 'ready',
    value: {
      summary: summary.answer,
      answers: answers.answer,
      last: last === null ? null : last.answer,
      candidates: candidates === null ? [] : candidates.answer,
      fieldNames: new Map(
        observed.outcome === CallOutcome.Done
          ? observed.answer.map((each) => [each.field, each.name])
          : [],
      ),
      waiting: waiting?.outcome === CallOutcome.Done ? waiting.answer : [],
      reviewFields: doubts?.outcome === CallOutcome.Done ? doubts.answer : [],
    },
  };
}

/** What the dialog takes. */
export interface PersonActDialogProps {
  readonly coordinator: PersonId;
  readonly batch: Schemas['BatchSummary'];
  readonly act: Act;
  readonly assignment: ActedAssignment;
  readonly people: ReadonlyMap<string, Person>;
  /** The people who still work the batch, none of whom can replace her. */
  readonly holders: readonly string[];
  readonly onBack: () => void;
  readonly onDone: () => void;
  /**
   * The control that gets the focus back when the dialog closes, for a screen that opens it
   * without an open dialog of its own, such as the report of UC-42.
   */
  readonly opener?: HTMLElement | null | undefined;
}

// The icon of each act, on its tile and its button, as the frames draw them.
const ACT_ICONS = { replace: 'user-switch', cancel: 'prohibit', discard: 'trash' } as const;

type ToOpen =
  | { readonly kind: 'sequence'; readonly id: string }
  | { readonly kind: 'field'; readonly id: string };

/**
 * Draws the dialog of one act.
 *
 * @param props - The coordinator, the batch, the act, the assignment, the people and the ways
 *   back and forward.
 * @returns The open dialog.
 */
export function PersonActDialog({
  coordinator,
  batch,
  act,
  assignment,
  people,
  holders,
  onBack,
  onDone,
  opener,
}: PersonActDialogProps): ReactNode {
  const api = useLocalApi();
  const [dropped, setDropped] = useState<ReadonlySet<string>>(new Set());
  const [reason, setReason] = useState('');
  const [successor, setSuccessor] = useState<string>();
  const [showAnswers, setShowAnswers] = useState(false);
  const [toOpen, setToOpen] = useState<ToOpen>();
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();
  const holder = assignment.holder ?? '';
  const nameOf = (person: string): string => people.get(person)?.full_name ?? person.slice(0, 8);
  const name = nameOf(holder);
  const read = useLoaded(
    () => readPicture(api, coordinator, batch, act, assignment),
    `${assignment.assignment} ${String(revision)}`,
  );
  const picture = read.kind === 'ready' ? read.value : undefined;
  // The check of the successor comes before she confirms, so she reads the reason under the
  // name and not after an act that the core refused (UC-07 V1.1, E2, E3, E6, E7).
  const checked = useLoaded<{
    readonly of: string;
    readonly refused: Schemas['RefusedPerson'] | undefined;
  }>(async () => {
    if (successor === undefined) {
      return { kind: 'ready', value: { of: '', refused: undefined } };
    }
    const listed = await api.call('/annotation/list_refused_people', {
      coordinator,
      namings: [
        {
          batch: batch.batch,
          people: [{ person: successor, time_limit: null }],
        },
      ],
      replaced_assignment: assignment.assignment,
    });
    return listed.outcome === CallOutcome.Done
      ? {
          kind: 'ready',
          value: { of: successor, refused: listed.answer[0] },
        }
      : { kind: 'failed', message: failureText(listed) };
  }, successor ?? '');
  const check =
    checked.kind === 'ready' && checked.value.of === successor ? checked.value : undefined;
  const comparisons = picture?.summary.fields ?? [];
  const discarded = discardedFields(comparisons, dropped);
  const differing = picture?.answers.filter((each) => each.differs).slice(0, 3) ?? [];
  const ready =
    picture !== undefined &&
    reason.trim() !== '' &&
    (act !== 'replace' ||
      (successor !== undefined && check !== undefined && check.refused === undefined)) &&
    (act !== 'discard' || discarded.length > 0);

  const send = async (): Promise<undefined> => {
    setBusy(true);
    setFailure(undefined);
    const common = {
      coordinator,
      assignment: assignment.assignment,
      reason: reason.trim(),
      discarded_fields: discarded,
    };
    const done =
      act === 'replace'
        ? await api.call('/annotation/reassign_assignment', {
            ...common,
            new_holder: successor ?? '',
          })
        : act === 'cancel'
          ? await api.call('/annotation/cancel_assignment', common)
          : await api.call('/annotation/discard_assignment_answers', common);
    setBusy(false);
    if (done.outcome !== CallOutcome.Done) {
      setFailure(actFailureText(done));
      return;
    }
    onDone();
  };

  const openHidden = async (target: ToOpen): Promise<undefined> => {
    setFailure(undefined);
    const done =
      target.kind === 'sequence'
        ? await api.call('/annotation/open_sequence_answers', {
            coordinator,
            sequence: target.id,
          })
        : await api.call('/annotation/open_field_answers', {
            coordinator,
            fields_of_a_sequence: [target.id],
          });
    setToOpen(undefined);
    if (done.outcome !== CallOutcome.Done) {
      setFailure(actFailureText(done));
      return;
    }
    setRevision(revision + 1);
  };

  const title =
    act === 'replace'
      ? PEOPLE.replace(name)
      : act === 'cancel'
        ? PEOPLE.cancel(name)
        : PEOPLE.discard(name);
  const last = picture?.last ?? null;
  // Once every field is discarded the assignment stays Complete with no answer that counts.
  const nothingLeft = act === 'discard' && picture?.summary.answer_count === 0;
  const description =
    act === 'cancel'
      ? ACT.cancelText(name, batch.code)
      : act === 'discard'
        ? nothingLeft
          ? ACT.discardNothing(batch.code)
          : ACT.discardText(batch.code, picture?.summary.answer_count)
        : `${
            last === null
              ? ''
              : last.answered_at === null
                ? `${ACT.noAnswer} `
                : `${ACT.lastAnswer(dayWord(last.answered_at), batch.code)} `
          }${ACT.replaceText}`;
  const hidden = picture !== undefined && picture.answers.length < picture.summary.answer_count;
  // Opening a field takes it out of her review (D-744), so no button offers a field that needs
  // no more answers or whose answer of this person already shows.
  const shown = new Set(picture?.answers.map((each) => each.sequence_field));
  const closedFields = (picture?.reviewFields ?? []).filter(
    (each) => each.agreeing_answers_needed > 0 && !shown.has(each.sequence_field),
  );
  const canOpen = picture !== undefined && picture.waiting.length + closedFields.length > 0;
  const others = listWords(holders.filter((each) => each !== holder).map(nameOf));

  return (
    <FrameDialog
      onClose={onBack}
      opener={opener}
      title={title}
      description={description}
      width="compact"
      icon={<Glyph name={ACT_ICONS[act]} />}
      iconTone={act === 'replace' ? 'blue' : 'red'}
    >
      <div className="assign-body">
        {read.kind === 'loading' ? <p role="status">{ACT.loading}</p> : null}
        {read.kind === 'failed' ? (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {read.message}
          </Banner>
        ) : null}
        {last !== null && last.within_notice_days && last.answered_at !== null ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
            {ACT.recent(name, dayWord(last.answered_at))}
          </Banner>
        ) : null}
        {picture === undefined || nothingLeft ? null : (
          <>
            {act === 'replace' ? (
              <>
                <SelectField
                  label={ACT.by}
                  placeholder={ACT.choosePerson}
                  value={successor}
                  onValueChange={setSuccessor}
                  options={picture.candidates
                    .filter((each) => !holders.includes(each.person))
                    .map((each) => ({
                      value: each.person,
                      label: ACT.personOption(
                        nameOf(each.person),
                        each.roles.map((role) => ROLE_NAMES[role].toLowerCase()).join(', '),
                        each.open_load,
                      ),
                    }))}
                />
                {check?.refused === undefined ? null : (
                  <p className="assign-person__refusal" role="alert">
                    {REFUSALS[check.refused.reason](
                      nameOf(check.refused.person),
                      picture.fieldNames.get(check.refused.restricted_field ?? '') ?? '',
                      others,
                    )}
                  </p>
                )}
                {checked.kind === 'failed' ? (
                  <p className="assign-person__refusal" role="alert">
                    {checked.message}
                  </p>
                ) : null}
              </>
            ) : null}
            <section className="assign-question">
              {act === 'discard' ? null : <h3>{ACT.question(picture.summary.answer_count)}</h3>}
              <div className="assign-compare">
                <p className="assign-compare__note">{ACT.compared}</p>
                {comparisons.map((each) => (
                  <FieldComparison
                    key={each.field}
                    comparison={each}
                    label={picture.fieldNames.get(each.field) ?? each.field}
                    drop={dropped.has(each.field)}
                    onDrop={(drop) => {
                      const next = new Set(dropped);
                      if (drop) {
                        next.add(each.field);
                      } else {
                        next.delete(each.field);
                      }
                      setDropped(next);
                    }}
                  />
                ))}
                <Button
                  variant={ButtonVariant.Text}
                  aria-expanded={showAnswers}
                  onClick={() => {
                    setShowAnswers(!showAnswers);
                  }}
                >
                  {ACT.seeAnswers(picture.answers.length)}
                </Button>
                {showAnswers ? <AnswersTable answers={picture.answers} /> : null}
              </div>
            </section>
            {act === 'discard' && differing.length > 0 ? (
              <section className="assign-question">
                <h3>{ACT.firstDiffering}</h3>
                <AnswersTable answers={differing} label={ACT.firstDiffering} />
              </section>
            ) : null}
            {hidden ? (
              <Banner tone={BannerTone.Info} icon={<Glyph name="eye-slash" />}>
                <span>
                  {ACT.hidden(picture.answers.length, picture.summary.answer_count, canOpen)}
                </span>
                <span className="assign-open">
                  {picture.waiting.map((each, index) => (
                    <Button
                      key={each.sequence}
                      variant={ButtonVariant.Soft}
                      onClick={() => {
                        setToOpen({ kind: 'sequence', id: each.sequence });
                      }}
                    >
                      {ACT.openSequence(index + 1)}
                    </Button>
                  ))}
                  {closedFields.map((each, index) => (
                    <Button
                      key={each.sequence_field}
                      variant={ButtonVariant.Soft}
                      onClick={() => {
                        setToOpen({ kind: 'field', id: each.sequence_field });
                      }}
                    >
                      {ACT.openField(index + 1)}
                    </Button>
                  ))}
                </span>
              </Banner>
            ) : null}
            {toOpen === undefined ? null : (
              <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
                <span>{ACT.openWarning}</span>
                <span className="assign-open">
                  <Button
                    variant={ButtonVariant.Soft}
                    onClick={() => {
                      setToOpen(undefined);
                    }}
                  >
                    {ACT.keepHidden}
                  </Button>
                  <Button
                    variant={ButtonVariant.Secondary}
                    onClick={() => {
                      void openHidden(toOpen);
                    }}
                  >
                    {ACT.confirmOpen}
                  </Button>
                </span>
              </Banner>
            )}
            {act === 'discard' ? (
              <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
                {ACT.discardEffects} {ACT.discardAgain(name)}
              </Banner>
            ) : (
              <div className="assign-meanings">
                <p>{ACT.keepMeaning}</p>
                <p>{ACT.dropMeaning}</p>
              </div>
            )}
            <TextField
              label={ACT.reason}
              hint={ACT.reasonHelp(name)}
              value={reason}
              onChange={(event) => {
                setReason(event.target.value);
              }}
            />
          </>
        )}
        {failure === undefined ? null : (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {failure}
          </Banner>
        )}
        <div className="assign-actions">
          {act === 'replace' ? (
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-left" />}
              onClick={onBack}
            >
              {ACT.back}
            </Button>
          ) : null}
          <Button
            variant={act === 'replace' ? ButtonVariant.Primary : ButtonVariant.Danger}
            icon={<Glyph name={ACT_ICONS[act]} />}
            disabled={!ready || busy}
            onClick={() => {
              void send();
            }}
          >
            {act === 'replace' ? ACT.replace : act === 'cancel' ? ACT.cancel : ACT.discardAll}
          </Button>
          {act === 'replace' ? null : (
            // The frames draw leaving in amber, second, so that it stands out from the act that
            // cannot be undone. Keeping every field changes nothing (UC-07 V5), and with no
            // answer left there is nothing to keep.
            <Button
              variant={ButtonVariant.Primary}
              icon={
                <Glyph name={act === 'cancel' || nothingLeft ? 'arrow-left' : 'check-circle'} />
              }
              onClick={onBack}
            >
              {act === 'cancel' || nothingLeft ? ACT.back : ACT.keepAll}
            </Button>
          )}
        </div>
      </div>
    </FrameDialog>
  );
}

// The icon of each suggestion; the text beside it names the suggestion (D-1106).
const SUGGESTIONS = {
  Keep: { icon: 'lightbulb', text: ACT.suggestKeep },
  Discard: { icon: 'warning', text: ACT.suggestDiscard },
  CannotJudgeYet: { icon: 'lightbulb', text: ACT.suggestNothing },
} as const;

// One field of the comparison: the person's share beside the others', the choice and PACHA's
// suggestion, as the frames draw them (D-549, D-967).
function FieldComparison({
  comparison,
  label,
  drop,
  onDrop,
}: {
  readonly comparison: Schemas['FieldAgreement'];
  readonly label: string;
  readonly drop: boolean;
  readonly onDrop: (drop: boolean) => void;
}): ReactNode {
  const { field, person_match: own, others_match: others, suggestion } = comparison;
  return (
    <fieldset className="assign-field">
      <legend className="visually-hidden">{label}</legend>
      <p className="assign-field__head">
        <strong aria-hidden="true">{label}</strong>
        <span>{ACT.match}</span>
      </p>
      <p className="assign-bar">
        {/* The bar repeats the two shares that the text beside it states. */}
        <span className="assign-bar__track" aria-hidden="true">
          <span
            className={`assign-bar__fill assign-bar__fill--${suggestion}`}
            style={{ width: percent(own).replace(' ', '') }}
          />
          {others === null ? null : (
            <span className="assign-bar__mark" style={{ left: percent(others).replace(' ', '') }} />
          )}
        </span>
        <strong>{percent(own)}</strong>
        <span className="assign-compare__note">
          {others === null ? ACT.cannotJudge : ACT.others(percent(others))}
        </span>
      </p>
      {[false, true].map((choice) => (
        <label key={String(choice)}>
          <input
            type="radio"
            name={`field-${field}`}
            checked={drop === choice}
            onChange={() => {
              onDrop(choice);
            }}
          />
          {choice ? ACT.drop : ACT.keep}
        </label>
      ))}
      <p className={`assign-field__suggestion assign-field__suggestion--${suggestion}`}>
        <span aria-hidden="true">
          <Glyph name={SUGGESTIONS[suggestion].icon} />
        </span>
        {SUGGESTIONS[suggestion].text}
      </p>
    </fieldset>
  );
}

// The person's answers beside the leading and the Final one.
function AnswersTable({
  answers,
  label,
}: {
  readonly answers: readonly Schemas['AnswerComparison'][];
  readonly label?: string;
}): ReactNode {
  return (
    <table className="assign-answers" aria-label={label}>
      <thead>
        <tr>
          <th scope="col">{ACT.answerColumns.theirs}</th>
          <th scope="col">{ACT.answerColumns.lead}</th>
          <th scope="col">{ACT.answerColumns.final}</th>
        </tr>
      </thead>
      <tbody>
        {answers.map((each) => (
          <tr key={each.answer}>
            <td>{each.answer_value}</td>
            <td>{each.leading_answer ?? '—'}</td>
            <td>{each.final_value ?? '—'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
