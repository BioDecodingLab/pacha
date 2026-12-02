/**
 * The two journeys from «Elige tu próximo lote» to the annotation canvas (UC-01 main flow step 4
 * and E1; UC-02 step 2): Playwright opens the stories of `Screens/Start to annotate` in the built
 * Storybook, walks each journey with the keyboard alone and checks every screen on the way with
 * axe (D-1106, D-1119).
 *
 * The stories answer through a fake core that serves both screens, with drawn photos, so the
 * journey runs without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS } from './storybook.ts';

const STORY = 'screens-start-to-annotate--';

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

// The canvas reads its sequence and its file after the first paint, so the check waits for the
// first photo's pixels.
async function canvasShown(page: Page, position: string): Promise<void> {
  const canvas = page.getByRole('region', { name: 'Anotar una secuencia' });
  await expect(canvas).toBeFocused();
  const photo = page.getByRole('img', { name: /^Foto 1/ });
  await expect(photo).toBeVisible();
  await expect
    .poll(() => photo.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth))
    .toBeGreaterThan(0);
  await expect(
    page.getByRole('navigation', { name: 'Migas de pan' }).getByText(position),
  ).toBeVisible();
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

test('the keyboard alone takes the recommended batch and starts to annotate it', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}take-and-start`);
  const take = page.getByRole('button', { name: 'Tomar este lote', exact: true });
  await expect(take).toBeVisible();
  await expect(page.getByText(/Quedan .* libres sobre los 2 GB reservados/u)).toBeVisible();
  await hasNoViolation(page);
  await startAtTheTop(page);

  // The skip link leads past the sidebar to the screen, and Tab then reaches the button.
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await tabTo(page, take);
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { level: 1, name: 'El lote RIV25-1003-a71f es tuyo' }),
  ).toBeFocused();
  await expect(page.getByText('Descargando 0,4 de 0,6 GB')).toBeVisible();
  await expect(
    page.getByRole('progressbar', { name: 'Avance de la descarga del lote' }),
  ).toBeVisible();
  await hasNoViolation(page);
  await tabTo(page, page.getByRole('button', { name: 'Empezar a anotar', exact: true }));
  await page.keyboard.press('Enter');

  await canvasShown(page, 'Secuencia 1 de 24');
  await hasNoViolation(page);
});

test('the keyboard alone leads from the dialog of an open batch to the canvas', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}go-to-my-batch`);
  const dialog = page.getByRole('dialog', { name: 'Ya tienes un lote abierto' });
  await expect(dialog).toBeVisible();
  await hasNoViolation(page);

  // The dialog gives the focus to its action, the first control inside it.
  await expect(dialog.getByRole('button', { name: 'Ir a mi lote', exact: true })).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(dialog).toHaveCount(0);
  await canvasShown(page, 'Secuencia 15 de 120');
  await hasNoViolation(page);
});

test('the keyboard alone closes the dialog of an open batch and reaches it from the page', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}go-to-my-batch`);
  await expect(page.getByRole('dialog', { name: 'Ya tienes un lote abierto' })).toBeVisible();

  await page.keyboard.press('Escape');

  await expect(page.getByRole('dialog')).toHaveCount(0);
  await hasNoViolation(page);
  await tabTo(page, page.getByRole('button', { name: 'Ir a mi lote', exact: true }));
  await page.keyboard.press('Enter');
  await canvasShown(page, 'Secuencia 15 de 120');
});
