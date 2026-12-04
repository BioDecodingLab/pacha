import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { ReadyUpdate, RunProgram } from './ready-update.ts';
import type { UpdateFeed } from './update-feed.ts';
import {
  DiskImageInstaller,
  InstallError,
  installerFor,
  type PackageInstaller,
  sha512Of,
  UpdaterInstaller,
  type Updater,
} from './update-installers.ts';

const BYTES = Buffer.from('an invented disk image');
const SHA512 = createHash('sha512').update(BYTES).digest('base64');

let folder: string;
let update: ReadyUpdate;

beforeEach(async () => {
  folder = await mkdtemp(join(tmpdir(), 'pacha-installers-'));
  const packagePath = join(folder, 'PACHA-1.1.0-arm64.dmg');
  await writeFile(packagePath, BYTES);
  update = { version: '1.1', packagePath, size: BYTES.length, sha512: SHA512 };
});

afterEach(async () => {
  await rm(folder, { recursive: true, force: true });
});

describe('sha512Of', () => {
  it('gives the base64 digest that the core computes', async () => {
    expect(await sha512Of(update.packagePath)).toBe(SHA512);
  });

  it('rejects for a file that is missing', async () => {
    await expect(sha512Of(join(folder, 'missing'))).rejects.toThrow();
  });
});

describe('UpdaterInstaller', () => {
  interface Calls {
    readonly steps: string[];
    readonly updater: Updater;
    readonly feed: UpdateFeed;
  }

  function arrange(offered: string | undefined, failure?: Error): Calls {
    const steps: string[] = [];
    const updater: Updater = {
      configure: (url) => {
        steps.push(`configure ${url}`);
      },
      check: () => {
        steps.push('check');
        return Promise.resolve(offered);
      },
      download: () => {
        steps.push('download');
        return failure === undefined ? Promise.resolve() : Promise.reject(failure);
      },
      quitAndInstall: () => {
        steps.push('quitAndInstall');
      },
    };
    const feed = {
      url: 'http://127.0.0.1:4000/',
      close: () => {
        steps.push('close feed');
        return Promise.resolve();
      },
    } as unknown as UpdateFeed;
    return { steps, updater, feed };
  }

  function installerOf(calls: Calls): UpdaterInstaller {
    return new UpdaterInstaller({
      updater: calls.updater,
      startFeed: () => {
        calls.steps.push('start feed');
        return Promise.resolve(calls.feed);
      },
      beforeQuit: () => {
        calls.steps.push('release lock');
      },
    });
  }

  it('serves the version, downloads it from the feed, closes the feed and then installs', async () => {
    const calls = arrange('1.1.0');

    await installerOf(calls).install(update);

    expect(calls.steps).toEqual([
      'start feed',
      'configure http://127.0.0.1:4000/',
      'check',
      'download',
      'close feed',
      'release lock',
      'quitAndInstall',
    ]);
  });

  it('installs nothing when the updater finds another version than the core named', async () => {
    const calls = arrange('1.2.0');

    await expect(installerOf(calls).install(update)).rejects.toThrow(InstallError);

    expect(calls.steps).not.toContain('download');
    expect(calls.steps).not.toContain('quitAndInstall');
    expect(calls.steps).toContain('close feed');
  });

  it('installs nothing when the updater finds no newer version', async () => {
    const calls = arrange(undefined);

    await expect(installerOf(calls).install(update)).rejects.toThrow(/none/u);

    expect(calls.steps).not.toContain('quitAndInstall');
  });

  it('installs nothing when the download fails its own check, and still closes the feed', async () => {
    const calls = arrange('1.1.0', new Error('sha512 checksum mismatch'));

    await expect(installerOf(calls).install(update)).rejects.toThrow('sha512 checksum mismatch');

    expect(calls.steps).toContain('close feed');
    expect(calls.steps).not.toContain('release lock');
    expect(calls.steps).not.toContain('quitAndInstall');
  });
});

