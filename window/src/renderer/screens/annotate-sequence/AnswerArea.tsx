/**
 * The area beside the canvas: the answer panel with the fields of her batch, and the fixed
 * footer under it, whose «Listo, siguiente» and «No hay animal» save her answer (UC-02 steps 3
 * and 4).
 *
 * The area stays on screen while she moves from one sequence to the next, so the fields of the
 * batch are read once for the assignment. The part that holds her selection, her marks and the
 * save starts again for each sequence, since the marks and the save belong to one sequence.
 */

import { type ReactNode, type RefObject, useEffect, useMemo, useRef, useState } from 'react';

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
  trackName,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { AnswerPanel } from './AnswerPanel.tsx';
import { CheckNotice } from './CheckNotice.tsx';
import { PreparingCard } from './Preparing.tsx';
import { PreviewDialog } from './PreviewDialog.tsx';
import { PREPARING_TEXTS } from './proposal-texts.ts';
import { type AcceptedDraft, acceptedOfSaved, keepAccepted } from './proposals.ts';
import { BlindCard, ProposalsCard } from './ProposalsCard.tsx';
import {
  keepRaised,
  NO_RAISED,
  raisedCountsOf,
  raisedOfSavedAnswers,
  type RaisedCounts,
} from './raised-counts.ts';
import type { RecomputedProposal } from './recompute.ts';
import { RecomputeStatus } from './RecomputeStatus.tsx';
import { SavedDialog } from './SavedDialog.tsx';
import { SecondLookDialog } from './SecondLookDialog.tsx';
import { answerOfDraft, blankAnswer } from './save-answer.ts';
import { FOOTER_KEYS, type SequenceActions, SequenceFooter } from './SequenceFooter.tsx';
import type { SequenceToAnswer } from './sequence-view.ts';
import { type FieldsRead, useFieldsToAnswer } from './use-fields-to-answer.ts';
import { useCardActs } from './use-card-acts.ts';
import { useKeys } from './use-keys.ts';
import type { RecomputeOutcome } from './use-recompute.ts';
import { useSaveAnswer } from './use-save-answer.ts';
import { useTimeOnScreen } from './use-time-on-screen.ts';
import type { PreparationProgress, StagesUnread } from './use-shown-sequence.ts';

/**
 * The acts that the opening screen gives; the area owns the three acts that change her answer,
 * «Listo, siguiente», «Duda» and «No hay animal».
 */
type OtherActions = Omit<SequenceActions, 'onDone' | 'onDoubt' | 'onBlank'>;

/** What the area needs of the preparation of the sequence and of her removals from it. */
export interface PreparationProps {
  /** The stages of the preparation while this computer runs them. */
  readonly preparation?: PreparationProgress | undefined;
  /** Set while the unread stages of the preparation hold the save (UC-02 E7.2). */
  readonly unread?: StagesUnread | undefined;
  /** Whether the core may hold proposals of the sequence that the screen has not read. */
  readonly behind?: boolean | undefined;
  /** Removes an animal with its track; gives why the core refused (UC-02 V5). */
  readonly onRemoveAnimal?: ((track: string) => Promise<string | undefined>) | undefined;
  /** Receives what she marked and her fields, from which the stage labels its boxes. */
  readonly onMarked?: ((marked: MarkedSequence) => void) | undefined;
  /** The results of her recomputes of the sequence (UC-02 V16). */
  readonly made?: readonly RecomputedProposal[] | undefined;
  /** Where the recompute that she asked for stands (UC-02 V16). */
  readonly recompute?: RecomputeOutcome | undefined;
  /** Why the core refused her last recompute, once its dialog is closed. */
  readonly refusal?: string | undefined;
}

/** What she marked on one sequence, with the fields that name it. */
export interface MarkedSequence {
  /** The sequence. */
  readonly sequence: string;
  /** What she marked. */
  readonly draft: AnswerDraft;
  /** The fields that she answers, once they are read. */
  readonly fields: readonly FieldToAnswer[];
}

