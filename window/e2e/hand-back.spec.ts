/**
 * The journeys of the hand-back of a batch (UC-05) over the built Storybook: every state in both
 * modes with axe and a screenshot at 1440, 1024 and 640 px, and the dialog with the keyboard
 * alone (D-1106, D-1117). The screenshots wait for a reviewer's comparison with the frames
 * 51:2697, 545:92357 and 737:100828.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

import { MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-hand-back-a-batch--';

// Every state of the dialog, by the story that reaches it and a text that proves it arrived.
const STATES: readonly (readonly [string, string | RegExp])[] = [
  ['form', '31 respuestas'],
  ['nothing-lost', /^Nada:/u],
  ['outbox-waiting', /todavía no confirma/u],
  ['review', 'El campo que tienes abierto.'],
  ['reason-missing', 'Devolver siempre lleva su motivo, y «Otro motivo» su nota.'],
  ['read-failed', /No se devolvió nada/u],
  ['offline', /el lote sigue siendo tuyo/u],
  ['waiting', 'Tu devolución quedó guardada'],
  ['complete', /No hay nada que devolver/u],
  ['closed', /se cerró como Reasignada/u],
  ['closed-at-time-limit', /porque pasó tu plazo/u],
  ['handed-back', /liberaron 0,6 GB/u],
  ['handed-back-for-the-media', /fuera de la oferta/u],
  ['review-handed-back', /oferta de las expertas/u],
];

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off and one time zone, so the screenshots hold still on every machine (D-1106).
test.use({ reducedMotion: 'reduce', timezoneId: 'UTC' });

async function openState(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  story: string,
  text: string | RegExp,
  mode?: (typeof MODES)[number],
): Promise<void> {
  await openStory(page, origin, storyIds, `${STORY}${story}`, mode);
  await expect(page.getByText(text).first()).toBeVisible();
}

for (const [story, text] of STATES) {
  for (const mode of MODES) {
    test(`the state «${story}» has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openState(page, origin, storyIds, story, text, mode);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }

  for (const width of WIDTHS) {
    test(`the state «${story}» looks as approved at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openState(page, origin, storyIds, story, text);

      await expect(page).toHaveScreenshot(`${STORY}${story}-${String(width)}.png`);
    });
  }
}

async function tabTo(page: Page, role: 'button' | 'radio', name: string): Promise<void> {
  const target = page.getByRole(role, { name, exact: true });
  for (
    let presses = 0;
    presses < 20 && !(await target.evaluate((element) => element === document.activeElement));
    presses += 1
  ) {
    await page.keyboard.press('Tab');
  }
  await expect(target).toBeFocused();
}

test('the keyboard alone hands the batch back and chooses another', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'form', '31 respuestas');

  // The reasons form one stop, and the arrow keys move between them.
  await tabTo(page, 'radio', 'No tengo tiempo');
  await page.keyboard.press('ArrowRight', { delay: 100 });
  await expect(page.getByRole('radio', { name: 'Es muy difícil para mí' })).toBeChecked();
  await page.keyboard.press('Tab');
  await page.keyboard.type('Me falta tiempo esta semana.');
  await tabTo(page, 'button', 'Devolver el lote');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('button', { name: 'Elegir otro lote' })).toBeFocused();
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
});
