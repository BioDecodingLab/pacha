/**
 * The journeys of the coordinators' notices of UC-10 (V6, E9.1, E10, E12, E15, E18, E23, E27,
 * E28): Playwright opens their stories in the built Storybook, checks each state with axe, walks
 * the acts with the keyboard alone and compares the screens with their baselines at 1440, 1024
 * and 640 px wide (D-402, D-403, D-1119). A reviewer approves each baseline against its Figma
 * frame (D-1117).
 */

import { expect, type Locator, type Page } from '@playwright/test';

import { scanAccessibility } from './axe-scan.ts';
import { MODES, openStory, test, WIDTHS } from './storybook.ts';

const STORY = 'screens-coordinatornotices--';

// Each story, with the text that shows once its play function has ended and the names have come.
const STATES: readonly { readonly id: string; readonly ready: (page: Page) => Locator }[] = [
  { id: 'cards', ready: (page) => page.getByRole('dialog').getByText(/Tania Rosero/u) },
  { id: 'new-key', ready: (page) => page.getByRole('dialog').getByText(/Tania Rosero envió 3/u) },
  {
    id: 'refused-key-without-account',
    ready: (page) => page.getByRole('dialog').getByText(/no dice qué cuenta lo escribió/u),
  },
  { id: 'this-computer-refused', ready: (page) => page.getByText(/no fue aceptada/u) },
  {
    id: 'refused-files',
    ready: (page) => page.getByRole('dialog').getByText(/Bruno Salas con 2 registros/u),
  },
  {
    id: 'access-review',
    ready: (page) => page.getByRole('dialog').getByText(/lo dio Tania Rosero/u),
  },
  { id: 'unregistered-key', ready: (page) => page.getByText(/no está registrada/u) },
  { id: 'other-rows', ready: (page) => page.getByRole('main').getByText(/Tania Rosero añadió/u) },
  { id: 'rows', ready: (page) => page.getByRole('main').getByText(/Tania Rosero añadió/u) },
  { id: 'silent-coordinators', ready: (page) => page.getByText(/Están detenidos/u) },
  {
    id: 'refused-unavailable',
    ready: (page) => page.getByText(/no pudo leer los actos que no cuentan/u),
  },
];

const BASELINES = [
  'cards',
  'new-key',
  'refused-key-without-account',
  'this-computer-refused',
  'refused-files',
  'rows',
  'other-rows',
  'silent-coordinators',
];

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the dialog holds still and the screenshots repeat (D-1106).
test.use({ reducedMotion: 'reduce' });

async function settled(page: Page, id: string): Promise<void> {
  const state = STATES.find((each) => each.id === id);
  await state?.ready(page).first().waitFor();
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

async function noViolations(page: Page): Promise<void> {
  expect((await scanAccessibility(page)).violations).toEqual([]);
}

for (const mode of MODES) {
  for (const { id } of STATES) {
    test(`${id} has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, `${STORY}${id}`, mode);
      await settled(page, id);

      await noViolations(page);
    });
  }
}

test('the keyboard alone understands each file that does not count, and the list keeps it', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}refused-files`);
  await settled(page, 'refused-files');
  const dialog = page.getByRole('dialog', { name: 'Avisos para coordinadoras' });
  const understood = dialog.getByRole('button', { name: /^Entendido/u });

  // Radix puts the focus on the first control of the dialog, the first card's act.
  await expect(understood.first()).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(dialog.getByRole('listitem')).toHaveCount(1);
  await page.keyboard.press('Tab');
  await expect(understood).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(dialog).toBeHidden();
  const files = page.getByRole('region', { name: 'Actos que no cuentan' });
  await expect(files.getByRole('listitem')).toHaveCount(2);
  await noViolations(page);
});

test('the keyboard alone reviews an access and returns to its row', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}rows`);
  await settled(page, 'rows');
  const review = page.getByRole('button', { name: /^Revisar el acceso/u });

  await review.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Avisos para coordinadoras' });
  await expect(dialog.getByRole('listitem')).toHaveCount(1);
  await noViolations(page);
  await page.keyboard.press('Escape');

  await expect(dialog).toBeHidden();
  await expect(review).toBeFocused();
});

test.describe('visual baselines', () => {
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  for (const id of BASELINES) {
    for (const width of WIDTHS) {
      test(`${id} at ${String(width)} px wide matches its baseline`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 960 });
        await openStory(page, origin, storyIds, `${STORY}${id}`);
        await settled(page, id);

        await expect(page).toHaveScreenshot(`coordinator-${id}-${String(width)}.png`, {
          fullPage: true,
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }
});
