/**
 * The journeys of the two acts on a model's row, on the built Storybook: every state is checked
 * with axe, each act is walked with the keyboard alone, and the states that the Figma draws
 * carry visual baselines at 1440, 1024 and 640 px wide (UC-28 V1, V4, E9 and E10, D-402, D-403,
 * D-1119).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-models-acts--';

// Every state, with what its screen shows once the story's steps end.
const STATES = [
  ['ask-to-delete', '¿Borrar MegaDetector v6 large?'],
  ['waiting', /PACHA pidió borrar MegaDetector v6 large/u],
  ['removed', /MegaDetector v6 large se borró/u],
  ['in-use', 'No se puede borrar MegaDetector v6'],
  ['refused-on-arrival', 'La nube rechazó el borrado'],
  ['deletion-failed', /PACHA no borró el modelo/u],
  ['mapping', 'Emparejamiento de Lab-Valle 1.2'],
  ['mapping-changed', 'Antes: «animal, sin especie»'],
  ['mapping-saved', 'PACHA guardó el cambio con tu firma y su fecha.'],
  ['mapping-unchanged', 'Cambia al menos un valor antes de guardar.'],
  ['mapping-many-categories', 'categoría de ejemplo 01'],
  ['mapping-failed', 'Volver a intentarlo'],
] as const;

// The states of frames 880:113885, 881:114010, 881:115051 and 881:115398, and the question
// before a deletion, which the frames lack (D-1117).
const BASELINES = [
  'ask-to-delete',
  'removed',
  'mapping-changed',
  'in-use',
  'refused-on-arrival',
] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

async function openState(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  name: string,
  mode: 'claro' | 'oscuro' = 'claro',
): Promise<void> {
  await openStory(page, origin, storyIds, `${STORY}${name}`, mode);
  const shown = STATES.find(([state]) => state === name)?.[1];
  await expect(page.getByText(shown ?? '').first()).toBeVisible();
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

for (const [state] of STATES) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openState(page, origin, storyIds, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of ['in-use', 'mapping-changed', 'removed'] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openState(page, origin, storyIds, state, 'oscuro');

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openState(page, origin, storyIds, state);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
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

// The frame fills the page, so the focus leaves for the page's body, and the first Tab reaches
// the skip link, the first control of the page.
async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

// Opens the list of the large detector's story and walks to the question of its deletion.
async function askWithTheKeyboard(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
): Promise<{ readonly act: Locator; readonly dialog: Locator }> {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}before-deletion`);
  const act = page.getByRole('button', { name: 'Borrar el modelo MegaDetector v6 large' });
  await expect(act).toBeVisible();
  await startAtTheTop(page);
  await tabTo(page, act);
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: '¿Borrar MegaDetector v6 large?' });
  await expect(dialog).toBeVisible();
  return { act, dialog };
}

test('a practitioner deletes a model with the keyboard alone (UC-28 V1.1)', async ({
  page,
  origin,
  storyIds,
}) => {
  const { act, dialog } = await askWithTheKeyboard(page, origin, storyIds);
  await tabTo(page, dialog.getByRole('button', { name: 'Borrar el modelo' }));

  await page.keyboard.press('Enter');

  await expect(page.getByText(/MegaDetector v6 large se borró/u)).toBeVisible();
  await expect(act).toHaveCount(0);
  await expect(page.locator('.model-acts__removed')).toBeFocused();
});

test('a practitioner withdraws a deletion with Escape and returns to its row (UC-28 V1)', async ({
  page,
  origin,
  storyIds,
}) => {
  const { act, dialog } = await askWithTheKeyboard(page, origin, storyIds);

  await page.keyboard.press('Escape');

  await expect(dialog).toBeHidden();
  await expect(act).toBeFocused();
});

test('a practitioner reads why a model is kept and returns to its row (UC-28 E9)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openState(page, origin, storyIds, 'in-use');
  const understood = page.getByRole('button', { name: 'Entendido' });
  await tabTo(page, understood);

  await page.keyboard.press('Enter');

  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(
    page.getByRole('button', { name: 'Borrar el modelo MegaDetector v6', exact: true }),
  ).toBeFocused();
});

test('a practitioner changes a mapping with the keyboard alone (UC-28 V4)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}mapping-many-categories`);
  await expect(page.getByRole('dialog')).toBeVisible();
  const select = page.getByRole('combobox', {
    name: 'Valor de PACHA para categoría de ejemplo 01',
  });
  await tabTo(page, select);
  await page.keyboard.press('Enter');
  // The list takes the focus after it opens, so each key waits for the option that holds it.
  await expect(page.getByRole('option', { name: 'animal, sin especie' })).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(page.getByRole('option', { name: /^pudú del norte/u })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByText('Antes: «animal, sin especie»')).toBeVisible();

  await tabTo(page, page.getByRole('button', { name: 'Guardar' }));
  await page.keyboard.press('Enter');

  await expect(page.getByText('PACHA guardó el cambio con tu firma y su fecha.')).toBeVisible();
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
});
