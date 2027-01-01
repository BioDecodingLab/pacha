/**
 * Where the keyboard stops on a page, for the tests that a control is out of its reach (D-1106).
 */

import type { UserEvent } from '@testing-library/user-event';

// More presses than any card or screen of these tests has controls, so one walk passes each.
const PRESSES = 40;

/**
 * Walks the page with Tab.
 *
 * @param user - The person who presses the keys.
 * @returns The accessible text of every control that the walk reached.
 */
export async function tabStops(user: UserEvent): Promise<readonly string[]> {
  const names: string[] = [];
  for (let presses = 0; presses < PRESSES; presses += 1) {
    await user.tab();
    const at = document.activeElement;
    names.push(at?.getAttribute('aria-label') ?? at?.textContent ?? '');
  }
  return names;
}
