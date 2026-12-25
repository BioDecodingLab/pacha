/**
 * The journey of the dialogs that give batches to people, over the built Storybook: axe on each
 * state, one keyboard-only path and the baselines at 1440, 1024 and 640 px wide (UC-07, D-402,
 * D-403, D-1119).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-assign-batches--';

// Each state with the text or control that shows it has read what it needs.
const STATES: ReadonlyMap<string, (page: Page) => Locator> = new Map([
  ['named', (page: Page) => page.getByText(/MON25-1002-0003 para Pilar Rivas y Teo Lara:/)],
  ['refused', (page: Page) => page.getByText('Teo Lara queda fuera.')],
  ['review-batch', (page: Page) => page.getByText(/no puede hacerse Final/)],
  ['bad-time-limit', (page: Page) => page.getByText(/número entero de días desde 1/)],
  ['issued', (page: Page) => page.getByRole('dialog', { name: 'Asignaciones emitidas' })],
  ['assignments-of-a-batch', (page: Page) => page.getByText(/sin responder desde/)],
  ['replace-a-person', (page: Page) => page.getByRole('textbox', { name: 'Motivo' })],
  ['cancel-an-assignment', (page: Page) => page.getByRole('textbox', { name: 'Motivo' })],
  ['discard-answers', (page: Page) => page.getByRole('textbox', { name: 'Motivo' })],
  ['nobody-can-take', (page: Page) => page.getByText(/Nadie activo/)],
  ['batches-left-out', (page: Page) => page.getByText(/no queda nada por revisar/)],
  ['fields-that-need-more', (page: Page) => page.getByText(/necesita otro experto/)],
  ['hidden-field', (page: Page) => page.getByRole('button', { name: 'Mostrar el campo 1' })],
  ['open-warning', (page: Page) => page.getByRole('button', { name: 'Mostrar de todos modos' })],
  ['hidden-answers', (page: Page) => page.getByText(/muestra 3 de sus 5 respuestas/)],
  [
    'notice-days',
    (page: Page) => page.getByRole('dialog', { name: 'Aviso de asignaciones sin respuesta' }),
  ],
]);

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so dialogs open at once and the screenshots hold still (D-1106).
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

// The window grows until the whole dialog fits, so that a baseline shows all of it.
async function showWholeDialog(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, extra] = await page.evaluate(() => {
        const veil = document.querySelector('.dialog-veil');
        return [window.innerHeight, veil === null ? 0 : veil.scrollHeight - veil.clientHeight];
      });
      const height = inner + Math.max(extra, 0);
      const settled = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return settled;
    })
    .toBe(true);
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
      await showWholeDialog(page, width);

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

test('a coordinator gives a batch to a person with the keyboard alone (UC-07 main)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, origin, storyIds, 'page');
  await expect(page.getByRole('checkbox', { name: 'Elegir MON25-1002-0003' })).toBeVisible();

  await tabTo(page, page.getByRole('checkbox', { name: 'Elegir MON25-1002-0003' }));
  await page.keyboard.press('Space');
  // «Asignar personas» comes before the table, so the path walks back to it.
  const assign = page.getByRole('button', { name: 'Asignar personas' });
  for (let presses = 0; presses < 80; presses += 1) {
    if (await assign.evaluate((element) => element === document.activeElement)) {
      break;
    }
    await page.keyboard.press('Shift+Tab');
  }
  await page.keyboard.press('Enter');
  const teo = page.getByRole('checkbox', { name: /^Teo Lara/ });
  await expect(teo).toBeVisible();
  await tabTo(page, teo);
  await page.keyboard.press('Space');
  const confirm = page.getByRole('button', { name: 'Asignar', exact: true });
  await expect(confirm).toBeEnabled();
  await tabTo(page, confirm);
  await page.keyboard.press('Enter');

  await expect(page.getByRole('dialog', { name: 'Asignaciones emitidas' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Volver a los lotes' })).toBeFocused();
  expect(await violations(page)).toEqual([]);
});
