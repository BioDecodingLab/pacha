/**
 * The canvas of a sequence: its media one at a time, the line above them, the view tools and the
 * controls under the stage (UC-02 step 2 and UC-16 step 2; Figma frames 46:841, 47:2461, 368:43576,
 * 395:689, 395:698, 462:939 and 50:1784).
 *
 * The annotation screen and the review screen both draw it. It reads only the media of the
 * sequence and the place of its deployment, so each screen hands it those two and the screen's own
 * parts stay outside: the panel, the footer and the batch's progress.
 */

import { Select } from 'radix-ui';
import { type ReactNode, type RefObject, useId, useRef, useState } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { MediaStage, type StageBox } from './MediaStage.tsx';
import {
  type CanvasSequence,
  headerLine,
  nextZoom,
  PLAIN_VIEW,
  positionOfKind,
  type ViewSettings,
  type Zoom,
} from './sequence-view.ts';
import { TEXTS } from './texts.ts';
import { useKeys } from './use-keys.ts';
import {
  BRIGHTNESS_KEY,
  MAGNIFIER_KEY,
  RECOMPUTE_KEY,
  type RecomputeTool,
  ViewTools,
} from './ViewTools.tsx';

import '../../components/menu.css';
import './annotate-sequence.css';

/** The speeds of a clip, as the select of frame 462:939 offers them. */
export const SPEEDS = [0.25, 0.5, 1, 2, 4] as const;

/** What the canvas needs. */
export interface SequenceCanvasProps {
  /** The media and the place of the sequence on screen. */
  readonly sequence: CanvasSequence;
  /** The person who looks at the media; the core reads each file for her. */
  readonly annotator: string;
  /** The screen's element, whose letter keys Z and C work the tools. */
  readonly scope: RefObject<HTMLElement | null>;
  /** Receives the place at the foot of the stage where a band that names a problem belongs. */
  readonly noticeRef: (slot: HTMLElement | null) => void;
  /**
   * What stands at the end of the line above the stage, after the zoom: the review screen puts its
   * position among the doubtful fields there (frame 50:1784).
   */
  readonly headerEnd?: ReactNode;
  /**
   * What stands before the zoom: the annotation screen puts the ring of a sequence still in
   * preparation there (frame 143:14526).
   */
  readonly beforeZoom?: ReactNode;
  /** The animals whose boxes the stage draws on each photo, with their labels. */
  readonly boxes?: readonly StageBox[];
  /** The tool that asks for the proposals again (UC-02 V16), where the screen offers it. */
  readonly recompute?: RecomputeTool | undefined;
  /** Called once when a medium did not open twice (UC-02 E1 step 2). */
  readonly onBroken?: ((medium: string, held: boolean) => void) | undefined;
  /** The medium whose file waits for the connection, if one does (UC-02 E3). */
  readonly awaited?: string | undefined;
}

/**
 * Draws the canvas of a sequence.
 *
 * @param props - The sequence, the person, the screen's element and the optional end of the line.
 * @returns The canvas.
 */
export function SequenceCanvas({
  sequence,
  annotator,
  scope,
  noticeRef,
  headerEnd,
  beforeZoom,
  boxes = [],
  recompute,
  onBroken,
  awaited,
}: SequenceCanvasProps): ReactNode {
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
    '+': () => {
      setZoom(nextZoom(zoom, 1));
    },
    '-': () => {
      setZoom(nextZoom(zoom, -1));
    },
    ' ': isClip
      ? () => {
          playOrPause(videoRef.current);
        }
      : undefined,
    [MAGNIFIER_KEY]: isClip
      ? undefined
      : () => {
          setMagnifier((on) => !on);
        },
    [BRIGHTNESS_KEY]: () => {
      setLightOpen((open) => !open);
    },
    [RECOMPUTE_KEY]: recompute === undefined || recompute.busy ? undefined : recompute.onOpen,
  });
  const show = (next: number): void => {
    setIndex(next);
    setPlaying(false);
  };
  return (
    <div className="annotate-canvas">
      <div className="annotate-canvas__header">
        <p className="annotate-canvas__line">{line}</p>
        {beforeZoom}
        <div className="annotate-canvas__zoom" role="group" aria-label={TEXTS.zoomLabel(zoom)}>
          <button
            type="button"
            className="annotate-chip"
            aria-label={TEXTS.zoomOut}
            aria-keyshortcuts="-"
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
            aria-keyshortcuts="+"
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
        {headerEnd}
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
          recompute={recompute}
        />
        <div
          className="annotate-stage"
          data-guide="media"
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
              boxes={boxes.filter((box) => box.medium === medium.medium)}
              onBroken={onBroken}
              waits={awaited === medium.medium}
              place={position}
            />
          )}
        </div>
      </div>
      {/* The band of a missing field stands at the foot of the stage, above the controls, in a
          place of its own. The place is empty, and so takes no height, until the band comes. */}
      <div ref={noticeRef} className="annotate-canvas__notice" />
      <div
        className="annotate-controls"
        role="toolbar"
        aria-label={TEXTS.controlsLabel}
        data-guide="timeline"
      >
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
          aria-keyshortcuts="Space"
          disabled={!isClip}
          onClick={() => {
            playOrPause(videoRef.current);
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

function playOrPause(video: HTMLVideoElement | null): void {
  if (video === null) {
    return;
  }
  if (video.paused) {
    void video.play();
  } else {
    video.pause();
  }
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
