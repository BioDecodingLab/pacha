/**
 * The area beside the canvas: the answer panel with the fields of her batch, and the fixed
 * footer under it (UC-02 step 3).
 *
 * The area stays on screen while she moves from one sequence to the next, so the fields of the
 * batch are read once for the assignment. The part that holds her selection and her marks starts
 * again for each sequence, since the marks belong to one sequence.
 */

import { type ReactNode, useMemo, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import {
  type AnswerDraft,
  draftOfSavedAnswers,
  EMPTY_DRAFT,
  fieldLine,
  type FieldToAnswer,
  isAnimal,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { AnswerPanel } from './AnswerPanel.tsx';
import { type SequenceActions, SequenceFooter } from './SequenceFooter.tsx';
import type { SequenceToAnswer } from './sequence-view.ts';
import { type FieldsRead, useFieldsToAnswer } from './use-fields-to-answer.ts';

/** What the area needs. */
export interface AnswerAreaProps extends SequenceActions {
  /** The person who annotates. */
  readonly annotator: string;
  /** Her assignment on the batch. */
  readonly assignment: string;
  /** The sequence on the canvas, or null while none shows. */
  readonly sequence: SequenceToAnswer | null;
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
      sequence={sequence}
      read={read}
      onRetry={retry}
      actions={actions}
    />
  );
}

function SequenceAnswer({
  sequence,
  read,
  onRetry,
  actions,
}: {
  readonly sequence: SequenceToAnswer;
  readonly read: FieldsRead;
  readonly onRetry: () => void;
  readonly actions: SequenceActions;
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
  const line =
    fields === undefined ? undefined : fieldLine(fields, sequence.fields, draft, sequence.tracks);
  return (
    <>
      <div className="annotate__panel-body">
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
            onDraftChange={setEdited}
          />
        )}
      </div>
      <SequenceFooter {...actions} fields={line} />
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
