/**
 * The area beside the canvas: the answer panel with the fields of her batch, and the fixed
 * footer under it, whose «Listo, siguiente» and «No hay animal» save her answer (UC-02 steps 3
 * and 4).
 *
 * The area stays on screen while she moves from one sequence to the next, so the fields of the
 * batch are read once for the assignment. The part that holds her selection, her marks and the
 * save starts again for each sequence, since the marks and the save belong to one sequence.
 */

import { type ReactNode, type RefObject, useMemo, useRef, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { blockedNotice, raisedLines, secondLookTexts } from './answer-checks.ts';
import {
  type AnswerDraft,
  draftOfSavedAnswers,
  EMPTY_DRAFT,
  fieldLine,
  flagUnanswered,
  type FieldToAnswer,
  fieldsToFlag,
  isAnimal,
  speciesFieldOf,
  speciesGroups,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { AnswerPanel } from './AnswerPanel.tsx';
import { CheckNotice } from './CheckNotice.tsx';
import {
  keepRaised,
  NO_RAISED,
  raisedCountsOf,
  raisedOfSavedAnswers,
  type RaisedCounts,
} from './raised-counts.ts';
import { SavedDialog } from './SavedDialog.tsx';
import { SecondLookDialog } from './SecondLookDialog.tsx';
import { answerOfDraft, blankAnswer } from './save-answer.ts';
import { FOOTER_KEYS, type SequenceActions, SequenceFooter } from './SequenceFooter.tsx';
import type { SequenceToAnswer } from './sequence-view.ts';
import { useFieldsToAnswer, type FieldsRead } from './use-fields-to-answer.ts';
import { useKeys } from './use-keys.ts';
import { useSaveAnswer } from './use-save-answer.ts';
import { useTimeOnScreen } from './use-time-on-screen.ts';

/**
 * The acts that the opening screen gives; the area owns the three acts that change her answer,
 * «Listo, siguiente», «Duda» and «No hay animal».
 */
type OtherActions = Omit<SequenceActions, 'onDone' | 'onDoubt' | 'onBlank'>;

/** What the area needs. */
export interface AnswerAreaProps extends OtherActions {
  /** The person who annotates. */
  readonly annotator: string;
  /** Her assignment on the batch. */
  readonly assignment: string;
  /** The sequence on the canvas, or null while none shows. */
  readonly sequence: SequenceToAnswer | null;
  /** The screen's element, whose letter keys A and B save her answer. */
  readonly scope: RefObject<HTMLElement | null>;
  /** Shows the next sequence once her answer is saved and she has seen the confirmation. */
  readonly onNext: () => void;
  /**
   * The place at the foot of the stage where the band that names a missing field belongs, or null
   * where the canvas gives none, such as in a test of the panel alone.
   */
  readonly noticeSlot: HTMLElement | null;
}

/**
 * Draws the panel and the footer for the sequence on the canvas.
 *
 * @param props - Her, her assignment, the sequence and the acts of the footer.
 * @returns The panel's body and its footer.
 */
export function AnswerArea({
  annotator,
  assignment,
  sequence,
  scope,
  onNext,
  noticeSlot,
  ...actions
}: AnswerAreaProps): ReactNode {
  const { read, retry } = useFieldsToAnswer(
    annotator,
    assignment,
    sequence?.sequence,
    sequence?.fields ?? [],
  );
  if (sequence === null) {
    return (
      <>
        <div className="annotate__panel-body" />
        <SequenceFooter {...actions} />
      </>
    );
  }
  return (
    <SequenceAnswer
      key={sequence.sequence}
      annotator={annotator}
      assignment={assignment}
      sequence={sequence}
      read={read}
      onRetry={retry}
      actions={actions}
      scope={scope}
      onNext={onNext}
      noticeSlot={noticeSlot}
    />
  );
}

function SequenceAnswer({
  annotator,
  assignment,
  sequence,
  read,
  onRetry,
  actions,
  scope,
  onNext,
  noticeSlot,
}: {
  readonly annotator: string;
  readonly assignment: string;
  readonly sequence: SequenceToAnswer;
  readonly read: FieldsRead;
  readonly onRetry: () => void;
  readonly actions: OtherActions;
  readonly scope: RefObject<HTMLElement | null>;
  readonly onNext: () => void;
  readonly noticeSlot: HTMLElement | null;
}): ReactNode {
  const fields: readonly FieldToAnswer[] | undefined =
    read.kind === 'ready' ? read.value : undefined;
  // The first animal starts selected; a person or a vehicle takes no field and is never selected.
  const [selected, setSelected] = useState<readonly string[]>(() =>
    sequence.tracks
      .filter(isAnimal)
      .slice(0, 1)
      .map((track) => track.track),
  );
  // What she marked on top of her saved answers; undefined until her first choice, so a read of
  // the fields that ends later still shows the answers she saved.
  const [edited, setEdited] = useState<AnswerDraft | undefined>(undefined);
  const saved = useMemo(
    () => (fields === undefined ? EMPTY_DRAFT : draftOfSavedAnswers(sequence.tracks, fields)),
    [fields, sequence.tracks],
  );
  const draft = edited ?? saved;
  // The counts she raised above the tracks of a species (UC-02 step 3, E5): her saved counts until
  // she changes one, as for the draft.
  const [editedRaised, setRaised] = useState<RaisedCounts | undefined>(undefined);
  const savedRaised = useMemo(
    () => (fields === undefined ? NO_RAISED : raisedOfSavedAnswers(saved, sequence.tracks, fields)),
    [fields, saved, sequence.tracks],
  );
  const raised = editedRaised ?? savedRaised;
  const body = useRef<HTMLDivElement | null>(null);
  const animals = useMemo(() => sequence.tracks.filter(isAnimal), [sequence.tracks]);
  const speciesField = fields === undefined ? undefined : speciesFieldOf(fields);
  const groupsOf = (from: AnswerDraft) =>
    speciesField === undefined ? [] : speciesGroups(from, animals, speciesField);
  const line =
    fields === undefined ? undefined : fieldLine(fields, sequence.fields, draft, sequence.tracks);
  const toFlag = fields === undefined ? [] : fieldsToFlag(fields, sequence.fields);
  const {
    state,
    saved: confirmation,
    save,
    confirm,
    review,
    dismiss,
  } = useSaveAnswer(annotator, assignment, sequence.sequence);
  const timeOnScreen = useTimeOnScreen();
  const change = (next: AnswerDraft): void => {
    dismiss();
    setEdited(next);
    // A count that the tracks reached, or whose species no animal holds now, is no raise.
    setRaised(keepRaised(raised, groupsOf(next)));
  };
  // «Listo, siguiente» waits for the fields, since its answer names them. «No hay animal» names
  // none, but it waits too, so the two acts that end her work show together with the line of
  // fields and the footer does not change while the panel loads. A sequence with no animal has
  // nothing to label, so only «No hay animal» answers it (UC-02 step 3).
  const hasAnimal = animals.length > 0;
  const done =
    fields === undefined || !hasAnimal
      ? undefined
      : (): void => {
          const answer = answerOfDraft(sequence, fields, draft, timeOnScreen(), raised);
          if (answer !== undefined) {
            save('done', answer);
          }
        };
  const blank =
    fields === undefined
      ? undefined
      : (): void => {
          save('blank', blankAnswer(sequence, timeOnScreen()));
        };
  // «Duda» flags the species of the selected animals that have no answer yet (UC-02 V2). It waits
  // while nothing is selected or every selected animal has an answer, so a press never does
  // nothing, and a sequence with no animal or no species to flag has no «Duda» at all.
  const flagged = flagUnanswered(draft, selected, toFlag);
  const nothingToFlag = flagged === draft;
  const doubt =
    toFlag.length === 0 || !hasAnimal
      ? undefined
      : (): void => {
          change(flagged);
        };
  useKeys(scope, {
    [FOOTER_KEYS.done.toLowerCase()]: done,
    [FOOTER_KEYS.doubt.toLowerCase()]: nothingToFlag ? undefined : doubt,
    [FOOTER_KEYS.blank.toLowerCase()]: blank,
  });
  return (
    <>
      <div ref={body} className="annotate__panel-body">
        {fields === undefined ? (
          <FieldsState read={read} onRetry={onRetry} />
        ) : (
          <AnswerPanel
            tracks={sequence.tracks}
            fields={fields}
            statuses={sequence.fields}
            selected={selected}
            onSelectedChange={setSelected}
            draft={draft}
            onDraftChange={change}
            raised={raised}
            onRaisedChange={(next) => {
              dismiss();
              setRaised(next);
            }}
          />
        )}
      </div>
      <SequenceFooter
        {...actions}
        onDone={done}
        onDoubt={doubt}
        doubtDisabled={nothingToFlag}
        onBlank={blank}
        fields={line}
        problem={state.kind === 'failed' ? state.message : undefined}
        saving={state.kind === 'saving' ? state.act : undefined}
      />
      {state.kind === 'broken' && fields !== undefined ? (
        <CheckNotice text={blockedNotice(state.errors, fields, toFlag)} slot={noticeSlot} />
      ) : null}
      {state.kind === 'second look' ? (
        <SecondLookDialog
          texts={secondLookTexts(
            raisedLines(
              raisedCountsOf(raised, groupsOf(draft)),
              (species) =>
                groupsOf(draft).find((group) => group.species === species)?.tracks.length ?? 0,
              speciesField,
            ),
          )}
          onKeep={confirm}
          onReview={review}
          returnTo={() => body.current?.querySelector<HTMLElement>('[data-raised-control]') ?? null}
        />
      ) : null}
      {confirmation === undefined ? null : (
        <SavedDialog
          saved={confirmation}
          fields={fields ?? []}
          tracks={sequence.tracks}
          onNext={onNext}
        />
      )}
    </>
  );
}

function FieldsState({
  read,
  onRetry,
}: {
  readonly read: FieldsRead;
  readonly onRetry: () => void;
}): ReactNode {
  if (read.kind === 'failed') {
    return (
      <div className="answer-panel answer-panel--state">
        <p role="alert" className="answer-state__text">
          {ANSWER_TEXTS.readFailed} {read.message}
        </p>
        <Button variant={ButtonVariant.Secondary} onClick={onRetry}>
          {ANSWER_TEXTS.retry}
        </Button>
      </div>
    );
  }
  return (
    <div className="answer-panel answer-panel--state" role="status">
      <p className="answer-state__text">{ANSWER_TEXTS.loading}</p>
    </div>
  );
}
