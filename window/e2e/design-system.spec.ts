/**
 * The design system's journeys: Playwright opens the built Storybook in Chromium and checks
 * every gallery of the basic components with axe, with the keyboard alone, with a real pointer
 * and against the visual baselines at the three widths of the layouts (D-402, D-403, D-1119).
 *
 * The built Storybook comes from `PACHA_STORYBOOK_DIR`, which `scripts/check.sh` sets after its
 * Storybook step. Without it the whole file skips, so `npm run e2e` still runs the Electron
 * journeys alone.
 *
 * The baselines exist for Linux only, because each system draws text a little differently. A
 * reviewer approves a new baseline after comparing it with its Figma frame (D-1117).
 */

import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import { extname, join, normalize, resolve } from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, test as base } from '@playwright/test';

// WCAG 2.2 at level AA, and every level below it (D-1106).
const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa'];

// The wide, medium and narrow windows of the layouts, as the Figma draws them.
const WIDTHS = [1440, 1024, 640] as const;

const MODES = ['claro', 'oscuro'] as const;
type Mode = (typeof MODES)[number];

// The galleries that show every component of the task in each of its types and states.
const GALLERIES = [
  'components-button--types',
  'components-badge--tones',
  'components-notice--all',
  'components-headers-and-action-bar--page-headers',
  'components-headers-and-action-bar--card-headers',
  'components-headers-and-action-bar--action-bars',
  'components-segmented-control--sets',
  'components-avatar--sizes-and-tones',
  'components-forms--all',
  'components-data--all',
  'components-brief-notices-and-bands--all',
] as const;

// The stories whose parts stand outside the story's root: a dialog in its portal over the veil,
// and a brief notice fixed at the foot of the window. axe reads the whole page, and their
// baselines capture the whole window.
const WINDOW_STORIES = [
  'components-dialogs--merge',
  'components-dialogs--delete-weights',
  'components-brief-notices-and-bands--saved',
] as const;

// The galleries of columns that are exactly 640 px wide, as the Figma's frames are. They keep
// their layout in any window that holds the column, so axe and one baseline at 1440 px check them,
// and the overflow test leaves them out, since a window of 640 px cannot hold the column and the
// stage's padding.
const COLUMN_GALLERIES = ['components-headers-and-action-bar--page-header-narrow'] as const;

const CONTENT_TYPES: Readonly<Record<string, string>> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.png': 'image/png',
};

interface Workers {
  /** The address of a static server over the built Storybook, on a port that the system chose. */
  readonly origin: string;
  /** The IDs of every story in the build, so a misspelt ID fails instead of showing a blank. */
  readonly storyIds: ReadonlySet<string>;
}

const test = base.extend<object, Workers>({
  origin: [
    async ({}, use) => {
      const root = resolve(process.env['PACHA_STORYBOOK_DIR'] ?? '.');
      const server = createServer((request, response) => {
        const path = normalize(decodeURIComponent((request.url ?? '/').split('?')[0] ?? '/'));
        const file = join(root, path.endsWith('/') ? `${path}index.html` : path);
        // A path that climbs out of the build's folder gets no file.
        if (!file.startsWith(root)) {
          response.writeHead(403).end();
          return;
        }
        readFile(file)
          .then((content) => {
            response.writeHead(200, {
              'Content-Type': CONTENT_TYPES[extname(file)] ?? 'application/octet-stream',
            });
            response.end(content);
          })
          .catch(() => {
            response.writeHead(404).end();
          });
      });
      await new Promise<void>((done) => server.listen(0, '127.0.0.1', done));
      await use(`http://127.0.0.1:${String((server.address() as AddressInfo).port)}`);
      await new Promise<void>((done) =>
        server.close(() => {
          done();
        }),
      );
    },
    { scope: 'worker' },
  ],
  storyIds: [
    async ({ origin }, use) => {
      const index = (await (await fetch(`${origin}/index.json`)).json()) as {
        entries: Record<string, unknown>;
      };
      await use(new Set(Object.keys(index.entries)));
    },
    { scope: 'worker' },
  ],
});

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

// Motion off, so the busy spinner and every transition hold still for the screenshots (D-1106).
test.use({ reducedMotion: 'reduce' });