/** What the area needs. */
export interface AnswerAreaProps extends OtherActions, PreparationProps {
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
  preparation,
  unread,
  behind,
  onRemoveAnimal,
  onMarked,
  made,
  recompute,
  refusal,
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
      preparation={preparation}
      unread={unread}
      behind={behind}
      onRemoveAnimal={onRemoveAnimal}
      onMarked={onMarked}
      made={made}
      recompute={recompute}
      refusal={refusal}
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
  preparation,
  unread,
  behind = false,
  onRemoveAnimal,
  onMarked,
  made,
  recompute = 'idle',
  refusal,
}: PreparationProps & {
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
  const animals = useMemo(() => sequence.tracks.filter(isAnimal), [sequence.tracks]);
  // The first animal starts selected, once one shows, since the tracks of a sequence still in
  // preparation come later; a person or a vehicle takes no field and is never selected.
  const [picked, setSelected] = useState<readonly string[] | undefined>(undefined);
  const selected = useMemo(
    () =>
      picked === undefined
        ? animals.slice(0, 1).map((track) => track.track)
        : picked.filter((one) => animals.some((track) => track.track === one)),
    [picked, animals],
  );
  // What she marked on top of her saved answers, with the values she accepted from a model;
  // undefined until her first choice, so a read of the fields that ends later still shows the
  // answers she saved.
  const [edited, setEdited] = useState<AcceptedDraft | undefined>(undefined);
  const saved = useMemo(
    (): AcceptedDraft => ({
      draft: fields === undefined ? EMPTY_DRAFT : draftOfSavedAnswers(sequence.tracks, fields),
      accepted: acceptedOfSaved(sequence.tracks),
    }),
    [fields, sequence.tracks],
  );
  const marks = edited ?? saved;
  const draft = marks.draft;
  // The acceptance answers of the core arrive later, so they write into the marks of that moment.
  const latest = useRef(marks);
  useEffect(() => {
    latest.current = marks;
  }, [marks]);
  // The counts she raised above the tracks of a species (UC-02 step 3, E5): her saved counts until
  // she changes one, as for the draft.
  const [editedRaised, setRaised] = useState<RaisedCounts | undefined>(undefined);
  const savedRaised = useMemo(
    () =>
      fields === undefined ? NO_RAISED : raisedOfSavedAnswers(saved.draft, sequence.tracks, fields),
    [fields, saved, sequence.tracks],
  );
  const raised = editedRaised ?? savedRaised;
  const body = useRef<HTMLDivElement | null>(null);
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
  const write = (next: AcceptedDraft): void => {
    dismiss();
    latest.current = next;
    setEdited(next);
    // A count that the tracks reached, or whose species no animal holds now, is no raise. An
    // answer of the core writes later, so the counts are those of that moment.
    setRaised((earlier) => keepRaised(earlier ?? savedRaised, groupsOf(next.draft)));
  };
  useEffect(() => {
    if (fields !== undefined) {
      onMarked?.({ sequence: sequence.sequence, draft, fields });
    }
  }, [onMarked, sequence.sequence, draft, fields]);
  const change = (next: AnswerDraft): void => {
    write({ draft: next, accepted: keepAccepted(latest.current.accepted, next) });
  };
  const [previewed, setPreviewed] = useState<string | undefined>(undefined);
  const { waiting, problem, accept, remove, setAside } = useCardActs({
    annotator,
    assignment,
    sequence,
    fields,
    latest,
    write,
    panel: body,
    onRemoveAnimal,
    onNext,
    behind,
  });
  const preparing = preparation !== undefined;
  // The footer offers «Luego» and says what it waits for while the sequence is prepared, and
  // where the core refused to say whether it is.
  const pending = preparing || unread === 'refused';
  // A save before the core answers would leave out what she accepts or removes, and a save
  // before it says that every stage ended would leave out what a stage still brings.
  const unready = preparing || unread !== undefined || waiting;
  const acceptSelected = (): void => {
    void accept(
      selected.map((track) => ({
        scope: 'AnimalValues',
        track,
        field: null,
        value: null,
        model: null,
      })),
    );
  };
  const choose = (track: string, field: string): void => {
    setSelected([track]);
    const card = body.current?.querySelector<HTMLElement>(`[data-field="${field}"]`);
    card?.scrollIntoView({ block: 'nearest' });
    card?.querySelector<HTMLElement>('input, button')?.focus();
  };
  // «Listo, siguiente» waits for the fields, since its answer names them. «No hay animal» names
  // none, but it waits too, so the two acts that end her work show together with the line of
  // fields and the footer does not change while the panel loads. A sequence with no animal has
  // nothing to label, so only «No hay animal» answers it (UC-02 step 3). While it is prepared
  // its tracks may still come, so frame 143:14526 draws «Listo, siguiente» and «Duda» disabled.
  const hasAnimal = animals.length > 0;
  const offersAnimalActs = hasAnimal || pending;
  const done =
    fields === undefined || !offersAnimalActs
      ? undefined
      : (): void => {
          const answer = answerOfDraft(
            sequence,
            fields,
            draft,
            timeOnScreen(),
            raised,
            marks.accepted,
          );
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
    toFlag.length === 0 || !offersAnimalActs
      ? undefined
      : (): void => {
          change(flagged);
        };
  // At «Luego» on a sequence still in preparation, sets it aside with what she marked (UC-02
  // E7). The core returns it at the end of the batch unless she accepted a value, which counts
  // the sequence as answered. Once the sequence is ready, «Luego» is the host's act.
  const later = (): void => {
    const marked =
      fields === undefined
        ? undefined
        : answerOfDraft(sequence, fields, draft, timeOnScreen(), raised, marks.accepted);
    void setAside(marked ?? { ...blankAnswer(sequence, timeOnScreen()), blank: false });
  };
  const hasProposals = sequence.proposals.length > 0;
  const previewedTrack = sequence.tracks.find((one) => one.track === previewed);
  useKeys(scope, {
    [FOOTER_KEYS.done.toLowerCase()]: unready ? undefined : done,
    [FOOTER_KEYS.doubt.toLowerCase()]: nothingToFlag || unready ? undefined : doubt,
    [FOOTER_KEYS.blank.toLowerCase()]: unready ? undefined : blank,
    enter: acceptSelected,
  });
  const lead = (): ReactNode => {
    if (sequence.blind) {
      return <BlindCard />;
    }
    return (
      <>
        <RecomputeStatus outcome={recompute} refusal={refusal} />
        {preparation === undefined ? null : <PreparingCard progress={preparation} />}
        {hasProposals && fields !== undefined ? (
          <ProposalsCard
            tracks={sequence.tracks}
            proposals={sequence.proposals}
            fields={fields}
            statuses={sequence.fields}
            raised={raised}
            draft={draft}
            accepted={marks.accepted}
            busy={waiting}
            problem={problem}
            onAccept={(acceptance) => {
              void accept([acceptance]);
            }}
            onPreview={setPreviewed}
            onRemove={(track) => {
              void remove(track);
            }}
            onChoose={choose}
            made={made}
          />
        ) : null}
      </>
    );
  };
  return (
    <>
      <div ref={body} className="annotate__panel-body" tabIndex={-1}>
        {fields === undefined ? (
          <FieldsState read={read} onRetry={onRetry} />
        ) : (
          <AnswerPanel
            lead={lead()}
            tracks={sequence.tracks}
            fields={fields}
            statuses={sequence.fields}
            preparing={preparing}
            awaitingTracks={preparation?.stages.some(
              (stage) => stage.stage === 'Tracker' && !stage.done,
            )}
            stagesUnread={unread !== undefined}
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
        onLater={pending ? later : actions.onLater}
        laterDisabled={waiting}
        saveDisabled={unready}
        fields={
          pending
            ? {
                answered: line?.answered.length ? line.answered : [PREPARING_TEXTS.nothingYet],
                missing: [PREPARING_TEXTS.stagesToEnd],
              }
            : line
        }
        problem={
          state.kind === 'failed'
            ? state.message
            : ((hasProposals ? undefined : problem) ??
              (unread === 'refused' ? PREPARING_TEXTS.unreadable : undefined))
        }
        saving={state.kind === 'saving' ? state.act : undefined}
      />
      {previewedTrack === undefined ? null : (
        <PreviewDialog
          annotator={annotator}
          sequence={sequence.sequence}
          track={previewedTrack.track}
          animal={trackName(previewedTrack, sequence.tracks.indexOf(previewedTrack))}
          media={sequence.media}
          returnTo={() =>
            body.current?.querySelector<HTMLElement>(
              `[data-track="${previewedTrack.track}"] [data-preview]`,
            ) ?? body.current
          }
          onClose={() => {
            setPreviewed(undefined);
          }}
        />
      )}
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
