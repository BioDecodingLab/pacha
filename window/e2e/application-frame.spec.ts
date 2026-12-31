/**
 * The application frame's journeys: Playwright opens the frame's stories in the built Storybook
 * and checks the three layouts with axe, with the keyboard alone and against the visual
 * baselines at 1440, 1024 and 640 px wide (D-402, D-403, D-1119).
 *
 * The stories hold the sixteen entries of the Figma's navigation rules, because the window's own
 * route table stays empty until the screen tasks add their rows. The Electron journey of
 * `smoke.spec.ts` checks the three layouts in the real window.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

import { MODES, openStory, test, WCAG_TAGS, WIDTHS } from './storybook.ts';

const FRAME = 'shell-applicationframe--coordinator';
const ANNOTATOR = 'shell-applicationframe--annotator';
// The states of the sidebar that a role changes, whose pictures bear their names.
const ROLE_FRAMES = [ANNOTATOR, 'shell-applicationframe--awaits-a-role'] as const;

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the narrow menu slides in at once and the screenshots hold still (D-1106).
test.use({ reducedMotion: 'reduce' });

// The frame fills the page, so a click anywhere would land on a control or start the keyboard's
// path inside the sidebar. The focus leaves for the page's body instead, so the first Tab
// reaches the skip link, the first control of the page.
async function startAtTheTop(page: Page): Promise<void> {
  await page.evaluate(() => {
    document.body.tabIndex = -1;
    document.body.focus();
    document.body.removeAttribute('tabindex');
  });
}

async function sidebarWidth(page: Page): Promise<number | undefined> {
  return (await page.getByRole('navigation', { name: 'Navegación principal' }).boundingBox())
    ?.width;
}

for (const mode of MODES) {
  for (const width of WIDTHS) {
    test(`the frame has no WCAG 2.2 AA violation at ${String(width)} px in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openStory(page, origin, storyIds, FRAME, mode);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
}

test('the layout follows the window’s width at each edge of D-403', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, FRAME);
  expect(await sidebarWidth(page)).toBe(248);

  await page.setViewportSize({ width: 1439, height: 900 });
  await expect.poll(() => sidebarWidth(page)).toBe(72);
  await page.setViewportSize({ width: 1024, height: 900 });
  await expect.poll(() => sidebarWidth(page)).toBe(72);

  await page.setViewportSize({ width: 1023, height: 900 });
  await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Abrir el menú' })).toBeVisible();
  // The narrow bar names the screen in place of the breadcrumbs.
  await expect(page.getByRole('navigation', { name: 'Migas de pan' })).toHaveCount(0);
  await expect(page.locator('.top-bar__name')).toHaveText('Lotes');
});

test('the keyboard alone opens another screen from the full sidebar', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, FRAME);
  await startAtTheTop(page);

  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Saltar al contenido' })).toBeFocused();
  // The four entries of «Mi trabajo» and «Lotes» come before «Personas».
  for (let entry = 0; entry < 6; entry += 1) {
    await page.keyboard.press('Tab');
  }
  const personas = page.getByRole('button', { name: 'Personas' });
  await expect(personas).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(personas).toHaveAttribute('aria-current', 'page');
  const crumbs = page.getByRole('navigation', { name: 'Migas de pan' });
  await expect(crumbs.getByRole('listitem')).toHaveText(['Coordinar', 'Personas']);
  await expect(page).toHaveTitle('Personas · PACHA');
  expect((await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).violations).toEqual([]);
});

test('the keyboard alone opens a screen from the icon rail, whose tooltip names the entry', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1024, height: 900 });
  await openStory(page, origin, storyIds, FRAME);
  await startAtTheTop(page);

  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Inicio' })).toBeFocused();
  await expect(page.getByRole('tooltip')).toHaveText('Inicio');
  await page.keyboard.press('Enter');

  await expect(page.getByRole('navigation', { name: 'Migas de pan' })).toHaveText('Inicio');
  await expect(page).toHaveTitle('Inicio · PACHA');
});

test('the keyboard alone opens the narrow menu, picks a screen and returns to the button', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 640, height: 560 });
  await openStory(page, origin, storyIds, FRAME);
  await startAtTheTop(page);
  const opener = page.getByRole('button', { name: 'Abrir el menú' });

  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');
  await expect(opener).toBeFocused();
  await page.keyboard.press('Enter');
  const menu = page.getByRole('dialog', { name: 'Menú' });
  await expect(menu.getByRole('button', { name: 'Inicio' })).toBeFocused();
  expect((await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).violations).toEqual([]);
  await page.keyboard.press('Escape');
  await expect(menu).toHaveCount(0);
  await expect(opener).toBeFocused();

  await page.keyboard.press('Enter');
  await page.keyboard.press('Tab');
  await expect(menu.getByRole('button', { name: 'Anotar' })).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(menu).toHaveCount(0);
  await expect(page.locator('.top-bar__name')).toHaveText('Anotar');
  await expect(opener).toBeFocused();
});

test('the keyboard reaches the search after the sidebar, and the search names its shortcut', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, FRAME);
  await startAtTheTop(page);
  const search = page.getByRole('button', { name: 'Buscar en PACHA' });

  // The skip link, the sixteen entries, the person's card, then the search.
  for (let stop = 0; stop < 19; stop += 1) {
    await page.keyboard.press('Tab');
  }

  await expect(search).toBeFocused();
  await expect(search).toHaveAttribute('aria-keyshortcuts', 'Control+K');
});

test('the keyboard walks an annotator’s sidebar, which holds «Mi trabajo» alone', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, ANNOTATOR);
  await startAtTheTop(page);
  const navigation = page.getByRole('navigation', { name: 'Navegación principal' });
  await expect(navigation.getByRole('list')).toHaveCount(1);
  await expect(navigation.getByText('Anotadora')).toBeVisible();

  await page.keyboard.press('Tab');
  for (const label of ['Inicio', 'Anotar', 'Revisar', 'Conversaciones']) {
    await page.keyboard.press('Tab');
    await expect(navigation.getByRole('button', { name: label })).toBeFocused();
  }
  // No entry of another group follows, so the next stops are her card and then the search.
  await page.keyboard.press('Tab');
  await expect(navigation.getByRole('button', { name: /Tu registro/u })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Buscar en PACHA' })).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await page.keyboard.press('Shift+Tab');
  await page.keyboard.press('Enter');

  await expect(page).toHaveTitle('Conversaciones · PACHA');
  expect((await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).violations).toEqual([]);
});

test.describe('visual baselines', () => {
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  for (const width of WIDTHS) {
    test(`the frame at ${String(width)} px wide matches its baseline`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width, height: 900 });
      await openStory(page, origin, storyIds, FRAME);

      await expect(page).toHaveScreenshot(`${FRAME}-${String(width)}.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }

  // The card and the groups show in the sidebar, in the rail and in the narrow menu.
  for (const frame of ROLE_FRAMES) {
    for (const width of WIDTHS) {
      test(`${frame} at ${String(width)} px wide matches its baseline`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 900 });
        await openStory(page, origin, storyIds, frame);
        // Below 1024 px the sidebar stands in the menu, so the picture holds the menu open.
        if (width < 1024) {
          await page.getByRole('button', { name: 'Abrir el menú' }).click();
          await expect(page.getByRole('dialog', { name: 'Menú' })).toBeVisible();
          await page.waitForFunction(() => document.getAnimations().length === 0);
        }

        await expect(page).toHaveScreenshot(`${frame}-${String(width)}.png`, {
          animations: 'disabled',
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }

  test('the open narrow menu at 640 px wide matches its baseline', async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width: 640, height: 900 });
    await openStory(page, origin, storyIds, FRAME);
    await page.getByRole('button', { name: 'Abrir el menú' }).click();
    await expect(page.getByRole('dialog', { name: 'Menú' })).toBeVisible();
    await page.waitForFunction(() => document.getAnimations().length === 0);

    await expect(page).toHaveScreenshot(`${FRAME}-menu-640.png`, {
      animations: 'disabled',
      maxDiffPixelRatio: 0.001,
    });
  });
});
