/**
 * The area beside the canvas: the answer panel with the fields of her batch, and the fixed
 * footer under it, whose «Listo, siguiente» and «No hay animal» save her answer (UC-02 steps 3
 * and 4).
 *
 * The area stays on screen while she moves from one sequence to the next, so the fields of the
 * batch are read once for the assignment. The part that holds her selection, her marks and the
 * save starts again for each sequence, since the marks and the save belong to one sequence.
 */

import { Tabs } from 'radix-ui';
import {
  type ReactNode,
  type RefObject,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { blockedNotice, raisedLines, secondLookTexts } from './answer-checks.ts';
import {
  type AnswerDraft,
  chooseValue,
  draftOfSavedAnswers,
  EMPTY_DRAFT,
  fieldLine,
  markDoubts,
  type FieldToAnswer,
  fieldsToFlag,
  isAnimal,
  speciesFieldOf,
  speciesGroups,
  trackName,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { COMMENT_TEXTS } from './changes-texts.ts';
import { CommentBox, type CommentDraft, NO_COMMENT } from './CommentBox.tsx';
import { type DoubtChoice, DoubtDialog } from './DoubtDialog.tsx';
import { AnswerPanel } from './AnswerPanel.tsx';
import {
  rangedFieldsOf,
  type BehaviourSpans,
  type BehaviourStretch,
  spansOfSaved,
  valuesOn,
} from './behaviour-spans.ts';
import {
  draftWith,
  keptSpans,
  type MarksChange,
  type MarksPort,
  marksOf,
  spansWith,
  steppedMarks,
} from './track-marks.ts';
import { CheckNotice } from './CheckNotice.tsx';
import { saveFailure } from './failure.ts';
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
import { answerOfDraft, blankAnswer, type SequenceAnswer as Answer } from './save-answer.ts';
import { FOOTER_KEYS, type SequenceActions, SequenceFooter } from './SequenceFooter.tsx';
import type { SequenceToAnswer } from './sequence-view.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import { type FieldsRead, useFieldsToAnswer } from './use-fields-to-answer.ts';
import { useCardActs } from './use-card-acts.ts';
import { useKeys } from './use-keys.ts';
import { useLoaded } from '../surveys/loading.ts';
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
  /** Whether an act on boxes still runs, which holds her saves until the core answers. */
  readonly acting?: boolean | undefined;
  /** Receives what she marked and her fields, from which the stage labels its boxes. */
  readonly onMarked?: ((marked: MarkedSequence) => void) | undefined;
  /** The results of her recomputes of the sequence (UC-02 V16). */
  readonly made?: readonly RecomputedProposal[] | undefined;
  /** Where the recompute that she asked for stands (UC-02 V16). */
  readonly recompute?: RecomputeOutcome | undefined;
  /** Why the core refused her last recompute, once its dialog is closed. */
  readonly refusal?: string | undefined;
  /** Raised at each change of the notices list, so the fields are read again (UC-02 E15). */
  readonly fieldsVersion?: number | undefined;
  /** Receives the names of fields that the new read no longer holds (UC-02 E15). */
  readonly onRestricted?: ((names: readonly string[]) => void) | undefined;
}

/** What she marked on one sequence, with the fields that name it. */
export interface MarkedSequence {
  /** The sequence. */
  readonly sequence: string;
  /** What she marked. */
  readonly draft: AnswerDraft;
  /** The fields that she answers, once they are read. */
  readonly fields: readonly FieldToAnswer[];
  /** The stretches of behaviour that she marked (UC-02 V13). */
  readonly spans: BehaviourSpans;
  /** The counts that she raised above the tracks of a species. */
  readonly raised: RaisedCounts;
  /** The values that she accepted from a model, which keep the model's name. */
  readonly accepted: AcceptedDraft['accepted'];
  /** Whether she changed anything on the sequence since it showed, which a wait must not lose. */
  readonly touched: boolean;
  /** The comment that she reviewed and kept, or null. */
  readonly comment: string | null;
  /** Her camera setup mark. */
  readonly cameraSetup: boolean;
  /** Reads how long the sequence has been on her screen so far, in milliseconds. */
  readonly timeOnScreen: () => number;
}

/** What the timeline asks of the answer, which this area holds. */
export interface AnswerHandle extends MarksPort {
  /**
   * Adds a behaviour to a track's answer, on a stretch or on the whole track (UC-02 V13). Gives
   * what it changed, for undo, or nothing when no field offers the value.
   */
  readonly markBehaviour: (
    track: string,
    value: string,
    stretch: Omit<BehaviourStretch, 'behaviour'> | undefined,
  ) => MarksChange | undefined;
  /** Moves the ends of the behaviour stretch at a place in the track's list (D-299). */
  readonly moveBehaviour: (
    track: string,
    place: number,
    ends: Omit<BehaviourStretch, 'behaviour'>,
  ) => MarksChange | undefined;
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
  /** The marked animals, which the timeline and the panel share where she can change boxes. */
  readonly picked?: readonly string[] | undefined;
  readonly onPick?: ((picked: readonly string[]) => void) | undefined;
  /** The tab «Pistas y cajas», which shows beside «Etiquetar» where she can change boxes. */
  readonly tracksTab?: ReactNode;
  /** Receives what the timeline may ask of her answer. */
  readonly handle?: RefObject<AnswerHandle | null> | undefined;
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
  picked,
  onPick,
  tracksTab,
  handle,
  fieldsVersion,
  onRestricted,
  acting,
  ...actions
}: AnswerAreaProps): ReactNode {
  const { read, retry } = useFieldsToAnswer(
    annotator,
    assignment,
    sequence?.sequence,
    sequence?.fields ?? [],
    fieldsVersion,
    onRestricted,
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
      acting={acting}
      onRemoveAnimal={onRemoveAnimal}
      onMarked={onMarked}
      made={made}
      recompute={recompute}
      refusal={refusal}
      picked={picked}
      onPick={onPick}
      tracksTab={tracksTab}
      handle={handle}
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
  acting = false,
  onRemoveAnimal,
  onMarked,
  made,
  recompute = 'idle',
  refusal,
  picked: sharedPick,
  onPick,
  tracksTab,
  handle,
}: PreparationProps &
  Pick<AnswerAreaProps, 'acting' | 'picked' | 'onPick' | 'tracksTab' | 'handle'> & {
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
  const [ownPick, setOwnPick] = useState<readonly string[] | undefined>(undefined);
  const picked = sharedPick ?? ownPick;
  const setSelected = onPick ?? setOwnPick;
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
  const [editedSpans, setSpans] = useState<BehaviourSpans | undefined>(undefined);
  const savedSpans = useMemo(() => spansOfSaved(sequence.tracks), [sequence.tracks]);
  const spans = editedSpans ?? savedSpans;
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
  // Why the core refused to clear the proposals before a blank (UC-02 V6).
  const [blankProblem, setBlankProblem] = useState<string | undefined>(undefined);
  const clearing = useRef(false);
  // The footer shows that the clearing is under way, so no save starts between it and the blank.
  const [clearingNow, setClearingNow] = useState(false);
  const write = (next: AcceptedDraft): void => {
    dismiss();
    setBlankProblem(undefined);
    latest.current = next;
    setEdited(next);
    setSpans((edited) => keptSpans(edited ?? savedSpans, next.draft));
    // A count that the tracks reached, or whose species no animal holds now, is no raise. An
    // answer of the core writes later, so the counts are those of that moment.
    setRaised((earlier) => keepRaised(earlier ?? savedRaised, groupsOf(next.draft)));
  };
  const change = (next: AnswerDraft): void => {
    write({ draft: next, accepted: keepAccepted(latest.current.accepted, next) });
  };
  // The field whose choices hold a behaviour.
  const fieldOfBehaviour = (value: string | undefined) =>
    rangedFieldsOf(fields ?? []).find((one) =>
      one.choices.some((choice) => choice.value === value),
    );
  // The marks of an animal as an act found or left them, which undo and redo compare: the value
  // of the field goes with its stretches, so that neither returns without the other (D-688).
  const behaviourMarks = (track: string, field: string, held: readonly BehaviourStretch[]) => ({
    [track]: { values: { [field]: latest.current.draft[track]?.[field] }, spans: held },
  });
  useImperativeHandle(handle, () => ({
    markBehaviour: (track, value, stretch) => {
      const field = fieldOfBehaviour(value);
      if (field === undefined) {
        return undefined;
      }
      const before = behaviourMarks(track, field.field, spans[track] ?? []);
      // Choosing a value that she already holds would unmark it.
      if (!valuesOn(latest.current.draft, track, field.field).includes(value)) {
        change(chooseValue(latest.current.draft, [track], field, value));
      }
      // With no marked stretch she means the whole track, so the value's stretches go (V13.1).
      const held =
        stretch === undefined
          ? (spans[track] ?? []).filter((span) => span.behaviour !== value)
          : [...(spans[track] ?? []), { behaviour: value, ...stretch }];
      setSpans((edited) => ({ ...(edited ?? savedSpans), [track]: held }));
      return { before, after: behaviourMarks(track, field.field, held) };
    },
    snapshot: (tracks) => marksOf(latest.current.draft, spans, tracks),
    restore: (step) => {
      const present = marksOf(latest.current.draft, spans, Object.keys(step.to));
      const written = steppedMarks(present, step, fields ?? []);
      change(draftWith(latest.current.draft, written));
      setSpans((edited) => spansWith(edited ?? savedSpans, written));
    },
    moveBehaviour: (track, place, ends) => {
      const held = spans[track] ?? [];
      const field = fieldOfBehaviour(held[place]?.behaviour);
      if (field === undefined) {
        return undefined;
      }
      const moved = held.map((span, at) => (at === place ? { ...span, ...ends } : span));
      setSpans((edited) => ({ ...(edited ?? savedSpans), [track]: moved }));
      return {
        before: behaviourMarks(track, field.field, held),
        after: behaviourMarks(track, field.field, moved),
      };
    },
  }));
  const [previewed, setPreviewed] = useState<string | undefined>(undefined);
  const [doubting, setDoubting] = useState(false);
  // Both stay undefined until her first act on them, as `edited` and `editedRaised` do.
  const [herComment, setComment] = useState<CommentDraft | undefined>(undefined);
  const comment = herComment ?? NO_COMMENT;
  const [herSetupMark, setCameraSetup] = useState<boolean | undefined>(undefined);
  const cameraSetup = herSetupMark ?? false;
  // Each choice in the fields sets `editedRaised` too, through `write`, so it stands for `edited`.
  // A stretch that she moves, or marks for a value that she already holds, changes `editedSpans`
  // alone. Without `editedSpans` in this list, a wait for a file would take that change away
  // (UC-02 E3, V13).
  const touched = [editedRaised, editedSpans, herComment, herSetupMark].some(
    (one) => one !== undefined,
  );
  useEffect(() => {
    if (fields !== undefined) {
      onMarked?.({
        sequence: sequence.sequence,
        draft,
        fields,
        spans,
        raised,
        accepted: marks.accepted,
        touched,
        comment: comment.kept,
        cameraSetup,
        timeOnScreen,
      });
    }
  }, [
    onMarked,
    sequence.sequence,
    draft,
    fields,
    spans,
    raised,
    marks.accepted,
    touched,
    comment.kept,
    cameraSetup,
    timeOnScreen,
  ]);
  const api = useLocalApi();
  const people = useLoaded<number>(async () => {
    const result = await api.call('/annotation/get_people_in_sequence', {
      annotator,
      sequence: sequence.sequence,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer.people_count }
      : { kind: 'failed', message: '' };
  }, sequence.sequence);
  const withPeople =
    sequence.tracks.some((track) => track.observation_type === 'person') ||
    (people.kind === 'ready' && people.value > 0);
  // What travels with the fields: her comment and the camera setup mark (UC-02 V20 and V8).
  const extras = (answer: Answer): Answer => ({
    ...answer,
    comment: comment.kept,
    marked_camera_setup: cameraSetup,
  });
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
  // A save before the core answers would leave out what she accepts, removes or changes on the
  // boxes, and a save before it says that every stage ended would leave out what a stage still
  // brings.
  const unready = preparing || unread !== undefined || waiting || acting;
  // While the box of her comment is open, no act saves an answer without it (UC-02 V20).
  const writing = comment.written !== null;
  const held = unready || writing || clearingNow;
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
  const saveDraft = (marked: AnswerDraft): void => {
    if (fields === undefined) {
      return;
    }
    const answer = answerOfDraft(
      sequence,
      fields,
      marked,
      timeOnScreen(),
      raised,
      keepAccepted(marks.accepted, marked),
      spans,
    );
    if (answer !== undefined) {
      save('done', extras(answer));
    }
  };
  const done =
    fields === undefined || !offersAnimalActs
      ? undefined
      : (): void => {
          saveDraft(draft);
        };
  // With proposals, the proposals are cleared before the blank is saved, so none of them stays
  // on her work (UC-02 V6 step 1). A refusal to clear saves nothing.
  const answerBlank = async (): Promise<void> => {
    if (sequence.proposals.length > 0) {
      clearing.current = true;
      setClearingNow(true);
      const cleared = await api.call('/annotation/clear_proposals', {
        annotator,
        sequence: sequence.sequence,
      });
      clearing.current = false;
      setClearingNow(false);
      if (cleared.outcome !== CallOutcome.Done) {
        setBlankProblem(saveFailure(cleared));
        return;
      }
    }
    setBlankProblem(undefined);
    save('blank', extras(blankAnswer(sequence, timeOnScreen())));
  };
  const blank =
    fields === undefined
      ? undefined
      : (): void => {
          if (!clearing.current) {
            void answerBlank();
          }
        };
  // «Duda» asks which of the fields she doubts (UC-02 V4). It waits while no animal is selected,
  // so a press never does nothing, and a sequence with no animal or no field to flag has none.
  const nothingToFlag = selected.length === 0;
  const doubt =
    toFlag.length === 0 || !offersAnimalActs
      ? undefined
      : (): void => {
          setDoubting(true);
        };
  const sendDoubt = (choice: DoubtChoice): void => {
    if (fields === undefined) {
      return;
    }
    const marked = markDoubts(
      draft,
      selected,
      choice.fields,
      choice.all ? toFlag : [],
      choice.words,
    );
    change(marked);
    setDoubting(false);
    // With nothing left to answer, the doubt goes to the experts at once; else she answers the
    // rest and presses «Listo, siguiente» (UC-02 V4 steps 3 and 4).
    const rest = fieldLine(fields, sequence.fields, marked, sequence.tracks);
    if (rest?.missing.length === 0 && !unready) {
      saveDraft(marked);
    }
  };
  // At «Luego» on a sequence still in preparation, sets it aside with what she marked (UC-02
  // E7). The core returns it at the end of the batch unless she accepted a value, which counts
  // the sequence as answered. Once the sequence is ready, «Luego» is the host's act.
  const later = (): void => {
    const marked =
      fields === undefined
        ? undefined
        : answerOfDraft(sequence, fields, draft, timeOnScreen(), raised, marks.accepted, spans);
    void setAside(extras(marked ?? { ...blankAnswer(sequence, timeOnScreen()), blank: false }));
  };
  const hasProposals = sequence.proposals.length > 0;
  const previewedTrack = sequence.tracks.find((one) => one.track === previewed);
  useKeys(scope, {
    [FOOTER_KEYS.done.toLowerCase()]: held ? undefined : done,
    [FOOTER_KEYS.doubt.toLowerCase()]: nothingToFlag || held ? undefined : doubt,
    [FOOTER_KEYS.blank.toLowerCase()]: held ? undefined : blank,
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
            busy={waiting || acting}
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
  const labelPanel = (
    <div ref={body} className="annotate__panel-body" tabIndex={-1}>
      {fields === undefined ? (
        <FieldsState read={read} onRetry={onRetry} />
      ) : (
        <AnswerPanel
          tabbed={tracksTab !== undefined}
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
          setup={
            withPeople ? (
              <label className="answer-note change-setup">
                <input
                  type="checkbox"
                  checked={cameraSetup}
                  onChange={(event) => {
                    setCameraSetup(event.target.checked);
                  }}
                />
                {COMMENT_TEXTS.cameraSetup}
              </label>
            ) : null
          }
          extra={
            <CommentBox
              annotator={annotator}
              sequence={sequence.sequence}
              comment={comment}
              onChange={setComment}
            />
          }
        />
      )}
    </div>
  );
  return (
    <>
      {tracksTab === undefined ? (
        labelPanel
      ) : (
        <Tabs.Root className="annotate-tabs" defaultValue="label">
          <Tabs.List className="annotate-tabs__list" aria-label={TRACK_TEXTS.tabs}>
            <Tabs.Trigger className="annotate-tabs__tab" value="label">
              {TRACK_TEXTS.labelTab}
            </Tabs.Trigger>
            <Tabs.Trigger className="annotate-tabs__tab" value="tracks">
              {TRACK_TEXTS.tracksTab}
            </Tabs.Trigger>
          </Tabs.List>
          <Tabs.Content className="annotate-tabs__content" value="label" forceMount>
            {labelPanel}
          </Tabs.Content>
          <Tabs.Content className="annotate-tabs__content" value="tracks">
            <div className="annotate__panel-body">{tracksTab}</div>
          </Tabs.Content>
        </Tabs.Root>
      )}
      <SequenceFooter
        {...actions}
        onDone={done}
        onDoubt={doubt}
        doubtDisabled={nothingToFlag}
        onBlank={blank}
        onLater={pending ? later : actions.onLater}
        laterDisabled={waiting || acting}
        saveDisabled={held}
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
            : (blankProblem ??
              (hasProposals ? undefined : problem) ??
              (unread === 'refused' ? PREPARING_TEXTS.unreadable : undefined))
        }
        saving={clearingNow ? 'blank' : state.kind === 'saving' ? state.act : undefined}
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
      {doubting ? (
        <DoubtDialog
          fields={toFlag}
          onSend={sendDoubt}
          onClose={() => {
            setDoubting(false);
          }}
        />
      ) : null}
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
          overrodeProposals={hasProposals}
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