async function openStory(
  page: Page,
  origin: string,
  storyIds: ReadonlySet<string>,
  id: string,
  mode: Mode = 'claro',
): Promise<void> {
  expect(storyIds.has(id), `The build has no story ${id}.`).toBe(true);
  // The add-on's global a11y.manual:!true stops the axe run that the Storybook accessibility
  // add-on starts after each render, because the preview sets a11y.test to 'error' (D-1106).
  // This spec calls axe itself, and axe refuses a second run in the same page with «Axe is
  // already running», so the two runs raced. The preview keeps its 'error' setting, so
  // Storybook's own test run still fails every story that has a violation.
  await page.goto(
    `${origin}/iframe.html?id=${id}&viewMode=story&globals=mode:${mode};a11y.manual:!true`,
  );
  await page.locator('body.sb-show-main').waitFor();
  // The browser fetches a weight of the typeface when the first text needs it, and the fallback
  // font is wider, so each weight loads before any measure or screenshot.
  await page.evaluate(async () => {
    await Promise.all(
      [400, 500, 600, 700, 800].map((weight) =>
        document.fonts.load(`${String(weight)} 16px "Bricolage Grotesque"`),
      ),
    );
    await document.fonts.ready;
  });
  // The story sets the mode after its first paint, and under reduced motion the base style sheet
  // turns every colour change into a 0.01 ms transition. axe and the screenshots wait until the
  // mode is set and its transitions have ended, so they never read a colour in between.
  await page.waitForFunction(
    (expected) => document.documentElement.dataset['mode'] === expected,
    mode,
  );
  await page.waitForFunction(() => document.getAnimations().length === 0);
}

// A click in the stage's padding gives the page the focus without touching a component, so the
// first Tab of a keyboard path always starts from the top of the page.
async function focusPage(page: Page): Promise<void> {
  await page.locator('#storybook-root').click({ position: { x: 4, y: 4 } });
}

for (const mode of MODES) {
  for (const id of [...GALLERIES, ...COLUMN_GALLERIES, ...WINDOW_STORIES]) {
    test(`the gallery ${id} has no WCAG 2.2 AA violation in the ${mode} mode`, async ({
      page,
      origin,
      storyIds,
    }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, id, mode);

      const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();

      expect(results.violations).toEqual([]);
    });
  }
}

test('the keyboard alone reaches the ten buttons in order, each with a ring 3 px away', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, 'components-button--types');
  await focusPage(page);
  const names = await page
    .getByRole('button')
    .evaluateAll((buttons) => buttons.map((button) => button.textContent));

  for (const expected of names) {
    await page.keyboard.press('Tab');
    const visited = await page.evaluate(() => document.activeElement?.textContent ?? null);
    // The base style sheet shortens every transition to 0.01 ms under reduced motion, so the
    // ring takes one frame to show, and toHaveCSS waits for it.
    const focused = page.locator(':focus');
    await expect(focused).toHaveCSS('outline-style', 'solid');
    await expect(focused).toHaveCSS('outline-width', '2px');
    await expect(focused).toHaveCSS('outline-offset', '3px');

    expect(visited).toBe(expected);
  }
});

test('the arrow keys move the choice of a segmented control that one Tab entered', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, 'components-segmented-control--sets');
  await focusPage(page);
  const group = page.getByRole('radiogroup', { name: 'Vista de la secuencia' });

  await page.keyboard.press('Tab');
  await expect(group.getByRole('radio', { name: 'Etiquetar' })).toBeFocused();
  // Radix moves the focus in a timer and chooses the option only if the key is still down, as
  // it is under a finger, so each press lasts 100 ms.
  await page.keyboard.press('ArrowRight', { delay: 100 });
  await expect(group.getByRole('radio', { name: 'Pistas y cajas' })).toBeChecked();
  await page.keyboard.press('ArrowRight', { delay: 100 });
  await expect(group.getByRole('radio', { name: 'Conversación' })).toBeChecked();
  // One Tab leaves the group for the next one, whose chosen option takes the focus.
  await page.keyboard.press('Tab');
  await expect(page.getByRole('radio', { name: 'Abiertas · 3' })).toBeFocused();
});

test('the keyboard alone visits the form controls in order, each with its focus cue', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await openStory(page, origin, storyIds, 'components-forms--all');
  await focusPage(page);
  // The disabled field leaves the order, and each segmented control and each row of chips takes
  // one stop, since the arrow keys move inside them.
  const expected = [
    'Normal',
    'Con foco',
    'Con error',
    'Correcto',
    'Lista desplegable',
    'Con icono',
    'Opcional',
    'Activado',
    'Desactivado',
    'Firme',
    'Pistas y cajas',
    'Camina',
    'Anotadora',
    'Confianza objetivo',
  ];

  for (const name of expected) {
    await page.keyboard.press('Tab');
    await expect(page.locator(':focus')).toHaveAccessibleName(name);
    if (name === 'Normal') {
      // A field shows its focus by the box's 2 px line in «Marca/ámbar ícono» (D-1106).
      const box = page.locator('.field__box:focus-within');
      await expect(box).toHaveCSS('border-top-width', '2px');
      await expect(box).toHaveCSS('border-top-color', 'rgb(183, 121, 31)');
    }
  }
});

