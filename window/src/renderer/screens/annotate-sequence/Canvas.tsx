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
import { type ReactNode, type RefObject, useEffect, useId, useRef, useState } from 'react';

import { Glyph } from '../../components/icons.tsx';
import type { AnswerDraft, FieldToAnswer } from './answer-draft.ts';
import type { BehaviourSpans } from './behaviour-spans.ts';
import { BoxLayer, type BoxTools, CENTRED_DRAFT } from './BoxLayer.tsx';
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
import { TRACK_TEXTS } from './track-texts.ts';
import { type Box, frameIndex, JUMP_MS } from './track-shapes.ts';
import { TrackTimeline, type TrackTimelineProps } from './TrackTimeline.tsx';
import type { LabelledBox } from './proposals.ts';
import { useKeys } from './use-keys.ts';
import { Tool, type TrackEditing } from './use-track-editing.ts';
import {
  BRIGHTNESS_KEY,
  MAGNIFIER_KEY,
  RECOMPUTE_KEY,
  type RecomputeTool,
  ViewTools,
} from './ViewTools.tsx';

import '../../components/menu.css';
import './annotate-sequence.css';
import './track-editing.css';

/** The speeds of a clip, as the select of frame 462:939 offers them. */
export const SPEEDS = [0.25, 0.5, 1, 2, 4] as const;

/** The jumps back and forward in a clip, in milliseconds (UC-02 V9.1, D-446). */
export const JUMPS_MS = [500, 1000, 2000] as const;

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
  /** Her work on the boxes and tracks, where she may change them. */
  readonly editing?: CanvasEditing | undefined;
  /** Her boxes on a photo, where the screen keeps them until she saves her answer (UC-16 V1). */
  readonly boxTools?: CanvasBoxTools | undefined;
  /** The tool that asks for the proposals again (UC-02 V16), where the screen offers it. */
  readonly recompute?: RecomputeTool | undefined;
  /** Called once when a medium did not open twice (UC-02 E1 step 2). */
  readonly onBroken?: ((medium: string, held: boolean) => void) | undefined;
  /** The medium whose file waits for the connection, if one does (UC-02 E3). */
  readonly awaited?: string | undefined;
}

/** What the canvas needs to change the boxes and to show the timeline. */
export interface CanvasEditing {
  readonly work: TrackEditing;
  readonly labels: readonly LabelledBox[];
  readonly blind: boolean;
  readonly ranged: readonly FieldToAnswer[];
  readonly draft: AnswerDraft;
  readonly spans: BehaviourSpans;
  readonly onBehaviour: (value: string) => void;
  readonly onBehaviourMove: TrackTimelineProps['onBehaviourMove'];
}

/**
 * Her boxes where no core command keeps them: the review screen holds them until her answer takes
 * them. They show on photos only, because an answer's box has no instant of a clip.
 */
