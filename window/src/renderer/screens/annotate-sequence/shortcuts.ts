/**
 * The keys of the annotation screen that the dialog «Atajos de teclado» lists (UC-02; Figma frame
 * 51:2644).
 *
 * The frame lists every key of the full tool, and the screen lists the keys that work now. Each
 * key has a control that the pointer reaches, and that control announces the key with
 * `aria-keyshortcuts`, so a test finds the control of each row by that attribute.
 */

import { FOOTER_KEYS } from './SequenceFooter.tsx';
import { SHORTCUT_TEXTS } from './texts.ts';
import { TRACK_TEXTS } from './track-texts.ts';
import { BRIGHTNESS_KEY, MAGNIFIER_KEY, RECOMPUTE_KEY } from './ViewTools.tsx';

/** One row of the dialog: the keys as the frame writes them, and what they do. */
export interface ShortcutRow {
  /** The keys, as the row shows them, such as «1 … 9». */
  readonly keys: string;
  /** What the keys do, in one line. */
  readonly text: string;
  /** The value of `aria-keyshortcuts` on each control that the keys stand for. */
  readonly controls: readonly string[];
}

/**
 * The keys that the screen offers, in the order of the frame: the keys of the view tools, then the
 * species' keys, then the answer's acts. The one row that the frame lacks, «/», stands after the
 * species' keys, whose card it opens. The list holds the keys of the whole screen, so a batch that
 * asks no species still lists the species' keys and «Duda», as the footer and the card appear
 * only where the batch asks for them.
 */
export const SHORTCUT_ROWS: readonly ShortcutRow[] = [
  { keys: '+ y −', text: SHORTCUT_TEXTS.keys.zoom, controls: ['+', '-'] },
  { keys: SHORTCUT_TEXTS.space, text: SHORTCUT_TEXTS.keys.play, controls: ['Space'] },
  {
    keys: MAGNIFIER_KEY.toUpperCase(),
    text: SHORTCUT_TEXTS.keys.magnifier,
    controls: [MAGNIFIER_KEY.toUpperCase()],
  },
  {
    keys: BRIGHTNESS_KEY.toUpperCase(),
    text: SHORTCUT_TEXTS.keys.brightness,
    controls: [BRIGHTNESS_KEY.toUpperCase()],
  },
  {
    keys: RECOMPUTE_KEY.toUpperCase(),
    text: SHORTCUT_TEXTS.keys.recompute,
    controls: [RECOMPUTE_KEY.toUpperCase()],
  },
  { keys: '1 … 9', text: SHORTCUT_TEXTS.keys.species, controls: ['1', '9'] },
  { keys: '/', text: SHORTCUT_TEXTS.keys.search, controls: ['/'] },
  { keys: FOOTER_KEYS.doubt, text: SHORTCUT_TEXTS.keys.doubt, controls: [FOOTER_KEYS.doubt] },
  { keys: FOOTER_KEYS.blank, text: SHORTCUT_TEXTS.keys.blank, controls: [FOOTER_KEYS.blank] },
  { keys: FOOTER_KEYS.done, text: SHORTCUT_TEXTS.keys.done, controls: [FOOTER_KEYS.done] },
];

/** The row of Enter, which the dialog lists while the sequence holds proposals (UC-02 V5). */
export const ACCEPT_ROW: ShortcutRow = {
  keys: 'Enter',
  text: SHORTCUT_TEXTS.keys.accept,
  controls: ['Enter'],
};

const BOX_KEYS = TRACK_TEXTS.shortcuts.keys;
const BOX_ROWS = TRACK_TEXTS.shortcuts;

/**
 * The keys of the boxes and tracks, in the order of frame 51:2644, which the dialog adds where
 * she can change them. «T» shows only where her batch asks a field along the track.
 */
export const EDIT_ROWS: readonly ShortcutRow[] = [
  { keys: 'V · N', text: BOX_ROWS.tools, controls: ['V', 'N'] },
  { keys: 'H', text: BOX_ROWS.pan, controls: ['H'] },
  { keys: '0', text: BOX_ROWS.fit, controls: ['0'] },
  { keys: 'Esc', text: BOX_ROWS.escape, controls: [] },
  { keys: BOX_KEYS.arrows, text: BOX_ROWS.arrows, controls: ['ArrowLeft', 'ArrowRight'] },
  { keys: BOX_KEYS.longArrows, text: BOX_ROWS.longArrows, controls: ['Shift+ArrowLeft'] },
  { keys: BOX_KEYS.placed, text: BOX_ROWS.placed, controls: ['Alt+ArrowLeft'] },
  { keys: BOX_KEYS.ends, text: BOX_ROWS.ends, controls: ['Home', 'End'] },
  { keys: 'I · F', text: BOX_ROWS.marks, controls: ['I', 'F'] },
  { keys: 'K', text: BOX_ROWS.confirm, controls: ['K'] },
  { keys: 'O', text: BOX_ROWS.gone, controls: ['O'] },
  { keys: BOX_KEYS.remove, text: BOX_ROWS.remove, controls: ['Delete'] },
  { keys: BOX_KEYS.removeAnimal, text: BOX_ROWS.removeAnimal, controls: ['Shift+Delete'] },
  { keys: 'L', text: BOX_ROWS.fill, controls: ['L'] },
  { keys: 'S', text: BOX_ROWS.split, controls: ['S'] },
  { keys: 'U', text: BOX_ROWS.join, controls: ['U'] },
  { keys: 'T', text: BOX_ROWS.behaviour, controls: ['T'] },
  { keys: BOX_KEYS.history, text: BOX_ROWS.history, controls: ['Control+Z', 'Control+Y'] },
];

// The keys that change nothing: those of the view and of the way through the media.
const LOOKING_TEXTS: ReadonlySet<string> = new Set([
  SHORTCUT_TEXTS.keys.zoom,
  SHORTCUT_TEXTS.keys.play,
  SHORTCUT_TEXTS.keys.magnifier,
  SHORTCUT_TEXTS.keys.brightness,
  BOX_ROWS.pan,
  BOX_ROWS.fit,
  BOX_ROWS.escape,
  BOX_ROWS.arrows,
  BOX_ROWS.longArrows,
  BOX_ROWS.placed,
  BOX_ROWS.ends,
]);

/** The keys that work while she only looks at a sequence, as at an earlier answer (UC-02 V10). */
export const LOOKING_ROWS: readonly ShortcutRow[] = [...SHORTCUT_ROWS, ...EDIT_ROWS].filter((row) =>
  LOOKING_TEXTS.has(row.text),
);
