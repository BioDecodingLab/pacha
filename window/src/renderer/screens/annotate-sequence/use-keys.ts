/**
 * The letter keys of the annotation screen: a key calls its handler only while the focus sits
 * inside the screen and outside a text field (WCAG 2.2 criterion 2.1.4, D-1106).
 */

import { type RefObject, useEffect, useEffectEvent } from 'react';

import { isTextEntry } from './text-entry.ts';

// The keys that press the control under the focus (WAI-ARIA keyboard practices).
const PRESSING_KEYS: ReadonlySet<string> = new Set(['Enter', ' ']);

const CONTROLS = 'button, a[href], summary, input, select, textarea, [role="button"], video';

// The keys by which a slider moves its own value.
const SLIDING_KEYS = /^(Arrow|Home$|End$|Page)/u;

function slides(event: KeyboardEvent): boolean {
  return (
    event.target instanceof HTMLInputElement &&
    event.target.type === 'range' &&
    SLIDING_KEYS.test(event.key)
  );
}

function isControl(target: EventTarget | null): boolean {
  return target instanceof Element && target.closest(CONTROLS) !== null;
}

/**
 * Calls the handler of a letter key pressed inside the screen and outside a text field.
 *
 * WCAG 2.2 criterion 2.1.4 lets a shortcut of one letter work only while its component has the
 * focus, so the keys listen on the screen alone: a letter pressed in the sidebar or the top bar
 * does nothing (D-1106). A letter typed in a text field stays text, and a letter pressed on a
 * checkbox or a button still works. Enter and Space press the control that holds the focus, so
 * their handlers take them only off a control. A key that she holds down calls its handler once,
 * so a held «A» never saves a second answer; a held arrow calls it again, so she runs through
 * the frames of a clip.
 *
 * @param scope - The screen's element, whose keys the handlers take.
 * @param handlers - The handler of each key, by its name in lower case, after «ctrl+» or
 *   «alt+» where she holds that key.
 */
export function useKeys(
  scope: RefObject<HTMLElement | null>,
  handlers: Readonly<Record<string, ((event: KeyboardEvent) => void) | undefined>>,
): void {
  const onKey = useEffectEvent((event: KeyboardEvent) => {
    if (event.defaultPrevented || event.metaKey) {
      return;
    }
    // A key with Control or Alt works only where a handler names it, such as «ctrl+z», so the
    // browser's own keys stay hers.
    const prefix = `${event.ctrlKey ? 'ctrl+' : ''}${event.altKey ? 'alt+' : ''}`;
    if (
      isTextEntry(event.target) ||
      slides(event) ||
      (PRESSING_KEYS.has(event.key) && isControl(event.target))
    ) {
      return;
    }
    const handler = handlers[`${prefix}${event.key.toLowerCase()}`];
    if (handler !== undefined) {
      event.preventDefault();
      if (!event.repeat || event.key.startsWith('Arrow')) {
        handler(event);
      }
    }
  });
  useEffect(() => {
    const element = scope.current;
    if (element === null) {
      return undefined;
    }
    const listener = (event: KeyboardEvent): void => {
      onKey(event);
    };
    element.addEventListener('keydown', listener);
    return () => {
      element.removeEventListener('keydown', listener);
    };
  }, [scope]);
}
