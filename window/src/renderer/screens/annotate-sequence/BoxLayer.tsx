/**
 * The boxes over the photo or the clip frame that she works on: she draws, moves and resizes
 * them with the pointer or the keyboard, and the bar of acts stands by the box that she chose
 * (UC-02 V1, V9, V14 and V17; Figma frames 47:157, 47:696 and 47:1128; component 462:847).
 *
 * A box keeps fractions of the medium, so it fits at any zoom; the keyboard steps in pixels of
 * the medium, which the stage reads when it opens the file.
 */

import {
  type CSSProperties,
  Fragment,
  type KeyboardEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from 'react';

import { BoxBar } from './BoxBar.tsx';
import type { LabelledBox } from './proposals.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import type { Box } from './track-shapes.ts';
import { Tool, type TrackEditing } from './use-track-editing.ts';

/** A step of the arrow keys, and of the arrow keys with Shift, in pixels of the medium. */
export const NUDGE_PIXELS = 1;
export const LONG_NUDGE_PIXELS = 10;

// A drag smaller than this part of the medium is a click, so it draws no box.
const MINIMUM_SIDE = 0.005;

// The size of the box that Enter starts for her to move, as a part of the medium.
const DRAFT_SIDE = 0.2;

/** The box that the keyboard starts in the middle of the frame. */
export const CENTRED_DRAFT: Box = {
  bbox_x: (1 - DRAFT_SIDE) / 2,
  bbox_y: (1 - DRAFT_SIDE) / 2,
  bbox_width: DRAFT_SIDE,
  bbox_height: DRAFT_SIDE,
};

const clamp = (part: number, most = 1): number => Math.min(most, Math.max(0, part));

/** Moves a box by fractions of the medium, keeping it inside. */
export function movedBox(box: Box, dx: number, dy: number): Box {
  return {
    ...box,
    bbox_x: clamp(box.bbox_x + dx, 1 - box.bbox_width),
    bbox_y: clamp(box.bbox_y + dy, 1 - box.bbox_height),
  };
}

/** A handle of a box, named by the sides that it moves: north, east, south and west. */
export type Handle = 'nw' | 'n' | 'ne' | 'e' | 'se' | 's' | 'sw' | 'w';

/** The eight handles of the chosen box, as frame 47:696 draws them. */
export const HANDLES: readonly Handle[] = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'];

/**
 * The box after she drags one of its handles to a point. A side that the handle does not name
 * stays where it was, and a side dragged past the opposite one swaps with it.
 */
export function resizedBox(
  box: Box,
  handle: Handle,
  to: { readonly x: number; readonly y: number },
): Box {
  const left = handle.includes('w') ? to.x : box.bbox_x;
  const right = handle.includes('e') ? to.x : box.bbox_x + box.bbox_width;
  const top = handle.includes('n') ? to.y : box.bbox_y;
  const bottom = handle.includes('s') ? to.y : box.bbox_y + box.bbox_height;
  return boxBetween({ x: left, y: top }, { x: right, y: bottom });
}

/** The box between two points, whichever corner she started from. */
export function boxBetween(
  one: { readonly x: number; readonly y: number },
  other: { readonly x: number; readonly y: number },
): Box {
  const left = clamp(Math.min(one.x, other.x));
  const top = clamp(Math.min(one.y, other.y));
  return {
    bbox_x: left,
    bbox_y: top,
    bbox_width: clamp(Math.max(one.x, other.x)) - left,
    bbox_height: clamp(Math.max(one.y, other.y)) - top,
  };
}

const ARROWS: Readonly<Record<string, readonly [number, number]>> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

interface Point {
  readonly x: number;
  readonly y: number;
}

interface Drag {
  readonly kind: 'draw' | 'move' | 'resize';
  readonly track?: string;
  readonly handle?: Handle;
  readonly start: Point;
  readonly box: Box;
  /** Set once a press has travelled far enough to be a move and no longer a click. */
  moved?: boolean;
  /** The width of a new box over its height, held while she holds Shift. */
  ratio?: number | undefined;
}

// The corner that she drags to with Shift: the box keeps the ratio it had when she pressed it.
// Both sides stop together at the photo's edge, since a side cut alone would lose the ratio.
function keptCorner(start: Point, to: Point, ratio: number): Point {
  const sideX = Math.sign(to.x - start.x);
  const sideY = Math.sign(to.y - start.y);
  const width = Math.min(
    Math.max(Math.abs(to.x - start.x), Math.abs(to.y - start.y) * ratio),
    sideX < 0 ? start.x : 1 - start.x,
    (sideY < 0 ? start.y : 1 - start.y) * ratio,
  );
  return { x: start.x + sideX * width, y: start.y + sideY * (width / ratio) };
}

interface Shown {
  readonly track: string;
  readonly name: string;
  readonly label: string;
  readonly box: Box;
  readonly suggestion: boolean;
}

/**
 * The part of her work on the boxes that the layer reads and changes. The annotation screen keeps
 * it with the core, and the review screen keeps it until her answer is saved (UC-16 V1).
 */
export type BoxTools = Pick<
  TrackEditing,
  | 'at'
  | 'boxInHand'
  | 'clearStretch'
  | 'held'
  | 'hidden'
  | 'nameOf'
  | 'notify'
  | 'select'
  | 'selected'
  | 'shownAt'
  | 'size'
  | 'tool'
> &
  // Absent for review, whose boxes are held only while PACHA prepares the sequence.
  Partial<Pick<TrackEditing, 'heldText' | 'readOnly'>> & {
    /** Places a new box. */
    readonly draw: (box: Box) => unknown;
    /** Moves or resizes the box of a track. */
    readonly move: (track: string, box: Box) => unknown;
    /**
     * Tells that a track's box takes no change, so it shows without handles and follows neither
     * the pointer nor the arrows. Every box may change where a screen gives no such rule.
     */
    readonly fixed?: (track: string) => boolean;
    /** The tracks whose boxes may show; the layer reads only their identifiers. */
    readonly tracks: readonly Pick<TrackEditing['tracks'][number], 'track'>[];
  };

/** What the layer needs. */
export interface BoxLayerProps {
  readonly editing: BoxTools;
  /** The work behind the bar of the box in hand, where its acts reach the core. */
  readonly bar?: TrackEditing | undefined;
  /** The labels of the boxes, with the species once one stands out. */
  readonly labels: readonly LabelledBox[];
  /** The new box that the keyboard moves before she places it, and how it changes. */
  readonly draft: Box | undefined;
  readonly onDraft: (box: Box | undefined) => void;
}

// The box of each shown animal on the current frame: its own, a suggestion, or the curve.
function shownBoxes({ editing, labels }: BoxLayerProps): readonly Shown[] {
  return editing.tracks.flatMap((track): readonly Shown[] => {
    const shown = editing.hidden.includes(track.track)
      ? undefined
      : editing.shownAt(track.track, editing.at);
    if (shown === undefined) {
      return [];
    }
    const name = editing.nameOf(track.track);
    const label = labels.find((one) => one.box === shown.box)?.label ?? name;
    return [{ track: track.track, name, label, ...shown }];
  });
}

/**
 * Draws the boxes of the frame and takes her drawing.
 *
 * @returns The layer, which covers the medium as it shows.
 */
export function BoxLayer(props: BoxLayerProps): ReactNode {
  const { editing, bar, draft, onDraft } = props;
  const layer = useRef<HTMLDivElement | null>(null);
  const drag = useRef<Drag | undefined>(undefined);
  // The box that a drag or the arrows change, before the change goes to the core.
  const [held, setHeld] = useState<{
    readonly track: string;
    readonly box: Box;
    readonly at: number;
  }>();
  const size = editing.size ?? { width: 1000, height: 1000 };
  const drawing = editing.tool === Tool.Draw;
  // Where the pointer is while she draws, which the two guide lines cross (frame 47:157).
  const [cross, setCross] = useState<Point>();
  // «Escape» drops the draft, so the drag that drew it ends too and places nothing.
  useEffect(() => {
    if (draft === undefined && drag.current?.kind === 'draw') {
      drag.current = undefined;
      setCross(undefined);
    }
  }, [draft]);

  const pointOf = (event: { readonly clientX: number; readonly clientY: number }) => {
    const rect = layer.current?.getBoundingClientRect();
    return !rect?.width || !rect.height
      ? undefined
      : {
          x: (event.clientX - rect.left) / rect.width,
          y: (event.clientY - rect.top) / rect.height,
        };
  };
  const dragged = (to: { readonly x: number; readonly y: number }): Box | undefined => {
    const now = drag.current;
    if (now === undefined) {
      return undefined;
    }
    if (now.kind === 'draw') {
      return boxBetween(now.start, to);
    }
    if (now.kind === 'move') {
      return movedBox(now.box, to.x - now.start.x, to.y - now.start.y);
    }
    return now.handle === undefined ? undefined : resizedBox(now.box, now.handle, to);
  };
  const release = (): void => {
    const now = drag.current;
    drag.current = undefined;
    if (now === undefined) {
      return;
    }
    if (now.kind === 'draw') {
      onDraft(undefined);
      setCross(undefined);
      if (
        draft !== undefined &&
        draft.bbox_width > MINIMUM_SIDE &&
        draft.bbox_height > MINIMUM_SIDE
      ) {
        void editing.draw(draft);
      }
      return;
    }
    commit();
  };
  const commit = (): void => {
    if (held?.at === editing.at) {
      void editing.move(held.track, held.box);
    }
    setHeld(undefined);
  };

  const onBoxKey = (event: KeyboardEvent, one: Shown): void => {
    const arrow = ARROWS[event.key];
    if (arrow !== undefined && !event.altKey) {
      event.preventDefault();
      if (editing.fixed?.(one.track) === true) {
        return;
      }
      const pixels = event.shiftKey ? LONG_NUDGE_PIXELS : NUDGE_PIXELS;
      const box = held?.track === one.track && held.at === editing.at ? held.box : one.box;
      setHeld({
        track: one.track,
        at: editing.at,
        box: movedBox(box, (arrow[0] * pixels) / size.width, (arrow[1] * pixels) / size.height),
      });
    } else if (event.key === 'Enter') {
      event.preventDefault();
      commit();
    } else if (event.key === 'Escape') {
      event.preventDefault();
      drag.current = undefined;
      // «Escape» drops a change that she had not placed; with none, it unmarks the animals.
      if (held?.track === one.track) {
        setHeld(undefined);
      } else {
        editing.clearStretch();
        editing.select([]);
        // A suggestion goes with its mark, so the stage takes the focus that the box held and
        // her keys keep working (WCAG 2.4.3).
        layer.current?.closest<HTMLElement>('.annotate-stage')?.focus();
      }
    }
  };
  const onDraftKey = (event: KeyboardEvent, box: Box): void => {
    const arrow = ARROWS[event.key];
    if (arrow !== undefined) {
      event.preventDefault();
      const pixels = event.shiftKey ? LONG_NUDGE_PIXELS : NUDGE_PIXELS;
      onDraft(movedBox(box, (arrow[0] * pixels) / size.width, (arrow[1] * pixels) / size.height));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      onDraft(undefined);
      void editing.draw(box);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      onDraft(undefined);
    }
  };

  const placement = (box: Box): CSSProperties => ({
    left: `${String(box.bbox_x * 100)}%`,
    top: `${String(box.bbox_y * 100)}%`,
    width: `${String(box.bbox_width * 100)}%`,
    height: `${String(box.bbox_height * 100)}%`,
  });
  const pixels = (part: number, side: number): number => Math.round(part * side);

  // The pointer draws here; the keyboard draws with Enter on the stage, and each box has its own
  // keys (WCAG 2.1.1).
  return (
    <div
      ref={layer}
      className={`annotate-layer${drawing ? ' annotate-layer--drawing' : ''}`}
      onPointerDown={(event) => {
        const point = pointOf(event);
        if (!drawing || point === undefined) {
          return;
        }
        if (editing.held) {
          editing.notify({ text: editing.heldText ?? TRACK_TEXTS.stillPreparing, problem: true });
          return;
        }
        event.currentTarget.setPointerCapture(event.pointerId);
        drag.current = { kind: 'draw', start: point, box: boxBetween(point, point) };
        onDraft(boxBetween(point, point));
      }}
      onPointerMove={(event) => {
        const point = pointOf(event);
        const now = drag.current;
        if (point === undefined || now === undefined) {
          return;
        }
        // A tremor of the hand during a click moves no box (D-436).
        now.moved ||=
          Math.abs(point.x - now.start.x) > MINIMUM_SIDE ||
          Math.abs(point.y - now.start.y) > MINIMUM_SIDE;
        if (now.kind !== 'draw' && !now.moved) {
          return;
        }
        if (now.kind === 'draw') {
          setCross(point);
          now.ratio =
            event.shiftKey && draft !== undefined
              ? (now.ratio ??
                (draft.bbox_height > 0 && draft.bbox_width > 0
                  ? draft.bbox_width / draft.bbox_height
                  : size.height / size.width))
              : undefined;
        }
        const box = dragged(
          now.ratio === undefined ? point : keptCorner(now.start, point, now.ratio),
        );
        if (box === undefined) {
          return;
        }
        if (now.kind === 'draw') {
          onDraft(box);
        } else if (now.track !== undefined) {
          setHeld({ track: now.track, box, at: editing.at });
        }
      }}
      onPointerUp={release}
    >
      {shownBoxes(props).map((one) => {
        const box = held?.track === one.track && held.at === editing.at ? held.box : one.box;
        const chosen = editing.selected.includes(one.track);
        const described = one.suggestion
          ? TRACK_TEXTS.suggestionLabel(one.name)
          : TRACK_TEXTS.boxLabel(
              one.name,
              pixels(box.bbox_x, size.width),
              pixels(box.bbox_y, size.height),
              pixels(box.bbox_width, size.width),
              pixels(box.bbox_height, size.height),
            );
        // The accessible name holds the words that the box shows, such as the species that a
        // model proposed, so that a voice command finds it (WCAG 2.5.3).
        const name = described.includes(one.label) ? described : `${one.label}. ${described}`;
        // A suggestion has no record yet, so it takes no bar.
        const inHand = editing.boxInHand === one.track && !one.suggestion && !drawing;
        return (
          <Fragment key={one.track}>
            <div
              role="button"
              tabIndex={0}
              data-own-keys
              aria-label={name}
              aria-pressed={chosen}
              className={`annotate-box${chosen ? ' annotate-box--chosen' : ''}${
                one.suggestion ? ' annotate-box--suggestion' : ''
              }`}
              style={placement(box)}
              onFocus={() => {
                // The first animal is marked before she chooses anything, so the focus also
                // records her choice of it. Two marked animals stay marked, for «Unir».
                if (!chosen || editing.selected.length === 1) {
                  editing.select([one.track]);
                }
              }}
              onKeyDown={(event) => {
                onBoxKey(event, one);
              }}
              onBlur={commit}
              onPointerDown={(event) => {
                const point = pointOf(event);
                if (drawing || editing.tool !== Tool.Select || point === undefined) {
                  return;
                }
                event.stopPropagation();
                event.currentTarget.focus();
                editing.select([one.track]);
                if (editing.fixed?.(one.track) === true) {
                  return;
                }
                if (editing.held) {
                  editing.notify({
                    text: editing.heldText ?? TRACK_TEXTS.stillPreparing,
                    problem: true,
                  });
                  return;
                }
                const handle = HANDLES.find(
                  (name) =>
                    event.target instanceof HTMLElement && event.target.dataset['handle'] === name,
                );
                drag.current = {
                  ...(handle === undefined ? { kind: 'move' } : { kind: 'resize', handle }),
                  track: one.track,
                  start: point,
                  box,
                };
                layer.current?.setPointerCapture(event.pointerId);
              }}
            >
              <span className="annotate-box__label" aria-hidden="true">
                {one.label}
              </span>
              {/* A box that she only looks at draws no handle, which would invite a drag. */}
              {chosen &&
              !one.suggestion &&
              editing.readOnly !== true &&
              editing.fixed?.(one.track) !== true
                ? HANDLES.map((handle) => (
                    <span
                      key={handle}
                      className={`annotate-box__handle annotate-box__handle--${handle}`}
                      data-handle={handle}
                      aria-hidden="true"
                    />
                  ))
                : null}
            </div>
            {/* The bar follows its box in the tab order, so Tab reaches it from the box. */}
            {inHand && bar !== undefined ? (
              <BoxBar editing={bar} name={one.name} box={box} />
            ) : null}
          </Fragment>
        );
      })}
      {draft === undefined ? null : (
        <div
          // The keyboard's new box takes the focus at once, so the arrows move it.
          ref={(element) => {
            if (drag.current === undefined) {
              element?.focus();
            }
          }}
          role="button"
          tabIndex={0}
          data-own-keys
          aria-label={TRACK_TEXTS.draftLabel}
          className="annotate-box annotate-box--draft"
          style={placement(draft)}
          onKeyDown={(event) => {
            onDraftKey(event, draft);
          }}
        />
      )}
      {/* The size stands outside the draft, whose name says its keys (WCAG 2.5.3). */}
      {draft === undefined ? null : (
        <span
          className="annotate-box__size"
          style={{
            left: `${String((draft.bbox_x + draft.bbox_width) * 100)}%`,
            top: `${String((draft.bbox_y + draft.bbox_height) * 100)}%`,
          }}
        >
          {TRACK_TEXTS.draftSize(
            pixels(draft.bbox_width, size.width),
            pixels(draft.bbox_height, size.height),
          )}
        </span>
      )}
      {cross === undefined || draft === undefined ? null : (
        <>
          <span
            className="annotate-cross annotate-cross--down"
            style={{ left: `${String(cross.x * 100)}%` }}
            aria-hidden="true"
          />
          <span
            className="annotate-cross annotate-cross--across"
            style={{ top: `${String(cross.y * 100)}%` }}
            aria-hidden="true"
          />
        </>
      )}
    </div>
  );
}
