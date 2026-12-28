/**
 * The journeys of escalating a field (UC-19) and of a specialist's escalated field (UC-16 V9):
 * Playwright opens the stories in the built Storybook and checks each state with axe, one path
 * with the keyboard alone, and the visual baselines at 1440, 1024 and 640 px wide (D-402, D-403,
 * D-1119).
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-escalation--';

// Each state with a text that its last step brings, so the check never runs while the story is
// still typing. The frames draw the form (50:2908), the refusal (944:154696), the offline message
// (944:155238) and the specialist's cards (947:157078).
const READY: Readonly<Record<string, string>> = {
  form: 'Para quién',
  chosen: 'Escalar también el otro campo con duda de esta secuencia',
  refused: 'No puede recibirlo: Henrik ya lo respondió.',
  'nobody-can': 'Ninguna otra experta ni especialista puede recibir este campo por nombre.',
  sender: 'Historia de «Especie»',
  done: 'Así quedó cada campo.',
  offline: 'Escalar necesita conexión con la nube.',
  lost: 'Motivo: la coordinación te reemplazó.',
  specialist: 'Tiempo límite: 30 nov 2025.',
  nameless: 'PACHA todavía no puede darle a una especialista',
};

// What the story of each of these states types, whole.
const MESSAGE = '¿Margay o tigrillo? La cola parece larga.';

const BASELINES = ['chosen', 'refused', 'sender', 'done', 'offline', 'specialist'] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

async function settled(page: Page, state: string): Promise<void> {
  await expect(page.getByText(READY[state] ?? '', { exact: false }).first()).toBeVisible();
  // The dialog shows these two states' texts before the story has finished typing.
  if (state === 'chosen' || state === 'refused') {
    await expect(page.getByRole('textbox', { name: 'Mensaje' })).toHaveValue(MESSAGE);
  }
  if (state === 'chosen') {
    await expect(page.getByRole('switch')).toBeChecked();
  }
  if (state === 'specialist') {
    await expect(page.getByRole('button', { name: 'Devolver el campo' })).toBeAttached();
    await expect(page.getByRole('img', { name: /^Foto 1/u })).toBeVisible();
  }
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

async function tabTo(page: Page, control: Locator): Promise<void> {
  for (let presses = 0; presses < 80; presses += 1) {
    if (await control.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await page.keyboard.press('Tab');
  }
  await expect(control).toBeFocused();
}

for (const state of Object.keys(READY)) {
  for (const mode of ['claro', 'oscuro'] as const) {
    test(`the state «${state}» has no WCAG 2.2 AA violation in ${mode}`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 960 });
      await openStory(page, origin, storyIds, `${STORY}${state}`, mode);
      await settled(page, state);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
}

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

      await expect(page).toHaveScreenshot(`${state}-${String(width)}.png`);
    });
  }
}

// The card stands below the fold of the panel, so it has pictures of its own (frame 947:157078).
for (const width of WIDTHS) {
  test(`the card «Devolver el campo» matches its baseline at ${String(width)} px`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width, height: 960 });
    await openStory(page, origin, storyIds, `${STORY}specialist`);
    await settled(page, 'specialist');
    const reason = page.getByRole('textbox', { name: 'Motivo' });
    await reason.fill('Solo se ve el lomo.');
    await reason.blur();

    await expect(page.getByRole('region', { name: 'Devolver el campo' })).toHaveScreenshot(
      `give-back-${String(width)}.png`,
    );
  });
}

test('an expert escalates a field with the keyboard alone', async ({ page, origin, storyIds }) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}form`);
  await settled(page, 'form');

  const dialog = page.getByRole('dialog');
  await tabTo(page, dialog.getByRole('combobox', { name: 'Para quién' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('option', { name: /^Henrik/u })).toBeFocused();
  await page.keyboard.press('Enter');
  await tabTo(page, dialog.getByRole('textbox', { name: 'Mensaje' }));
  await page.keyboard.type('La cola esta tapada.');
  await tabTo(page, dialog.getByRole('button', { name: 'Escalar', exact: true }));
  await page.keyboard.press('Enter');

  await expect(dialog.getByRole('status')).toContainText('antes de sus otras dudas.');
  await tabTo(page, dialog.getByRole('button', { name: 'Entendido' }));
  await page.keyboard.press('Enter');
  await expect(dialog).toHaveCount(0);
});

test('a specialist gives a field back with the keyboard alone', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await openStory(page, origin, storyIds, `${STORY}specialist`);
  await settled(page, 'specialist');

  await tabTo(page, page.getByRole('textbox', { name: 'Motivo' }));
  await page.keyboard.type('Solo se ve el lomo.');
  await tabTo(page, page.getByRole('button', { name: 'Devolver el campo' }));
  await page.keyboard.press('Enter');

  // The next field brings a card of its own, which starts empty.
  await expect(page.getByRole('textbox', { name: 'Motivo' })).toHaveValue('');
});
