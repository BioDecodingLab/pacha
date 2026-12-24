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

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { SegmentedControl, SegmentLayout } from '../../components/SegmentedControl.tsx';
import { CheckNotice } from '../annotate-sequence/CheckNotice.tsx';
import { SecondLookDialog } from '../annotate-sequence/SecondLookDialog.tsx';
import { SequenceFooter } from '../annotate-sequence/SequenceFooter.tsx';
import type { OpenWork } from '../hand-back/hand-back-view.ts';
import { useKeys } from '../annotate-sequence/use-keys.ts';
import {
  ConversationList,
  EarlierCard,
  FieldCard,
  LockedAnswer,
  OutcomeCard,
  SavedNote,
  WhyNote,
} from './ReviewCards.tsx';
import { CARD_TEXTS, REVIEW_TEXTS } from './review-texts.ts';
import {
  answersNeeded,
  answerText,
  choiceText,
  doubtOf,
  earlierRows,
  type FieldOutcome,
  whyLines,
} from './review-view.ts';
import type { ShownField } from './use-review-flow.ts';
import { conversationHash } from '../conversation/address.ts';
import { type FieldFacts, useFieldInfo } from './use-field-info.ts';
import { type Reveal, useReviewAnswer } from './use-review-answer.ts';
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
  /** Asks for the next field once her answer is saved, or once she sets the field aside. */
  readonly onNext: () => void;
  /** Tells the screen that she answered this field, so that she can come back to it (V6.2). */
  readonly onAnswered: (shown: ShownField) => void;
  /**
   * Opens the hand-back of her review batch (UC-05 V2) with the field she has open; the footer
   * shows «Devolver el lote» only when the screen gives this.
   */
  readonly onHandBack?: ((open: OpenWork) => void) | undefined;
}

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
  onAnswered,
  onHandBack,
}: ReviewPanelProps): ReactNode {
  const { under, field } = shown;
  const { read, retry } = useFieldInfo(member, field.observation_field);
  const facts = read.kind === 'ready' ? read.value : undefined;
  const answer = useReviewAnswer({
    member,
    field: field.field,
    observationField: field.observation_field,
    fieldName: facts?.info.name,
    tracks: under.tracks.length,
    initial: shown.answered,
  });
  const [tab, setTab] = useState<Tab>('label');
  const aside = useRef(false);
  const revealed = answer.reveal !== undefined;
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
  const act = revealed ? moveOn : answer.submit;
  useKeys(scope, { a: facts === undefined ? undefined : act });
  const later = (): void => {
    if (aside.current) {
      return;
    }
    aside.current = true;
    void answer.setAside().then((kept) => {
      aside.current = false;
      if (kept) {
        onNext();
      }
    });
  };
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
          {read.kind === 'loading' ? (
            <p className="answer-note" role="status">
              {REVIEW_TEXTS.loadingField}
            </p>
          ) : null}
          {read.kind === 'failed' ? (
            <div className="review-failed">
              <p className="answer-note" role="alert">
                {read.message}
              </p>
              <Button variant={ButtonVariant.Secondary} onClick={retry}>
                {REVIEW_TEXTS.retry}
              </Button>
            </div>
          ) : null}
          {facts === undefined ? null : conversation ? (
            <ConversationList
              messages={answer.reveal.view.conversation}
              href={conversationHash(shown.under.sequence)}
            />
          ) : (
            <LabelTab
              shown={shown}
              facts={facts}
              answer={answer}
              disabled={answer.save.kind === 'saving'}
            />
          )}
        </div>
      </div>
      <SequenceFooter
        fields={
          fieldName === undefined
            ? undefined
            : {
                answered: answer.choice === null && !revealed ? [] : [fieldName],
                missing: answer.choice === null && !revealed ? [fieldName] : [],
              }
        }
        problem={answer.save.kind === 'failed' ? answer.save.message : undefined}
        saving={answer.save.kind === 'saving' ? 'done' : undefined}
        onDone={facts === undefined ? undefined : act}
        onLater={revealed ? undefined : later}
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

// The tab «Etiquetar»: the cards in the order of frames 50:1784 and 235:16388. Before her answer
// the panel holds the reasons, the field and her own answer. After it, her saved answer comes first,
// then the reasons with the doubt, the field, the earlier answers and what her answer did, and her
// answer closes the column, locked.
function LabelTab({
  shown,
  facts,
  answer,
  disabled,
}: {
  readonly shown: ShownField;
  readonly facts: FieldFacts;
  readonly answer: ReturnType<typeof useReviewAnswer>;
  readonly disabled: boolean;
}): ReactNode {
  const { field } = shown;
  const { info, names } = facts;
  const { reveal } = answer;
  const outcome = revealedOutcome(reveal);
  const view = reveal?.kind === 'full' ? reveal.view : undefined;
  const doubt = view === undefined ? undefined : doubtOf(view);
  const choiceWords = answer.choice === null ? '' : choiceText(answer.choice, names);
  if (reveal !== undefined) {
    const saved = outcome === undefined ? choiceWords : answerText(outcome.answer, names);
    return (
      <>
        <SavedNote answer={CARD_TEXTS.saved(saved)} />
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
        <LockedAnswer outcome={outcome} fallback={choiceWords} names={names} />
      </>
    );
  }
  const unknown = answer.choice?.kind === 'unknown';
  return (
    <>
      <WhyNote lines={whyLines(field, info.name)} blind />
      <FieldCard
        fieldName={info.name}
        flaggedBy={field.flagged_by}
        needed={answersNeeded(field.answers_needed)}
        quote={undefined}
      />
      <section className="answer-card answer-card--field" aria-label={CARD_TEXTS.yourAnswerTitle}>
        <CardHeader title={CARD_TEXTS.yourAnswerTitle} />
        <ValuePicker
          info={info}
          choice={answer.choice}
          disabled={disabled}
          onChoose={answer.choose}
        >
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
        </ValuePicker>
      </section>
    </>
  );
}
