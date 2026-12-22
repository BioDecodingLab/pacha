/**
 * Tells a screen of the window that a card covers it, as a start-up question does while the
 * window stays mounted and hidden behind it (UC-44 E13, V6). A covered screen is not in front
 * of her, so what counts her time there stops (UC-02 success postcondition, D-455).
 */

import { createContext } from 'react';

/** True while a card covers the window; false for a screen that nothing wraps. */
export const ScreenCovered = createContext(false);
