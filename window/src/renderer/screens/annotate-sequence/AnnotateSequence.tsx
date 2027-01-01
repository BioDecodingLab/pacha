/**
 * The annotation screen's canvas: the next sequence of her batch, its media one at a time, the
 * line above them, the view tools, the controls and the fixed footer, with the batch's progress
 * in the top bar (UC-02 step 2; Figma frames 46:841, 47:2461, 368:43576, 395:689, 395:698,
 * 462:939 and 379:78662).
 *
 * The screen calls get_next_sequence for the sequence, count_sequences_left for the progress and
 * get_medium for each medium it shows. Every tool changes only her view. «Listo, siguiente» and
 * «No hay animal» save her answer with record_sequence_answers and then show the next sequence
 * (UC-02 steps 3 and 4). «Luego» sets the sequence aside, and PACHA keeps her work after each
 * change, so an interrupted session goes on where it stopped (UC-02 V11 and E2). The hand-back
 * comes from the screen that opens this one. The tool «Recalcular propuestas» asks for the
 * proposals again, which a blind batch never offers
 * (UC-02 V16 and V17). When get_next_sequence gives none, nothing is left to answer, so the
 * canvas asks whether she ends the batch (UC-02 V12).
 *
 * «Mis respuestas», «Revisar mis respuestas» and an address that names a sequence open the view
 * of an earlier answer, in which the canvas draws a sequence that she answered through this
 * assignment and she may answer it again (UC-02 V10, UC-51 V3; Figma frame 182:17340).
 *
 * The screen also shows what reaches her from outside her answer: the notices of a changed
 * assignment, the time offline, the media that have not arrived and a medium that does not open
 * (UC-02 V19, E1, E3, E4, E9, E10, E11, E13 and E15).
 */

