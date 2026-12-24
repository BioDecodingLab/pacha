/**
 * The annotation screen's canvas: the next sequence of her batch, its media one at a time, the
 * line above them, the view tools, the controls and the fixed footer, with the batch's progress
 * in the top bar (UC-02 step 2; Figma frames 46:841, 47:2461, 368:43576, 395:689, 395:698,
 * 462:939 and 379:78662).
 *
 * The screen calls get_next_sequence for the sequence, count_sequences_left for the progress and
 * get_medium for each medium it shows. Every tool changes only her view. «Listo, siguiente» and
 * «No hay animal» save her answer with record_sequence_answers and then show the next sequence
 * (UC-02 steps 3 and 4); the other acts of the footer come from the screen that opens it. The
 * tool «Recalcular propuestas» asks for the proposals again, which a blind batch never offers
 * (UC-02 V16 and V17). When get_next_sequence gives none, the canvas asks whether she ends the
 * batch (UC-02 V12).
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
import { type Loaded, useLoaded } from '../surveys/loading.ts';
import { EMPTY_DRAFT } from './answer-draft.ts';
import { BatchPaws } from './BatchPaws.tsx';
import { SequenceCanvas } from './Canvas.tsx';
import { AnswerArea, type MarkedSequence } from './AnswerArea.tsx';
import { failure } from './failure.ts';
import { Guide } from './Guide.tsx';
import { NothingLeft } from './NothingLeft.tsx';
import { PreparingBand, PreparingRing } from './Preparing.tsx';
import { RecomputeDialog } from './RecomputeDialog.tsx';
import { withRecomputed } from './recompute.ts';
import { type LabelledBox, labelledBoxes } from './proposals.ts';
import type { SequenceActions } from './SequenceFooter.tsx';
import { ACCEPT_ROW, type ShortcutRow, SHORTCUT_ROWS } from './shortcuts.ts';
import { ShortcutsDialog } from './ShortcutsDialog.tsx';
import { leftLabel, type SequenceToAnswer, sequencePosition } from './sequence-view.ts';
import type { OpenWork } from '../hand-back/hand-back-view.ts';
import { SHORTCUT_TEXTS, TEXTS } from './texts.ts';
import { useGuide } from './use-guide.ts';
import { useNextSequence } from './use-next-sequence.ts';
import { useRecompute } from './use-recompute.ts';
import { useShownSequence } from './use-shown-sequence.ts';
import { RECOMPUTE_KEY, type RecomputeTool } from './ViewTools.tsx';

import './annotate-sequence.css';

/** The batch as the screen that opens the canvas knows it, from the batch she took (UC-01). */
export interface BatchOfAssignment {
  /** The batch's code, such as «KUY26-0516-5b02». */
  readonly code: string;
  /** The number of sequences in the batch. */
  readonly size: number;
}

/**
 * What the screen needs; it owns the acts «Listo, siguiente», «Duda» and «No hay animal», which
 * change her answer.
 */
export interface AnnotateSequenceProps extends Omit<
  SequenceActions,
  'onDone' | 'onDoubt' | 'onBlank' | 'onHandBack'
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
}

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

/**
 * Draws the canvas of the next sequence of her assignment.
 *
 * @returns The screen.
 */