describe('DiskImageInstaller', () => {
  let bundle: string;
  let mounts: string[];
  let relaunched: number;

  // A stand-in for hdiutil and ditto: attach makes the mount point hold an app that carries the
  // new version's marker, and ditto copies the folder, as the real programs would.
  const run: RunProgram = async (program, args) => {
    if (program === 'hdiutil' && args[0] === 'attach') {
      const mount = args[args.indexOf('-mountpoint') + 1] ?? '';
      mounts.push(mount);
      await mkdir(join(mount, 'PACHA.app', 'Contents'), { recursive: true });
      await writeFile(join(mount, 'PACHA.app', 'Contents', 'marker'), 'new');
    } else if (program === 'ditto') {
      const [from, to] = args as [string, string];
      await mkdir(join(to, 'Contents'), { recursive: true });
      await writeFile(
        join(to, 'Contents', 'marker'),
        await readFile(join(from, 'Contents', 'marker')),
      );
    }
    return '';
  };

  function installer(runner: RunProgram = run): DiskImageInstaller {
    return new DiskImageInstaller({
      run: runner,
      bundle,
      temporary: folder,
      relaunch: () => {
        relaunched += 1;
      },
    });
  }

  beforeEach(async () => {
    mounts = [];
    relaunched = 0;
    bundle = join(folder, 'Applications', 'PACHA.app');
    await mkdir(join(bundle, 'Contents'), { recursive: true });
    await writeFile(join(bundle, 'Contents', 'marker'), 'old');
  });

  it('replaces the app with the one in the disk image, then starts the new app', async () => {
    await installer().install(update);

    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('new');
    expect(relaunched).toBe(1);
  });

  it('leaves no copy of either app beside the installed one', async () => {
    await installer().install(update);

    expect(await readdir(join(folder, 'Applications'))).toEqual(['PACHA.app']);
  });

  it('detaches the disk image that it attached', async () => {
    const programs: string[] = [];
    const recording: RunProgram = (program, args, env) => {
      programs.push(`${program} ${args[0] ?? ''}`);
      return run(program, args, env);
    };

    await installer(recording).install(update);

    expect(programs.filter((step) => step.startsWith('hdiutil'))).toEqual([
      'hdiutil attach',
      'hdiutil detach',
    ]);
  });

  it('refuses a disk image that changed after the core checked it, and touches nothing', async () => {
    await writeFile(update.packagePath, 'a disk image that somebody replaced');
    const runner = vi.fn<RunProgram>(run);

    await expect(installer(runner).install(update)).rejects.toThrow(InstallError);

    expect(runner).not.toHaveBeenCalled();
    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('old');
    expect(relaunched).toBe(0);
  });

  it('leaves no mount folder behind when the disk image does not attach', async () => {
    const refusing: RunProgram = (program, args, env) =>
      program === 'hdiutil' && args[0] === 'attach'
        ? Promise.reject(new Error('the image is damaged'))
        : run(program, args, env);

    await expect(installer(refusing).install(update)).rejects.toThrow('the image is damaged');

    expect((await readdir(folder)).sort()).toEqual(['Applications', 'PACHA-1.1.0-arm64.dmg']);
    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('old');
    expect(relaunched).toBe(0);
  });

  it('keeps the old app and detaches the image when the copy fails', async () => {
    const programs: string[] = [];
    const failing: RunProgram = (program, args, env) => {
      programs.push(`${program} ${args[0] ?? ''}`);
      return program === 'ditto' ? Promise.reject(new Error('no room')) : run(program, args, env);
    };

    await expect(installer(failing).install(update)).rejects.toThrow('no room');

    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('old');
    expect(programs).toContain('hdiutil detach');
    expect(relaunched).toBe(0);
  });
});

describe('installerFor', () => {
  const linux: PackageInstaller = { install: () => Promise.resolve() };

  it('makes the installer of the system that runs', () => {
    expect(installerFor({ linux: () => linux }, 'linux')).toBe(linux);
  });

  it('gives none to a system without a row', () => {
    expect(installerFor({ linux: () => linux }, 'freebsd')).toBeUndefined();
  });
});
