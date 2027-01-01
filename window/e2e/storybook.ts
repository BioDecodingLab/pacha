/**
 * The Storybook fixture of the journeys that run against the built Storybook (D-1119).
 *
 * The browser context of each test reads the build of `PACHA_STORYBOOK_DIR` through a route, so
 * no request of a story crosses the network. A test opens one story at a time in the mode it
 * names, with every weight of the typeface loaded.
 */

import { readFile } from 'node:fs/promises';
import { extname, isAbsolute, join, relative, resolve, sep } from 'node:path';

import { type BrowserContext, expect, type Page, type Route, test as base } from '@playwright/test';

/** WCAG 2.2 at level AA, and every level below it (D-1106). */
export const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22a', 'wcag22aa'];

/** The wide, medium and narrow windows of the layouts, as the Figma draws them. */
export const WIDTHS = [1440, 1024, 640] as const;

/** The two colour modes of the design tokens. */
export const MODES = ['claro', 'oscuro'] as const;

/** One of the colour modes. */
export type Mode = (typeof MODES)[number];

/** The folder of the built Storybook. */
export const BUILD = resolve(process.env['PACHA_STORYBOOK_DIR'] ?? '.');

/**
 * The address at which a page opens the build. No server listens there, because the route of
 * `routeToBuild` answers every request to it. Chromium treats a `.localhost` name as a secure
 * context, as it treats 127.0.0.1, so a story keeps the browser features of a secure context.
 */
const STORYBOOK_ORIGIN = 'http://storybook.localhost';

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

/**
 * The files of the build that this worker has read, by path. A story makes about 50 requests, and
 * under a load near 150 the route added a median 0.6 s to each story while it read the disk for
 * each request, against 0.25 s with each file kept in memory.
 */
const FILES_READ = new Map<string, Promise<Buffer | undefined>>();

/**
 * Reads a file of the build from the disk, and keeps it in memory for the worker's later requests.
 *
 * @param file - The absolute path of the file.
 * @returns The file's bytes, or `undefined` when the disk refuses the read.
 */
function readBuildFile(file: string): Promise<Buffer | undefined> {
  const kept = FILES_READ.get(file);
  if (kept !== undefined) {
    return kept;
  }
  const content = readFile(file).catch(() => {
    // A failed read keeps no entry, so the next request reads the disk again. A transient error,
    // such as EMFILE under load, then fails one request, and the worker's later stories still
    // get the file.
    FILES_READ.delete(file);
    return undefined;
  });
  FILES_READ.set(file, content);
  return content;
}

/**
 * Answers one request with the file of the build that the request's path names.
 *
 * @param route - A request that a page made to the build's address.
 * @param build - The folder of the built Storybook.
 */
async function answerFromBuild(route: Route, build: string): Promise<void> {
  const path = decodeURIComponent(new URL(route.request().url()).pathname);
  const file = join(build, path.endsWith('/') ? `${path}index.html` : path);
  const inside = relative(build, file);
  // A path that climbs out of the build's folder gets no file.
  if (inside === '..' || inside.startsWith(`..${sep}`) || isAbsolute(inside)) {
    await route.fulfill({ status: 403 });
    return;
  }
  const body = await readBuildFile(file);
  await route.fulfill(
    body === undefined
      ? { status: 404 }
      : {
          status: 200,
          contentType: CONTENT_TYPES[extname(file)] ?? 'application/octet-stream',
          body,
        },
  );
}

/**
 * Answers every request that a page of the context makes to the build's address, from the
 * build's folder.
 *
 * Chromium fails every request in flight with ERR_NETWORK_CHANGED when a network interface of
 * the computer appears or goes away, even a request to 127.0.0.1. Other jobs' containers add and
 * remove such interfaces on the shared node. A story that loses a module or a style sheet shows
 * Storybook's error page, and its journey then waits out its 30 s. A routed request never reaches
 * Chromium's network stack, so no change of the computer's interfaces fails it (D-1119).
 *
 * @param context - The browser context whose pages open stories.
 * @param build - The folder of the built Storybook; a test of the route passes a folder of its own.
 */
export async function routeToBuild(context: BrowserContext, build: string = BUILD): Promise<void> {
  await context.route(
    (url) => url.origin === STORYBOOK_ORIGIN,
    (route) => answerFromBuild(route, build),
  );
}

interface Workers {
  /** The address at which a page opens the build. */
  readonly origin: string;
  /** The IDs of every story in the build, so a misspelt ID fails instead of showing a blank. */
  readonly storyIds: ReadonlySet<string>;
}

/**
 * Playwright's test, whose browser context reads the build through `routeToBuild`, with two
 * fixtures that each worker sets up once: `origin`, the address of the build, and `storyIds`,
 * the IDs of every story in that build.
 */
export const test = base.extend<object, Workers>({
  context: async ({ context }, use) => {
    await routeToBuild(context);
    await use(context);
    // A page may still load a font when its test ends, and an answer to a closed page fails, so
    // the route drops its unfinished answers before Playwright closes the context.
    await context.unrouteAll({ behavior: 'ignoreErrors' });
  },
  origin: [STORYBOOK_ORIGIN, { scope: 'worker' }],
  storyIds: [
    async ({}, use) => {
      const index = JSON.parse(await readFile(join(BUILD, 'index.json'), 'utf8')) as {
        entries: Record<string, unknown>;
      };
      await use(new Set(Object.keys(index.entries)));
    },
    { scope: 'worker' },
  ],
});

/**
 * Loads every weight of the typeface into the page.
 *
 * The browser fetches a weight when the first text needs it, and the fallback font is wider, so
 * each weight loads before any measure or screenshot.
 *
 * @param page - The page that shows a story.
 */
export async function loadTypeface(page: Page): Promise<void> {
  await page.evaluate(async () => {
    await Promise.all(
      [400, 500, 600, 700, 800].map((weight) =>
        document.fonts.load(`${String(weight)} 16px "Bricolage Grotesque"`),
      ),
    );
    await document.fonts.ready;
  });
}

/**
 * Opens one story alone in the page, in a colour mode, and waits until the story can be measured.
 *
 * The wait covers every weight of the typeface, the colour mode and the end of every animation and
 * transition, so axe and the screenshots never read the fallback font or a colour in between.
 *
 * @param page - The page that shows the story.
 * @param origin - The address at which the page opens the build.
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
  await loadTypeface(page);
  // The story sets the mode after its first paint. axe and the screenshots wait until the mode is
  // set and every animation and transition has ended: under reduced motion a brief notice still
  // rises for 0.01 ms, and with motion on a switch's track changes colour over 150 ms (D-1106).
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
