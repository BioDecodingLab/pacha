/**
 * The timeline under the stage: the acts on boxes and tracks, the position in the sequence and a
 * row of each animal with its boxes, its stretches and its behaviour (UC-02 V1, V7, V9, V13 and
 * V14; Figma frames 47:157, 47:1930 and 292:39204 to 292:40690).
 */

import { DropdownMenu, Tooltip } from 'radix-ui';
import { Fragment, type ReactNode, useRef, useState } from 'react';

import { Glyph, type GlyphName } from '../../components/icons.tsx';
import type { AnswerDraft, FieldToAnswer } from './answer-draft.ts';
import { choiceName } from './answer-draft.ts';
import {
  type BehaviourSpans,
  boundedSpan,
  rangeOf,
  segmentsOf,
  type TimeRange,
  valuesOn,
} from './behaviour-spans.ts';
import { ToolTip } from './ToolTip.tsx';
import { TRACK_TEXTS } from './track-texts.ts';
import { CLIP_STEP_MS, type Frame, spanOf } from './track-shapes.ts';
import type { TrackEditing } from './use-track-editing.ts';

import '../../components/menu.css';

/** What the timeline needs. */
export interface TrackTimelineProps {
  readonly editing: TrackEditing;
  /** Whether her batch is blind, which asks her to draw each animal (UC-02 V17). */
  readonly blind: boolean;
  /** The field that she answers along the track, when her batch asks one. */
  readonly ranged: readonly FieldToAnswer[];
  readonly draft: AnswerDraft;
  readonly spans: BehaviourSpans;
  /** Marks a behaviour on the stretch she marked, or on the whole track. */
  readonly onBehaviour: (value: string) => void;
  /** Moves the ends of the behaviour stretch at a place in the track's list. */
  readonly onBehaviourMove: (
    track: string,
    place: number,
    ends: { readonly start: number; readonly end: number },
    gesture?: symbol,
  ) => void;
  /** How far «Shift» and an arrow jump, which her «Salto» says, in milliseconds. */
  readonly jumpLength: number;
  /** Whether the menu of behaviours is open, which «T» opens. */
  readonly behaviourOpen: boolean;
  readonly onBehaviourOpenChange: (open: boolean) => void;
}

const percent = (part: number, whole: number): string => `${String((part / whole) * 100)}%`;

// The run of boxes of one origin that a row draws as one block.
interface Run {
  readonly first: number;
  readonly last: number;
  readonly kind: string;
}

// The colours of the behaviour segments in track-editing.css (frame 47:1930).
const BEHAVIOUR_TONES = 3;

// The way that each of the two arrow keys steps along the frames.
const ARROW_SIDES: Readonly<Record<string, 1 | -1 | undefined>> = {
  ArrowLeft: -1,
  ArrowRight: 1,
};

// The widest the timeline's zoom makes the rows, as times the width of the panel.
const MOST_ZOOM = 8;

// The seconds whose numbers the ruler writes at a zoom of one; every second keeps its line.
const LABELLED_SECONDS = 20;

function runsOfBoxes(editing: TrackEditing, track: string): readonly Run[] {
  const runs: Run[] = [];
  for (const { at, view } of editing.boxes.get(track) ?? []) {
    let kind: string = view.origin;
    if (view.suggestion) {
      kind = 'suggestion';
    }
    const last = runs.at(-1);
    if (last?.kind === kind && at - last.last <= 1) {
      runs[runs.length - 1] = { ...last, last: at };
    } else {
      runs.push({ first: at, last: at, kind });
    }
  }
  return runs;
}

/** One act on boxes, with its icon, its words and its key. */
export function Act({
  text,
  tip,
  keys,
  shortcut,
  icon,
  disabled,
  onClick,
}: {
  /** The sentence that says what the act does, which its tooltip shows (D-435). */
  readonly tip: string;
  readonly text: string;
  readonly keys: string;
  readonly shortcut: string;
  readonly icon: GlyphName;
  readonly disabled: boolean;
  readonly onClick: () => void;
}): ReactNode {
  return (
    <ToolTip side="top" text={tip}>
      <button
        type="button"
        className="annotate-acts__act"
        aria-keyshortcuts={shortcut}
        disabled={disabled}
        onClick={onClick}
      >
        <Glyph name={icon} />
        {text}
        <span className="annotate-acts__key" aria-hidden="true">
          {keys}
        </span>
      </button>
    </ToolTip>
  );
}

