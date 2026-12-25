/** How a component test opens a screen whose reads a fake core answers at once. */

import { act } from '@testing-library/react';

/**
 * Renders a screen and ends once it shows every answer that the fake core gives at once.
 *
 * A screen reads the core and renders again with each answer. A `findBy…` wait must see the last
 * of these renders within Testing Library's 1 s, which a loaded machine can miss. React's `act`
 * ends when no update is left and has no time limit, so the opening ends the same way at any speed
 * (rule 12 of docs/testing.md, D-1119). The function does not wait for an answer that a test
 * holds or that a timer brings, so the test waits for that answer itself. A timer of some
 * milliseconds can bring updates faster than a loaded machine renders them, and `act` then never
 * ends, so a test of such a timer uses fake timers.
 *
 * @param draw - Renders the screen.
 */
export async function renderWithAnswers(draw: () => void): Promise<void> {
  // An async callback keeps React's test mode on until act has rendered every answer.
  await act(async () => {
    draw();
    await Promise.resolve();
  });
}
