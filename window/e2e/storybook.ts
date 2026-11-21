/**
 * The Storybook fixture of the journeys that run against the built Storybook (D-1119).
 *
 * Each worker serves the build of `PACHA_STORYBOOK_DIR` on a port that the system chose, and a
 * test opens one story at a time in the mode it names, with every weight of the typeface loaded.
 */

import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import { extname, join, normalize, resolve } from 'node:path';

import { expect, type Page, test as base } from '@playwright/test';

/** WCAG 2.2 at level AA, and every level below it (D-1106). */
export const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa'];

/** The wide, medium and narrow windows of the layouts, as the Figma draws them. */
export const WIDTHS = [1440, 1024, 640] as const;

/** The two colour modes of the design tokens. */
export const MODES = ['claro', 'oscuro'] as const;

/** One of the colour modes. */
export type Mode = (typeof MODES)[number];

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

/**
 * Playwright's test with two fixtures that each worker sets up once: `origin`, the address of a
 * static server over the built Storybook, and `storyIds`, the IDs of every story in that build.
 */
export const test = base.extend<object, Workers>({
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

/**
 * Opens one story alone in the page, in a colour mode, and waits until the story can be measured.
 *
 * The wait covers every weight of the typeface and the end of the mode's colour transitions, so
 * axe and the screenshots never read the fallback font or a colour in between.
 *
 * @param page - The page that shows the story.
 * @param origin - The address of the server over the built Storybook.
 * @param storyIds - The IDs of every story in the build; an ID outside it fails the test.
 * @param id - The story's ID, such as `shell-applicationframe--coordinator`.
 * @param mode - The colour mode, light by default.
 */
export async function openStory(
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

/**
 * Gives the page the focus, so the first Tab of a keyboard path starts from the top of the page.
 *
 * The click lands in the stage's padding, where it touches no component.
 *
 * @param page - The page that shows a story.
 */
export async function focusPage(page: Page): Promise<void> {
  await page.locator('#storybook-root').click({ position: { x: 4, y: 4 } });
}
