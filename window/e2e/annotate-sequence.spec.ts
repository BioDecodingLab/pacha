/**
 * The annotation canvas's journeys: Playwright opens the screen's stories in the built
 * Storybook and checks each state with axe, one path with the keyboard alone, and the visual
 * baselines at 1440, 1024 and 640 px wide (UC-02 step 2, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core with drawn photos and a drawn clip, so the journey runs
 * the canvas without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-annotatesequence--';

// Every state of the canvas, as the stories name them.
const STATES = [
  'sequence',
  'brightness',
  'clip',
  'does-not-open',
  'in-the-bin',
  'erased',
  'nothing-left',
  'core-unavailable',
] as const;

// The states that the Figma draws, with a baseline at each width: frame 46:841 (sequence) and
// frame 47:2461 (brightness).
const BASELINES = ['sequence', 'brightness'] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the popover opens at once and the screenshots hold still (D-1106).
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

// The canvas reads its sequence and its file after the first paint, so each check waits for
// the text or the medium that the state shows, and for the photo's pixels.
async function settled(page: Page, state: string): Promise<void> {
  const ready: Record<string, string> = {
    'does-not-open': 'Esta foto no se abre.',
    'in-the-bin': 'Esta foto está en la Papelera.',
    erased: 'borrado',
    'nothing-left': 'No te quedan secuencias por responder en este lote.',
    'core-unavailable': 'Volver a intentarlo',
  };
  const text = ready[state];
  if (text !== undefined) {
    await expect(page.getByText(text).first()).toBeVisible();
  } else if (state === 'clip') {
    await expect(page.getByRole('button', { name: 'Reproducir el video' })).toBeEnabled();
  } else {
    const photo = page.getByRole('img', { name: state === 'brightness' ? /^Foto 3/ : /^Foto 1/ });
    await expect(photo).toBeVisible();
    await expect
      .poll(() => photo.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth))
      .toBeGreaterThan(0);
    if (state === 'brightness') {
      await expect(page.getByRole('switch', { name: 'Igualar las fotos de noche' })).toBeChecked();
      await expect(page.getByText('+10')).toBeVisible();
      await expect(page.locator('.annotate-stage__lens')).toBeVisible();
    }
  }
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

for (const state of STATES) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 960 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

test('the canvas has no violation in the dark mode', async ({ page, origin, storyIds }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}sequence`, 'oscuro');
  await settled(page, 'sequence');

  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

  expect(results.violations).toEqual([]);
});

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 960 });
      await openStory(page, origin, storyIds, `${STORY}${state}`);
      await settled(page, state);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

test('an annotator looks through a sequence and brightens a photo with the keyboard alone (UC-02 step 2)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}sequence`);
  await settled(page, 'sequence');
  await startAtTheTop(page);

  const next = page.getByRole('button', { name: 'Foto o video siguiente' });
  await tabTo(page, next);
  await page.keyboard.press('Enter');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('img', { name: /^Foto 3 de 3/ })).toBeVisible();
  await tabTo(page, page.getByRole('button', { name: 'Acercar' }));
  await page.keyboard.press('Enter');
  await expect(page.getByText('125 %')).toBeVisible();
  await page.keyboard.press('c');
  const card = page.getByRole('dialog', { name: 'Brillo y contraste' });
  await expect(card).toBeVisible();
  await tabTo(page, card.getByRole('slider', { name: 'Brillo' }));
  await page.keyboard.press('ArrowRight');
  await expect(card.getByText('+1')).toBeVisible();
  expect(await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).toHaveProperty(
    'violations',
    [],
  );
  await page.keyboard.press('Escape');

  await expect(card).toHaveCount(0);
  // The focus returns to the control that opened the card (WCAG 2.2, criterion 2.4.3).
  await expect(page.getByRole('button', { name: 'Brillo y contraste' })).toBeFocused();
});
