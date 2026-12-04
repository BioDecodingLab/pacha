/**
 * The route that answers the journeys' requests to the built Storybook (D-1119).
 *
 * Chromium fails a request in flight when a network interface of the computer changes, so a story
 * that read its files from a server failed at random on the shared node. These tests check that a
 * story reads every file through the route of `storybook.ts`, and that the route keeps each
 * request inside the build's folder.
 */

import { expect } from '@playwright/test';

import { openStory, test } from './storybook';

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

test('the route refuses a path outside the build and answers 404 for a missing file', async ({
  page,
  origin,
}) => {
  await page.goto(`${origin}/index.json`);

  const statuses = await page.evaluate(async () =>
    Promise.all(
      ['/..%2Fpackage.json', '/assets/missing.js', '/index.json'].map(
        async (path) => (await fetch(path)).status,
      ),
    ),
  );

  expect(statuses).toEqual([403, 404, 200]);
});
