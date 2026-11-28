/**
 * The annotation screen's canvas: the next sequence of her batch, its media one at a time, the
 * line above them, the view tools, the controls and the fixed footer, with the batch's progress
 * in the top bar (UC-02 step 2; Figma frames 46:841, 47:2461, 368:43576, 395:689, 395:698,
 * 462:939 and 379:78662).
 *
 * The screen calls get_next_sequence for the sequence, count_sequences_left for the progress and
 * get_medium for each medium it shows. It changes nothing in PACHA: every tool changes only her
 * view, and the acts of the footer come from the screen that opens it.
 */

import { Select } from 'radix-ui';
import {
  type ReactNode,
  type RefObject,
  useEffect,
  useEffectEvent,
  useId,
  useMemo,
  useRef,
  useState,
} from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { countLabel } from '../import-card/format.ts';
import { type FailedCall, type Loaded, useLoaded } from '../surveys/loading.ts';
import { MediaStage } from './MediaStage.tsx';
import {
  type FieldLine,
  FOOTER_KEYS,
  type SequenceActions,
  SequenceFooter,
} from './SequenceFooter.tsx';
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
import { FAILURE_TEXTS, TEXTS } from './texts.ts';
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

/** What the screen needs. */
export interface AnnotateSequenceProps extends SequenceActions {
  /** The person who annotates. */
  readonly annotator: string;
  /** Her assignment on the batch. */
  readonly assignment: string;
  /** The batch, when the opening screen knows it; the paws need its size. */
  readonly batch?: BatchOfAssignment | undefined;
  /** Her fields, once the answer panel reads their names. */
  readonly fields?: FieldLine | undefined;
  /** The answer panel above the footer, which the flows of step 3 fill. */
  readonly panel?: ReactNode;
}

/** The speeds of a clip, as the select of frame 462:939 offers them. */
export const SPEEDS = [0.25, 0.5, 1, 2, 4] as const;

/**
 * Says why a call of the canvas failed, in the screen's words.
 *
 * @param result - The failed call.
 * @returns The text that the screen shows.
 */
export function failure(result: FailedCall): string {
  if (result.outcome === CallOutcome.CoreUnavailable) {
    return FAILURE_TEXTS.noCore;
  }
  if (result.outcome === CallOutcome.NotSent) {
    return FAILURE_TEXTS.notSent;
  }
  const byStatus: Readonly<Record<number, string>> = {
    403: FAILURE_TEXTS.role,
    404: FAILURE_TEXTS.unknown,
    501: FAILURE_TEXTS.notBuilt,
    503: FAILURE_TEXTS.unavailable,
  };
  return byStatus[result.refusal.status] ?? FAILURE_TEXTS.fault;
}

/**
 * Draws the canvas of the next sequence of her assignment.
 *
 * @returns The screen.
 */
export function AnnotateSequence(props: AnnotateSequenceProps): ReactNode {
  const { annotator, assignment } = props;
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  const sequence = useLoaded<SequenceToAnswer | null>(
    async () => {
      const result = await api.call('/annotation/get_next_sequence', { annotator, assignment });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failure(result) };
    },
    `${annotator}/${assignment}/${String(attempt)}`,
  );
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
  useBatchBar(props.batch, left.kind === 'ready' ? left.value : undefined);
  const retry = (): void => {
    setAttempt((count) => count + 1);
  };
  const scope = useRef<HTMLElement | null>(null);
  useKeys(scope, {
    [FOOTER_KEYS.done.toLowerCase()]: props.onDone,
    [FOOTER_KEYS.doubt.toLowerCase()]: props.onDoubt,
    [FOOTER_KEYS.blank.toLowerCase()]: props.onBlank,
  });
  return (
    // The screen takes the focus of a click anywhere on it, so its letter keys work after a
    // click on the photo or the panel, and only there (WCAG 2.2 criterion 2.1.4, D-1106).
    <section ref={scope} className="annotate" aria-label={TEXTS.screenLabel} tabIndex={-1}>
      <div className="annotate__main">
        <SequenceArea sequence={sequence} annotator={annotator} scope={scope} onRetry={retry} />
      </div>
      <aside className="annotate__panel">
        <div className="annotate__panel-body">{props.panel}</div>
        <SequenceFooter {...props} />
      </aside>
    </section>
  );
}

/**
 * Hands the top bar the batch and the sequence as crumbs, and the paws with the count of
 * sequences left after them, as frame 395:689 draws the variant «Tipo=Anotación».
 *
 * @param batch - The batch, when the opening screen knows it.
 * @param left - The sequences left, the one on the canvas included, once the core answers.
 */
function useBatchBar(batch: BatchOfAssignment | undefined, left: number | undefined): void {
  const code = batch?.code;
  const size = batch?.size;
  const bar = useMemo((): ScreenBar | undefined => {
    if (left === undefined) {
      return code === undefined ? undefined : { crumbs: [{ label: TEXTS.batch(code) }] };
    }
    const status = (
      <>
        {size === undefined ? null : <BatchPaws size={size} left={left} />}
        <span className="annotate-progress__left">{leftLabel(left)}</span>
      </>
    );
    if (code === undefined || size === undefined) {
      return { crumbs: [], detail: leftLabel(left), status };
    }
    const position = countLabel(sequencePosition(size, left));
    return {
      crumbs: [
        { label: TEXTS.batch(code) },
        { label: TEXTS.sequenceOf(position, countLabel(size)) },
      ],
      detail: leftLabel(left),
      status,
    };
  }, [code, size, left]);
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
  scope,
  onRetry,
}: {
  readonly sequence: Loaded<SequenceToAnswer | null>;
  readonly annotator: string;
  readonly scope: RefObject<HTMLElement | null>;
  readonly onRetry: () => void;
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
      <div className="annotate__state">
        <EmptyState icon={<Glyph name="check-circle" />} title={TEXTS.nothingLeft} headingLevel={2}>
          {null}
        </EmptyState>
      </div>
    );
  }
  return (
    <Canvas
      key={sequence.value.sequence}
      sequence={sequence.value}
      annotator={annotator}
      scope={scope}
    />
  );
}

/**
 * Calls the handler of a letter key pressed inside the screen and outside a text field.
 *
 * WCAG 2.2 criterion 2.1.4 lets a shortcut of one letter work only while its component has the
 * focus, so the keys listen on the screen alone: a letter pressed in the sidebar or the top bar
 * does nothing (D-1106). A letter typed in a field stays text.
 *
 * @param scope - The screen's element, whose keys the handlers take.
 * @param handlers - The handler of each key, by its lower-case letter.
 */
function useKeys(
  scope: RefObject<HTMLElement | null>,
  handlers: Readonly<Record<string, (() => void) | undefined>>,
): void {
  const onKey = useEffectEvent((event: KeyboardEvent) => {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) {
      return;
    }
    const target = event.target;
    if (
      target instanceof HTMLElement &&
      (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
    ) {
      return;
    }
    const handler = handlers[event.key.toLowerCase()];
    if (handler !== undefined) {
      event.preventDefault();
      handler();
    }
  });
  useEffect(() => {
    const element = scope.current;
    if (element === null) {
      return undefined;
    }
    const listener = (event: KeyboardEvent): void => {
      onKey(event);
    };
    element.addEventListener('keydown', listener);
    return () => {
      element.removeEventListener('keydown', listener);
    };
  }, [scope]);
}

function Canvas({
  sequence,
  annotator,
  scope,
}: {
  readonly sequence: SequenceToAnswer;
  readonly annotator: string;
  readonly scope: RefObject<HTMLElement | null>;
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
