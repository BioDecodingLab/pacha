/**
 * The panel beside the canvas and its fixed footer: the field that waits for her, blind, and then
 * what her answer did (UC-16 steps 2 to 4, V5 and E5; Figma frames 50:1784 and 235:16388).
 *
 * The panel keeps her choice in the window until she saves it. «Listo, siguiente» saves it, and
 * after the save the same button moves to the next field, as the frame keeps the label. «Luego»
 * sets the field aside with her unsaved choice (V5). The panel starts again for each field, since
 * her choice and the save belong to one field.
 */

import { type ReactNode, type RefObject, useEffect, useRef, useState } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl, SegmentLayout } from '../../components/SegmentedControl.tsx';
import { CheckNotice } from '../annotate-sequence/CheckNotice.tsx';
import { SecondLookDialog } from '../annotate-sequence/SecondLookDialog.tsx';
import { SequenceFooter } from '../annotate-sequence/SequenceFooter.tsx';
import type { OpenWork } from '../hand-back/hand-back-view.ts';
import { useKeys } from '../annotate-sequence/use-keys.ts';
import { EscalateDialog } from '../escalation/EscalateDialog.tsx';
import { GiveBackCard } from '../escalation/GiveBackCard.tsx';
import { ESCALATE_TEXTS, FIELD_WORD, SPECIALIST_TEXTS } from '../escalation/texts.ts';
import { useSpecialistOrigin } from '../escalation/use-specialist-origin.ts';
import {
  ConversationList,
  EarlierCard,
  FieldCard,
  LockedAnswer,
  OutcomeCard,
  SavedNote,
  WhyNote,
} from './ReviewCards.tsx';
import {
  BoxesCard,
  DoubtsCard,
  type DoubtsCardProps,
  LockNote,
  PeopleCard,
  ReopenedNote,
  AnswerComment,
  WarningNote,
} from './FlowCards.tsx';
import { Blindness, blindnessOf, reopenedLines, savedNotes } from './flow-rules.ts';
import { FLOW_TEXTS } from './flow-texts.ts';
import { useAnswerLock, usePeopleAndVehicles } from './use-flow-reads.ts';
import type { ReviewBoxes } from './use-review-boxes.ts';

import { CARD_TEXTS, REVIEW_TEXTS } from './review-texts.ts';
import {
  answersNeeded,
  choiceText,
  doubtOf,
  earlierRows,
  ownAnswerText,
  type FieldOutcome,
  whyLines,
} from './review-view.ts';
import type { ShownField } from './use-review-flow.ts';
import { conversationHash } from '../conversation/address.ts';
import { type FieldFacts, useFieldInfo } from './use-field-info.ts';
import { type Remembered, type Reveal, useReviewAnswer } from './use-review-answer.ts';
import { ValuePicker } from './ValuePicker.tsx';

import '../annotate-sequence/answer-panel.css';
import './review.css';

type Tab = 'label' | 'conversation';

/** What the panel needs. */
export interface ReviewPanelProps {
  /** The person who reviews. */
  readonly member: string;
  /** The field on screen, with the reveal of a field that she already answered. */
  readonly shown: ShownField;
  /** The screen's element, whose letter key A saves her answer. */
  readonly scope: RefObject<HTMLElement | null>;
  /** The place at the foot of the stage for the band of a rule that blocks the save, or null. */
  readonly noticeSlot: HTMLElement | null;
  /** Moves on once her answer is saved: to the next doubt of the sequence, or the next field. */
  readonly onNext: () => void;
  /** Asks for the next field once she set the field aside, gave it back or escalated it. */
  readonly onLeave: () => void;
  /** Tells the screen that she answered this field, so that she can come back to it (V6.2). */
  readonly onAnswered: (shown: ShownField) => void;
  /**
   * Opens the hand-back of her review batch (UC-05 V2) with the field she has open; the footer
   * shows «Devolver el lote» only when the screen gives this.
   */
  readonly onHandBack?: ((open: OpenWork) => void) | undefined;
  readonly reviewer: Reviewer;
  /** Her boxes on this field, which travel with her answer (UC-16 V1). */
  readonly boxes: ReviewBoxes;
  /** What she chose and saw on this field before she looked at another doubt (V4). */
  readonly remembered: Remembered | undefined;
  /** Keeps what she chose and saw on a field, for when she looks at another doubt. */
  readonly onRemember: (field: string, remembered: Remembered) => void;
  /** The list of the sequence's doubts, given when there is a doubt to tell apart (UC-16 V4). */
  readonly doubts: DoubtsCardProps | undefined;
  /** Set while she has not answered a doubt of the sequence that is hers to answer. */
  readonly doubtUnanswered: boolean;
}

