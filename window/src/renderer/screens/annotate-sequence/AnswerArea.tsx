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
  useEffectEvent,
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
import { durationMs } from './duration.ts';
import { workAsBrought, withOpeningMarks, workOfSequence } from './kept-work.ts';
import { REVISE_TEXTS } from './revise-texts.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { COMMENT_TEXTS } from './changes-texts.ts';
import { CommentBox, type CommentDraft, NO_COMMENT } from './CommentBox.tsx';
import { type DoubtChoice, DoubtDialog } from './DoubtDialog.tsx';
import { AnswerPanel } from './AnswerPanel.tsx';
import {
  type HistoryPort,
  type PanelChange,
  panelChange,
  type PanelState,
  settledState,
  steppedPanel,
} from './panel-history.ts';
import {
  rangedFieldsOf,
  type BehaviourSpans,
  type BehaviourStretch,
  spansOfSaved,
  valuesOn,
} from './behaviour-spans.ts';
import {
  acceptedWith,
  draftWith,
  type MarksChange,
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
import { useKeepWork, type WorkKeeping } from './use-keep-work.ts';
import { useTimeOnScreen } from './use-time-on-screen.ts';
import type { PreparationProgress, StagesUnread } from './use-shown-sequence.ts';

/**
 * The acts that the opening screen gives; the area owns the four acts that act on her answer,
 * «Listo, siguiente», «Duda», «No hay animal» and «Luego».
 */
type OtherActions = Omit<SequenceActions, 'onDone' | 'onDoubt' | 'onBlank' | 'onLater'>;

/** What the area needs of the preparation of the sequence and of her removals from it. */
export interface PreparationProps {
  /** The stages of the preparation while this computer runs them. */
  readonly preparation?: PreparationProgress | undefined;
  /** Set while the unread stages of the preparation hold the save (UC-02 E7.2). */
  readonly unread?: StagesUnread | undefined;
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
  /** Whether the box of her comment is open, whose text is not kept yet. */
  readonly writing: boolean;
  /** Her camera setup mark. */
  readonly cameraSetup: boolean;
  /** Reads how long the sequence has been on her screen so far, in milliseconds. */
  readonly timeOnScreen: () => number;
}

/** What the timeline, the history and the repair ask of the answer, which this area holds. */
export interface AnswerHandle extends HistoryPort {
  /** The keeping of her work, which a repair stops before it sends her work away (UC-02 E1). */
  readonly keeping: Pick<WorkKeeping, 'settle' | 'resume'>;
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
   * Whether she answers an earlier sequence again. She does not set it aside, so the footer offers
   * no «Luego», and the panel keeps no unsaved work of it (UC-02 V10).
   */
  readonly revising?: boolean | undefined;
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
  /**
   * The sequence as it opened, which holds the work that PACHA kept. A later `list_tracks` gives
   * her saved answers alone, and the canvas may hold a copy read before «Luego» (UC-02 V11, E2).
   */
  readonly opened?: SequenceToAnswer | undefined;
  /** How many of her acts on the boxes and tracks of the sequence the core took. */
  readonly boxActs?: number | undefined;
  /**
   * Receives each act of hers in the panel, so that undo and redo reverse it (D-296). A change
   * with the gesture of the one before replaces it, and no change takes that one away.
   */
  readonly onAct?: ((change: PanelChange | undefined, gesture?: symbol) => void) | undefined;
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
  onRemoveAnimal,
  onMarked,
  made,
  recompute,
  refusal,
  picked,
  onPick,
  tracksTab,
  handle,
  opened,
  boxActs,
  onAct,
  revising,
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
      revising={revising}
      noticeSlot={noticeSlot}
      preparation={preparation}
      unread={unread}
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
      opened={opened}
      boxActs={boxActs}
      onAct={onAct}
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
  opened,
  boxActs = 0,
  onAct,
  revising = false,
}: PreparationProps &
  Pick<
    AnswerAreaProps,
    | 'acting'
    | 'picked'
    | 'onPick'
    | 'tracksTab'
    | 'handle'
    | 'opened'
    | 'boxActs'
    | 'onAct'
    | 'revising'
  > & {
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
  // `list_tracks` gives her saved answers alone, so her kept ones come from the opening of the
  // sequence until she changes them (UC-02 V11.2 and E2.1).
  const marked = useMemo(
    () => withOpeningMarks(sequence.tracks, opened),
    [sequence.tracks, opened],
  );
  // The kept work comes from the sequence as it opened too. When the sequence returns after
  // «Luego», the copy on the canvas may be the one read before that press (UC-02 V11.2).
  const keptWork = (opened ?? sequence).kept ?? undefined;
  const saved = useMemo(
    (): AcceptedDraft => ({
      draft: fields === undefined ? EMPTY_DRAFT : draftOfSavedAnswers(marked, fields),
      accepted: acceptedOfSaved(marked),
    }),
    [fields, marked],
  );
  const marks = edited ?? saved;
  const draft = marks.draft;
  // The counts she raised above the tracks of a species (UC-02 step 3, E5): her saved counts until
  // she changes one.
  const [editedRaised, setRaised] = useState<RaisedCounts | undefined>(undefined);
  // Kept work carries its raised counts apart from the tracks (UC-02 V11 and E2). Without it,
  // her saved counts are read from the tracks that the sequence opened with, since a removal
  // takes its animal off `sequence.tracks`, and the count must come back with an undo (D-296).
  // A track that a later stage or a recompute brings carries no saved answer of hers.
  const keptRaised = keptWork?.raised_counts;
  const [openingTracks] = useState(sequence.tracks);
  const savedRaised = useMemo(() => {
    if (keptRaised !== undefined) {
      return Object.fromEntries(keptRaised.map((one) => [one.species, one.count]));
    }
    return fields === undefined
      ? NO_RAISED
      : raisedOfSavedAnswers(draftOfSavedAnswers(openingTracks, fields), openingTracks, fields);
  }, [fields, openingTracks, keptRaised]);
  const raised = editedRaised ?? savedRaised;
  const body = useRef<HTMLDivElement | null>(null);
  const [editedSpans, setSpans] = useState<BehaviourSpans | undefined>(undefined);
  const savedSpans = useMemo(() => spansOfSaved(marked), [marked]);
  const spans = editedSpans ?? savedSpans;
  // Both stay undefined until her first act on them, as `edited` and `editedRaised` do, and
  // until then they show what PACHA kept of her work (UC-02 V11 and E2).
  const [herComment, setComment] = useState<CommentDraft | undefined>(undefined);
  const comment = herComment ?? { ...NO_COMMENT, kept: keptWork?.comment ?? null };
  const [herSetupMark, setCameraSetup] = useState<boolean | undefined>(undefined);
  const cameraSetup = herSetupMark ?? keptWork?.marked_camera_setup ?? false;
  const current: PanelState = {
    draft,
    accepted: marks.accepted,
    spans,
    raised,
    comment: comment.kept,
    cameraSetup,
  };
  // Undo, redo and the timeline ask of her marks between two drawings of the panel, so they read
  // the marks that the latest write left.
  const latest = useRef(current);
  useEffect(() => {
    latest.current = current;
  });
  const speciesField = fields === undefined ? undefined : speciesFieldOf(fields);
  const groupsOf = (from: AnswerDraft) =>
    speciesField === undefined ? [] : speciesGroups(from, animals, speciesField);
  const line =
    fields === undefined ? undefined : fieldLine(fields, sequence.fields, draft, sequence.tracks);
  const toFlag = fields === undefined ? [] : fieldsToFlag(fields, sequence.fields);
  const keeping = useKeepWork(annotator, assignment, sequence.sequence);
  const {
    state,
    saved: confirmation,
    save,
    confirm,
    review,
    dismiss,
  } = useSaveAnswer(annotator, assignment, sequence.sequence, keeping);
  // The time goes on from what PACHA kept with her work, so it counts only the time on screen.
  const timeOnScreen = useTimeOnScreen(durationMs(keptWork?.time_on_screen ?? ''));
  // Why the core refused to clear the proposals before a blank (UC-02 V6).
  const [blankProblem, setBlankProblem] = useState<string | undefined>(undefined);
  const clearing = useRef(false);
  // The footer shows that the clearing is under way, so no save starts between it and the blank.
  const [clearingNow, setClearingNow] = useState(false);
  // Writes her marks and gives them as the panel holds them. Only a choice in the panel gives
  // `found`, her draft as the choice found it, so that a choice that takes a species off its last
  // animal ends the raise. An undo, a redo and an act on boxes or on the timeline leave it out,
  // since the raised count of an animal that returns must wait for it (D-296).
  const apply = (next: PanelState, found?: AnswerDraft): PanelState => {
    const before = latest.current;
    const settled = settledState(next, sequence.tracks, fields ?? [], found);
    dismiss();
    setBlankProblem(undefined);
    latest.current = settled;
    setEdited({ draft: settled.draft, accepted: settled.accepted });
    setSpans(settled.spans);
    setRaised(settled.raised);
    if (settled.comment !== before.comment) {
      setComment((box) => ({ written: box?.written ?? null, kept: settled.comment }));
    }
    if (settled.cameraSetup !== before.cameraSetup) {
      setCameraSetup(settled.cameraSetup);
    }
    return settled;
  };
  // The number that she is typing, with the panel as her first key found it, so that the whole
  // number is one act.
  const typing = useRef<{ readonly gesture: symbol; readonly before: PanelState } | undefined>(
    undefined,
  );
  // An act of hers in the panel, which the history keeps so that undo reverses it (D-296).
  const act = (part: Partial<PanelState>, gesture?: symbol): void => {
    const before = latest.current;
    const started =
      gesture !== undefined && typing.current?.gesture === gesture ? typing.current.before : before;
    typing.current = gesture === undefined ? undefined : { gesture, before: started };
    // Applied before the call, which a panel with no history skips together with its arguments.
    const after = apply({ ...before, ...part }, before.draft);
    onAct?.(panelChange(started, after), gesture);
  };
  // The field whose choices hold a behaviour.
  const fieldOfBehaviour = (value: string | undefined) =>
    rangedFieldsOf(fields ?? []).find((one) =>
      one.choices.some((choice) => choice.value === value),
    );
  // The marks of an animal as an act found or left them, which undo and redo compare: the value
  // of the field goes with its stretches, so that neither returns without the other (D-688), and
  // with its model, so that an accepted value returns as accepted (UC-02 V5.4).
  const behaviourMarks = (track: string, field: string, held: readonly BehaviourStretch[]) => ({
    [track]: {
      values: { [field]: latest.current.draft[track]?.[field] },
      spans: held,
      accepted: latest.current.accepted[track],
    },
  });
  useImperativeHandle(handle, () => ({
    keeping,
    markBehaviour: (track, value, stretch) => {
      const field = fieldOfBehaviour(value);
      if (field === undefined) {
        return undefined;
      }
      const now = latest.current;
      const before = behaviourMarks(track, field.field, now.spans[track] ?? []);
      // Choosing a value that she already holds would unmark it.
      const marked = valuesOn(now.draft, track, field.field).includes(value)
        ? now.draft
        : chooseValue(now.draft, [track], field, value);
      // With no marked stretch she means the whole track, so the value's stretches go (V13.1).
      const held =
        stretch === undefined
          ? (now.spans[track] ?? []).filter((span) => span.behaviour !== value)
          : [...(now.spans[track] ?? []), { behaviour: value, ...stretch }];
      apply({ ...now, draft: marked, spans: { ...now.spans, [track]: held } });
      return { before, after: behaviourMarks(track, field.field, held) };
    },
    snapshot: (tracks) =>
      marksOf(latest.current.draft, latest.current.spans, tracks, latest.current.accepted),
    restore: (step) => {
      const now = latest.current;
      const present = marksOf(now.draft, now.spans, Object.keys(step.to), now.accepted);
      const written = steppedMarks(present, step, fields ?? []);
      apply({
        ...now,
        draft: draftWith(now.draft, written),
        accepted: acceptedWith(now.accepted, written),
        spans: spansWith(now.spans, written),
      });
    },
    restorePanel: (step) => {
      apply(steppedPanel(latest.current, step, sequence.tracks, fields ?? []));
    },
    moveBehaviour: (track, place, ends) => {
      const now = latest.current;
      const held = now.spans[track] ?? [];
      const field = fieldOfBehaviour(held[place]?.behaviour);
      if (field === undefined) {
        return undefined;
      }
      const moved = held.map((span, at) => (at === place ? { ...span, ...ends } : span));
      const before = behaviourMarks(track, field.field, held);
      apply({ ...now, spans: { ...now.spans, [track]: moved } });
      return { before, after: behaviourMarks(track, field.field, moved) };
    },
  }));
  const [previewed, setPreviewed] = useState<string | undefined>(undefined);
  const [doubting, setDoubting] = useState(false);
  // Each choice in the fields sets `editedRaised` too, through `apply`, so it stands for `edited`.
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
        writing: comment.written !== null,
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
    comment.written,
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
    write: act,
    panel: body,
    onRemoveAnimal,
    onNext,
    keeping,
  });
  const preparing = preparation !== undefined;
  // The footer offers «Luego» and says what it waits for while the sequence is prepared, and
  // where the core refused to say whether it is.
  const pending = preparing || unread === 'refused';
  // A save before the core answers would leave out what she removes or changes on the boxes, and
  // a save before it says that every stage ended would leave out what a stage still brings.
  const unready = preparing || unread !== undefined || waiting || acting;
  // While the box of her comment is open, no act saves an answer without it (UC-02 V20).
  const writing = comment.written !== null;
  const held = unready || writing || clearingNow;
  const acceptSelected = (): void => {
    accept(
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
    act({ draft: marked });
    setDoubting(false);
    // With nothing left to answer, the doubt goes to the experts at once; else she answers the
    // rest and presses «Listo, siguiente» (UC-02 V4 steps 3 and 4).
    const rest = fieldLine(fields, sequence.fields, marked, sequence.tracks);
    if (rest?.missing.length === 0 && !unready) {
      saveDraft(marked);
    }
  };
  // What she marked so far, as the core keeps it; undefined until the fields are read.
  const workSoFar = (): Answer | undefined =>
    fields === undefined
      ? undefined
      : workOfSequence(
          sequence,
          {
            fields,
            draft,
            raised,
            accepted: marks.accepted,
            spans,
            comment: comment.kept,
            cameraSetup,
          },
          timeOnScreen(),
        );
  // The screen counts her box acts for longer than this component lives, so a sequence that
  // returns after «Luego» may bring the earlier count. Only an act since it opened is a change,
  // and a sequence that she did not change must not count as left open (UC-02 V11.2).
  const [actsAtOpening] = useState(boxActs);
  // Keeps her work after each change of hers, on her answer or on the boxes, an undo and a redo
  // included (UC-02 E2.1). The tracks that a stage of the preparation brings are no act of hers.
  // An earlier sequence keeps none: the core gives a sequence with kept work as the next one, and
  // no operation drops that work after «Cancelar» (UC-02 V10, D-1114).
  const keepWork = useEffectEvent(() => {
    if (!revising) {
      keeping.keep(workSoFar(), touched || boxActs > actsAtOpening, boxActs);
    }
  });
  useEffect(() => {
    keepWork();
  }, [fields, draft, raised, marks.accepted, spans, comment.kept, cameraSetup, touched, boxActs]);
  // At «Luego», keeps her work and sets the sequence aside (UC-02 V11 and E7). The core returns
  // it at the end of the batch, since an accepted value stays in her marks and is no answer
  // until she saves. A sequence still in preparation may have no fields read, and the work that
  // it brought then goes back as it came.
  const later = (): void => {
    const brought = { tracks: marked, raised, comment: comment.kept, cameraSetup };
    void setAside(workSoFar() ?? workAsBrought(sequence, brought, timeOnScreen()));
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
              accept([acceptance]);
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
          onDraftChange={(next, gesture) => {
            act({ draft: next }, gesture);
          }}
          raised={raised}
          onRaisedChange={(next, gesture) => {
            act({ raised: next }, gesture);
          }}
          setup={
            withPeople ? (
              <label className="answer-note change-setup">
                <input
                  type="checkbox"
                  checked={cameraSetup}
                  onChange={(event) => {
                    act({ cameraSetup: event.target.checked });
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
              onChange={(next) => {
                setComment(next);
                // What she is still writing is no act; the comment counts once she keeps it.
                if (next.kept !== latest.current.comment) {
                  act({ comment: next.kept });
                }
              }}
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
        onLater={revising ? undefined : later}
        // A save or the clearing before a blank excludes setting aside, which is no answer of
        // hers (UC-02 V11.2). An open comment box holds text that she has not kept yet (V20). Only
        // the fields tell the counts that she raised in a saved answer, so only a sequence in
        // preparation may be set aside before they are read (E7).
        laterDisabled={
          waiting ||
          acting ||
          writing ||
          clearingNow ||
          state.kind === 'saving' ||
          (fields === undefined && !pending)
        }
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
          nextLabel={revising ? REVISE_TEXTS.seeNeeds : undefined}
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