import { Tooltip } from 'radix-ui';
import { type ReactNode, type RefObject, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { countLabel } from '../import-card/format.ts';
import { SyncGlyph } from '../synchronisation/glyphs.tsx';
import { type Loaded, useLoaded } from '../surveys/loading.ts';
import { choiceName, draftOfSavedAnswers, EMPTY_DRAFT } from './answer-draft.ts';
import { BatchPaws } from './BatchPaws.tsx';
import { NOTICE_TEXTS, OFFLINE_TEXTS, REPAIR_TEXTS } from './changes-texts.ts';
import { NoticeDialog, noticeWords } from './NoticeDialog.tsx';
import type { SequenceAnswer } from './save-answer.ts';
import { type ChangeNotice, noticeKey, useChanges } from './use-changes.ts';
import { useOpenSequenceCheck } from './use-open-sequence.ts';
import { type OtherBatch, useOtherBatch } from './use-other-batch.ts';
import { lacksRoom, roomText, WaitingReminder, waitingText } from './Waits.tsx';
import { SequenceCanvas } from './Canvas.tsx';
import { AnswerArea, type AnswerHandle, type MarkedSequence } from './AnswerArea.tsx';
import { rangedFieldsOf, spansOfSaved } from './behaviour-spans.ts';
import type { CanvasEditing } from './Canvas.tsx';
import { TracksPanel } from './TracksPanel.tsx';
import { TRACK_TEXTS } from './track-texts.ts';
import { useTrackEditing } from './use-track-editing.ts';
import { failure } from './failure.ts';
import { Guide } from './Guide.tsx';
import { NothingLeft } from './NothingLeft.tsx';
import { PreparingBand, PreparingRing } from './Preparing.tsx';
import { RecomputeDialog } from './RecomputeDialog.tsx';
import { withRecomputed } from './recompute.ts';
import { type LabelledBox, labelledBoxes } from './proposals.ts';
import type { SequenceActions } from './SequenceFooter.tsx';
import {
  ACCEPT_ROW,
  EDIT_ROWS,
  LOOKING_ROWS,
  type ShortcutRow,
  SHORTCUT_ROWS,
} from './shortcuts.ts';
import { ShortcutsDialog } from './ShortcutsDialog.tsx';
import {
  asksForFile,
  leftLabel,
  type SequenceToAnswer,
  sequencePosition,
} from './sequence-view.ts';
import type { OpenWork } from '../hand-back/hand-back-view.ts';
import { SHORTCUT_TEXTS, TEXTS } from './texts.ts';
import { useGuide } from './use-guide.ts';
import { useNextSequence } from './use-next-sequence.ts';
import { useRecoveredWork } from './use-recovered-work.ts';
import { useRecompute } from './use-recompute.ts';
import { useShownSequence } from './use-shown-sequence.ts';
import { RecoveredNotice } from './RecoveredNotice.tsx';
import { workOfSequence } from './kept-work.ts';
import { RECOMPUTE_KEY, type RecomputeTool } from './ViewTools.tsx';
import { AGAIN_KEY } from './CurrentAnswer.tsx';
import { RevisionPanel } from './RevisionPanel.tsx';
import { REVISE_TEXTS } from './revise-texts.ts';
import {
  type EarlierRead,
  type NothingToRevise,
  type RevisionStage,
  useRevision,
} from './use-revision.ts';

import './annotate-sequence.css';

/** The batch as the screen that opens the canvas knows it, from the batch she took (UC-01). */
export interface BatchOfAssignment {
  /** The batch's code, such as «KUY26-0516-5b02». */
  readonly code: string;
  /** The number of sequences in the batch. */
  readonly size: number;
  /** The bytes of its photos and videos, which the question of a full computer names. */
  readonly mediaSize?: number | undefined;
}

/**
 * What the screen needs; it owns the acts «Listo, siguiente», «Duda», «No hay animal» and
 * «Luego», which change her answer or keep it.
 */
export interface AnnotateSequenceProps extends Omit<
  SequenceActions,
  'onDone' | 'onDoubt' | 'onBlank' | 'onLater' | 'onHandBack'
> {
  /**
   * Opens the hand-back of her batch (UC-05) with the sequence she has open, whose work is
   * unsaved; the footer shows «Devolver el lote» only when the opening screen gives this.
   */
  readonly onHandBack?: ((open: OpenWork) => void) | undefined;
  /** The person who annotates. */
  readonly annotator: string;
  /** Her assignment on the batch. */
  readonly assignment: string;
  /** The batch, when the opening screen knows it; the paws need its size. */
  readonly batch?: BatchOfAssignment | undefined;
  /**
   * Takes her to the choice of her next batch once she ended hers; the button «Tomar otro lote»
   * of «Lote terminado» shows only when the opening screen gives this.
   */
  readonly onTakeAnother?: (() => void) | undefined;
  /**
   * Takes her to the home once she ended her batch; the button «Volver al inicio» shows only when
   * the opening screen gives this, which waits for the home (task W3-LINKS).
   */
  readonly onHome?: (() => void) | undefined;
  /**
   * Takes her to another batch of hers, which the canvas offers while this one only waits for
   * photos (UC-02 E3 step 2).
   */
  readonly onContinue?: ((other: OtherBatch) => void) | undefined;
  /**
   * Whether she is handing this batch back here, so the core's notice of a hand-back is about her
   * own act and not about another computer.
   */
  readonly handingBack?: boolean | undefined;
  /**
   * The sequence that an address named, which opens the view of her earlier answers on it
   * (UC-51 V3).
   */
  readonly addressed?: string | undefined;
}

// The parts of her marks that name the boxes and the stretches of behaviour.
type MarkedBoxes = Pick<MarkedSequence, 'sequence' | 'fields' | 'draft' | 'spans'>;

// One array for every render without a sequence, so the recompute sees no change of tracks.
const NO_TRACKS: SequenceToAnswer['tracks'] = [];

// What the canvas holds open: the sequence on screen with its place in the batch, or nothing.
function openWork(
  sequence: string | undefined,
  size: number | undefined,
  left: Loaded<number>,
): OpenWork {
  if (sequence === undefined) {
    return { kind: 'none' };
  }
  const number =
    size === undefined || left.kind !== 'ready' ? undefined : sequencePosition(size, left.value);
  return { kind: 'sequence', sequence, number };
}

// What the canvas draws of the view of an earlier answer. A view with no sequence of hers has
// nothing to draw, and says so in its own state.
function canvasRead(read: EarlierRead): Loaded<SequenceToAnswer | null> {
  if (read.kind !== 'ready') {
    return read;
  }
  return { kind: 'ready', value: typeof read.value === 'string' ? null : read.value.view };
}

// Why the boxes of an earlier sequence take no change. A sequence in repair and the panel of the
// needs have no button «Responder de nuevo», so their notices do not ask her to press it (UC-02
// V10 and E1).
function whyHeld(stage: RevisionStage | undefined, inRepair: boolean): string | undefined {
  if (stage === 'viewing') {
    return inRepair ? REVISE_TEXTS.inRepair : REVISE_TEXTS.readOnly;
  }
  return stage === 'saved' ? REVISE_TEXTS.savedReadOnly : undefined;
}

/**
 * Draws the canvas of the next sequence of her assignment.
 *
 * @returns The screen.
 */
export function AnnotateSequence(props: AnnotateSequenceProps): ReactNode {
  const { annotator, assignment } = props;
  const api = useLocalApi();
  const { sequence: next, askAgain } = useNextSequence(annotator, assignment);
  const recovery = useRecoveredWork(annotator, next);
  const sequenceKey = next.kind === 'ready' ? (next.value?.sequence ?? 'none') : '';
  const changes = useChanges(annotator, assignment, sequenceKey);
  const revision = useRevision(
    annotator,
    assignment,
    `${sequenceKey}/${String(changes.version)}`,
    props.addressed,
  );
  const revising = revision.stage !== undefined;
  // While she looks at an earlier answer, the canvas draws that sequence in place of the next one.
  const sequence = revising ? canvasRead(revision.earlier) : next;
  // The sequences that the view sent to repair and that the core does not call damaged yet, since
  // a repair counts once its record arrives (D-370).
  const [sentToRepair, setSentToRepair] = useState<ReadonlySet<string>>(() => new Set());
  const fromCore =
    revision.earlier.kind === 'ready' && typeof revision.earlier.value !== 'string'
      ? revision.earlier.value
      : undefined;
  // Once the core says that a sequence is in repair, its reads alone decide, so the sequence opens
  // to her again when the file is restored (UC-02 E1 step 2 and V10).
  if (fromCore?.inRepair === true && sentToRepair.has(fromCore.view.sequence)) {
    setSentToRepair(new Set([...sentToRepair].filter((one) => one !== fromCore.view.sequence)));
  }
  const earlier = useMemo(
    () =>
      fromCore !== undefined && sentToRepair.has(fromCore.view.sequence)
        ? { ...fromCore, inRepair: true }
        : fromCore,
    [fromCore, sentToRepair],
  );
  const left = useLoaded<number>(
    async () => {
      const result = await api.call('/annotation/count_sequences_left', {
        holder: annotator,
        assignment,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failure(result) };
    },
    `${annotator}/${assignment}/${sequenceKey}/${String(changes.version)}`,
  );
  const notice =
    props.handingBack === true && changes.notice?.notice.kind === 'HandedBackElsewhere'
      ? undefined
      : changes.notice;
  // A closing notice takes the canvas away as soon as it is known: what she had not saved is
  // lost (UC-02 E4, E9, E13 and V19).
  const closing = changes.closed ?? (notice?.closes === true ? notice : undefined);
  const [repaired, setRepaired] = useState<string>();
  // The sequences on their way to repair and those that the canvas of the batch sent, each of which
  // goes once.
  const repairing = useRef(new Set<string>());
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const {
    shown: base,
    progress,
    preparing,
    unread,
    removeAnimal,
    restoreAnimal,
    readTracks,
    keepTracks,
  } = useShownSequence(annotator, assignment, sequence.kind === 'ready' ? sequence.value : null);
  // A blind batch shows no program's proposal, so it reads and offers no recompute (UC-02 V17).
  // An earlier answer shows none either, since no operation gives its proposals.
  const asks = base !== null && !base.blind && !revising;
  const recompute = useRecompute(
    annotator,
    asks ? base.sequence : undefined,
    base?.tracks ?? NO_TRACKS,
    readTracks,
  );
  const added = useMemo(
    () => (base === null ? undefined : withRecomputed(base, recompute.listed)),
    [base, recompute.listed],
  );
  const shown = added?.sequence ?? null;
  const [recomputeOpen, setRecomputeOpen] = useState(false);
  // The answer area reads her fields and holds what she marks, and hands both up, so the stage
  // names each box as she answers it.
  const [marked, setMarked] = useState<MarkedSequence>();
  // Until she answers an earlier sequence again, the stage names each box from her saved answer.
  const saved = useMemo(
    (): MarkedBoxes | undefined =>
      revision.stage !== 'viewing' || earlier === undefined
        ? undefined
        : {
            sequence: earlier.view.sequence,
            fields: earlier.fields,
            draft: draftOfSavedAnswers(earlier.view.tracks, earlier.fields),
            spans: spansOfSaved(earlier.view.tracks),
          },
    [revision.stage, earlier],
  );
  const named: MarkedBoxes | undefined = revision.stage === 'viewing' ? saved : marked;
  const boxes = useMemo((): readonly LabelledBox[] => {
    if (shown === null) {
      return [];
    }
    const mine = named?.sequence === shown.sequence ? named : undefined;
    return labelledBoxes(
      shown.tracks,
      mine?.fields ?? [],
      mine?.draft ?? EMPTY_DRAFT,
      shown.proposals,
      shown.fields,
    );
  }, [shown, named]);
  const guide = useGuide(annotator, assignment, revising ? null : shown);
  const answer = useRef<AnswerHandle | null>(null);
  const work = useTrackEditing({
    annotator,
    sequence: shown,
    onTracks: keepTracks,
    // The same condition that holds the save: a stage may still bring tracks (UC-02 E7.2).
    // Her earlier answer changes only once she answers it again (UC-02 V10 step 3).
    held: preparing || unread !== undefined || (revising && revision.stage !== 'answering'),
    heldWhy: whyHeld(revision.stage, earlier?.inRepair === true),
    marks: {
      snapshot: (tracks) => answer.current?.snapshot(tracks) ?? {},
      restore: (step) => {
        answer.current?.restore(step);
      },
      restorePanel: (step) => {
        answer.current?.restorePanel(step);
      },
    },
    onRemoveAnimal: removeAnimal,
    onRestoreAnimal: restoreAnimal,
  });
  const mine = named !== undefined && named.sequence === shown?.sequence ? named : undefined;
  const ranged = rangedFieldsOf(mine?.fields ?? []);
  const markBehaviour = (value: string): void => {
    const stretch = work.stretch;
    const track = stretch?.track ?? work.active?.track;
    if (track === undefined) {
      return;
    }
    const change = answer.current?.markBehaviour(
      track,
      value,
      stretch === undefined
        ? undefined
        : {
            start: work.frames[stretch.first]?.offset ?? 0,
            end: work.frames[stretch.last]?.offset ?? 0,
          },
    );
    const choice = ranged.flatMap((field) => field.choices).find((one) => one.value === value);
    if (change === undefined) {
      return;
    }
    work.record(change, {
      text: TRACK_TEXTS.did.behaviour(
        choice === undefined ? value : choiceName(choice),
        work.nameOf(track),
      ),
    });
  };
  const editing: CanvasEditing | undefined =
    shown === null
      ? undefined
      : {
          work,
          labels: boxes,
          blind: shown.blind,
          ranged,
          draft: mine?.draft ?? EMPTY_DRAFT,
          spans: mine?.spans ?? {},
          onBehaviour: markBehaviour,
          onBehaviourMove: (track, place, ends, gesture) => {
            const change = answer.current?.moveBehaviour(track, place, ends);
            if (change !== undefined) {
              const text = TRACK_TEXTS.did.movedBehaviour(work.nameOf(track));
              work.record(change, { text }, gesture);
            }
          },
        };
  // The button «Atajos» stands in the top bar, so the screen hands it up with the batch's levels.
  // Below 1440 px its word leaves the page and the icon stays, so the crumbs keep their room
  // (annotate-sequence.css). Its name «Atajos de teclado» then shows in a Radix Primitives
  // tooltip, which opens on keyboard focus as well as on hover, since a title attribute never
  // shows to a person who moves with the keyboard (CODING_RULES section 3, D-1106). The bar
  // draws this element outside the screen, so it brings its own tooltip provider.
  const { outbox } = changes;
  const { hasAnswers, open: openRevision } = revision;
  // The view would drop the text of an open comment box, so its entry waits as «Luego» does.
  const writing = marked?.sequence === shown?.sequence && marked?.writing === true;
  // The entry shows once she answered a sequence through this assignment (UC-02 V10 step 1).
  const offersAnswers = hasAnswers && !revising;
  const tools = useMemo(
    () => (
      <Tooltip.Provider delayDuration={300}>
        {offersAnswers ? (
          <Tooltip.Root>
            <Tooltip.Trigger asChild>
              <Button
                variant={ButtonVariant.Text}
                icon={<Glyph name="clock" />}
                aria-label={REVISE_TEXTS.openLabel}
                disabled={writing}
                onClick={openRevision}
              >
                <span className="annotate-shortcuts__word">{REVISE_TEXTS.open}</span>
              </Button>
            </Tooltip.Trigger>
            <Tooltip.Portal>
              <Tooltip.Content className="tooltip" side="bottom" sideOffset={8}>
                {REVISE_TEXTS.openLabel}
              </Tooltip.Content>
            </Tooltip.Portal>
          </Tooltip.Root>
        ) : null}
        <Tooltip.Root>
          <Tooltip.Trigger asChild>
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="keyboard" />}
              aria-label={SHORTCUT_TEXTS.buttonLabel}
              aria-haspopup="dialog"
              onClick={() => {
                setShortcutsOpen(true);
              }}
            >
              <span className="annotate-shortcuts__word">{SHORTCUT_TEXTS.button}</span>
            </Button>
          </Tooltip.Trigger>
          <Tooltip.Portal>
            <Tooltip.Content className="tooltip" side="bottom" sideOffset={8}>
              {SHORTCUT_TEXTS.buttonLabel}
            </Tooltip.Content>
          </Tooltip.Portal>
        </Tooltip.Root>
      </Tooltip.Provider>
    ),
    [offersAnswers, openRevision, writing],
  );
  useBatchBar(
    props.batch,
    left.kind === 'ready' ? left.value : undefined,
    changes.wait?.sequences_waiting ?? 0,
    tools,
    revising,
  );
  // The band that names a missing field belongs at the foot of the stage, in the canvas, while the
  // check that raises it belongs to the answer area, so the canvas hands its place to the area.
  const [noticeSlot, setNoticeSlot] = useState<HTMLElement | null>(null);
  const scope = useRef<HTMLElement | null>(null);
  // After a save the dialog closes and its focus goes with it, so the screen takes the focus when
  // the next sequence shows, and her letter keys work on it at once (WCAG 2.2 criterion 2.4.3).
  const movedOn = useRef(false);
  useEffect(() => {
    if (movedOn.current && sequence.kind !== 'loading') {
      movedOn.current = false;
      scope.current?.focus();
    }
  }, [sequence]);
  // The file that this computer lacks while the cloud store is out of reach, so it waits.
  const [awaited, setAwaited] = useState<string>();
  // The canvas asks for the file again once the connection is back. A store that stops answering
  // between two exchanges never reads as offline, so while the last exchange connected, a change
  // of the notices list asks again too (UC-02 E3, D-1114). A new read alone must not ask: each
  // wait starts one, so the screen would ask a silent store without end.
  const [wasOffline, setWasOffline] = useState(changes.offline);
  const [lastVersion, setLastVersion] = useState(changes.version);
  if (wasOffline !== changes.offline || lastVersion !== changes.version) {
    setWasOffline(changes.offline);
    setLastVersion(changes.version);
    if (!changes.offline) {
      setAwaited(undefined);
    }
  }
  const showNext = (): void => {
    movedOn.current = true;
    askAgain();
  };
  // Back in the batch, the next sequence is read again, and with nothing left the question to end
  // the batch comes again (UC-02 V10 step 5).
  const backToBatch = (): void => {
    revision.close();
    showNext();
  };
  // Her answer so far on the sequence on the canvas, which a repair and a check of her batch keep.
  const unsaved = (): SequenceAnswer | undefined => {
    // Until the fields are read she has marked nothing here, and an answer with no track would
    // replace the work that she set aside on the sequence.
    if (shown === null || marked?.sequence !== shown.sequence) {
      return undefined;
    }
    return workOfSequence(shown, marked, marked.timeOnScreen());
  };
  // A check of her batch and a repair may keep the work that they are given, which an earlier
  // sequence must not get, since the core would then give it as the next one (UC-02 V10).
  const keepableWork = (): SequenceAnswer | undefined => (revising ? undefined : unsaved());
  // A medium that did not open twice sends its sequence to repair with her unsaved work, and
  // the next sequence shows; a refused call leaves the sequence on the canvas (UC-02 E1).
  const repair = async (medium: string, held: boolean): Promise<void> => {
    const broken = shown?.media.find((one) => one.medium === medium);
    if (shown === null || broken === undefined || repairing.current.has(shown.sequence)) {
      return;
    }
    repairing.current.add(shown.sequence);
    const wait = (): void => {
      repairing.current.delete(shown.sequence);
      setAwaited(medium);
      changes.again();
    };
    // A file that this computer does not hold may only be waiting for the connection, and then
    // its sequence stays in her batch (UC-02 E3). A file here that does not open, or one that the
    // cloud store does not give while connected, is broken (E1).
    if (!held) {
      const status = await api.call('/synchronisation/get_exchange_status', { member: annotator });
      if (status.outcome !== CallOutcome.Done || status.answer.outcome === 'NotConnected') {
        wait();
        return;
      }
    }
    // An earlier sequence already in repair is not sent again, which would take the view and her
    // answer away. The check follows the one above, so a file that only waits for the connection
    // still says so (UC-02 E3 step 2).
    if (revising && earlier?.inRepair === true) {
      repairing.current.delete(shown.sequence);
      return;
    }
    // The line above the stage counts photos and clips apart, so the notice does too.
    const alike = shown.media.filter((one) => one.kind === broken.kind);
    // A track that holds no answer and no span is no work of hers to keep.
    const marks = keepableWork()?.track_answers.filter(
      (track) => track.field_answers.length > 0 || track.behaviour_spans.length > 0,
    );
    // A keep that arrived after the repair would mark the sequence as left open, and it would
    // then come first instead of at the end of the batch (UC-02 E1.2).
    await answer.current?.keeping.settle();
    const result = await api.call('/media/send_sequence_to_repair', {
      member: annotator,
      sequence: shown.sequence,
      unsaved_work:
        marks === undefined || marks.length === 0
          ? null
          : { chosen_value: null, track_answers: marks, tracks: [] },
    });
    if (result.outcome !== CallOutcome.Done) {
      // A refused repair may be asked again when the medium fails anew.
      repairing.current.delete(shown.sequence);
      answer.current?.keeping.resume();
      // The store may have stopped answering since the last exchange, and the core then refuses
      // the repair, so a file that is not here waits for it too (UC-02 E3 step 2).
      if (
        !held &&
        result.outcome === CallOutcome.Refused &&
        result.refusal.status === 503 &&
        result.refusal.body.exception === 'CloudStoreUnavailable'
      ) {
        wait();
      }
      return;
    }
    setRepaired(REPAIR_TEXTS.sent(broken.kind, alike.indexOf(broken) + 1, alike.length));
    // Nobody answers a sequence in repair, so an earlier one leaves the view for the next of her
    // batch (UC-02 E1 step 2, D-301).
    if (revising) {
      // The view's own mark now keeps the sequence from going twice, so a photo that fails again
      // after the file is restored can be sent again.
      setSentToRepair((before) => new Set(before).add(shown.sequence));
      repairing.current.delete(shown.sequence);
      backToBatch();
      return;
    }
    showNext();
  };
  const waits = changes.wait;
  // The stage of the wait takes the canvas only when her first file is missing and she changed
  // nothing on the sequence, so it never takes her marks with it (UC-02 E3 step 3). A later file
  // that is missing leaves her the files before it.
  const stalled =
    closing === undefined &&
    shown !== null &&
    awaited !== undefined &&
    awaited === shown.media.find(asksForFile)?.medium &&
    !(marked?.sequence === shown.sequence && marked.touched)
      ? waits
      : undefined;
  // The stage of the wait takes the place of the control that had the focus, and leaves the page
  // with its own buttons, so the screen takes the focus and her letter keys keep working (WCAG
  // 2.2 criterion 2.4.3).
  const onStage = stalled !== undefined;
  const wasOnStage = useRef(onStage);
  useEffect(() => {
    if (wasOnStage.current !== onStage) {
      wasOnStage.current = onStage;
      if (document.activeElement === document.body) {
        scope.current?.focus();
      }
    }
  }, [onStage]);
  const other = useOtherBatch(annotator, assignment, stalled !== undefined);
  const offered = props.onContinue === undefined ? undefined : other;
  // A freeing may take her open sequence and a restriction may leave it with nothing to answer,
  // so each notice waits until the core has said which (UC-02 E10 and E15).
  const freeing = notice?.notice.kind === 'SequencesFreed' ? notice : undefined;
  const freed = useOpenSequenceCheck(
    annotator,
    assignment,
    freeing === undefined ? undefined : noticeKey(freeing.notice),
    keepableWork,
    freeing?.closes === true,
  );
  const restricted = useOpenSequenceCheck(
    annotator,
    assignment,
    changes.restriction === undefined ? undefined : 'restriction',
    keepableWork,
    // A restriction takes one field away and leaves her assignment open (UC-02 E15).
    false,
  );

  const answerArea = (
    <AnswerArea
      annotator={annotator}
      assignment={assignment}
      sequence={closing === undefined && stalled === undefined ? shown : null}
      fieldsVersion={changes.version}
      onRestricted={changes.restrict}
      preparation={preparing ? progress : undefined}
      unread={unread}
      made={added?.made}
      recompute={recompute.outcome}
      refusal={recomputeOpen ? undefined : recompute.refusal}
      // The bin of the proposals card removes as «Quitar el animal» does, so undo brings
      // the animal back (UC-02 V14.3, D-437).
      onRemoveAnimal={work.takeOut}
      onAct={work.recordPanel}
      acting={work.busy}
      onMarked={setMarked}
      picked={work.selected}
      onPick={work.select}
      tracksTab={shown === null ? undefined : <TracksPanel editing={work} />}
      handle={answer}
      opened={sequence.kind === 'ready' ? (sequence.value ?? undefined) : undefined}
      boxActs={work.acts}
      scope={scope}
      noticeSlot={noticeSlot}
      // After a save or «Luego» the same sequence may return at once, with no line. An earlier
      // answer saved again shows what its fields still need (UC-02 V10 step 4).
      onNext={() => {
        if (revising) {
          revision.saved();
          return;
        }
        recovery.forget();
        showNext();
      }}
      // A correction is not set aside and hands nothing back.
      revising={revising}
      onHandBack={
        revising || closing !== undefined || props.onHandBack === undefined
          ? undefined
          : () => {
              props.onHandBack?.(openWork(shown?.sequence, props.batch?.size, left));
            }
      }
    />
  );

  // The question of the media that do not fit opens once for the canvas (UC-02 E11), and waits
  // for the other dialogs to close.
  const [roomSeen, setRoomSeen] = useState(false);
  const full =
    waits !== undefined &&
    !changes.offline &&
    lacksRoom(waits) &&
    shown !== null &&
    closing === undefined &&
    notice === undefined &&
    changes.restriction === undefined &&
    guide.parts === undefined &&
    !roomSeen;
  const reminder =
    changes.reminder && closing === undefined && outbox !== undefined ? (
      <WaitingReminder outbox={outbox} onDismiss={changes.dismissReminder} />
    ) : null;
  return (
    // The screen takes the focus of a click anywhere on it, so its letter keys work after a
    // click on the photo or the panel, and only there (WCAG 2.2 criterion 2.1.4, D-1106).
    <section ref={scope} className="annotate" aria-label={TEXTS.screenLabel} tabIndex={-1}>
      <div className="annotate__main">
        {repaired === undefined ? null : (
          <div className="change-band annotate__waits" role="status">
            <p>{repaired}</p>
            <Button
              variant={ButtonVariant.Text}
              onClick={() => {
                setRepaired(undefined);
                scope.current?.focus();
              }}
            >
              {REPAIR_TEXTS.dismiss}
            </Button>
          </div>
        )}
        <SequenceArea
          closed={closing}
          waiting={
            stalled === undefined
              ? undefined
              : {
                  title: OFFLINE_TEXTS.waitingTitle(stalled.sequences_waiting),
                  text: waitingText(offered?.code),
                }
          }
          other={offered}
          awaited={awaited}
          revising={revising}
          nothingToRevise={
            revising &&
            revision.earlier.kind === 'ready' &&
            typeof revision.earlier.value === 'string'
              ? revision.earlier.value
              : undefined
          }
          onBackToBatch={backToBatch}
          onReview={hasAnswers ? revision.open : undefined}
          onContinue={props.onContinue}
          onBroken={(medium, held) => {
            void repair(medium, held);
          }}
          onEnded={changes.ended}
          sequence={sequence.kind === 'ready' ? { kind: 'ready', value: shown } : sequence}
          boxes={boxes}
          editing={editing}
          recompute={
            asks
              ? {
                  busy: recompute.outcome === 'running',
                  onOpen: () => {
                    setRecomputeOpen(true);
                  },
                }
              : undefined
          }
          beforeZoom={
            preparing && progress !== undefined ? <PreparingRing progress={progress} /> : undefined
          }
          annotator={annotator}
          assignment={assignment}
          scope={scope}
          onRetry={() => {
            setAwaited(undefined);
            if (revising) {
              revision.retry();
              return;
            }
            changes.again();
            showNext();
          }}
          onTakeAnother={props.onTakeAnother}
          onHome={props.onHome}
          noticeRef={setNoticeSlot}
        />
        {noticeSlot === null ? reminder : createPortal(reminder, noticeSlot)}
      </div>
      <aside className="annotate__panel">
        {revising && closing === undefined ? (
          <RevisionPanel
            revision={revision}
            data={earlier}
            annotator={annotator}
            scope={scope}
            answering={answerArea}
            onBack={backToBatch}
          />
        ) : (
          answerArea
        )}
      </aside>
      {preparing && noticeSlot !== null ? createPortal(<PreparingBand />, noticeSlot) : null}
      {recovery.found && !revising && noticeSlot !== null
        ? createPortal(<RecoveredNotice />, noticeSlot)
        : null}
      <ShortcutsDialog
        open={shortcutsOpen}
        onOpenChange={setShortcutsOpen}
        rows={shortcutRows(shown, asks, revision.stage, earlier?.inRepair === true)}
        onReplayGuide={shown === null ? undefined : guide.replay}
      />
      {notice === undefined || !freed.known ? null : (
        <NoticeDialog
          {...noticeWords(notice, props.batch?.code, freed.gone)}
          batch={props.batch?.code}
          completed={notice.notice.kind === 'Completed'}
          counts={notice.counts}
          closes={notice.closes}
          onSeen={() => {
            changes.seen();
            // Her open sequence was freed, so the next one takes its place. The stage of a wait
            // holds no work of hers, so the canvas also reads again from there.
            if (!notice.closes && (freed.gone || stalled !== undefined)) {
              showNext();
            }
          }}
          onTakeAnother={props.onTakeAnother}
          onHome={props.onHome}
          returnTo={() => scope.current}
        />
      )}
      {changes.restriction === undefined || !restricted.known ? null : (
        <NoticeDialog
          title={NOTICE_TEXTS.restrictedTitle}
          text={NOTICE_TEXTS.restricted(changes.restriction, outbox?.answers_waiting ?? 0)}
          batch={props.batch?.code}
          acknowledge={NOTICE_TEXTS.keepAnnotating}
          closes={false}
          onSeen={() => {
            changes.restrictionSeen();
            // Nothing is left for her to answer on the sequence (UC-02 E15 step 2).
            if (restricted.gone) {
              showNext();
            }
          }}
          returnTo={() => scope.current}
        />
      )}
      {full ? (
        <NoticeDialog
          title={OFFLINE_TEXTS.waitingTitle(waits.sequences_waiting)}
          text={`${roomText(waits, props.batch?.mediaSize)} ${OFFLINE_TEXTS.meanwhile(
            left.kind === 'ready' ? left.value - waits.sequences_waiting : 0,
            props.batch?.size,
          )}`}
          batch={props.batch?.code}
          acknowledge={NOTICE_TEXTS.keepAnnotating}
          closes={false}
          onSeen={() => {
            setRoomSeen(true);
          }}
          returnTo={() => scope.current}
        />
      ) : null}
      {recomputeOpen ? (
        <RecomputeDialog
          onRecompute={recompute.ask}
          onClose={() => {
            setRecomputeOpen(false);
          }}
          returnTo={() => scope.current}
        />
      ) : null}
      {guide.parts === undefined ? null : (
        <Guide parts={guide.parts} onClose={guide.close} returnTo={() => scope.current} />
      )}
    </section>
  );
}

// The keys that work on the sequence: «R» only where she can recompute, Enter with proposals.
// An earlier answer that she only looks at takes the keys of the view, and «A» answers it again
// unless the sequence is in repair.
function shortcutRows(
  shown: SequenceToAnswer | null,
  asks: boolean,
  stage: RevisionStage | undefined,
  inRepair: boolean,
): readonly ShortcutRow[] {
  if (stage === 'viewing' && !inRepair) {
    const again = { keys: AGAIN_KEY, text: REVISE_TEXTS.answerAgain, controls: [AGAIN_KEY] };
    return [...LOOKING_ROWS, again];
  }
  if (stage === 'viewing' || stage === 'saved') {
    return LOOKING_ROWS;
  }
  const rows = SHORTCUT_ROWS.filter(
    (row) => asks || !row.controls.includes(RECOMPUTE_KEY.toUpperCase()),
  );
  if (shown === null) {
    return rows;
  }
  const accept = shown.proposals.length === 0 ? [] : [ACCEPT_ROW];
  return [...rows, ...accept, ...EDIT_ROWS];
}

/**
 * Hands the top bar the batch and the sequence as crumbs, and the paws with the count of
 * sequences left after them, as frame 395:689 draws the variant «Tipo=Anotación».
 *
 * @param batch - The batch, when the opening screen knows it.
 * @param left - The sequences left, the one on the canvas included, once the core answers.
 * @param waiting - The sequences whose photos are not here yet (frame 925:130196).
 * @param tools - The controls of the screen at the bar's end, such as the button «Atajos».
 * @param revising - Whether an earlier answer shows, whose place in the batch nothing tells.
 */
function useBatchBar(
  batch: BatchOfAssignment | undefined,
  left: number | undefined,
  waiting: number,
  tools: ReactNode,
  revising: boolean,
): void {
  const code = batch?.code;
  const size = batch?.size;
  const bar = useMemo((): ScreenBar => {
    if (revising) {
      const batchCrumb = code === undefined ? [] : [{ label: TEXTS.batch(code) }];
      return { crumbs: [...batchCrumb, { label: REVISE_TEXTS.batchCrumb }], tools };
    }
    if (left === undefined) {
      return { crumbs: code === undefined ? [] : [{ label: TEXTS.batch(code) }], tools };
    }
    const remaining =
      waiting === 0 ? leftLabel(left) : `${leftLabel(left)} · ${OFFLINE_TEXTS.barWaiting(waiting)}`;
    const status = (
      <>
        {size === undefined ? null : (
          <BatchPaws
            size={size}
            left={left}
            label={TEXTS.progressLabel(countLabel(sequencePosition(size, left)), countLabel(size))}
          />
        )}
        <span className="annotate-progress__left">{remaining}</span>
      </>
    );
    if (code === undefined || size === undefined) {
      return { crumbs: [], detail: remaining, status, tools };
    }
    const position = countLabel(sequencePosition(size, left));
    return {
      crumbs: [
        { label: TEXTS.batch(code) },
        { label: TEXTS.sequenceOf(position, countLabel(size)) },
      ],
      detail: remaining,
      status,
      tools,
    };
  }, [code, size, left, waiting, tools, revising]);
  useScreenBar(bar);
}

function SequenceArea({
  sequence,
  annotator,
  assignment,
  scope,
  onRetry,
  onTakeAnother,
  onHome,
  noticeRef,
  boxes,
  beforeZoom,
  recompute,
  editing,
  closed,
  waiting,
  other,
  awaited,
  onContinue,
  onBroken,
  onEnded,
  revising,
  nothingToRevise,
  onBackToBatch,
  onReview,
}: {
  /** Whether the area shows an earlier answer, which has its own wait and its way back. */
  readonly revising: boolean;
  readonly nothingToRevise: NothingToRevise | undefined;
  readonly onBackToBatch: () => void;
  readonly onReview: (() => void) | undefined;
  readonly editing: CanvasEditing | undefined;
  readonly awaited: string | undefined;
  readonly other: OtherBatch | undefined;
  readonly onContinue: ((other: OtherBatch) => void) | undefined;
  readonly closed: ChangeNotice | undefined;
  readonly waiting: { readonly title: string; readonly text: string } | undefined;
  readonly onBroken: (medium: string, held: boolean) => void;
  readonly onEnded: () => void;
  readonly recompute: RecomputeTool | undefined;
  readonly boxes: readonly LabelledBox[];
  readonly beforeZoom: ReactNode;
  readonly sequence: Loaded<SequenceToAnswer | null>;
  readonly annotator: string;
  readonly assignment: string;
  readonly scope: RefObject<HTMLElement | null>;
  readonly onRetry: () => void;
  readonly onTakeAnother: (() => void) | undefined;
  readonly onHome: (() => void) | undefined;
  readonly noticeRef: (slot: HTMLElement | null) => void;
}): ReactNode {
  if (closed !== undefined) {
    return (
      <div className="annotate__state">
        <EmptyState
          icon={<Glyph name="warning-circle" />}
          title={noticeWords(closed, undefined, false).title}
          headingLevel={2}
          action={null}
        >
          {NOTICE_TEXTS.closed}
        </EmptyState>
      </div>
    );
  }
  if (sequence.kind === 'loading') {
    return (
      <div className="annotate__state" role="status">
        <p>{revising ? REVISE_TEXTS.loading : TEXTS.loading}</p>
      </div>
    );
  }
  if (sequence.kind === 'failed') {
    return (
      <div className="annotate__state">
        <EmptyState
          icon={<Glyph name="warning-circle" />}
          title={sequence.message}
          headingLevel={2}
          action={
            <>
              <Button variant={ButtonVariant.Secondary} onClick={onRetry}>
                {TEXTS.retry}
              </Button>
              {revising ? (
                <Button variant={ButtonVariant.Text} onClick={onBackToBatch}>
                  {REVISE_TEXTS.back}
                </Button>
              ) : null}
            </>
          }
        >
          {null}
        </EmptyState>
      </div>
    );
  }
  if (waiting !== undefined) {
    // Sequences that wait for their media stay in her batch, which she cannot end (UC-02 E3). The
    // frame 183:16912 draws no way to read again, which she needs where no notice says that the
    // connection is back.
    return (
      <div className="change-stage">
        <span className="change-stage__icon" aria-hidden="true">
          <SyncGlyph name="cloud-slash" />
        </span>
        <h2>{waiting.title}</h2>
        <p>{waiting.text}</p>
        <div className="change-actions">
          {other === undefined ? null : (
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                onContinue?.(other);
              }}
            >
              {OFFLINE_TEXTS.continueWith(other.code)}
            </Button>
          )}
          <Button variant={ButtonVariant.Soft} onClick={onRetry}>
            {OFFLINE_TEXTS.retry}
          </Button>
        </div>
      </div>
    );
  }
  if (nothingToRevise !== undefined) {
    return (
      <div className="annotate__state">
        <EmptyState
          icon={<Glyph name="clock" />}
          title={
            nothingToRevise === 'answer-gone' ? REVISE_TEXTS.answerGone : REVISE_TEXTS.notInBatch
          }
          headingLevel={2}
          action={
            <Button variant={ButtonVariant.Secondary} onClick={onBackToBatch}>
              {REVISE_TEXTS.back}
            </Button>
          }
        >
          {nothingToRevise === 'answer-gone' ? <p>{REVISE_TEXTS.answerGoneWhy}</p> : null}
        </EmptyState>
      </div>
    );
  }
  if (sequence.value === null) {
    return (
      <NothingLeft
        onReview={onReview}
        onFinished={onEnded}
        annotator={annotator}
        assignment={assignment}
        onTakeAnother={onTakeAnother}
        onHome={onHome}
      />
    );
  }
  return (
    <SequenceCanvas
      key={sequence.value.sequence}
      sequence={sequence.value}
      annotator={annotator}
      scope={scope}
      noticeRef={noticeRef}
      boxes={boxes}
      beforeZoom={beforeZoom}
      recompute={recompute}
      editing={editing}
      awaited={awaited}
      onBroken={onBroken}
    />
  );
}
