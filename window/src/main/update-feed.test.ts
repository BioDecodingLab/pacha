import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import type { ReadyUpdate } from './ready-update.ts';
import { feedDescription, semanticVersion, UpdateFeed } from './update-feed.ts';

const SHA512 = 'q83vEjRWeJCrze8SNFZ4kKvN7xI0VniQq83vEjRWeJCrze8SNFZ4kKvN7xI0VniQq83vEjRWeJA=';
const DATE = new Date('2026-12-03T10:00:00.000Z');
const BYTES = Buffer.from('an invented installer');

let folder: string;
let update: ReadyUpdate;
let feed: UpdateFeed | undefined;

beforeEach(async () => {
  folder = await mkdtemp(join(tmpdir(), 'pacha-feed-'));
  const packagePath = join(folder, 'PACHA-1.1.0-x86_64.AppImage');
  await writeFile(packagePath, BYTES);
  update = { version: '1.1', packagePath, size: BYTES.length, sha512: SHA512 };
});

afterEach(async () => {
  await feed?.close();
  feed = undefined;
  await rm(folder, { recursive: true, force: true });
});

describe('semanticVersion', () => {
  it.each([
    ['1', '1.0.0'],
    ['1.1', '1.1.0'],
    ['1.1.2', '1.1.2'],
    ['0.1', '0.1.0'],
  ])('writes %s as %s', (version, expected) => {
    expect(semanticVersion(version)).toBe(expected);
  });
});

describe('feedDescription', () => {
  it('describes the one version, with the digest that the core computed', () => {
    expect(feedDescription(update, DATE)).toBe(
      [
        'version: "1.1.0"',
        'files:',
        '  - url: "PACHA-1.1.0-x86_64.AppImage"',
        `    sha512: "${SHA512}"`,
        `    size: ${String(BYTES.length)}`,
        'path: "PACHA-1.1.0-x86_64.AppImage"',
        `sha512: "${SHA512}"`,
        'releaseDate: "2026-12-03T10:00:00.000Z"',
        '',
      ].join('\n'),
    );
  });
});

describe('UpdateFeed', () => {
  it('answers on the loopback address only, on a port that the system chose', async () => {
    feed = await UpdateFeed.start(update, DATE);

    expect(feed.url).toMatch(/^http:\/\/127\.0\.0\.1:\d+\/$/u);
  });

  it.each(['latest.yml', 'latest-linux.yml', 'latest-mac.yml', 'latest-linux-arm64.yml'])(
    'serves the description under the name %s that a system asks for',
    async (name) => {
      feed = await UpdateFeed.start(update, DATE);

      const response = await fetch(new URL(name, feed.url));

      expect(response.status).toBe(200);
      expect(await response.text()).toBe(feedDescription(update, DATE));
    },
  );

  it('serves the installer that the core checked, byte for byte', async () => {
    feed = await UpdateFeed.start(update, DATE);

    const response = await fetch(new URL('PACHA-1.1.0-x86_64.AppImage', feed.url));

    expect(response.status).toBe(200);
    expect(Buffer.from(await response.arrayBuffer())).toEqual(BYTES);
  });

  it('serves no other file of the folder', async () => {
    await writeFile(join(folder, 'secret.txt'), 'not for the installer');
    feed = await UpdateFeed.start(update, DATE);

    for (const path of ['secret.txt', '../secret.txt', '%2e%2e/secret.txt', '']) {
      const response = await fetch(new URL(path, feed.url));
      expect(response.status).toBe(404);
      await response.arrayBuffer();
    }
  });

  it('refuses a request that is no GET', async () => {
    feed = await UpdateFeed.start(update, DATE);

    const response = await fetch(new URL('latest.yml', feed.url), { method: 'POST', body: 'x' });

    expect(response.status).toBe(405);
  });

  it('refuses an installer that changed its size since the core checked it', async () => {
    feed = await UpdateFeed.start(update, DATE);
    await writeFile(update.packagePath, Buffer.concat([BYTES, Buffer.from('!')]));

    const response = await fetch(new URL('PACHA-1.1.0-x86_64.AppImage', feed.url));

    expect(response.status).toBe(409);
  });

  it('answers 500 when the installer is gone', async () => {
    feed = await UpdateFeed.start(update, DATE);
    await rm(update.packagePath);

    const response = await fetch(new URL('PACHA-1.1.0-x86_64.AppImage', feed.url));

    expect(response.status).toBe(500);
  });

  it('stops answering when it closes', async () => {
    feed = await UpdateFeed.start(update, DATE);
    const address = new URL('latest.yml', feed.url);

    await feed.close();

    await expect(fetch(address)).rejects.toThrow();
  });
});
