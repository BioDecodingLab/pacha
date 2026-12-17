/**
 * The annotation screen's canvas: the next sequence of her batch, its media one at a time, the
 * line above them, the view tools, the controls and the fixed footer, with the batch's progress
 * in the top bar (UC-02 step 2; Figma frames 46:841, 47:2461, 368:43576, 395:689, 395:698,
 * 462:939 and 379:78662).
 *
 * The screen calls get_next_sequence for the sequence, count_sequences_left for the progress and
 * get_medium for each medium it shows. Every tool changes only her view. «Listo, siguiente» and
 * «No hay animal» save her answer with record_sequence_answers and then show the next sequence
 * (UC-02 steps 3 and 4); the other acts of the footer come from the screen that opens it. When
 * get_next_sequence gives none, the canvas asks whether she ends the batch (UC-02 V12).
 */

import { Select, Tooltip } from 'radix-ui';
import { type ReactNode, type RefObject, useEffect, useId, useMemo, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { countLabel } from '../import-card/format.ts';
import { type Loaded, useLoaded } from '../surveys/loading.ts';
import { MediaStage } from './MediaStage.tsx';
import { AnswerArea } from './AnswerArea.tsx';
import { failure } from './failure.ts';
import { NothingLeft } from './NothingLeft.tsx';
import { FOOTER_KEYS, type SequenceActions } from './SequenceFooter.tsx';
import { ShortcutsDialog } from './ShortcutsDialog.tsx';
import {
  headerLine,
  leftLabel,
  nextZoom,
  pawStates,
  PLAIN_VIEW,
  positionOfKind,
  type SequenceToAnswer,
  sequencePosition,
  type ViewSettings,
  type Zoom,
} from './sequence-view.ts';
import { SHORTCUT_TEXTS, TEXTS } from './texts.ts';
import { useKeys } from './use-keys.ts';
import { useNextSequence } from './use-next-sequence.ts';
import { BRIGHTNESS_KEY, MAGNIFIER_KEY, ViewTools } from './ViewTools.tsx';

import '../../components/menu.css';
import './annotate-sequence.css';

/** The batch as the screen that opens the canvas knows it, from the batch she took (UC-01). */
export interface BatchOfAssignment {
  /** The batch's code, such as «KUY26-0516-5b02». */
  readonly code: string;
  /** The number of sequences in the batch. */
  readonly size: number;
}

/** What the screen needs; it owns the acts «Listo, siguiente» and «No hay animal», which save. */
export interface AnnotateSequenceProps extends Omit<SequenceActions, 'onDone' | 'onBlank'> {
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

/** The speeds of a clip, as the select of frame 462:939 offers them. */
export const SPEEDS = [0.25, 0.5, 1, 2, 4] as const;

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
  useKeys(scope, { [FOOTER_KEYS.doubt.toLowerCase()]: props.onDoubt });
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
          sequence={sequence}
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
          sequence={sequence.kind === 'ready' ? sequence.value : null}
          scope={scope}
          noticeSlot={noticeSlot}
          onNext={() => {
            movedOn.current = true;
            askAgain();
          }}
          onDoubt={props.onDoubt}
          onLater={props.onLater}
          onHandBack={props.onHandBack}
        />
      </aside>
      <ShortcutsDialog
        open={shortcutsOpen}
        onOpenChange={setShortcutsOpen}
        offersDoubt={props.onDoubt !== undefined}
      />
    </section>
  );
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
        {size === undefined ? null : <BatchPaws size={size} left={left} />}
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

// The batch's progress of frame 368:43576: twenty paws, one for each twentieth of the batch.
function BatchPaws({ size, left }: { readonly size: number; readonly left: number }): ReactNode {
  const position = countLabel(sequencePosition(size, left));
  return (
    <span
      className="annotate-progress__paws"
      role="img"
      aria-label={TEXTS.progressLabel(position, countLabel(size))}
    >
      {pawStates(size, left).map((paw) => (
        <span
          key={paw.number}
          className={`annotate-progress__paw annotate-progress__paw--${paw.state}`}
        >
          <Glyph name="paw" />
        </span>
      ))}
    </span>
  );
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
}: {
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
    <Canvas
      key={sequence.value.sequence}
      sequence={sequence.value}
      annotator={annotator}
      scope={scope}
      noticeRef={noticeRef}
    />
  );
}

