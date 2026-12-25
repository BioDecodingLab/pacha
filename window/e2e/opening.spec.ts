/**
 * The warnings of PACHA's opening (UC-50 V3.1, UC-44 V7): Playwright opens their stories in the
 * built Storybook, checks each state with axe, closes the warning with the keyboard alone and
 * compares it with its baselines at 1440, 1024 and 640 px wide (D-402, D-403, D-1119). A
 * reviewer approves each baseline against its Figma frame (D-1117).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

import { MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const UNLOCKED = 'shell-opening--disk-unlocked';
const STATES = ['shell-opening--checking', UNLOCKED, 'shell-opening--checks-failed'] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

test.use({ reducedMotion: 'reduce' });

// The story's play ends once its state shows, so the checks read that state.
async function shown(page: Page, id: (typeof STATES)[number]): Promise<void> {
  const state =
    id === 'shell-opening--checking'
      ? page.getByRole('heading', { level: 1, name: 'PACHA revisa esta computadora' })
      : page.getByRole('alert');
  await state.waitFor();
}

for (const mode of MODES) {
  for (const id of STATES) {
    test(`${id} has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, id, mode);
      await shown(page, id);

      const { violations } = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(violations).toEqual([]);
    });
  }

  for (const width of WIDTHS) {
    test(`the warning of the disk at ${String(width)} px in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openStory(page, origin, storyIds, UNLOCKED, mode);
      await shown(page, UNLOCKED);

      await expect(page.locator('.opening-notice')).toHaveScreenshot(
        `disk-unlocked-${String(width)}-${mode}.png`,
      );
    });
  }
}

test('the keyboard alone closes the warning and goes on to the screen', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, UNLOCKED);
  const understood = page.getByRole('button', { name: 'Entendido' });
  await understood.waitFor();

  await understood.focus();
  await page.keyboard.press('Enter');

  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(page.getByRole('main')).toBeFocused();
});
