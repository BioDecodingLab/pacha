/**
 * The models screen's journeys: Playwright opens the screen's stories in the built Storybook and
 * checks each state with axe, one path with the keyboard alone, and the visual baselines at 1440,
 * 1024 and 640 px wide (UC-27 main step 1, UC-28 V1.1 and V4.1, D-402, D-403, D-1119).
 *
 * The stories answer through a fake core, so the journey runs the screen's own flow from the
 * list to a chosen model without a core.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

import { openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const STORY = 'screens-models--';

// Every state of the screen, as the stories name them.
const STATES = [
  'list',
  'selected',
  'empty',
  'no-match',
  'core-unavailable',
  'role-refused',
  'no-member',
] as const;

type State = (typeof STATES)[number];

// The states that the Figma draws, which carry a visual baseline at each width: frames 60:4739
// (list) and 136:13650 (empty); the other two are the states that the frames lack (D-1117).
const BASELINES = ['list', 'empty', 'no-match', 'core-unavailable'] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the screenshots hold still (D-1106).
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

// The screen reads its data after the first paint, so each check waits for what the state shows.
async function settled(page: Page, state: State): Promise<void> {
  const ready: Record<State, string> = {
    list: 'Todos los modelos',
    selected: 'Todos los modelos',
    empty: 'Todavía no hay modelos',
    'no-match': 'Ningún modelo coincide',
    'core-unavailable': 'Volver a intentarlo',
    'role-refused': 'Volver a intentarlo',
    'no-member': 'Entra con tu cuenta para ver los modelos.',
  };
  await expect(page.getByText(ready[state]).first()).toBeVisible();
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

for (const state of STATES) {
  test(`the state «${state}» has no WCAG 2.2 AA violation`, async ({ page, origin, storyIds }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`);
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

for (const state of ['list', 'empty'] as const) {
  test(`the state «${state}» has no violation in the dark mode`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openStory(page, origin, storyIds, `${STORY}${state}`, 'oscuro');
    await settled(page, state);

    const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

    expect(results.violations).toEqual([]);
  });
}

// The frame holds the window's height and scrolls only its content, so a baseline grows the
// window until the whole screen fits. The height counts as settled once two readings agree,
// since a resize can wrap the screen's text again.
async function showWholeContent(page: Page, width: number): Promise<void> {
  let lastHeight = -1;
  await expect
    .poll(async () => {
      const [inner, client, natural] = await page.evaluate(() => [
        window.innerHeight,
        document.querySelector('.shell__content')?.clientHeight ?? 0,
        Math.ceil(document.querySelector('.models')?.getBoundingClientRect().height ?? 0),
      ]);
      const height = Math.max(inner - client + natural, 560);
      const settledHeight = height === inner && height === lastHeight;
      lastHeight = height;
      if (height !== inner) {
        await page.setViewportSize({ width, height });
      }
      return settledHeight;
    })
    .toBe(true);
}

for (const state of BASELINES) {
  for (const width of WIDTHS) {
    test(`the state «${state}» matches its baseline at ${String(width)} px`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openStory(page, origin, storyIds, `${STORY}${state}`);
      await settled(page, state);
      await showWholeContent(page, width);

      await expect(page).toHaveScreenshot(`${STORY}${state}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
}

test('the list in the dark mode matches its baseline at 1440 px (frame 249:42604)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`, 'oscuro');
  await settled(page, 'list');
  await showWholeContent(page, 1440);

  await expect(page).toHaveScreenshot(`${STORY}list-oscuro-1440.png`, {
    animations: 'disabled',
    maxDiffPixelRatio: 0.001,
  });
});

test('a practitioner chooses a model with the keyboard alone (UC-28 V1.1)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);

  const choice = page.getByRole('button', { name: /^SpeciesNet v4 / });
  await tabTo(page, choice);
  await expect(choice).toHaveAttribute('aria-pressed', 'false');
  await page.keyboard.press('Enter');

  await expect(choice).toHaveAttribute('aria-pressed', 'true');
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  expect(results.violations).toEqual([]);
});

test('a practitioner narrows the list with the search and a filter by keyboard (UC-27 main step 1)', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, `${STORY}list`);
  await settled(page, 'list');
  await startAtTheTop(page);

  await tabTo(page, page.getByRole('searchbox', { name: 'Buscar modelo' }));
  await page.keyboard.type('selvanet');
  await expect(page.getByRole('button', { name: /^SpeciesNet v4 / })).toBeHidden();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Tipo' })).toBeFocused();
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  // The menu opens on its first value, and each press of the arrow moves to the next.
  await expect(page.getByRole('menuitemcheckbox', { name: 'Actual' })).toBeFocused();
  for (const value of ['Aceptado', 'Registrado', 'Reemplazado', 'Rechazado']) {
    await page.keyboard.press('ArrowDown');
    await expect(page.getByRole('menuitemcheckbox', { name: value })).toBeFocused();
  }
  await page.keyboard.press('Space');
  await page.keyboard.press('Escape');

  await expect(page.getByRole('button', { name: 'Estado · 1' })).toBeFocused();
  await expect(page.getByRole('button', { name: /^Selvanet v4b / })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Selvanet v3 / })).toBeHidden();
});
