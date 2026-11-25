/**
 * The founding journeys: Playwright opens the founding stories in the built Storybook and checks
 * each card with axe, the whole flow with the keyboard alone, and the visual baselines at 1440,
 * 1024 and 640 px wide (UC-46, D-402, D-403, D-1119).
 *
 * The story «Journey» runs the screens against a fake core, so the keyboard path reaches the
 * ready organisation without a cloud storage.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-foundorganisation';

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// The cards that the Figma draws, and the states of the variants and exceptions in scope.
const FIGMA_CARDS = ['start', 'facts', 'place', 'details', 'ready'] as const;
const CASE_CARDS = [
  'start-network-drive',
  'network-login',
  'guide',
  'details-missing',
  'unreachable',
  'folder-taken',
] as const;

for (const card of [...FIGMA_CARDS, ...CASE_CARDS, 'start-dark', 'ready-dark']) {
  for (const width of WIDTHS) {
    test(`the card «${card}» has no WCAG 2.2 AA violation at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openStory(
        page,
        origin,
        storyIds,
        `${STORY}--${card}`,
        card.endsWith('-dark') ? 'oscuro' : 'claro',
      );

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
}

// Presses Tab until the focus reaches the control of that name, as a keyboard user does.
async function tabTo(page: Page, name: string): Promise<void> {
  for (let presses = 0; presses < 25; presses += 1) {
    await page.keyboard.press('Tab');
    const focused = await page.evaluate(() => {
      const element = document.activeElement;
      if (element === null) {
        return '';
      }
      // A field takes its name from its label; a button or a link from its text.
      const label =
        element instanceof HTMLInputElement
          ? (element.labels?.[0]?.textContent ?? '')
          : element.textContent;
      return (element.getAttribute('aria-label') ?? label).trim();
    });
    if (focused === name) {
      return;
    }
  }
  throw new Error(`The keyboard never reached «${name}».`);
}

async function expectNoViolation(page: Page): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
}

test('the keyboard alone founds the organisation, with no violation on any card', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--journey`);
  await expectNoViolation(page);

  await tabTo(page, 'Crear el cliente con la guía');
  await page.keyboard.press('Enter');
  await expect(
    page.getByRole('heading', { name: 'Crea el cliente de la organización' }),
  ).toBeFocused();
  await expectNoViolation(page);
  await tabTo(page, 'Confirmo que publiqué el cliente en la consola.');
  await page.keyboard.press('Space');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('textbox', { name: 'ID del cliente' })).toBeFocused();
  await page.keyboard.type('1234-abcd.apps.googleusercontent.com');
  await tabTo(page, 'Comprobar el cliente');
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { name: 'Antes de fundar: tu cuenta personal de Google' }),
  ).toBeFocused();
  await expectNoViolation(page);
  await tabTo(page, 'Entrar con Google');
  await page.keyboard.press('Enter');

  await expect(
    page.getByRole('heading', { name: 'Elige dónde va la carpeta de la organización' }),
  ).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('radio', { name: /Mi unidad/u })).toBeFocused();
  // Radix's radio group chooses an option only while the arrow key is still down, so the key
  // stays down until the choice shows.
  await page.keyboard.down('ArrowDown');
  await expect(page.getByRole('radio', { name: /Fauna/u })).toBeChecked();
  await page.keyboard.up('ArrowDown');
  await expect(
    page.getByText(/Los miembros de «Fauna» deben ser solo coordinadoras/u),
  ).toBeVisible();
  await expectNoViolation(page);
  await tabTo(page, 'Usar este lugar');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Funda tu organización' })).toBeFocused();
  await page.keyboard.press('Tab');
  await page.keyboard.type('Fundación Páramo Vivo');
  await page.keyboard.press('Tab');
  await page.keyboard.type('Valeria Montes');
  await page.keyboard.press('Tab');
  await page.keyboard.type('Valeria');
  await expectNoViolation(page);
  await tabTo(page, 'Fundar la organización');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: 'Tu organización está lista' })).toBeFocused();
  await expect(page.getByText('pacha-union-2f9c-81ad-77e0')).toBeVisible();
  await expectNoViolation(page);
});

test('the keyboard alone hears what is missing and lands on the first missing field (E10)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 640, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--journey`);

  await page.getByRole('radio', { name: 'Una unidad de red' }).click();
  await tabTo(page, 'Seguir');
  await page.keyboard.press('Enter');
  await page.getByRole('textbox', { name: 'Usuario' }).fill('epaz');
  await page.getByLabel('Contraseña').fill('clave-inventada');
  await tabTo(page, 'Seguir');
  await page.keyboard.press('Enter');
  await page.getByRole('radio', { name: /Mi unidad/u }).click();
  await tabTo(page, 'Usar este lugar');
  await page.keyboard.press('Enter');
  await tabTo(page, 'Fundar la organización');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('alert')).toHaveText(
    'Faltan el nombre de la organización, tu nombre completo y tu nombre visible.',
  );
  await expect(page.getByRole('textbox', { name: 'Nombre de la organización' })).toBeFocused();
  await expectNoViolation(page);
});

test.describe('visual baselines', () => {
  // A baseline holds only once a reviewer approved it against the Figma frame (D-1117).
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  for (const card of FIGMA_CARDS) {
    for (const width of WIDTHS) {
      test(`the card «${card}» matches its baseline at ${String(width)} px`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 960 });
        await openStory(page, origin, storyIds, `${STORY}--${card}`);

        await expect(page).toHaveScreenshot(`founding-${card}-${String(width)}.png`, {
          animations: 'disabled',
          fullPage: true,
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }

  for (const card of CASE_CARDS) {
    test(`the card «${card}» matches its baseline at 1440 px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 960 });
      await openStory(page, origin, storyIds, `${STORY}--${card}`);

      await expect(page).toHaveScreenshot(`founding-${card}-1440.png`, {
        animations: 'disabled',
        fullPage: true,
        maxDiffPixelRatio: 0.001,
      });
    });
  }
});
