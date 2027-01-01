/**
 * The tool rail of the annotation canvas: the magnifier, the brightness and contrast popover
 * (UC-02 step 2; Figma frames 46:841 and 47:2461) and, where the screen gives it, the tool that
 * asks for the proposals again (UC-02 V16; component 379:78583).
 *
 * The rail's other tools, for boxes, tracks and proposals, come with the flows of UC-02 that use
 * them, so the rail shows only tools that work. The popover is a Radix Primitives popover, which
 * keeps the focus inside it and gives it back to the button that opened it. Each tool says what
 * it is for in a Radix Primitives tooltip, which opens on keyboard focus as well as on hover
 * (D-1106).
 */

import { Popover, Tooltip } from 'radix-ui';
import type { ReactNode } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { IconTile, TileSize, TileTone } from '../../components/IconTile.tsx';
import { Slider } from '../../components/Slider.tsx';
import { Switch } from '../../components/Switch.tsx';
import { RECOMPUTE_TEXTS } from './proposal-texts.ts';
import { signedLabel, type ViewSettings } from './sequence-view.ts';
import { TEXTS } from './texts.ts';
import { ToolTip } from './ToolTip.tsx';
import { TRACK_TEXTS } from './track-texts.ts';
import { Tool, type TrackEditing } from './use-track-editing.ts';

/** The key that turns the magnifier on and off, as the rail's frame writes it. */
export const MAGNIFIER_KEY = 'z';

/** The key that opens and closes the brightness and contrast popover. */
export const BRIGHTNESS_KEY = 'c';

/** The key that opens the recompute of the proposals, as the frames of the shortcuts give it. */
export const RECOMPUTE_KEY = 'r';

/** The tool that asks for the proposals again (UC-02 V16). */
export interface RecomputeTool {
  /** Opens the dialog of the recompute. */
  readonly onOpen: () => void;
  /** Whether a recompute that she asked for still goes, so no second one can start. */
  readonly busy: boolean;
}

/** What the rail needs. */
export interface ViewToolsProps {
  /** Whether the magnifier follows the pointer. */
  readonly magnifier: boolean;
  /** Called with the magnifier's new state. */
  readonly onMagnifierChange: (on: boolean) => void;
  /** Whether the magnifier can work on the shown medium, which it cannot on a clip. */
  readonly magnifierWorks: boolean;
  /** Whether the brightness and contrast popover is open. */
  readonly brightnessOpen: boolean;
  /** Called when the popover opens or closes. */
  readonly onBrightnessOpenChange: (open: boolean) => void;
  /** Her brightness, contrast and night levels. */
  readonly view: ViewSettings;
  /** Called with her new settings. */
  readonly onViewChange: (view: ViewSettings) => void;
  /** The recompute of the proposals; the review screen and a blind batch give none. */
  readonly recompute?: RecomputeTool | undefined;
  /** Her work on the boxes, which adds the tools of the boxes and the undo. */
  readonly editing?: TrackEditing | undefined;
  /** The pointer tools where her boxes stay in the window until her answer (UC-16 V1). */
  readonly pointer?: Pick<TrackEditing, 'tool' | 'setTool'> | undefined;
}

// The tools of the pointer, with their keys, in the order of component 462:986.
const POINTER_TOOLS = [
  { tool: Tool.Select, key: 'V', icon: 'cursor', text: TRACK_TEXTS.select },
  { tool: Tool.Draw, key: 'N', icon: 'square', text: TRACK_TEXTS.draw },
  { tool: Tool.Pan, key: 'H', icon: 'hand', text: TRACK_TEXTS.pan },
] as const;

function PointerTools({
  editing,
}: {
  readonly editing: Pick<TrackEditing, 'tool' | 'setTool'>;
}): ReactNode {
  return POINTER_TOOLS.map(({ tool, key, icon, text }) => (
    <ToolTip key={tool} side="right" text={TRACK_TEXTS.tips[tool]}>
      <button
        type="button"
        className="annotate-tools__tool"
        aria-pressed={editing.tool === tool}
        aria-keyshortcuts={key}
        onClick={() => {
          editing.setTool(tool);
        }}
      >
        <span className="annotate-tools__icon">
          <Glyph name={icon} />
        </span>
        <span className="visually-hidden">{text}</span>
        <span className="annotate-tools__key" aria-hidden="true">
          {key}
        </span>
      </button>
    </ToolTip>
  ));
}

function UndoTools({ editing }: { readonly editing: TrackEditing }): ReactNode {
  const acts = [
    ['undo', 'arrow-counter-clockwise', 'Control+Z', editing.can.undo, editing.undo],
    ['redo', 'arrow-u-up-left', 'Control+Y', editing.can.redo, editing.redo],
  ] as const;
  return acts.map(([name, icon, keys, can, run]) => (
    <ToolTip key={name} side="right" text={TRACK_TEXTS.tips[name]}>
      <button
        type="button"
        className="annotate-tools__tool annotate-tools__tool--plain"
        aria-keyshortcuts={keys}
        disabled={!can || editing.busy}
        onClick={() => void run()}
      >
        <span className="annotate-tools__icon">
          <Glyph name={icon} />
        </span>
        <span className="visually-hidden">{TRACK_TEXTS[name]}</span>
      </button>
    </ToolTip>
  ));
}

