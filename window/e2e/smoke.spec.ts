/**
 * The smoke journey: PACHA's window opens, draws its shell and keeps its pages away from the
 * core except through the bridge.
 */

import { fileURLToPath } from 'node:url';

import {
  _electron as electron,
  type ElectronApplication,
  expect,
  type Page,
  test,
} from '@playwright/test';

import type { PachaBridge } from '../src/shared/bridge.ts';
import { scanAccessibility } from './axe-scan.ts';

// Each journey of this file starts the built window, which can take longer than the 30 s of
// playwright.config.ts when the node runs many check runs at once. Three sessions saw a journey
// reach «Test timeout of 30000ms exceeded» at a load average between 80 and 112. The same limit
// bounds each wait for the window: Playwright would end `firstWindow` after 30 s, and
// `windowShown` has no limit of its own. A journey still ends the moment its last wait holds, so
// a quiet node takes no longer than before, and none retries (D-1119).
const JOURNEY_LIMIT_MS = 120_000;
test.describe.configure({ timeout: JOURNEY_LIMIT_MS });

async function launch(dataFolder: string): Promise<ElectronApplication> {
  return electron.launch({
    args: ['.'],
    // A URL's pathname keeps «%20» for a space and a leading slash before «C:», so a checkout
    // in such a folder, or any checkout on Windows, would name a folder that does not exist.
    cwd: fileURLToPath(new URL('..', import.meta.url)),
    env: { ...process.env, PACHA_DATA_DIR: dataFolder },
  });
}

/**
 * Waits until PACHA's window shows, which PACHA does on Electron's event «ready-to-show»
 * (src/main/index.ts).
 *
 * Before its first paint, the page takes the window's first new size and holds the next one
 * until that paint, whether the window shows or not. On the loaded node, the second size of the
 * layout journey waited up to 3 s for that paint, and a paint after the poll's 5 s failed the
 * journey. On an idle computer, the first paint follows the «show» within 0.1 s. On a loaded one
 * it can follow seconds later, so `shownPage` also waits for the shell. From the paint on, each
 * new size reaches the page at once, so the poll keeps its limit and each size goes once (D-1119).
 *
 * @param application - The started PACHA.
 */
async function windowShown(application: ElectronApplication): Promise<void> {
  await application.evaluate(async ({ BrowserWindow }) => {
    const opened = BrowserWindow.getAllWindows()[0];
    if (opened === undefined) {
      throw new Error('PACHA opened no window.');
    }
    // The check and the listener run in the same turn of the main process, so no «show» event
    // can fall between them.
    if (!opened.isVisible()) {
      await new Promise<void>((resolve) => {
        opened.once('show', () => {
          resolve();
        });
      });
    }
  });
}

/**
 * Gives the page of PACHA's first window once the window shows and React has drawn the shell.
 *
 * `firstWindow` answers as soon as the page exists, before it has drawn anything. On 31 December
 * 2026, the loaded node took longer than 5 s from there to the navigation, and the journey of the
 * first Tab failed, because Playwright ends an `expect` after 5 s. The window can show before
 * React has drawn the shell, so the wait goes on until the page holds its main region, which
 * every layout draws. The start therefore draws on the journey's own limit, and each later wait
 * keeps its 5 s (D-1119).
 *
 * @param application - The started PACHA.
 * @returns The page, which holds the shell.
 */
async function shownPage(application: ElectronApplication): Promise<Page> {
  const page = await application.firstWindow({ timeout: JOURNEY_LIMIT_MS });
  await windowShown(application);
  await page.getByRole('main').waitFor({ timeout: JOURNEY_LIMIT_MS });
  return page;
}

test('the window opens with the shell and keeps its smallest size of 640 by 560', async ({}, testInfo) => {
  const application = await launch(testInfo.outputPath('data'));
  try {
    const page = await shownPage(application);

    // The route table's first screen opens at the start and names the window.
    await expect(page).toHaveTitle('Inicio · PACHA');
    await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible();
    await expect(page.getByRole('main')).toBeAttached();
    const smallest = await application.evaluate(({ BrowserWindow }) =>
      BrowserWindow.getAllWindows()[0]?.getMinimumSize(),
    );
    expect(smallest).toEqual([640, 560]);
  } finally {
    await application.close();
  }
});

// The three layouts of D-403 at each edge, with the sidebar's width that each one draws; the
// narrow layout draws no sidebar until its menu opens.
const LAYOUTS = [
  [1440, 248],
  [1439, 72],
  [1024, 72],
  [1023, undefined],
  [640, undefined],
] as const;

// One height for every step, above the smallest of 560 px, so only the width decides the layout.
const HEIGHT = 720;

test('the real window takes the layout of its width at each edge of D-403', async ({}, testInfo) => {
  const application = await launch(testInfo.outputPath('data'));
  try {
    const page = await shownPage(application);
    const navigation = page.getByRole('navigation', { name: 'Navegación principal' });
    await expect(navigation).toBeVisible();

    for (const [width, sidebar] of LAYOUTS) {
      await application.evaluate(
        ({ BrowserWindow }, size) => {
          BrowserWindow.getAllWindows()[0]?.setContentSize(size.width, size.height);
        },
        { width, height: HEIGHT },
      );
      // The poll waits for both sides, because the first step changes only the height.
      await expect
        .poll(() => page.evaluate(() => [window.innerWidth, window.innerHeight]))
        .toEqual([width, HEIGHT]);

      if (sidebar === undefined) {
        await expect(navigation).toHaveCount(0);
        await expect(page.getByRole('button', { name: 'Abrir el menú' })).toBeVisible();
      } else {
        await expect.poll(async () => (await navigation.boundingBox())?.width).toBe(sidebar);
      }
    }
  } finally {
    await application.close();
  }
});

for (const colorScheme of ['light', 'dark'] as const) {
  test(`the shell has no WCAG 2.2 AA violation in ${colorScheme} mode`, async ({}, testInfo) => {
    const application = await launch(testInfo.outputPath('data'));
    try {
      const page = await shownPage(application);
      await page.emulateMedia({ colorScheme });
      await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible();

      const results = await scanAccessibility(page);

      expect(results.violations).toEqual([]);
    } finally {
      await application.close();
    }
  });
}

test('a page holds no Node and reaches the core only through the bridge', async ({}, testInfo) => {
  const application = await launch(testInfo.outputPath('data'));
  try {
    const page = await application.firstWindow({ timeout: JOURNEY_LIMIT_MS });

    const nodeInPage = await page.evaluate(() => 'require' in window || 'process' in window);
    const reply = await page.evaluate(() =>
      (window as unknown as { pacha: PachaBridge }).pacha.request({
        method: 'GET',
        path: '/any_operation',
      }),
    );

    expect(nodeInPage).toBe(false);
    // No core starts in this journey, so the main process answers that none is available.
    expect(reply).toEqual({ outcome: 'core-unavailable' });
  } finally {
    await application.close();
  }
});

test('the first Tab reaches the skip link, which moves the focus to the content', async ({}, testInfo) => {
  const application = await launch(testInfo.outputPath('data'));
  try {
    const page = await shownPage(application);
    await expect(page.getByRole('navigation', { name: 'Navegación principal' })).toBeVisible();

    await page.keyboard.press('Tab');
    const skipLink = page.getByRole('link', { name: 'Saltar al contenido' });
    await expect(skipLink).toBeFocused();
    await page.keyboard.press('Enter');

    await expect(page.getByRole('main')).toBeFocused();
  } finally {
    await application.close();
  }
});
