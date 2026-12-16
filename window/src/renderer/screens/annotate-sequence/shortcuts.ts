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
import { BRIGHTNESS_KEY, MAGNIFIER_KEY } from './ViewTools.tsx';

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
 * Lists the keys that the screen offers now, in the order of the frame: the keys of the view
 * tools, then the species' keys, then the answer's acts. The one row that the frame lacks, «/»,
 * stands after the species' keys, whose card it opens.
 *
 * @param offersDoubt - Whether the footer has the act «Duda», whose key then works.
 * @returns One row for each key or range of keys.
 */
export function shortcutRows(offersDoubt: boolean): readonly ShortcutRow[] {
  const magnifier = MAGNIFIER_KEY.toUpperCase();
  const brightness = BRIGHTNESS_KEY.toUpperCase();
  const rows: ShortcutRow[] = [
    { keys: magnifier, text: SHORTCUT_TEXTS.keys.magnifier, controls: [magnifier] },
    { keys: brightness, text: SHORTCUT_TEXTS.keys.brightness, controls: [brightness] },
    { keys: '1 … 9', text: SHORTCUT_TEXTS.keys.species, controls: ['1', '9'] },
    { keys: '/', text: SHORTCUT_TEXTS.keys.search, controls: ['/'] },
  ];
  if (offersDoubt) {
    rows.push({
      keys: FOOTER_KEYS.doubt,
      text: SHORTCUT_TEXTS.keys.doubt,
      controls: [FOOTER_KEYS.doubt],
    });
  }
  rows.push(
    { keys: FOOTER_KEYS.blank, text: SHORTCUT_TEXTS.keys.blank, controls: [FOOTER_KEYS.blank] },
    { keys: FOOTER_KEYS.done, text: SHORTCUT_TEXTS.keys.done, controls: [FOOTER_KEYS.done] },
  );
  return rows;
}
