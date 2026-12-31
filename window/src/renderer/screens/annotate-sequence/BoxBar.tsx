/**
 * The bar of acts by the box that she chose: the animal of the box, «Confirmar caja», «Dividir»,
 * «Ya no se ve» and the removal (UC-02 V7 and V14; Figma frame 47:696).
 *
 * The acts are those of the timeline, so a key or either button does the same.
 */

import { DropdownMenu, Tooltip } from 'radix-ui';
import type { CSSProperties, ReactNode } from 'react';

import { Glyph } from '../../components/icons.tsx';
import type { Box } from './track-shapes.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import { ToolTip } from './ToolTip.tsx';
import { Act, AnimalMenu } from './TrackTimeline.tsx';
import type { TrackEditing } from './use-track-editing.ts';

// The part of the photo's height that the bar and the box's label take above a box.
const BAR_ROOM = 0.2;

/**
 * Where the bar stands, as offsets inside the layer over the photo: above the box, below it when
 * the box starts near the top, and inside its top edge when the box fills the photo's height.
 */
export function barPlacement(box: Box): CSSProperties {
  const percent = (part: number): string => `${String(Math.round(part * 1000) / 10)}%`;
  const end = box.bbox_y + box.bbox_height;
  if (box.bbox_y >= BAR_ROOM) {
    return { bottom: `calc(${percent(1 - box.bbox_y)} + 32px)` };
  }
  return end <= 1 - BAR_ROOM
    ? { top: `calc(${percent(end)} + 16px)` }
    : { top: `calc(${percent(box.bbox_y)} + 16px)` };
}

/** What the bar needs. */
export interface BoxBarProps {
  readonly editing: TrackEditing;
  /** The name of the animal of the box, such as «Animal 1». */
  readonly name: string;
  readonly box: Box;
}

/**
 * Draws the acts on one box.
 *
 * @returns The bar, placed by the box.
 */
export function BoxBar({ editing, name, box }: BoxBarProps): ReactNode {
  const { can, busy } = editing;
  return (
    <Tooltip.Provider delayDuration={300}>
      <div className="annotate-boxbar" style={barPlacement(box)}>
        <div className="annotate-boxbar__acts" role="group" aria-label={TRACK_TEXTS.boxBar(name)}>
          <DropdownMenu.Root>
            <DropdownMenu.Trigger
              className="annotate-acts__act"
              aria-label={TRACK_TEXTS.boxAnimal(name)}
              disabled={busy}
            >
              {name}
              <Glyph name="caret-down" />
            </DropdownMenu.Trigger>
            <AnimalMenu editing={editing} from={editing.boxInHand} onGive={editing.giveBox} />
          </DropdownMenu.Root>
          <Act
            text={TRACK_TEXTS.confirm}
            tip={TRACK_TEXTS.tips.confirm}
            keys="K"
            shortcut="K"
            icon="check-circle"
            disabled={busy || !can.confirm}
            onClick={() => void editing.confirm()}
          />
          <Act
            text={TRACK_TEXTS.split}
            tip={TRACK_TEXTS.tips.split}
            keys="S"
            shortcut="S"
            icon="scissors"
            disabled={busy || !can.split}
            onClick={() => void editing.splitHere()}
          />
          <Act
            text={TRACK_TEXTS.gone}
            tip={TRACK_TEXTS.tips.gone}
            keys="O"
            shortcut="O"
            icon="eye-slash"
            disabled={busy || !can.gone}
            onClick={() => void editing.goneFromHere()}
          />
          {/* The frame shows the icon and the key alone, so the words are for screen readers. */}
          <ToolTip side="top" text={TRACK_TEXTS.tips.remove}>
            <button
              type="button"
              className="annotate-acts__act"
              aria-keyshortcuts="Delete"
              disabled={busy || !can.remove}
              onClick={() => void editing.removeHere()}
            >
              <Glyph name="trash" />
              <span className="visually-hidden">{TRACK_TEXTS.remove}</span>
              <span className="annotate-acts__key" aria-hidden="true">
                Supr
              </span>
            </button>
          </ToolTip>
        </div>
      </div>
    </Tooltip.Provider>
  );
}
