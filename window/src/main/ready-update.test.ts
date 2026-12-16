import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import fc from 'fast-check';
import { afterEach, beforeEach, describe, expect, it, type MockInstance, vi } from 'vitest';

import {
  askReadyUpdate,
  hasDownloads,
  READY_UPDATE_ARGUMENT,
  readReadyUpdate,
  type RunProgram,
} from './ready-update.ts';

const SHA512 = 'q83vEjRWeJCrze8SNFZ4kKvN7xI0VniQq83vEjRWeJCrze8SNFZ4kKvN7xI0VniQq83vEjRWeJA=';
const ANSWER = JSON.stringify({
  version: '1.1',
  package: '/data/core/updates/1.1/PACHA-1.1.0-x86_64.AppImage',
  size: 1234,
  sha512: SHA512,
});

describe('readReadyUpdate', () => {
  it('reads the version that the core names', () => {
    expect(readReadyUpdate(`${ANSWER}\n`)).toEqual({
      version: '1.1',
      packagePath: '/data/core/updates/1.1/PACHA-1.1.0-x86_64.AppImage',
      size: 1234,
      sha512: SHA512,
    });
  });

  it('reads the last line, so a line that a library wrote before it does not matter', () => {
    expect(readReadyUpdate(`a warning from a library\n${ANSWER}\n`)?.version).toBe('1.1');
  });

  it.each(['', '\n', '{}', '[]', 'null', 'not json', '"1.1"'])(
    'names no version for the answer %j',
    (answer) => {
      expect(readReadyUpdate(answer)).toBeUndefined();
    },
  );

  it.each([
    ['a version with a suffix', { version: '1.1.0-rc.1' }],
    ['a version with four numbers', { version: '1.1.0.0' }],
    ['a version that is no text', { version: 1.1 }],
    ['an empty path', { package: '' }],
    ['a path that is no text', { package: 7 }],
    ['a size of zero', { size: 0 }],
    ['a negative size', { size: -5 }],
    ['a size with a fraction', { size: 1.5 }],
    ['a size that is no number', { size: '1234' }],
    ['a digest with a character outside base64', { sha512: 'abc def' }],
    ['an empty digest', { sha512: '' }],
    ['no digest', { sha512: undefined }],
  ])('refuses %s', (_name, change) => {
    const answer: unknown = { ...(JSON.parse(ANSWER) as object), ...change };

    expect(readReadyUpdate(JSON.stringify(answer))).toBeUndefined();
  });

  it('keeps every version of one to three numbers', () => {
    fc.assert(
      fc.property(fc.array(fc.nat({ max: 999 }), { minLength: 1, maxLength: 3 }), (numbers) => {
        const version = numbers.join('.');
        const line = JSON.stringify({ version, package: '/p', size: 1, sha512: SHA512 });

        expect(readReadyUpdate(line)?.version).toBe(version);
      }),
    );
  });
});

describe('askReadyUpdate', () => {
  const core = { program: '/opt/PACHA/core/pacha-core', args: ['--flag'] };
  const environment = { PACHA_DATA_DIR: '/data/core' };
  let stderr: MockInstance<typeof process.stderr.write>;

  beforeEach(() => {
    stderr = vi.spyOn(process.stderr, 'write').mockReturnValue(true);
  });
  afterEach(() => {
    stderr.mockRestore();
  });

  it('starts the packed core with the question and its own environment', async () => {
    const run = vi.fn<RunProgram>(() => Promise.resolve(ANSWER));

    const ready = await askReadyUpdate(core, environment, run);

    expect(run).toHaveBeenCalledExactlyOnceWith(
      core.program,
      ['--flag', READY_UPDATE_ARGUMENT],
      environment,
    );
    expect(ready?.version).toBe('1.1');
  });

  it('gives no version when the core names none', async () => {
    expect(await askReadyUpdate(core, environment, () => Promise.resolve('{}\n'))).toBeUndefined();
  });

  it('lets PACHA start as it is when the core fails to answer, and says why', async () => {
    const run: RunProgram = () => Promise.reject(new Error('exit code 2'));

    expect(await askReadyUpdate(core, environment, run)).toBeUndefined();
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('exit code 2'));
  });
});

describe('hasDownloads', () => {
  let folder: string;
  beforeEach(async () => {
    folder = await mkdtemp(join(tmpdir(), 'pacha-downloads-'));
  });
  afterEach(async () => {
    await rm(folder, { recursive: true, force: true });
  });

  it('finds no download in a folder that does not exist', async () => {
    expect(await hasDownloads(join(folder, 'updates'))).toBe(false);
  });

  it('finds no download in an empty folder', async () => {
    expect(await hasDownloads(folder)).toBe(false);
  });

  it('finds a download when the folder holds a version', async () => {
    await mkdir(join(folder, '1.1'));

    expect(await hasDownloads(folder)).toBe(true);
  });

  it('throws a fault that is not a missing folder', async () => {
    const file = join(folder, 'a-file');
    await writeFile(file, 'text');

    // A file in the folder's place gives ENOTDIR, which the main process must not hide.
    await expect(hasDownloads(file)).rejects.toThrow();
  });
});
