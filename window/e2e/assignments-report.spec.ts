/**
 * The journey of «Seguimiento del trabajo», over the built Storybook: axe on each state, one
 * keyboard-only path and the baselines at 1440, 1024 and 640 px wide (UC-42, D-402, D-403,
 * D-1119).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-assignments-report--';

// Each state with the text or control that shows it has read what it needs.
const STATES: ReadonlyMap<string, (page: Page) => Locator> = new Map([
  ['report', (page: Page) => page.getByText('5 filas')],
  ['offline', (page: Page) => page.getByText(/como lo recibió esta computadora/)],
  ['row-menu', (page: Page) => page.getByRole('menu')],
  ['replace', (page: Page) => page.getByRole('textbox', { name: 'Motivo' })],
  ['empty-list', (page: Page) => page.getByText(/Ninguna fila coincide/)],
  ['by-person', (page: Page) => page.getByRole('radio', { name: 'Por persona', checked: true })],
  ['failed', (page: Page) => page.getByRole('button', { name: 'Reintentar' })],
  ['signed-out', (page: Page) => page.getByText(/Entra con tu cuenta/)],
]);

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so menus open at once and the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

async function open(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  state: string,
  mode: 'claro' | 'oscuro' = 'claro',
): Promise<void> {
  await openStory(page, origin, storyIds, `${STORY}${state}`, mode);
  const ready = STATES.get(state);
  if (ready !== undefined) {
    await expect(ready(page)).toBeVisible();
  }
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

async function violations(page: Page): Promise<unknown[]> {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  return results.violations;
}

for (const mode of ['claro', 'oscuro'] as const) {
  for (const state of STATES.keys()) {
    test(`the state «${state}» has no WCAG 2.2 AA violation in ${mode}`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await open(page, origin, storyIds, state, mode);

      expect(await violations(page)).toEqual([]);
    });
  }
}

for (const state of STATES.keys()) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, origin, storyIds, state);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

// Presses Tab until the control holds the focus, and fails after eighty presses.
async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 80; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

test('a coordinator reads the report and starts a replacement with the keyboard (UC-42 V2)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, origin, storyIds, 'report');

  const more = page.getByRole('button', { name: /^Acciones de Hugo Paz/ });
  await tabTo(page, more);
  await page.keyboard.press('Enter');
  const replace = page.getByRole('menuitem', { name: 'Reemplazar a Hugo Paz…' });
  await expect(replace).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(page.getByRole('textbox', { name: 'Motivo' })).toBeVisible();
  expect(await violations(page)).toEqual([]);
  await page.keyboard.press('Escape');

  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(more).toBeFocused();
});
