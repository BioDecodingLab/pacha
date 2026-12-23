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
