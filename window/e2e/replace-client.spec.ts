/**
 * The journeys of the card that replaces the organisation's client: Playwright opens its stories
 * in the built Storybook and checks each state with axe, the replacement with the keyboard alone,
 * the exceptions with their way back, and the visual baselines at 1440, 1024 and 640 px wide
 * (UC-46 V3, D-402, D-403, D-1119).
 *
 * The stories «Journey…» run the card against a fake core. A baseline holds only once a reviewer
 * approved it against frame 936:152574 (D-1117).
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-replaceclient';

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// The states that the Figma draws, and the states of the variants and exceptions in scope.
const FIGMA_CARDS = ['start', 'one-drive', 'replaced'] as const;
const CASE_CARDS = [
  'start-without-reminder',
  'google-drive',
  'google-workspace',
  'fact-missing',
  'confirmation-missing',
  'secret-missing',
  'replaced-google',
  'client-problems',
  'code-not-read',
  'unreachable',
  'no-person',
] as const;

for (const card of [...FIGMA_CARDS, ...CASE_CARDS, 'start-dark', 'replaced-dark']) {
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
  for (let presses = 0; presses < 30; presses += 1) {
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

test('the keyboard alone replaces the client and reads the new code (V3)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--journey-replace`);
  await expectNoViolation(page);

  await expect(page.getByText(/El secreto del cliente vence el 1 dic 2028\./u)).toBeVisible();
  await tabTo(page, 'Google Drive');
  // Radix's radio group chooses an option only while the arrow key is still down, so the key
  // stays down until the choice shows.
  await page.keyboard.down('ArrowRight');
  await expect(page.getByRole('radio', { name: 'OneDrive' })).toBeChecked();
  await page.keyboard.up('ArrowRight');
  await tabTo(page, 'Personal');
  await page.keyboard.down('ArrowRight');
  await expect(
    page.getByRole('radio', { name: 'De tu organización, como Microsoft 365' }),
  ).toBeChecked();
  await page.keyboard.up('ArrowRight');
  await expect(page.getByRole('list', { name: 'Pasos de la guía' })).toBeVisible();
  await expect(page.getByText(/lo que da el portal de Azure\./u)).toBeVisible();
  await expectNoViolation(page);

  await tabTo(page, 'ID del cliente');
  await page.keyboard.type('app-5e1d-azure');
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Secreto nuevo del cliente')).toBeFocused();
  await page.keyboard.type('secreto-nuevo-inventado');
  await expectNoViolation(page);
  await tabTo(page, 'Reemplazar');
  await page.keyboard.press('Enter');

  const block = page.getByRole('group', { name: /^PACHA firmó el registro del nuevo cliente\./u });
  await expect(block).toBeFocused();
  await expect(page.getByText('pacha-union-9b4e-30cf-12aa')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Reemplazar' })).toHaveCount(0);
  await expectNoViolation(page);
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Copiar el código' })).toBeFocused();
});

test('the keyboard alone hears what is missing and lands on the first missing choice', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 640, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}--journey-replace`);

  await tabTo(page, 'Reemplazar');
  await page.keyboard.press('Enter');

  await expect(page.getByText('Elige tu almacenamiento.')).toBeVisible();
  await expect(page.getByRole('radio', { name: 'Google Drive' })).toBeFocused();
  await expectNoViolation(page);
});

test.describe('the journeys of the exceptions', () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
  });

  test('a failed check opens its console page, and the card keeps the pasted client (E11)', async ({
    page,
    origin,
    storyIds,
  }) => {
    await openStory(page, origin, storyIds, `${STORY}--journey-client-problems`);
    await page.getByRole('radio', { name: 'OneDrive' }).click();
    await page.getByRole('radio', { name: 'De tu organización, como Microsoft 365' }).click();
    await page.getByRole('textbox', { name: 'ID del cliente' }).fill('app-5e1d-azure');
    await page.getByRole('button', { name: 'Reemplazar' }).click();

    await expect(page.getByText('PACHA comprobó el cliente que pegaste.')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Abrir esa página de la consola' })).toBeVisible();
    await expect(page.getByRole('textbox', { name: 'ID del cliente' })).toHaveValue(
      'app-5e1d-azure',
    );
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Reemplazar' }).click();

    await expect(page.getByText('pacha-union-9b4e-30cf-12aa')).toBeVisible();
    await expectNoViolation(page);
  });

  test('a code that cannot be read leaves the record signed, and reading again shows it (V3.2)', async ({
    page,
    origin,
    storyIds,
  }) => {
    await openStory(page, origin, storyIds, `${STORY}--journey-code-not-read`);
    await page.getByRole('radio', { name: 'OneDrive' }).click();
    await page.getByRole('radio', { name: 'De tu organización, como Microsoft 365' }).click();
    await page.getByRole('textbox', { name: 'ID del cliente' }).fill('app-5e1d-azure');
    await page.getByRole('button', { name: 'Reemplazar' }).click();

    await expect(page.getByText(/PACHA no pudo leer el código nuevo para unirse\./u)).toBeVisible();
    await expect(page.getByText(/No se guardó nada/u)).toHaveCount(0);
    await expectNoViolation(page);
    await page.getByRole('button', { name: 'Leer el código otra vez' }).click();

    await expect(page.getByText('pacha-union-9b4e-30cf-12aa')).toBeVisible();
    await expect(
      page.getByRole('group', { name: /Este es el nuevo código para unirse/u }),
    ).toBeFocused();
    await expectNoViolation(page);
  });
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

        await expect(page).toHaveScreenshot(`replace-client-${card}-${String(width)}.png`, {
          animations: 'disabled',
          fullPage: true,
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }

  for (const card of [...CASE_CARDS, 'start-dark', 'replaced-dark']) {
    test(`the card «${card}» matches its baseline at 1440 px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 960 });
      await openStory(
        page,
        origin,
        storyIds,
        `${STORY}--${card}`,
        card.endsWith('-dark') ? 'oscuro' : 'claro',
      );

      await expect(page).toHaveScreenshot(`replace-client-${card}-1440.png`, {
        animations: 'disabled',
        fullPage: true,
        maxDiffPixelRatio: 0.001,
      });
    });
  }
});
