/**
 * Tells a control in which she types text from a control she only presses, so a letter key of
 * the screen works on the second kind and leaves the first kind alone (WCAG 2.2 criterion 2.1.4).
 */

// A checkbox, a radio button, a button and a slider take no text, so a key pressed on one of
// them still reaches the screen's shortcuts, such as «I» on the slider of the position.
const PRESSED_ONLY = new Set([
  'checkbox',
  'radio',
  'button',
  'submit',
  'reset',
  'image',
  'file',
  'range',
]);

/**
 * Says whether a key event came from a control in which she types.
 *
 * @param target - The element that had the focus when the key was pressed.
 * @returns True for a text box, a text area, a list box, a number box or editable content.
 */
export function isTextEntry(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  if (target.isContentEditable) {
    return true;
  }
  if (target instanceof HTMLInputElement) {
    return !PRESSED_ONLY.has(target.type);
  }
  return target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement;
}