function Canvas({
  sequence,
  annotator,
  scope,
  noticeRef,
}: {
  readonly sequence: SequenceToAnswer;
  readonly annotator: string;
  readonly scope: RefObject<HTMLElement | null>;
  readonly noticeRef: (slot: HTMLElement | null) => void;
}): ReactNode {
  const [index, setIndex] = useState(0);
  const [zoom, setZoom] = useState<Zoom>(100);
  const [view, setView] = useState<ViewSettings>(PLAIN_VIEW);
  const [magnifier, setMagnifier] = useState(false);
  const [lightOpen, setLightOpen] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<number>(1);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const medium = sequence.media[index];
  const line = headerLine(sequence, index);
  const isClip = medium?.kind === 'clip';
  const position = positionOfKind(sequence.media, index);
  const mediumName = TEXTS.mediumOf(medium?.kind ?? 'still', position.number, position.count);
  useKeys(scope, {
    [MAGNIFIER_KEY]: isClip
      ? undefined
      : () => {
          setMagnifier((on) => !on);
        },
    [BRIGHTNESS_KEY]: () => {
      setLightOpen((open) => !open);
    },
  });
  const show = (next: number): void => {
    setIndex(next);
    setPlaying(false);
  };
  return (
    <div className="annotate-canvas">
      <div className="annotate-canvas__header">
        <p className="annotate-canvas__line">{line}</p>
        <div className="annotate-canvas__zoom" role="group" aria-label={TEXTS.zoomLabel(zoom)}>
          <button
            type="button"
            className="annotate-chip"
            aria-label={TEXTS.zoomOut}
            disabled={zoom === 100}
            onClick={() => {
              setZoom(nextZoom(zoom, -1));
            }}
          >
            −
          </button>
          <output className="annotate-chip annotate-chip--value" aria-live="polite">
            {TEXTS.zoomLevel(zoom)}
          </output>
          <button
            type="button"
            className="annotate-chip"
            aria-label={TEXTS.zoomIn}
            disabled={zoom === 400}
            onClick={() => {
              setZoom(nextZoom(zoom, 1));
            }}
          >
            +
          </button>
          <button
            type="button"
            className="annotate-chip"
            aria-label={TEXTS.fitLabel}
            onClick={() => {
              setZoom(100);
            }}
          >
            <span className="annotate-chip__icon">
              <Glyph name="corners-out" />
            </span>
            {TEXTS.fit}
          </button>
        </div>
      </div>
      <div className="annotate-canvas__body">
        <ViewTools
          magnifier={magnifier && !isClip}
          onMagnifierChange={setMagnifier}
          magnifierWorks={!isClip}
          brightnessOpen={lightOpen}
          onBrightnessOpenChange={setLightOpen}
          view={view}
          onViewChange={setView}
        />
        <div
          className="annotate-stage"
          // eslint-disable-next-line jsx-a11y-x/no-noninteractive-tabindex -- the stage scrolls when she zooms in, and WCAG 2.1.1 asks that the keyboard reach a region that scrolls.
          tabIndex={0}
          role="region"
          aria-label={TEXTS.stageLabel(line)}
        >
          {medium === undefined ? null : (
            <MediaStage
              annotator={annotator}
              medium={medium}
              line={line}
              zoom={zoom}
              view={view}
              magnifier={magnifier && !isClip}
              speed={speed}
              videoRef={videoRef}
              onPlayingChange={setPlaying}
            />
          )}
        </div>
      </div>
      {/* The band of a missing field stands at the foot of the stage, above the controls, in a
          place of its own. The place is empty, and so takes no height, until the band comes. */}
      <div ref={noticeRef} className="annotate-canvas__notice" />
      <div className="annotate-controls" role="toolbar" aria-label={TEXTS.controlsLabel}>
        <button
          type="button"
          className="annotate-controls__button"
          aria-label={TEXTS.previousMedium}
          disabled={index === 0}
          onClick={() => {
            show(index - 1);
          }}
        >
          <Glyph name="caret-line-left" />
        </button>
        <button
          type="button"
          className="annotate-controls__button annotate-controls__button--play"
          aria-label={playing ? TEXTS.pause : TEXTS.play}
          disabled={!isClip}
          onClick={() => {
            const video = videoRef.current;
            if (video === null) {
              return;
            }
            if (video.paused) {
              void video.play();
            } else {
              video.pause();
            }
          }}
        >
          <Glyph name={playing ? 'player-pause' : 'player-play'} />
        </button>
        <button
          type="button"
          className="annotate-controls__button"
          aria-label={TEXTS.nextMedium}
          disabled={index >= sequence.media.length - 1}
          onClick={() => {
            show(index + 1);
          }}
        >
          <Glyph name="caret-line-right" />
        </button>
        <p className="annotate-controls__place">
          {TEXTS.placeLabel(mediumName, TEXTS.speedValue(speed))}
        </p>
        <SpeedChip speed={speed} disabled={!isClip} onSpeedChange={setSpeed} />
      </div>
    </div>
  );
}

/**
 * Draws the clip's speed as the chip «Velocidad 1×» of frame 462:939, a Radix Primitives select
 * whose list opens under it (D-1106).
 *
 * @returns The chip.
 */
function SpeedChip({
  speed,
  disabled,
  onSpeedChange,
}: {
  readonly speed: number;
  readonly disabled: boolean;
  readonly onSpeedChange: (speed: number) => void;
}): ReactNode {
  const labelId = useId();
  return (
    <Select.Root
      value={String(speed)}
      disabled={disabled}
      onValueChange={(chosen) => {
        onSpeedChange(Number(chosen));
      }}
    >
      <Select.Trigger className="annotate-speed" aria-labelledby={labelId}>
        <span id={labelId} className="annotate-speed__label">
          {TEXTS.speed}
        </span>
        <span className="annotate-speed__value">
          <Select.Value />
        </span>
        <Select.Icon className="annotate-speed__caret">
          <Glyph name="caret-down" />
        </Select.Icon>
      </Select.Trigger>
      <Select.Portal>
        <Select.Content className="menu" position="popper" side="top" sideOffset={6}>
          <Select.Viewport>
            {SPEEDS.map((rate) => (
              <Select.Item key={rate} value={String(rate)} className="menu__item">
                <Select.ItemText>{TEXTS.speedValue(rate)}</Select.ItemText>
                <Select.ItemIndicator className="menu__check">
                  <Glyph name="check" />
                </Select.ItemIndicator>
              </Select.Item>
            ))}
          </Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  );
}
