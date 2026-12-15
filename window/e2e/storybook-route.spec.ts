/**
 * The route that answers the journeys' requests to the built Storybook (D-1119).
 *
 * Chromium fails a request in flight when a network interface of the computer changes, so a story
 * that read its files from a server failed at random on the shared node. These tests check that a
 * story reads every file through the route of `storybook.ts`, that the route keeps each request
 * inside the build's folder, and that a failed read of a file is not kept.
 */

import { mkdir, rm, writeFile } from 'node:fs/promises';
import { basename, join, resolve } from 'node:path';

import { expect } from '@playwright/test';

import { openStory, routeToBuild, test } from './storybook.ts';

test.skip(
  process.env['PACHA_STORYBOOK_DIR'] === undefined,
  'PACHA_STORYBOOK_DIR names no built Storybook.',
);

test('a story reads every file through the route and none from a server', async ({
  page,
  origin,
  storyIds,
}) => {
  const addresses: Promise<{ ipAddress: string; port: number } | null>[] = [];
  page.on('response', (response) => {
    addresses.push(response.serverAddr());
  });

  await openStory(page, origin, storyIds, 'shell-applicationframe--coordinator');

  // The page, the preview's modules, the style sheets and the fonts make dozens of responses, so
  // a short list would mean that the listener missed them.
  expect(addresses.length).toBeGreaterThan(10);
  const reached = (await Promise.all(addresses)).filter((address) => address !== null);
  expect(reached).toEqual([]);
});

test('a story runs in a secure context, as it does on 127.0.0.1', async ({
  page,
  origin,
  storyIds,
}) => {
  await openStory(page, origin, storyIds, 'shell-applicationframe--coordinator');

  expect(await page.evaluate(() => window.isSecureContext)).toBe(true);
});

test('the route refuses a path outside the build and answers from inside it', async ({
  page,
  origin,
}) => {
  // Three paths climb out of the build: to another file of its parent folder, to the parent folder
  // itself, and into a sibling folder whose name begins with the build's name, which a check of
  // the path's prefix would let through.
  const buildName = basename(resolve(process.env['PACHA_STORYBOOK_DIR'] ?? '.'));
  const sibling = `${encodeURIComponent(buildName)}-other`;
  const expected: Readonly<Record<string, number>> = {
    '/..%2Fpackage.json': 403,
    '/x%2F..%2F..': 403,
    [`/..%2F${sibling}%2Fx`]: 403,
    '/assets/missing.js': 404,
    '/index.json': 200,
    '/': 200,
  };
  await page.goto(`${origin}/index.json`);

  const statuses = await page.evaluate(async (paths) => {
    const answers = await Promise.all(paths.map(async (path) => (await fetch(path)).status));
    return Object.fromEntries(paths.map((path, index) => [path, answers[index]]));
  }, Object.keys(expected));

  expect(statuses).toEqual(expected);
});

test('the route reads a file again after a read that failed', async ({
  browser,
  origin,
}, testInfo) => {
  // No test can make the disk fail one read on demand, as EMFILE does under load, so a folder in
  // the file's place makes the first read fail.
  const build = testInfo.outputPath('storybook');
  await mkdir(join(build, 'story.js'), { recursive: true });
  await writeFile(join(build, 'index.html'), '<!doctype html><title>Build</title>');
  const context = await browser.newContext();
  try {
    await routeToBuild(context, build);
    const page = await context.newPage();
    await page.goto(`${origin}/index.html`);
    const read = async (): Promise<number> =>
      page.evaluate(async () => (await fetch('/story.js')).status);

    const failed = await read();
    await rm(join(build, 'story.js'), { recursive: true });
    await writeFile(join(build, 'story.js'), 'export {};');
    const again = await read();

    expect([failed, again]).toEqual([404, 200]);
  } finally {
    await context.close();
  }
});