/** The animals that can receive boxes of the animal `from`, and «Animal nuevo» (UC-02 V7.3). */
export function AnimalMenu({
  editing,
  from,
  onGive,
}: {
  readonly editing: TrackEditing;
  readonly from: string | undefined;
  readonly onGive: (to: string | undefined) => Promise<void>;
}): ReactNode {
  return (
    <DropdownMenu.Portal>
      <DropdownMenu.Content className="menu" side="top" sideOffset={6}>
        {editing.tracks
          .filter((track) => track.track !== from)
          .map((track) => (
            <DropdownMenu.Item
              key={track.track}
              className="menu__item"
              onSelect={() => {
                void onGive(track.track);
              }}
            >
              {editing.nameOf(track.track)}
            </DropdownMenu.Item>
          ))}
        <DropdownMenu.Item
          className="menu__item"
          onSelect={() => {
            void onGive(undefined);
          }}
        >
          {TRACK_TEXTS.newAnimal}
        </DropdownMenu.Item>
      </DropdownMenu.Content>
    </DropdownMenu.Portal>
  );
}

function MoveMenu({ editing }: { readonly editing: TrackEditing }): ReactNode {
  return (
    // Not modal, so the screen behind the menu stays in the accessibility tree while it is open.
    <DropdownMenu.Root modal={false}>
      <ToolTip side="top" text={TRACK_TEXTS.tips.move}>
        <DropdownMenu.Trigger className="annotate-acts__act" disabled={!editing.can.move}>
          <Glyph name="arrow-right" />
          {TRACK_TEXTS.move}
        </DropdownMenu.Trigger>
      </ToolTip>
      <AnimalMenu editing={editing} from={editing.stretch?.track} onGive={editing.give} />
    </DropdownMenu.Root>
  );
}