export interface CanvasBoxTools {
  /** Set once her boxes can change no more, when they show and take no tool or key. */
  readonly locked: boolean;
  readonly tool: Tool;
  readonly setTool: (tool: Tool) => void;
  readonly setSize: (medium: string, size: { width: number; height: number }) => void;
  readonly layerFor: (medium: string) => BoxTools;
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
  editing,
  boxTools,
  onBroken,
  awaited,
}: SequenceCanvasProps): ReactNode {
  const [ownIndex, setIndex] = useState(0);
  const work = editing?.work;
  // Where she can change the boxes, the frame of the timeline says which medium shows.
  const index =
    work?.frame === undefined
      ? ownIndex
      : sequence.media.findIndex((one) => one.medium === work.frame?.medium);
  const [newBox, setNewBox] = useState<Box>();
  const [behaviourOpen, setBehaviourOpen] = useState(false);
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const [zoom, setZoom] = useState<Zoom>(100);
  const [view, setView] = useState<ViewSettings>(PLAIN_VIEW);
  const [magnifier, setMagnifier] = useState(false);
  const [lightOpen, setLightOpen] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<number>(1);
  const [jumpLength, setJumpLength] = useState<number>(JUMP_MS);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  // An act or a dropped draft may take away the box or the button that held the focus, which
  // would leave the keys of the screen dead. The stage then takes the focus (WCAG 2.4.3).
  const stageRef = useRef<HTMLDivElement | null>(null);
  const actNotice = editing?.work.notice;
  const before = useRef({ actNotice, newBox });
  useEffect(() => {
    const was = before.current;
    before.current = { actNotice, newBox };
    const dropped = was.newBox !== undefined && newBox === undefined;
    if ((was.actNotice !== actNotice || dropped) && document.activeElement === document.body) {
      stageRef.current?.focus();
    }
  }, [actNotice, newBox]);
  const medium = sequence.media[index];
  const line = headerLine(sequence, index);
  const isClip = medium?.kind === 'clip';
  const position = positionOfKind(sequence.media, index);
  const mediumName = TEXTS.mediumOf(medium?.kind ?? 'still', position.number, position.count);
  const own = work === undefined && !isClip ? boxTools : undefined;
  const drawable = own?.locked === false ? own : undefined;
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
    const shownMedium = sequence.media[next];
    if (work !== undefined && shownMedium !== undefined) {
      work.seek(work.frames.findIndex((one) => one.medium === shownMedium.medium));
    }
  };
  const act = (run: (held: TrackEditing) => unknown): (() => void) | undefined =>
    work === undefined
      ? undefined
      : () => {
          run(work);
        };
  // The keys V, N, Enter and Escape of her own boxes, where no track editing answers them.
  useKeys(scope, {
    ...(drawable === undefined
      ? {}
      : {
          v: () => {
            drawable.setTool(Tool.Select);
          },
          n: () => {
            drawable.setTool(Tool.Draw);
          },
          escape: () => {
            setNewBox(undefined);
            drawable.setTool(Tool.Select);
          },
          enter:
            drawable.tool === Tool.Draw && newBox === undefined
              ? () => {
                  setNewBox(CENTRED_DRAFT);
                }
              : undefined,
        }),
  });
  useKeys(scope, {
    v: act((held) => {
      held.setTool(Tool.Select);
    }),
    n: act((held) => {
      held.setTool(Tool.Draw);
    }),
    h: act((held) => {
      held.setTool(Tool.Pan);
    }),
    '0': () => {
      setZoom(100);
    },
    // A box that holds the focus takes «Escape» to drop its own change.
    escape:
      work === undefined
        ? undefined
        : (event) => {
            if (event.target instanceof Element && event.target.closest('[data-own-keys]')) {
              return;
            }
            setNewBox(undefined);
            work.clearStretch();
            // With no animal marked, her next box starts a new one (UC-02 V7.1).
            work.select([]);
            work.setTool(Tool.Select);
          },
    i: act((held) => {
      held.markStart();
    }),
    f: act((held) => {
      held.markEnd();
    }),
    k: act((held) => held.confirm()),
    o: act((held) => held.goneFromHere()),
    l: act((held) => held.fill()),
    s: act((held) => held.splitHere()),
    u: act((held) => held.join()),
    t:
      (editing?.ranged.length ?? 0) === 0 || work?.can.mark !== true
        ? undefined
        : () => {
            setBehaviourOpen(true);
          },
    delete:
      work === undefined
        ? undefined
        : (event) => {
            void (event.shiftKey ? work.removeAnimal() : work.removeBox());
          },
    'ctrl+z': act((held) => held.undo()),
    'ctrl+y': act((held) => held.redo()),
  });
  // The arrows step through the frames while the whole photo shows; on a zoomed photo they
  // scroll the stage, and the slider of the timeline still steps (WCAG 2.1.1).
  const steps = (side: 1 | -1) =>
    work === undefined || zoom !== 100
      ? undefined
      : (event: KeyboardEvent): void => {
          if (event.target instanceof Element && event.target.closest('[data-own-keys]') === null) {
            if (event.shiftKey) {
              work.jump(side, jumpLength);
            } else {
              work.seek(work.at + side);
            }
          }
        };
  const toKnownBox = (side: 1 | -1) =>
    act((held) => {
      held.toKnownBox(side);
    });
  useKeys(canvasRef, {
    arrowleft: steps(-1),
    arrowright: steps(1),
    'alt+arrowleft': toKnownBox(-1),
    'alt+arrowright': toKnownBox(1),
    home: act((held) => {
      held.seek(0);
    }),
    end: act((held) => {
      held.seek(held.frames.length - 1);
    }),
    enter:
      work?.tool === Tool.Draw && newBox === undefined
        ? () => {
            if (work.held) {
              work.notify({ text: TRACK_TEXTS.stillPreparing, problem: true });
            } else {
              setNewBox(CENTRED_DRAFT);
            }
          }
        : undefined,
  });
  // With the hand tool, a drag moves a zoomed photo under the stage (frame 51:2644, «H»).
  const panFrom = useRef<{ readonly x: number; readonly y: number } | undefined>(undefined);
  const following = work?.following;
  const resting =
    work?.notice ??
    (editing?.blind === true ? { text: TRACK_TEXTS.blindNotice, problem: false } : undefined);
  // While a new box is drawn the band says how to draw it (frame 47:157).
  const notice = newBox === undefined ? resting : { text: TRACK_TEXTS.drawHint, problem: false };
  return (
    <div ref={canvasRef} className="annotate-canvas">
      <div className="annotate-canvas__header">
        <p className="annotate-canvas__line">{line}</p>
        {beforeZoom}
        {following === undefined || work === undefined ? null : (
          <p className="annotate-chip annotate-following" role="status">
            {TRACK_TEXTS.following(
              work.nameOf(following.track),
              Math.round((following.following_progress ?? 0) * 100),
            )}
          </p>
        )}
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
            aria-keyshortcuts="0"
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
          editing={work}
          pointer={drawable ?? work}
        />
        <div
          className={`annotate-stage${work?.tool === Tool.Pan ? ' annotate-stage--pan' : ''}`}
          onPointerDown={(event) => {
            if (work?.tool === Tool.Pan) {
              panFrom.current = { x: event.clientX, y: event.clientY };
            }
          }}
          onPointerMove={(event) => {
            if (panFrom.current !== undefined) {
              event.currentTarget.scrollLeft -= event.clientX - panFrom.current.x;
              event.currentTarget.scrollTop -= event.clientY - panFrom.current.y;
              panFrom.current = { x: event.clientX, y: event.clientY };
            }
          }}
          onPointerUp={() => {
            panFrom.current = undefined;
          }}
          ref={stageRef}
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
              {...(editing === undefined || work === undefined
                ? {}
                : {
                    overlay: (
                      <BoxLayer
                        editing={work}
                        bar={work}
                        labels={editing.labels}
                        draft={newBox}
                        onDraft={setNewBox}
                      />
                    ),
                    onSize: work.setSize,
                    onClipLength: work.setClipLength,
                    clipTime: work.frame?.instant ?? undefined,
                    onClipTime: (milliseconds: number) => {
                      const ref = {
                        medium: medium.medium,
                        instant: `PT${String(milliseconds / 1000)}S`,
                      };
                      work.seek(frameIndex(work.frames, ref));
                    },
                  })}
              {...(own === undefined
                ? {}
                : {
                    overlay: (
                      <BoxLayer
                        editing={own.layerFor(medium.medium)}
                        labels={[]}
                        draft={newBox}
                        onDraft={setNewBox}
                      />
                    ),
                    onSize: own.setSize,
                  })}
              onBroken={onBroken}
              waits={awaited === medium.medium}
              place={position}
            />
          )}
        </div>
      </div>
      {/* The band of a missing field stands at the foot of the stage, above the controls, in a
          place of its own. The place is empty, and so takes no height, until the band comes. */}
      {notice === undefined ? null : (
        <div
          className={`annotate-band${notice.problem === true ? ' annotate-band--problem' : ''}`}
          role="status"
        >
          <p>{notice.text}</p>
          {work?.reversible === true && newBox === undefined ? (
            <button type="button" className="annotate-band__undo" onClick={() => void work.undo()}>
              {TRACK_TEXTS.undo}
            </button>
          ) : null}
        </div>
      )}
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
        {/* The jumps belong to the timeline, which a canvas without her boxes has not. */}
        {work === undefined ? null : (
          <ChoiceChip
            label={TEXTS.jump}
            value={jumpLength}
            choices={JUMPS_MS}
            wording={TEXTS.jumpValue}
            disabled={!isClip}
            onChange={setJumpLength}
          />
        )}
        <ChoiceChip
          label={TEXTS.speed}
          value={speed}
          choices={SPEEDS}
          wording={TEXTS.speedValue}
          disabled={!isClip}
          onChange={setSpeed}
        />
      </div>
      {editing === undefined || work === undefined ? null : (
        <TrackTimeline
          editing={work}
          blind={editing.blind}
          ranged={editing.ranged}
          draft={editing.draft}
          spans={editing.spans}
          onBehaviour={editing.onBehaviour}
          onBehaviourMove={editing.onBehaviourMove}
          jumpLength={jumpLength}
          behaviourOpen={behaviourOpen}
          onBehaviourOpenChange={setBehaviourOpen}
        />
      )}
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
 * Draws a choice of the clip player as a chip, such as «Velocidad 1×» or «Salto 1 s» of frame
 * 462:939: a Radix Primitives select whose list opens above it (D-1106).
 *
 * @returns The chip.
 */
function ChoiceChip({
  label,
  value,
  choices,
  wording,
  disabled,
  onChange,
}: {
  readonly label: string;
  readonly value: number;
  readonly choices: readonly number[];
  readonly wording: (choice: number) => string;
  readonly disabled: boolean;
  readonly onChange: (choice: number) => void;
}): ReactNode {
  const labelId = useId();
  return (
    <Select.Root
      value={String(value)}
      disabled={disabled}
      onValueChange={(chosen) => {
        onChange(Number(chosen));
      }}
    >
      <Select.Trigger className="annotate-speed" aria-labelledby={labelId}>
        <span id={labelId} className="annotate-speed__label">
          {label}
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
            {choices.map((choice) => (
              <Select.Item key={choice} value={String(choice)} className="menu__item">
                <Select.ItemText>{wording(choice)}</Select.ItemText>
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