/**
 * The role in which the person reviews. An expert may escalate a field (UC-19); a specialist
 * answers or gives back what was given to her by name, and never escalates (D-270).
 */
export const Reviewer = {
  Expert: 'expert',
  Specialist: 'specialist',
} as const;

export type Reviewer = (typeof Reviewer)[keyof typeof Reviewer];

/**
 * Draws the panel and the footer for the field on screen.
 *
 * @param props - Her, the field and the ways to move on.
 * @returns The panel's body and its footer.
 */
export function ReviewPanel({
  member,
  shown,
  scope,
  noticeSlot,
  onNext,
  onLeave,
  onAnswered,
  onHandBack,
  reviewer,
  boxes,
  remembered,
  onRemember,
  doubts,
  doubtUnanswered,
}: ReviewPanelProps): ReactNode {
  const { under, field } = shown;
  const [escalating, setEscalating] = useState(false);
  const specialist = reviewer === Reviewer.Specialist;
  const origin = useSpecialistOrigin(specialist ? member : undefined, under.assignment);
  const { read, retry, roleRefused } = useFieldInfo(member, field.observation_field);
  const facts = read.kind === 'ready' ? read.value : undefined;
  // The core refuses a specialist the field's names and values, so she answers without them. Any
  // other failure keeps its own words and «Reintentar».
  const nameless = specialist && roleRefused;
  const answer = useReviewAnswer({
    member,
    field: field.field,
    observationField: field.observation_field,
    fieldName: facts?.info.name ?? (nameless ? FIELD_WORD.toLowerCase() : undefined),
    trackCount: under.tracks.length,
    initial: shown.answered,
    remembered,
    tracks: boxes.edits,
  });
  const [tab, setTab] = useState<Tab>('label');
  const aside = useRef(false);
  const revealed = answer.reveal !== undefined;
  const { choice, comment, reveal } = answer;
  const saving = answer.save.kind === 'saving';
  useEffect(() => {
    onRemember(field.field, { choice, comment, reveal, saving });
  }, [field.field, choice, comment, reveal, saving, onRemember]);
  const blindness = blindnessOf(field.not_blind, shown.offered);
  const refused = blindness === Blindness.Refused && !revealed;
  const lock = useAnswerLock(member, field.field, revealed);
  // The count also takes in what other people answered on a track, so it waits until she has
  // answered every doubt of the sequence (UC-16 step 2 and V8.2, D-735).
  const people = usePeopleAndVehicles(member, field.field, revealed && !doubtUnanswered);
  useEffect(() => {
    if (revealed) {
      onAnswered(shown);
    }
  }, [revealed, shown, onAnswered]);
  // The button that saves her answer is the one that moves on once the answer shows, so a double
  // click would save and then skip the answers that she has not read. The second click of a
  // double click carries `detail` 2, and the screen ignores it. The footer passes the click's event
  // to the act, and a letter key passes none.
  const moveOn = (event?: { readonly detail: number }): void => {
    if ((event?.detail ?? 1) <= 1) {
      onNext();
    }
  };
  // A field that she showed and that waits for another expert takes no answer, so the footer's
  // button only moves on (UC-16 E9).
  const act = revealed || refused ? moveOn : answer.submit;
  const answerable = refused || facts !== undefined || nameless;
  useKeys(scope, { a: answerable ? act : undefined });
  const openEscalation = (): void => {
    setEscalating(true);
  };
  // Before her answer only an expert escalates. After it, get_answer_lock says whether she
  // still may, which a Final field refuses (UC-16 V12).
  const escalate = specialist ? undefined : openEscalation;
  const giveBack =
    specialist && under.batch === null && !revealed ? (
      <GiveBackCard specialist={member} field={field.field} onGivenBack={onLeave} />
    ) : null;
  const later = (): void => {
    if (aside.current) {
      return;
    }
    aside.current = true;
    void answer.setAside().then((kept) => {
      aside.current = false;
      if (kept) {
        onLeave();
      }
    });
  };
  const lockNote = (name: string): ReactNode => (
    <LockNote
      lock={lock.read}
      fieldName={name}
      conversation={conversationHash(under.sequence)}
      onEscalate={openEscalation}
      onRetry={lock.retry}
    />
  );
  const fieldName = facts?.info.name;
  // The conversation tab stays disabled, as frame 50:1784 draws it, until the earlier answers are
  // read, since the conversation shows after her answer (D-735).
  const conversation = tab === 'conversation' && answer.reveal?.kind === 'full';
  return (
    <>
      <div className="annotate__panel-body">
        <div className="answer-panel">
          <SegmentedControl
            label={REVIEW_TEXTS.panelLabel}
            options={[
              { value: 'label', label: REVIEW_TEXTS.tabLabel },
              {
                value: 'conversation',
                label: REVIEW_TEXTS.tabConversation,
                disabled: answer.reveal?.kind !== 'full',
              },
            ]}
            value={conversation ? 'conversation' : 'label'}
            onValueChange={setTab}
            layout={SegmentLayout.Fill}
          />
          {doubts === undefined || conversation ? null : (
            <DoubtsCard {...doubts} disabled={saving} />
          )}
          {revealed ? null : <BoxesCard boxes={boxes} />}
          {read.kind === 'loading' ? (
            <p className="answer-note" role="status">
              {REVIEW_TEXTS.loadingField}
            </p>
          ) : null}
          {nameless && !conversation ? (
            <NamelessField
              explanation={
                under.batch === null ? SPECIALIST_TEXTS.unread : SPECIALIST_TEXTS.unreadInBatch
              }
              origin={origin}
              answer={answer}
              disabled={answer.save.kind === 'saving'}
              onRetry={retry}
              lock={lockNote(FIELD_WORD.toLowerCase())}
            />
          ) : null}
          {read.kind === 'failed' && !nameless ? (
            <div className="review-failed">
              <p className="answer-note" role="alert">
                {read.message}
              </p>
              <Button variant={ButtonVariant.Secondary} onClick={retry}>
                {REVIEW_TEXTS.retry}
              </Button>
            </div>
          ) : null}
          {conversation ? (
            <ConversationList
              messages={answer.reveal.view.conversation}
              href={conversationHash(shown.under.sequence)}
            />
          ) : facts === undefined ? null : (
            <LabelTab
              shown={shown}
              facts={facts}
              answer={answer}
              disabled={answer.save.kind === 'saving'}
              origin={origin}
              onEscalate={escalate}
              blindness={blindness}
              lock={lockNote(facts.info.name)}
            />
          )}
          {conversation ? null : <PeopleCard read={people.read} onRetry={people.retry} />}
          {giveBack}
        </div>
      </div>
      <SequenceFooter
        fields={
          fieldName === undefined || refused
            ? undefined
            : {
                answered: answer.choice === null && !revealed ? [] : [fieldName],
                missing: answer.choice === null && !revealed ? [fieldName] : [],
              }
        }
        problem={answer.save.kind === 'failed' ? answer.save.message : undefined}
        saving={answer.save.kind === 'saving' ? 'done' : undefined}
        onDone={answerable ? act : undefined}
        onLater={revealed || refused ? undefined : later}
        onHandBack={
          onHandBack === undefined
            ? undefined
            : () => {
                // A field whose answer is saved is nothing that the hand-back loses.
                onHandBack(revealed ? { kind: 'none' } : { kind: 'field', field: field.field });
              }
        }
      />
      {answer.save.kind === 'blocked' ? (
        <CheckNotice text={answer.save.message} slot={noticeSlot} />
      ) : null}
      {escalating ? (
        <EscalateDialog
          member={member}
          field={{ field: field.field, observationField: field.observation_field }}
          others={under.fields
            .filter((one) => one.field !== field.field)
            .map((one) => ({ field: one.field, observationField: one.observation_field }))}
          answered={revealed}
          onWithdraw={() => {
            setEscalating(false);
          }}
          onLeft={() => {
            setEscalating(false);
            onLeave();
          }}
        />
      ) : null}
      {answer.save.kind === 'second-look' ? (
        <SecondLookDialog
          texts={answer.save.texts}
          onKeep={answer.keep}
          onReview={answer.review}
          returnTo={() => null}
        />
      ) : null}
    </>
  );
}