function BehaviourMenu({
  ranged,
  open,
  onOpenChange,
  disabled,
  onBehaviour,
}: {
  readonly ranged: readonly FieldToAnswer[];
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
  readonly disabled: boolean;
  readonly onBehaviour: (value: string) => void;
}): ReactNode {
  return (
    <DropdownMenu.Root open={open} onOpenChange={onOpenChange}>
      <ToolTip side="top" text={TRACK_TEXTS.tips.behaviour}>
        <DropdownMenu.Trigger
          className="annotate-acts__act"
          aria-keyshortcuts="T"
          disabled={disabled}
        >
          <Glyph name="pencil" />
          {TRACK_TEXTS.behaviour}
          <span className="annotate-acts__key" aria-hidden="true">
            T
          </span>
        </DropdownMenu.Trigger>
      </ToolTip>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="menu" side="top" sideOffset={6}>
          {ranged.map((field) => (
            <DropdownMenu.Group key={field.field}>
              {ranged.length > 1 ? (
                <DropdownMenu.Label className="menu__item">{field.name}</DropdownMenu.Label>
              ) : null}
              {field.choices.map((choice) => (
                <DropdownMenu.Item
                  key={choice.value}
                  className="menu__item"
                  onSelect={() => {
                    onBehaviour(choice.value);
                  }}
                >
                  {choiceName(choice)}
                </DropdownMenu.Item>
              ))}
            </DropdownMenu.Group>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

// The line of the marked stretch, which names its ends and offers its acts (frame 292:39204).
function StretchLine({ editing }: { readonly editing: TrackEditing }): ReactNode {
  const { stretch, frames } = editing;
  if (stretch === undefined) {
    return null;
  }
  const animal = editing.nameOf(stretch.track);
  const single = stretch.first === stretch.last;
  const length =
    ((frames[stretch.last]?.offset ?? 0) - (frames[stretch.first]?.offset ?? 0)) / 1000;
  return (
    <div className="annotate-stretch" role="group" aria-label={TRACK_TEXTS.marked}>
      <p className="annotate-stretch__text">
        {single
          ? TRACK_TEXTS.oneImage(animal, editing.frameName(stretch.first))
          : TRACK_TEXTS.stretch(
              animal,
              editing.frameName(stretch.first),
              editing.frameName(stretch.last),
              length.toFixed(1).replace('.', ','),
            )}
      </p>
      {single ? null : (
        <button
          type="button"
          className="annotate-acts__act"
          disabled={!editing.can.fill}
          onClick={() => {
            void editing.fill();
          }}
        >
          {TRACK_TEXTS.fillShort}
        </button>
      )}
      <button
        type="button"
        className="annotate-acts__act"
        onClick={() => {
          void editing.removeBox();
        }}
      >
        {TRACK_TEXTS.removeShort}
      </button>
      <MoveMenu editing={editing} />
      <button
        type="button"
        className="annotate-acts__act"
        aria-label={TRACK_TEXTS.closeStretch}
        onClick={editing.clearStretch}
      >
        <Glyph name="close" />
      </button>
    </div>
  );
}

// The bar of one animal: a drag or Shift and a click mark a stretch, which may be one image.
function Bar({
  editing,
  track,
}: {
  readonly editing: TrackEditing;
  readonly track: string;
}): ReactNode {
  // The frame where her drag began, and whether the pointer has left it since.
  const drag = useRef<{ readonly from: number; readonly left: boolean }>(undefined);
  const count = editing.frames.length;
  const frameAt = (element: HTMLElement, clientX: number): number => {
    const rect = element.getBoundingClientRect();
    const share = rect.width === 0 ? 0 : (clientX - rect.left) / rect.width;
    return Math.min(count - 1, Math.max(0, Math.floor(share * count)));
  };
  const markTo = (start: number, at: number): void => {
    editing.markStretch(track, spanOf(start, at));
  };
  // A press that stays on its frame marks no stretch. Once the pointer has left that frame, a
  // way back marks it alone, since a stretch may be one image (D-435).
  const dragTo = (at: number): void => {
    const started = drag.current;
    if (started !== undefined && (started.left || started.from !== at)) {
      drag.current = { from: started.from, left: true };
      markTo(started.from, at);
    }
  };
  const block = (first: number, last: number) => ({
    left: percent(first, count),
    width: percent(last - first + 1, count),
  });
  return (
    <div
      className="annotate-track__bar"
      aria-hidden="true"
      onPointerDown={(event) => {
        const at = frameAt(event.currentTarget, event.clientX);
        if (event.shiftKey) {
          markTo(editing.at, at);
          return;
        }
        event.currentTarget.setPointerCapture(event.pointerId);
        drag.current = { from: at, left: false };
        editing.select([track]);
        editing.seek(at);
      }}
      // The stretch and its times show while she drags, not only once she lets go (D-435).
      onPointerMove={(event) => {
        dragTo(frameAt(event.currentTarget, event.clientX));
      }}
      onPointerUp={(event) => {
        dragTo(frameAt(event.currentTarget, event.clientX));
        drag.current = undefined;
      }}
    >
      {runsOfBoxes(editing, track).map((run) => (
        <span
          key={run.first}
          className={`annotate-track__run annotate-track__run--${run.kind}`}
          style={block(run.first, run.last)}
        />
      ))}
      {(editing.boxes.get(track) ?? [])
        .filter((one) => !one.view.suggestion && one.view.origin === 'PlacedByPerson')
        .map((one) => (
          <span
            key={one.at}
            className="annotate-track__placed"
            style={{ left: percent(one.at + 0.5, count) }}
          />
        ))}
      {(editing.boxes.get(track) ?? [])
        .filter((one) => !one.view.suggestion && one.view.origin === 'ProposedByDetector')
        .map((one) => (
          <span
            key={one.at}
            className="annotate-track__detected"
            style={{ left: percent(one.at + 0.5, count) }}
          />
        ))}
      {editing.holes(track).map((hole) => (
        <span
          key={hole.first}
          className="annotate-track__gone"
          style={block(hole.first, hole.last)}
        >
          {TRACK_TEXTS.goneBetween(editing.frameName(hole.first), editing.frameName(hole.last))}
        </span>
      ))}
      {editing.stretch?.track === track ? (
        <span
          className="annotate-track__stretch"
          style={block(editing.stretch.first, editing.stretch.last)}
        />
      ) : null}
    </div>
  );
}

// The frames where a stretch of behaviour starts and ends.
function framesAt(frames: readonly Frame[], stretch: TimeRange) {
  return {
    first: frames.findIndex((frame) => frame.offset >= stretch.start),
    last: frames.findLastIndex((frame) => frame.offset <= stretch.end),
  };
}

/** One end of a stretch of behaviour, which she drags or steps with the arrows (D-299). */
function SpanEdge({
  editing,
  label,
  at,
  bounds,
  side,
  onMove,
}: {
  readonly editing: TrackEditing;
  readonly label: string;
  readonly at: number;
  readonly bounds: { readonly first: number; readonly last: number };
  readonly side: 'start' | 'end';
  /** Moves the end to a frame; the moves of one drag carry the same gesture. */
  readonly onMove: (to: number, gesture?: symbol) => void;
}): ReactNode {
  const dragging = useRef<symbol>(undefined);
  const count = editing.frames.length;
  const move = (to: number, gesture?: symbol): void => {
    const next = Math.min(bounds.last, Math.max(bounds.first, to));
    if (next !== at) {
      onMove(next, gesture);
    }
  };
  return (
    <span
      role="slider"
      tabIndex={0}
      // The arrows move this end, so they do not also step through the frames.
      data-own-keys
      className="annotate-behaviour__edge"
      aria-label={label}
      aria-valuemin={bounds.first}
      aria-valuemax={bounds.last}
      aria-valuenow={at}
      aria-valuetext={editing.frameName(at)}
      style={{ left: percent(side === 'start' ? at : at + 1, count) }}
      onKeyDown={(event) => {
        const step = ARROW_SIDES[event.key];
        if (step !== undefined) {
          event.preventDefault();
          move(at + step);
        }
      }}
      onPointerDown={(event) => {
        dragging.current = Symbol('edge drag');
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={(event) => {
        const rect = event.currentTarget.parentElement?.getBoundingClientRect();
        if (dragging.current !== undefined && rect !== undefined && rect.width > 0) {
          const frame = Math.floor(((event.clientX - rect.left) / rect.width) * count);
          // The end's handle stands after its frame, so the pointer's frame there is the one
          // before the handle.
          move(side === 'start' ? frame : frame - 1, dragging.current);
        }
      }}
      onPointerUp={() => {
        dragging.current = undefined;
      }}
    />
  );
}

function Row({
  editing,
  track,
  ranged,
  draft,
  spans,
  onBehaviourMove,
}: {
  readonly editing: TrackEditing;
  readonly track: string;
  readonly ranged: readonly FieldToAnswer[];
  readonly draft: AnswerDraft;
  readonly spans: BehaviourSpans;
  readonly onBehaviourMove: TrackTimelineProps['onBehaviourMove'];
}): ReactNode {
  const name = editing.nameOf(track);
  const chosen = editing.selected.includes(track);
  const hidden = editing.hidden.includes(track);
  const boxes = (editing.boxes.get(track) ?? []).filter((one) => !one.view.suggestion);
  const mine = boxes.filter((one) => one.view.origin === 'PlacedByPerson').length;
  const range = rangeOf(editing.frames, boxes);
  const values = ranged.flatMap((field) => valuesOn(draft, track, field.field));
  const marked = ranged.filter((field) => valuesOn(draft, track, field.field).length > 0);
  const segments = segmentsOf(editing.frames, values, spans[track] ?? [], range);
  // The field's own name, such as «Qué hace», names the row on screen and to a screen reader.
  const fieldNames = marked.map((field) => field.name).join(', ');
  const stretches = (spans[track] ?? []).flatMap((span, place) => {
    const inside = values.includes(span.behaviour) ? boundedSpan(span, range) : undefined;
    return inside === undefined ? [] : [{ place, span: inside }];
  });
  const nameOfValue = (value: string): string => {
    const choice = ranged.flatMap((field) => field.choices).find((one) => one.value === value);
    return choice === undefined ? value : choiceName(choice);
  };
  return (
    <li className={`annotate-track${chosen ? ' annotate-track--chosen' : ''}`}>
      <div className="annotate-track__head">
        <input
          type="checkbox"
          className="annotate-track__check"
          aria-label={TRACK_TEXTS.mark(editing.tracks.findIndex((one) => one.track === track) + 1)}
          checked={chosen}
          onChange={() => {
            editing.select(
              chosen
                ? editing.selected.filter((one) => one !== track)
                : [...editing.selected, track],
            );
          }}
        />
        <span className="annotate-track__name">
          {name}
          <span className="annotate-track__sub">{TRACK_TEXTS.boxCount(boxes.length, mine)}</span>
        </span>
        <button
          type="button"
          className="annotate-track__eye"
          aria-label={TRACK_TEXTS.seen(name)}
          aria-pressed={!hidden}
          onClick={() => {
            editing.toggleHidden(track);
          }}
        >
          <Glyph name={hidden ? 'eye-slash' : 'eye'} />
        </button>
      </div>
      <Bar editing={editing} track={track} />
      {segments.length === 0 ? null : (
        <span className="annotate-behaviour__name">{fieldNames}</span>
      )}
      {segments.length === 0 ? null : (
        <div className="annotate-behaviour-row">
          <ul className="annotate-behaviour" aria-label={`${fieldNames}: ${name}`}>
            {segments.map((segment) => (
              <li
                key={segment.first}
                className="annotate-behaviour__segment"
                // The colour follows the order in which she marked the values, and the words
                // of each segment say the value, so colour carries no meaning alone.
                data-tone={values.indexOf(segment.values[0] ?? '') % BEHAVIOUR_TONES}
                style={{
                  left: percent(segment.first, editing.frames.length),
                  width: percent(segment.last - segment.first + 1, editing.frames.length),
                }}
              >
                {segment.values.map(nameOfValue).join(', ')}
              </li>
            ))}
          </ul>
          {stretches.map(({ place, span }) => {
            const { first, last } = framesAt(editing.frames, span);
            const inside = range === undefined ? undefined : framesAt(editing.frames, range);
            const offsetOf = (at: number): number => editing.frames[at]?.offset ?? 0;
            return (
              <Fragment key={place}>
                <SpanEdge
                  editing={editing}
                  label={TRACK_TEXTS.spanStart(nameOfValue(span.behaviour), name)}
                  side="start"
                  at={first}
                  bounds={{ first: inside?.first ?? 0, last }}
                  onMove={(to, gesture) => {
                    onBehaviourMove(track, place, { start: offsetOf(to), end: span.end }, gesture);
                  }}
                />
                <SpanEdge
                  editing={editing}
                  label={TRACK_TEXTS.spanEnd(nameOfValue(span.behaviour), name)}
                  side="end"
                  at={last}
                  bounds={{ first, last: inside?.last ?? editing.frames.length - 1 }}
                  onMove={(to, gesture) => {
                    onBehaviourMove(
                      track,
                      place,
                      { start: span.start, end: offsetOf(to) },
                      gesture,
                    );
                  }}
                />
              </Fragment>
            );
          })}
        </div>
      )}
    </li>
  );
}

// The slider of the position: the arrows step a frame, «Shift» jumps and «Alt» goes to the next
// box of a person or the detector, as frame 51:2644 gives the keys.
function Position({
  editing,
  jumpLength,
}: {
  readonly editing: TrackEditing;
  readonly jumpLength: number;
}): ReactNode {
  const current = editing.frameName(editing.at);
  return (
    <div className="annotate-position">
      <input
        type="range"
        className="annotate-position__slider"
        aria-label={TRACK_TEXTS.position}
        aria-keyshortcuts="ArrowLeft ArrowRight Shift+ArrowLeft Shift+ArrowRight Alt+ArrowLeft Alt+ArrowRight Home End"
        aria-valuetext={current}
        min={0}
        max={Math.max(0, editing.frames.length - 1)}
        value={editing.at}
        onChange={(event) => {
          editing.seek(Number(event.currentTarget.value));
        }}
        onKeyDown={(event) => {
          const side = ARROW_SIDES[event.key];
          if (side === undefined || !(event.shiftKey || event.altKey)) {
            return;
          }
          event.preventDefault();
          if (event.altKey) {
            editing.toKnownBox(side);
          } else {
            editing.jump(side, jumpLength);
          }
        }}
      />
      <output className="annotate-position__value">{current}</output>
    </div>
  );
}

// The play head writes a photo as the ruler does, such as «F1» (frame 47:1930).
function playheadName(editing: TrackEditing): string {
  const { frames, at } = editing;
  return frames[at]?.instant === null
    ? TRACK_TEXTS.photoShort(frames.slice(0, at + 1).filter((one) => one.instant === null).length)
    : editing.frameName(at);
}

// The buttons and the slider that widen the rows, as frame 47:1930 draws them.
function TimelineZoom({
  zoom,
  onZoom,
}: {
  readonly zoom: number;
  readonly onZoom: (zoom: number) => void;
}): ReactNode {
  return (
    <div className="annotate-timezoom">
      <button
        type="button"
        className="annotate-acts__act"
        aria-label={TRACK_TEXTS.timelineZoomOut}
        disabled={zoom === 1}
        onClick={() => {
          onZoom(zoom - 1);
        }}
      >
        −
      </button>
      <input
        type="range"
        className="annotate-timezoom__slider"
        aria-label={TRACK_TEXTS.timelineZoom}
        min={1}
        max={MOST_ZOOM}
        value={zoom}
        onChange={(event) => {
          onZoom(Number(event.currentTarget.value));
        }}
      />
      <button
        type="button"
        className="annotate-acts__act"
        aria-label={TRACK_TEXTS.timelineZoomIn}
        disabled={zoom === MOST_ZOOM}
        onClick={() => {
          onZoom(zoom + 1);
        }}
      >
        +
      </button>
      <button
        type="button"
        className="annotate-acts__act"
        aria-label={TRACK_TEXTS.timelineFit}
        onClick={() => {
          onZoom(1);
        }}
      >
        <Glyph name="corners-out" />
      </button>
    </div>
  );
}

// A line at each second of the clip and at each photo, with its number (D-435).
function Ruler({
  frames,
  zoom,
}: {
  readonly frames: readonly Frame[];
  readonly zoom: number;
}): ReactNode {
  const seconds = frames.filter((frame) => frame.instant !== null).length / (1000 / CLIP_STEP_MS);
  const step = Math.max(1, Math.ceil(seconds / (LABELLED_SECONDS * zoom)));
  const marks = frames.flatMap((frame, at) => {
    if (frame.instant === null) {
      const photos = frames.slice(0, at + 1).filter((one) => one.instant === null).length;
      return [{ at, label: TRACK_TEXTS.photoShort(photos) }];
    }
    if (frame.instant % 1000 !== 0) {
      return [];
    }
    const second = frame.instant / 1000;
    return [{ at, label: second % step === 0 ? TRACK_TEXTS.seconds(second) : '' }];
  });
  return (
    <div className="annotate-ruler" aria-hidden="true">
      <div className="annotate-ruler__marks">
        {marks.map((mark) => (
          <span
            key={mark.at}
            className="annotate-ruler__mark"
            style={{ left: percent(mark.at, frames.length) }}
          >
            {mark.label}
          </span>
        ))}
      </div>
    </div>
  );
}

/**
 * Draws the timeline with its acts and rows.
 *
 * @returns The timeline.
 */
export function TrackTimeline(props: TrackTimelineProps): ReactNode {
  const { editing, ranged } = props;
  const { can } = editing;
  const idle = editing.busy;
  const [zoom, setZoom] = useState(1);
  // The playhead stands in the middle of the frame that she looks at.
  const playhead = { '--at': String((editing.at + 0.5) / Math.max(1, editing.frames.length)) };
  return (
    <Tooltip.Provider delayDuration={300}>
      <div className="annotate-timeline" role="group" aria-label={TRACK_TEXTS.timeline}>
        <div className="annotate-acts" role="group" aria-label={TRACK_TEXTS.toolsGroup}>
          <Act
            text={TRACK_TEXTS.confirm}
            tip={TRACK_TEXTS.tips.confirm}
            keys="K"
            shortcut="K"
            icon="check-circle"
            disabled={idle || !can.confirm}
            onClick={() => void editing.confirm()}
          />
          <Act
            text={TRACK_TEXTS.gone}
            tip={TRACK_TEXTS.tips.gone}
            keys="O"
            shortcut="O"
            icon="eye-slash"
            disabled={idle || !can.gone}
            onClick={() => void editing.goneFromHere()}
          />
          <Act
            text={TRACK_TEXTS.split}
            tip={TRACK_TEXTS.tips.split}
            keys="S"
            shortcut="S"
            icon="scissors"
            disabled={idle || !can.split}
            onClick={() => void editing.splitHere()}
          />
          <Act
            text={can.join ? TRACK_TEXTS.joinTwo : TRACK_TEXTS.join}
            tip={TRACK_TEXTS.tips.join}
            keys="U"
            shortcut="U"
            icon="merge"
            disabled={idle || !can.join}
            onClick={() => void editing.join()}
          />
          {ranged.length === 0 ? null : (
            <BehaviourMenu
              ranged={ranged}
              open={props.behaviourOpen}
              onOpenChange={props.onBehaviourOpenChange}
              disabled={!can.mark}
              onBehaviour={props.onBehaviour}
            />
          )}
          <Act
            text={TRACK_TEXTS.markStart}
            tip={TRACK_TEXTS.tips.markStart}
            keys="I"
            shortcut="I"
            icon="arrow-left"
            disabled={!can.mark}
            onClick={editing.markStart}
          />
          <Act
            text={TRACK_TEXTS.markEnd}
            tip={TRACK_TEXTS.tips.markEnd}
            keys="F"
            shortcut="F"
            icon="arrow-right"
            disabled={!can.mark}
            onClick={editing.markEnd}
          />
          <Act
            text={TRACK_TEXTS.fill}
            tip={TRACK_TEXTS.tips.fill}
            keys="L"
            shortcut="L"
            icon="selection-plus"
            disabled={idle || !can.fill}
            onClick={() => void editing.fill()}
          />
          <MoveMenu editing={editing} />
          <Act
            text={TRACK_TEXTS.remove}
            tip={TRACK_TEXTS.tips.remove}
            keys="Supr"
            shortcut="Delete"
            icon="trash"
            disabled={idle || !can.remove}
            onClick={() => void editing.removeBox()}
          />
        </div>
        <div className="annotate-timeline__position">
          <Position editing={editing} jumpLength={props.jumpLength} />
          <TimelineZoom zoom={zoom} onZoom={setZoom} />
        </div>
        <StretchLine editing={editing} />
        {editing.tracks.length === 0 ? (
          <p className="annotate-timeline__empty">
            {TRACK_TEXTS.drawYours}
            {props.blind ? ` · ${TRACK_TEXTS.blindBatch}` : ''}
          </p>
        ) : (
          <div className="annotate-scroll">
            <div
              className="annotate-scroll__content"
              style={{ width: percent(zoom, 1), ...playhead }}
            >
              <Ruler frames={editing.frames} zoom={zoom} />
              <ul className="annotate-tracks">
                {editing.tracks.map((track) => (
                  <Row
                    key={track.track}
                    editing={editing}
                    track={track.track}
                    ranged={ranged}
                    draft={props.draft}
                    spans={props.spans}
                    onBehaviourMove={props.onBehaviourMove}
                  />
                ))}
              </ul>
              <div className="annotate-playhead" aria-hidden="true">
                <span className="annotate-playhead__bubble">{playheadName(editing)}</span>
              </div>
            </div>
          </div>
        )}
        <ul className="annotate-legend">
          {Object.entries(TRACK_TEXTS.legend).map(([kind, text]) => (
            <li key={kind} className={`annotate-legend__item annotate-legend__item--${kind}`}>
              {text}
            </li>
          ))}
        </ul>
      </div>
    </Tooltip.Provider>
  );
}
