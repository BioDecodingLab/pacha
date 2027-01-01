/**
 * How a journey works the controls: with the pointer, or with the keyboard alone (D-1106).
 */

import { expect, type Locator, type Page } from '@playwright/test';

/** How the person works the window. */
export interface Hands {
  press(control: Locator): Promise<void>;
  /** Chooses one radio button of a group, or ticks a checkbox. */
  choose(control: Locator): Promise<void>;
  fill(field: Locator, text: string): Promise<void>;
}

// A journey's screen may wait minutes for a core that writes through rclone and the notaries
// (D-1119).
const REACHABLE_MS = 120_000;
// The key that brings the focus nearer to a control, by where the focus stands.
const KEY_TOWARDS = { away: 'Tab', 'in group': 'ArrowDown', 'in row': 'ArrowRight' } as const;

export function pointer(): Hands {
  return {
    press: (control) => control.click(),
    choose: (control) => control.check(),
    fill: (field, text) => field.fill(text),
  };
}

// Tab walks the page until the focus reaches the control, and the arrow keys walk a radio group, a
// menu or a list of options, each of which is one tab stop. No step moves the focus by script, so
// the walk proves that the keyboard reaches each control.
async function reach(page: Page, control: Locator): Promise<void> {
  await expect(control).toBeEnabled({ timeout: REACHABLE_MS });
  for (let presses = 0; presses < 150; presses += 1) {
    const where = await control.evaluate((element) => {
      const active = document.activeElement;
      if (element === active) {
        return 'on';
      }
      const group = element.closest('[role="radiogroup"], [role="menu"], [role="listbox"]');
      const walked = element.matches('[role="radio"], [role^="menuitem"], [role="option"]');
      const inGroup = walked && active !== null && group?.contains(active) === true;
      if (!inGroup) {
        return 'away';
      }
      // A group that is laid out in a row listens to the arrows of its row only.
      return element.getAttribute('data-orientation') === 'horizontal' ? 'in row' : 'in group';
    });
    if (where === 'on') {
      return;
    }
    await page.keyboard.press(KEY_TOWARDS[where]);
  }
  await expect(control).toBeFocused();
}

export function keyboard(page: Page): Hands {
  return {
    press: async (control) => {
      await reach(page, control);
      await page.keyboard.press('Enter');
    },
    choose: async (control) => {
      await reach(page, control);
      if (!(await control.isChecked())) {
        await page.keyboard.press('Space');
      }
      await expect(control).toBeChecked();
    },
    fill: async (field, text) => {
      await reach(page, field);
      await page.keyboard.press('Control+A');
      await page.keyboard.type(text);
    },
  };
}