function revealedOutcome(reveal: Reveal | undefined): FieldOutcome | undefined {
  if (reveal?.kind === 'full') {
    return reveal.view.outcome;
  }
  return reveal?.kind === 'outcome' ? reveal.outcome : undefined;
}

// The tab «Etiquetar». Before her answer the panel holds the reasons, the field and her own
// answer, as frame 50:1784 draws them. After it, the saved note, the reopened note and her locked
// answer come first, as frames 237:42277 and 928:139659 set them, so she sees why she cannot
// change it. The reasons, the field, the earlier answers and what her answer did follow.
function LabelTab({
  shown,
  facts,
  answer,
  disabled,
  origin,
  onEscalate,
  blindness,
  lock,
}: {
  readonly shown: ShownField;
  readonly facts: FieldFacts;
  readonly answer: ReturnType<typeof useReviewAnswer>;
  readonly disabled: boolean;
  readonly origin: readonly string[];
  readonly onEscalate: (() => void) | undefined;
  readonly blindness: Blindness;
  /** The note of the locked answer, which shows under it once her answer is saved. */
  readonly lock: ReactNode;
}): ReactNode {
  const { field } = shown;
  const { info, names } = facts;
  const { reveal } = answer;
  const outcome = revealedOutcome(reveal);
  const view = reveal?.kind === 'full' ? reveal.view : undefined;
  const doubt = view === undefined ? undefined : doubtOf(view);
  const choiceWords = answer.choice === null ? '' : choiceText(answer.choice, names);
  if (reveal !== undefined) {
    const own = answer.choice?.kind === 'unknown' ? CARD_TEXTS.ownUnknown : choiceWords;
    const saved = outcome === undefined ? own : ownAnswerText(outcome.answer, names);
    const written = (outcome === undefined ? answer.comment?.trim() : outcome.answer.comment) ?? '';
    const reopened = outcome === undefined ? undefined : reopenedLines(outcome, info.name, names);
    return (
      <>
        <SavedNote
          answer={CARD_TEXTS.saved(saved)}
          lines={[
            ...(written === '' ? [] : [FLOW_TEXTS.yourComment(written)]),
            ...(outcome === undefined ? [] : savedNotes(outcome)),
          ]}
        />
        {reopened === undefined ? null : <ReopenedNote lines={reopened} />}
        <LockedAnswer outcome={outcome} fallback={own} names={names}>
          {lock}
        </LockedAnswer>
        <WhyNote lines={whyLines(field, info.name, doubt)} blind={false} />
        <FieldCard
          fieldName={info.name}
          flaggedBy={field.flagged_by}
          needed={undefined}
          quote={doubt?.text ?? undefined}
        />
        {view === undefined ? (
          <p className="review-note review-note--unread" role="status">
            {CARD_TEXTS.unreadAnswers}
          </p>
        ) : (
          <EarlierCard rows={earlierRows(view, names)} outcome={view.outcome} />
        )}
        {outcome === undefined ? null : <OutcomeCard outcome={outcome} names={names} />}
      </>
    );
  }
  const unknown = answer.choice?.kind === 'unknown';
  return (
    <>
      {blindness === Blindness.Blind ? null : (
        <WarningNote
          icon="eye-slash"
          role="note"
          lines={[blindness === Blindness.Refused ? FLOW_TEXTS.shownOther : FLOW_TEXTS.shownAlone]}
        />
      )}
      <WhyNote lines={[...origin, ...whyLines(field, info.name)]} blind />
      <FieldCard
        fieldName={info.name}
        flaggedBy={field.flagged_by}
        needed={answersNeeded(field.answers_needed)}
        quote={undefined}
      />
      {blindness === Blindness.Refused ? null : (
        <section className="answer-card answer-card--field" aria-label={CARD_TEXTS.yourAnswerTitle}>
          <CardHeader title={CARD_TEXTS.yourAnswerTitle} />
          {blindness === Blindness.MarkedNotBlind ? (
            <Badge tone={BadgeTone.Error}>{FLOW_TEXTS.notBlind}</Badge>
          ) : null}
          <ValuePicker
            info={info}
            choice={answer.choice}
            disabled={disabled}
            onChoose={answer.choose}
          >
            <div className="escalation-chips">
              <button
                type="button"
                className="choice-chip answer-not-visible"
                aria-pressed={unknown}
                data-state={unknown ? 'on' : 'off'}
                disabled={disabled}
                onClick={() => {
                  answer.choose(unknown ? null : { kind: 'unknown' });
                }}
              >
                {CARD_TEXTS.unknown}
              </button>
              {onEscalate === undefined ? null : (
                <button type="button" className="choice-chip" onClick={onEscalate}>
                  {ESCALATE_TEXTS.chip}
                </button>
              )}
            </div>
          </ValuePicker>
          <EscalateButton onEscalate={onEscalate} />
          <AnswerComment comment={answer.comment} disabled={disabled} onWrite={answer.write} />
        </section>
      )}
    </>
  );
}