export function AnnotateSequence(props: AnnotateSequenceProps): ReactNode {
  const { annotator, assignment } = props;
  const api = useLocalApi();
  const { sequence, askAgain } = useNextSequence(annotator, assignment);
  const sequenceKey = sequence.kind === 'ready' ? (sequence.value?.sequence ?? 'none') : '';
  const left = useLoaded<number>(async () => {
    const result = await api.call('/annotation/count_sequences_left', {
      holder: annotator,
      assignment,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failure(result) };
  }, `${annotator}/${assignment}/${sequenceKey}`);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const {
    shown: base,
    progress,
    preparing,
    unread,
    behind,
    removeAnimal,
    readTracks,
  } = useShownSequence(annotator, assignment, sequence.kind === 'ready' ? sequence.value : null);
  // A blind batch shows no program's proposal, so it reads and offers no recompute (UC-02 V17).
  const asks = base !== null && !base.blind;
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
  const boxes = useMemo((): readonly LabelledBox[] => {
    if (shown === null) {
      return [];
    }
    const mine = marked?.sequence === shown.sequence ? marked : undefined;
    return labelledBoxes(
      shown.tracks,
      mine?.fields ?? [],
      mine?.draft ?? EMPTY_DRAFT,
      shown.proposals,
      shown.fields,
    );
  }, [shown, marked]);
  const guide = useGuide(annotator, assignment, shown);
  // The button «Atajos» stands in the top bar, so the screen hands it up with the batch's levels.
  // Below 1440 px its word leaves the page and the icon stays, so the crumbs keep their room
  // (annotate-sequence.css). Its name «Atajos de teclado» then shows in a Radix Primitives
  // tooltip, which opens on keyboard focus as well as on hover, since a title attribute never
  // shows to a person who moves with the keyboard (CODING_RULES section 3, D-1106). The bar
  // draws this element outside the screen, so it brings its own tooltip provider.
  const tools = useMemo(
    () => (
      <Tooltip.Provider delayDuration={300}>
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
    [],
  );
  useBatchBar(props.batch, left.kind === 'ready' ? left.value : undefined, tools);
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
  return (
    // The screen takes the focus of a click anywhere on it, so its letter keys work after a
    // click on the photo or the panel, and only there (WCAG 2.2 criterion 2.1.4, D-1106).
    <section ref={scope} className="annotate" aria-label={TEXTS.screenLabel} tabIndex={-1}>
      <div className="annotate__main">
        <SequenceArea
          sequence={sequence.kind === 'ready' ? { kind: 'ready', value: shown } : sequence}
          boxes={boxes}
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
          onRetry={askAgain}
          onTakeAnother={props.onTakeAnother}
          onHome={props.onHome}
          noticeRef={setNoticeSlot}
        />
      </div>
      <aside className="annotate__panel">
        <AnswerArea
          annotator={annotator}
          assignment={assignment}
          sequence={shown}
          preparation={preparing ? progress : undefined}
          unread={unread}
          // The core may not take a recomputed proposal in a wide acceptance, so each value
          // then travels by itself, also while a run may bring proposals that nobody read.
          behind={behind || recompute.behind}
          made={added?.made}
          recompute={recompute.outcome}
          refusal={recomputeOpen ? undefined : recompute.refusal}
          onRemoveAnimal={removeAnimal}
          onMarked={setMarked}
          scope={scope}
          noticeSlot={noticeSlot}
          onNext={() => {
            movedOn.current = true;
            askAgain();
          }}
          onLater={props.onLater}
          onHandBack={
            props.onHandBack === undefined
              ? undefined
              : () => {
                  props.onHandBack?.(openWork(shown?.sequence, props.batch?.size, left));
                }
          }
        />
      </aside>
      {preparing && noticeSlot !== null ? createPortal(<PreparingBand />, noticeSlot) : null}
      <ShortcutsDialog
        open={shortcutsOpen}
        onOpenChange={setShortcutsOpen}
        rows={shortcutRows(shown, asks)}
        onReplayGuide={shown === null ? undefined : guide.replay}
      />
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
function shortcutRows(shown: SequenceToAnswer | null, asks: boolean): readonly ShortcutRow[] {
  const rows = SHORTCUT_ROWS.filter(
    (row) => asks || !row.controls.includes(RECOMPUTE_KEY.toUpperCase()),
  );
  return shown === null || shown.proposals.length === 0 ? rows : [...rows, ACCEPT_ROW];
}

/**
 * Hands the top bar the batch and the sequence as crumbs, and the paws with the count of
 * sequences left after them, as frame 395:689 draws the variant «Tipo=Anotación».
 *
 * @param batch - The batch, when the opening screen knows it.
 * @param left - The sequences left, the one on the canvas included, once the core answers.
 * @param tools - The controls of the screen at the bar's end, such as the button «Atajos».
 */
function useBatchBar(
  batch: BatchOfAssignment | undefined,
  left: number | undefined,
  tools: ReactNode,
): void {
  const code = batch?.code;
  const size = batch?.size;
  const bar = useMemo((): ScreenBar => {
    if (left === undefined) {
      return { crumbs: code === undefined ? [] : [{ label: TEXTS.batch(code) }], tools };
    }
    const status = (
      <>
        {size === undefined ? null : (
          <BatchPaws
            size={size}
            left={left}
            label={TEXTS.progressLabel(countLabel(sequencePosition(size, left)), countLabel(size))}
          />
        )}
        <span className="annotate-progress__left">{leftLabel(left)}</span>
      </>
    );
    if (code === undefined || size === undefined) {
      return { crumbs: [], detail: leftLabel(left), status, tools };
    }
    const position = countLabel(sequencePosition(size, left));
    return {
      crumbs: [
        { label: TEXTS.batch(code) },
        { label: TEXTS.sequenceOf(position, countLabel(size)) },
      ],
      detail: leftLabel(left),
      status,
      tools,
    };
  }, [code, size, left, tools]);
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
}: {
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
  if (sequence.kind === 'loading') {
    return (
      <div className="annotate__state" role="status">
        <p>{TEXTS.loading}</p>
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
            <Button variant={ButtonVariant.Secondary} onClick={onRetry}>
              {TEXTS.retry}
            </Button>
          }
        >
          {null}
        </EmptyState>
      </div>
    );
  }
  if (sequence.value === null) {
    return (
      <NothingLeft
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
    />
  );
}