test('the keyboard alone opens a destructive dialog, closes it, then confirms it by name', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1024, height: 900 });
  await openStory(page, origin, storyIds, 'components-dialogs--screen');
  await focusPage(page);
  const opener = page.getByRole('button', { name: 'Borrar los pesos' });

  await page.keyboard.press('Tab');
  await expect(opener).toBeFocused();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Borrar los pesos de PACHA-Andes v2' });
  await expect(dialog.getByLabel('Para confirmar, escribe PACHA-Andes v2')).toBeFocused();
  expect((await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze()).violations).toEqual([]);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(opener).toBeFocused();

  await page.keyboard.press('Enter');
  await page.keyboard.type('PACHA-Andes v2');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');
  await expect(dialog.getByRole('button', { name: 'Borrar los pesos' })).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('region', { name: /^Avisos breves/u })).toContainText(
    'Pesos borrados.',
  );
});

test('a table shows its rows as cards below 1024 px and as a table from 1024 px', async ({
  page,
  origin,
  storyIds,
}) => {
  await page.setViewportSize({ width: 1023, height: 900 });
  await openStory(page, origin, storyIds, 'components-data--all');
  const cards = page.getByRole('list', { name: 'Lotes' });

  await expect(cards.getByRole('listitem')).toHaveCount(2);
  await expect(page.getByRole('table')).toHaveCount(0);
  await page.setViewportSize({ width: 1024, height: 900 });
  await expect(page.getByRole('table', { name: 'Lotes' }).getByRole('row')).toHaveCount(3);
});

test('a real pointer darkens the amber on hover and sinks the button when pressed', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, 'components-button--normal');
  const button = page.getByRole('button', { name: 'Listo, siguiente' });

  await expect(button).toHaveCSS('background-color', 'rgb(227, 162, 26)');
  await button.hover();
  await expect(button).not.toHaveCSS('background-color', 'rgb(227, 162, 26)');
  await page.mouse.down();
  // The large button's relief is 5 px deep, so a pressed button sinks by 5 px.
  await expect(button).toHaveCSS('transform', 'matrix(1, 0, 0, 1, 0, 5)');
  await expect(button).toHaveCSS('box-shadow', 'none');
  await page.mouse.up();
});

for (const width of WIDTHS) {
  test(`no gallery overflows a window ${String(width)} px wide`, async ({
    page,
    origin,
    storyIds,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const id of GALLERIES) {
      await openStory(page, origin, storyIds, id);

      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );

      expect(overflow, `${id} at ${String(width)} px`).toBeLessThanOrEqual(0);
    }
  });
}

test.describe('visual baselines', () => {
  test.skip(process.platform !== 'linux', 'The baselines hold the text as Linux draws it.');

  for (const width of WIDTHS) {
    for (const id of GALLERIES) {
      test(`${id} at ${String(width)} px wide matches its baseline`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 900 });
        await openStory(page, origin, storyIds, id);

        await expect(page.locator('#storybook-root')).toHaveScreenshot(
          `${id}-${String(width)}.png`,
          { animations: 'disabled', maxDiffPixelRatio: 0.001 },
        );
      });
    }
  }

  for (const id of COLUMN_GALLERIES) {
    test(`${id} at 1440 px wide matches its baseline`, async ({ page, origin, storyIds }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, id);

      await expect(page.locator('#storybook-root')).toHaveScreenshot(`${id}-1440.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }

  for (const width of WIDTHS) {
    for (const id of WINDOW_STORIES) {
      test(`${id} at ${String(width)} px wide matches its baseline`, async ({
        page,
        origin,
        storyIds,
      }) => {
        await page.setViewportSize({ width, height: 900 });
        await openStory(page, origin, storyIds, id);

        await expect(page).toHaveScreenshot(`${id}-${String(width)}.png`, {
          animations: 'disabled',
          maxDiffPixelRatio: 0.001,
        });
      });
    }
  }

  for (const id of [
    'components-button--types-dark',
    'components-notice--all-dark',
    'components-forms--all-dark',
    'components-data--all-dark',
    'components-brief-notices-and-bands--all-dark',
  ]) {
    test(`${id} at 1440 px wide matches its baseline`, async ({ page, origin, storyIds }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await openStory(page, origin, storyIds, id, 'oscuro');

      await expect(page.locator('#storybook-root')).toHaveScreenshot(`${id}-1440.png`, {
        animations: 'disabled',
        maxDiffPixelRatio: 0.001,
      });
    });
  }
});