function EscalateButton({
  onEscalate,
}: {
  readonly onEscalate: (() => void) | undefined;
}): ReactNode {
  return onEscalate === undefined ? null : (
    <div className="escalation-open">
      <Button variant={ButtonVariant.Text} icon={<Glyph name="arrow-right" />} onClick={onEscalate}>
        {ESCALATE_TEXTS.open}
      </Button>
    </div>
  );
}

// The panel of a specialist whom the core gives no names: she reads why the field came to her,
// and she can still say that she does not know.
function NamelessField({
  explanation,
  origin,
  answer,
  disabled,
  onRetry,
  lock,
}: {
  readonly explanation: string;
  readonly origin: readonly string[];
  readonly answer: ReturnType<typeof useReviewAnswer>;
  readonly disabled: boolean;
  readonly onRetry: () => void;
  /** The note of the locked answer, which shows under the saved note. */
  readonly lock: ReactNode;
}): ReactNode {
  const unknown = answer.choice?.kind === 'unknown';
  if (answer.reveal !== undefined) {
    // Without the field's names, only the answer that she gave here can be written out.
    const written = answer.comment?.trim() ?? '';
    return (
      <>
        <SavedNote
          answer={unknown ? CARD_TEXTS.saved(CARD_TEXTS.ownUnknown) : SPECIALIST_TEXTS.saved}
          lines={written === '' ? [] : [FLOW_TEXTS.yourComment(written)]}
        />
        {lock}
      </>
    );
  }
  return (
    <>
      <WhyNote lines={origin} blind />
      <p className="answer-note" role="status">
        {explanation}
      </p>
      <Button variant={ButtonVariant.Secondary} onClick={onRetry}>
        {REVIEW_TEXTS.retry}
      </Button>
      <button
        type="button"
        className="choice-chip answer-not-visible"
        aria-pressed={unknown}
        data-state={unknown ? 'on' : 'off'}
        disabled={disabled}
        onClick={() => {
          answer.choose(unknown ? null : { kind: 'unknown' });
        }}
      >
        {CARD_TEXTS.unknown}
      </button>
      <AnswerComment comment={answer.comment} disabled={disabled} onWrite={answer.write} />
    </>
  );
}
