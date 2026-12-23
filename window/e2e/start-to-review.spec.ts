/**
 * The journey from the offers of review batches to the review canvas (UC-01 V1 and UC-16 step 1):
 * Playwright opens the stories of `Screens/Review row` in the built Storybook, walks the journey
 * with the keyboard alone and checks every screen on the way with axe (D-1106, D-1119).
 *
 * The stories answer through a fake core that serves both screens, with drawn photos, so the
 * journey runs without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS } from './storybook.ts';

const STORY = 'screens-review-row--';

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the dialog opens at once and nothing moves under axe (D-1106).
test.use({ reducedMotion: 'reduce' });

// The frame fills the page, so the focus leaves for the page's body, and the first Tab reaches
// the skip link, the first control of the page.
async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

// Presses Tab until the control holds the focus, and fails after sixty presses.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 60; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

async function hasNoViolation(page: Page): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
}

test('the keyboard alone takes a review batch and starts to review it', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}expert-with-no-field-waiting`);
  const take = page.getByRole('button', { name: 'Tomar este lote', exact: true });
  await expect(take).toBeVisible();
  await expect(
    page.getByRole('heading', { level: 1, name: 'Elige tu próximo lote de revisión' }),
  ).toBeVisible();
  await hasNoViolation(page);

  await startAtTheTop(page);
  await tabTo(page, take);
  await page.keyboard.press('Enter');

  const start = page.getByRole('button', { name: 'Empezar a revisar', exact: true });
  await expect(start).toBeVisible();
  await hasNoViolation(page);
  await tabTo(page, start);
  await page.keyboard.press('Enter');

  // The canvas takes the focus, since the button that she pressed left with the offers, and the
  // check waits for the first photo's pixels, which arrive after the first paint.
  await expect(page.getByRole('region', { name: 'Revisar un campo con duda' })).toBeFocused();
  await expect(page.getByRole('navigation', { name: 'Migas de pan' })).toContainText(
    'Lote RIV25-2001-c4d1',
  );
  const photo = page.getByRole('img', { name: /^Foto 1/ });
  await expect(photo).toBeVisible();
  await expect
    .poll(() => photo.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth))
    .toBeGreaterThan(0);
  await expect(page.getByRole('region', { name: 'Campo con duda: especie' })).toBeVisible();
  await page.waitForFunction(() => document.getAnimations().length === 0);
  await hasNoViolation(page);
});

test('a specialist with no field waiting keeps the sentence and sees no offer', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}specialist-with-no-field-waiting`);

  await expect(page.getByText('No tienes dudas por responder.')).toBeVisible();
  await expect(page.getByRole('radiogroup')).toHaveCount(0);
  await hasNoViolation(page);
});
