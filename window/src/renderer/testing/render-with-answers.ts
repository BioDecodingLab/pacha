/** How a component test shows what a screen draws from the answers that a fake core gives at once. */

import { act } from '@testing-library/react';

/**
 * Renders or changes a screen, and ends once it shows every answer that the fake core gives at once.
 *
 * A screen reads the core and renders again with each answer. A `findBy…` wait must see the last
 * of these renders within Testing Library's 1 s, which a loaded machine can miss. React's `act`
 * ends when no update is left and has no time limit, so the function ends the same way at any speed
 * (rule 12 of docs/testing.md, D-1119). The function does not wait for an answer that a test
 * holds or that a timer brings, so the test waits for that answer itself. A timer of some
 * milliseconds can bring updates faster than a loaded machine renders them, and `act` then never
 * ends, so a test of such a timer uses fake timers.
 *
 * @param draw - Renders the screen, or makes a change after which the screen shows new answers of the
 *   core. Such a change is an event of `fireEvent`, such as a click, the release of an answer that
 *   the test held, or an announcement, the core's message that one of its lists changed.
 */
export async function renderWithAnswers(draw: () => void): Promise<void> {
  // An async callback keeps React's test mode on until act has rendered every answer.
  await act(async () => {
    draw();
    await Promise.resolve();
  });
}