/**
 * Draws the rail and the popover.
 *
 * @returns The rail.
 */
export function ViewTools({
  magnifier,
  onMagnifierChange,
  magnifierWorks,
  brightnessOpen,
  onBrightnessOpenChange,
  view,
  onViewChange,
  recompute,
  editing,
  pointer = editing,
}: ViewToolsProps): ReactNode {
  return (
    <Tooltip.Provider delayDuration={300}>
      <div
        className="annotate-tools"
        role="toolbar"
        aria-label={TEXTS.toolsLabel}
        aria-orientation="vertical"
      >
        {pointer === undefined ? null : <PointerTools editing={pointer} />}
        <ToolTip side="right" text={TEXTS.magnifierHint}>
          <button
            type="button"
            className="annotate-tools__tool"
            aria-pressed={magnifier}
            aria-keyshortcuts={MAGNIFIER_KEY.toUpperCase()}
            disabled={!magnifierWorks}
            onClick={() => {
              onMagnifierChange(!magnifier);
            }}
          >
            <span className="annotate-tools__icon">
              <Glyph name="magnifying-glass-plus" />
            </span>
            <span className="visually-hidden">{TEXTS.magnifier}</span>
            <span className="annotate-tools__key" aria-hidden="true">
              {MAGNIFIER_KEY.toUpperCase()}
            </span>
          </button>
        </ToolTip>
        <BrightnessCard
          open={brightnessOpen}
          onOpenChange={onBrightnessOpenChange}
          view={view}
          onViewChange={onViewChange}
        />
        {recompute === undefined ? null : (
          <ToolTip side="right" text={RECOMPUTE_TEXTS.toolHint}>
            <button
              type="button"
              className="annotate-tools__tool"
              aria-keyshortcuts={RECOMPUTE_KEY.toUpperCase()}
              disabled={recompute.busy}
              onClick={recompute.onOpen}
            >
              <span className="annotate-tools__icon">
                <Glyph name="arrows-clockwise" />
              </span>
              <span className="visually-hidden">{RECOMPUTE_TEXTS.tool}</span>
              <span className="annotate-tools__key" aria-hidden="true">
                {RECOMPUTE_KEY.toUpperCase()}
              </span>
            </button>
          </ToolTip>
        )}
        {editing === undefined ? null : <UndoTools editing={editing} />}
      </div>
    </Tooltip.Provider>
  );
}

function BrightnessCard({
  open,
  onOpenChange,
  view,
  onViewChange,
}: {
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
  readonly view: ViewSettings;
  readonly onViewChange: (view: ViewSettings) => void;
}): ReactNode {
  return (
    <Popover.Root open={open} onOpenChange={onOpenChange}>
      <ToolTip side="right" text={TEXTS.brightnessTip}>
        <Popover.Trigger
          className="annotate-tools__tool"
          aria-keyshortcuts={BRIGHTNESS_KEY.toUpperCase()}
        >
          <span className="annotate-tools__icon">
            <Glyph name="sun" />
          </span>
          <span className="visually-hidden">{TEXTS.brightness}</span>
          <span className="annotate-tools__key" aria-hidden="true">
            {BRIGHTNESS_KEY.toUpperCase()}
          </span>
        </Popover.Trigger>
      </ToolTip>
      <Popover.Portal>
        <Popover.Content
          className="annotate-light"
          side="right"
          align="start"
          sideOffset={12}
          aria-label={TEXTS.brightness}
        >
          <div className="annotate-light__head">
            <IconTile tone={TileTone.Warning} size={TileSize.Small}>
              <Glyph name="sun" />
            </IconTile>
            <div>
              <p className="annotate-light__title">{TEXTS.brightness}</p>
              <p className="annotate-light__hint">{TEXTS.brightnessHint}</p>
            </div>
          </div>
          <Slider
            label={TEXTS.brightnessSlider}
            value={view.brightness}
            min={-50}
            max={50}
            step={1}
            formatValue={signedLabel}
            onValueChange={(brightness) => {
              onViewChange({ ...view, brightness });
            }}
          />
          <Slider
            label={TEXTS.contrastSlider}
            value={view.contrast}
            min={-50}
            max={50}
            step={1}
            formatValue={signedLabel}
            onValueChange={(contrast) => {
              onViewChange({ ...view, contrast });
            }}
          />
          <Switch
            label={TEXTS.evenOut}
            checked={view.evenOut}
            onCheckedChange={(evenOut) => {
              onViewChange({ ...view, evenOut });
            }}
          />
          <p className="annotate-light__method">{TEXTS.evenOutHint}</p>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
