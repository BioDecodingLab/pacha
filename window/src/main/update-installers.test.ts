import { createHash } from 'node:crypto';
import { EventEmitter } from 'node:events';
import { existsSync } from 'node:fs';
import { mkdir, mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { afterEach, beforeEach, describe, expect, it, type MockInstance, vi } from 'vitest';

import type { ReadyUpdate, RunProgram } from './ready-update.ts';
import type { UpdateFeed } from './update-feed.ts';
import {
  DiskImageInstaller,
  type ElectronAutoUpdater,
  electronUpdater,
  InstallError,
  installerFor,
  type PackageInstaller,
  quitAndInstallOrThrow,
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

  function arrange(offered: string | undefined, failure?: Error, installFailure?: Error): Calls {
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
        if (installFailure !== undefined) {
          throw installFailure;
        }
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
      afterFailedInstall: () => {
        calls.steps.push('retake lock');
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

  it('takes the lock back and passes the error on when the install does not start', async () => {
    const calls = arrange('1.1.0', undefined, new InstallError('the AppImage is read-only'));

    await expect(installerOf(calls).install(update)).rejects.toThrow('the AppImage is read-only');

    expect(calls.steps.slice(-3)).toEqual(['release lock', 'quitAndInstall', 'retake lock']);
  });

  it('keeps the lock released when the install starts', async () => {
    const calls = arrange('1.1.0');

    await installerOf(calls).install(update);

    expect(calls.steps).not.toContain('retake lock');
  });

  it('installs nothing when the download fails its own check, and still closes the feed', async () => {
    const calls = arrange('1.1.0', new Error('sha512 checksum mismatch'));

    await expect(installerOf(calls).install(update)).rejects.toThrow('sha512 checksum mismatch');

    expect(calls.steps).toContain('close feed');
    expect(calls.steps).not.toContain('release lock');
    expect(calls.steps).not.toContain('retake lock');
    expect(calls.steps).not.toContain('quitAndInstall');
  });
});

describe('quitAndInstallOrThrow', () => {
  // electron-updater announces a failed install as an «error» event and then returns, as this
  // stand-in does.
  function updaterThat(announces: Error | undefined): {
    readonly events: EventEmitter;
    readonly quitAndInstall: () => void;
  } {
    const events = new EventEmitter();
    return {
      events,
      quitAndInstall: () => {
        if (announces !== undefined) {
          events.emit('error', announces);
        }
      },
    };
  }

  it('throws the updater reason when the updater announces that the install failed', () => {
    const { events, quitAndInstall } = updaterThat(new Error('EACCES: permission denied'));

    expect(() => {
      quitAndInstallOrThrow(events, quitAndInstall);
    }).toThrow(
      new InstallError('The updater could not start the install: EACCES: permission denied'),
    );
  });

  it('returns when the updater announces nothing, which means that the install started', () => {
    const { events, quitAndInstall } = updaterThat(undefined);

    expect(() => {
      quitAndInstallOrThrow(events, quitAndInstall);
    }).not.toThrow();
  });

  it.each([
    ['an install that starts', undefined],
    ['an install that fails', new Error('EACCES')],
  ])('leaves no listener on the updater after %s', (_name, announces) => {
    const { events, quitAndInstall } = updaterThat(announces);

    try {
      quitAndInstallOrThrow(events, quitAndInstall);
    } catch {
      // The failed install throws, and the listener must be gone all the same.
    }

    expect(events.listenerCount('error')).toBe(0);
  });

  it('leaves no listener on the updater when quitAndInstall itself throws, and passes the throw on', () => {
    const events = new EventEmitter();

    expect(() => {
      quitAndInstallOrThrow(events, () => {
        throw new Error('the updater broke');
      });
    }).toThrow('the updater broke');
    expect(events.listenerCount('error')).toBe(0);
  });
});

describe('electronUpdater', () => {
  interface Stand {
    readonly autoUpdater: ElectronAutoUpdater;
    readonly calls: string[];
  }

  // A stand-in for electron-updater's `autoUpdater` that records what the adapter asks of it.
  // Like the real one, it announces a failed install as an «error» event and returns.
  function standIn(options: {
    readonly offers?: { readonly isUpdateAvailable: boolean; readonly version: string } | null;
    readonly installFails?: Error;
  }): Stand {
    const calls: string[] = [];
    const events = new EventEmitter();
    const autoUpdater: ElectronAutoUpdater = Object.assign(events, {
      autoDownload: true,
      autoInstallOnAppQuit: true,
      allowDowngrade: true,
      disableWebInstaller: false,
      disableDifferentialDownload: false,
      setFeedURL: (feed: { readonly provider: 'generic'; readonly url: string }): void => {
        calls.push(`setFeedURL ${feed.provider} ${feed.url}`);
      },
      checkForUpdates: () => {
        calls.push('checkForUpdates');
        const offers = options.offers ?? null;
        return Promise.resolve(
          offers === null
            ? null
            : {
                isUpdateAvailable: offers.isUpdateAvailable,
                updateInfo: { version: offers.version },
              },
        );
      },
      downloadUpdate: () => {
        calls.push('downloadUpdate');
        return Promise.resolve(['the installer']);
      },
      quitAndInstall: (isSilent: boolean, isForceRunAfter: boolean): void => {
        calls.push(`quitAndInstall ${String(isSilent)} ${String(isForceRunAfter)}`);
        if (options.installFails !== undefined) {
          events.emit('error', options.installFails);
        }
      },
    });
    return { autoUpdater, calls };
  }

  it('throws InstallError when the real updater announces that its install failed', () => {
    const { autoUpdater } = standIn({ installFails: new Error('EACCES: permission denied') });
    const updater = electronUpdater(autoUpdater);

    expect(() => {
      updater.quitAndInstall();
    }).toThrow(
      new InstallError('The updater could not start the install: EACCES: permission denied'),
    );
  });

  it('starts a silent install that runs the new version after it, when the updater announces nothing', () => {
    const { autoUpdater, calls } = standIn({});
    const updater = electronUpdater(autoUpdater);

    updater.quitAndInstall();

    expect(calls).toEqual(['quitAndInstall true true']);
  });

  it('sets the updater to act only when PACHA asks, never to downgrade or fetch a web installer', () => {
    const { autoUpdater } = standIn({});

    electronUpdater(autoUpdater);

    expect({
      autoDownload: autoUpdater.autoDownload,
      autoInstallOnAppQuit: autoUpdater.autoInstallOnAppQuit,
      allowDowngrade: autoUpdater.allowDowngrade,
      disableWebInstaller: autoUpdater.disableWebInstaller,
      disableDifferentialDownload: autoUpdater.disableDifferentialDownload,
    }).toEqual({
      autoDownload: false,
      autoInstallOnAppQuit: false,
      allowDowngrade: false,
      disableWebInstaller: true,
      disableDifferentialDownload: true,
    });
  });

  it('points the updater at the generic feed and downloads when asked', async () => {
    const { autoUpdater, calls } = standIn({});
    const updater = electronUpdater(autoUpdater);

    updater.configure('http://127.0.0.1:4000/');
    await updater.download();

    expect(calls).toEqual(['setFeedURL generic http://127.0.0.1:4000/', 'downloadUpdate']);
  });

  it.each([
    [
      'names the version that the feed offers',
      { isUpdateAvailable: true, version: '1.1.0' },
      '1.1.0',
    ],
    [
      'names none when the feed offers no newer version',
      { isUpdateAvailable: false, version: '1.0.0' },
      undefined,
    ],
    ['names none when this build checks no feed', null, undefined],
  ])('check %s', async (_name, offers, expected) => {
    const { autoUpdater } = standIn({ offers });

    expect(await electronUpdater(autoUpdater).check()).toBe(expected);
  });
});

describe('DiskImageInstaller', () => {
  let bundle: string;
  let mounts: string[];
  let relaunched: number;
  let stderr: MockInstance<typeof process.stderr.write>;

  // A stand-in for hdiutil, ditto and rm: attach makes the mount point hold an app that carries
  // the new version's marker, ditto copies the folder and rm removes it, as the real programs do.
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
    } else if (program === 'rm') {
      await rm(args.at(-1) ?? '', { recursive: true, force: true });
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
    stderr = vi.spyOn(process.stderr, 'write').mockReturnValue(true);
    bundle = join(folder, 'Applications', 'PACHA.app');
    await mkdir(join(bundle, 'Contents'), { recursive: true });
    await writeFile(join(bundle, 'Contents', 'marker'), 'old');
  });

  afterEach(() => {
    stderr.mockRestore();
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

  // Electron's fs reads the archive app.asar inside an app as a folder, so it cannot remove an
  // app. Vitest runs outside Electron, so the test checks which program removes each one: the
  // copy of an earlier attempt, an earlier old app, the old app after the swap and the copy again.
  it('removes every app with the rm of the system, never with the fs of Electron', async () => {
    const removals: string[] = [];
    const recording: RunProgram = (program, args, env) => {
      if (program === 'rm') {
        removals.push(args.join(' '));
      }
      return run(program, args, env);
    };

    await installer(recording).install(update);

    const copy = `-rf ${bundle}.new`;
    const old = `-rf ${bundle}.previous`;
    expect(removals).toEqual([copy, old, old, copy]);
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
    const failing: RunProgram = async (program, args, env) => {
      programs.push(`${program} ${args[0] ?? ''}`);
      if (program === 'ditto') {
        // ditto stops half way, so a part of the new app already stands beside the old one.
        await mkdir(join(args[1] ?? '', 'Contents'), { recursive: true });
        throw new Error('no room');
      }
      return run(program, args, env);
    };

    await expect(installer(failing).install(update)).rejects.toThrow('no room');

    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('old');
    expect(await readdir(join(folder, 'Applications'))).toEqual(['PACHA.app']);
    expect(programs).toContain('hdiutil detach');
    expect(relaunched).toBe(0);
  });

  // A stand-in for an app that this person may rename and may not delete, as a second
  // administrator of a Mac finds an app that the first one copied: rm refuses `app` once a
  // folder stands there, and finds nothing to remove before that.
  function refusingRemove(app: string, rest: RunProgram = run): RunProgram {
    return (program, args, env) =>
      program === 'rm' && args.at(-1) === app && existsSync(app)
        ? Promise.reject(new Error('Permission denied'))
        : rest(program, args, env);
  }

  it('starts the new app when the old one cannot be removed after the swap, and says why', async () => {
    await installer(refusingRemove(`${bundle}.previous`)).install(update);

    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('new');
    expect(relaunched).toBe(1);
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('Permission denied'));
  });

  it('throws the copy error and detaches the image when the half-made copy cannot be removed', async () => {
    const programs: string[] = [];
    const copyFails: RunProgram = async (program, args, env) => {
      programs.push(`${program} ${args[0] ?? ''}`);
      if (program === 'ditto') {
        await mkdir(args[1] ?? '', { recursive: true });
        throw new Error('no room');
      }
      return run(program, args, env);
    };

    await expect(
      installer(refusingRemove(`${bundle}.new`, copyFails)).install(update),
    ).rejects.toThrow('no room');

    expect(programs).toContain('hdiutil detach');
    expect(relaunched).toBe(0);
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('Permission denied'));
  });

  // A leftover of an earlier attempt that stays would mix into the new copy, so this remove is no
  // cleanup.
  it.each(['new', 'previous'])(
    'keeps the old app and starts nothing when a leftover PACHA.app.%s cannot be removed',
    async (leftover) => {
      await mkdir(`${bundle}.${leftover}`);

      await expect(
        installer(refusingRemove(`${bundle}.${leftover}`)).install(update),
      ).rejects.toThrow('Permission denied');

      expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('old');
      expect(relaunched).toBe(0);
    },
  );

  it('puts the old app back, detaches the image and starts nothing when the swap fails', async () => {
    const programs: string[] = [];
    // A ditto that reports success and copies nothing: the old app has moved aside by the time
    // the rename of the new app finds no folder to move.
    const copiesNothing: RunProgram = (program, args, env) => {
      programs.push(`${program} ${args[0] ?? ''}`);
      return program === 'ditto' ? Promise.resolve('') : run(program, args, env);
    };

    await expect(installer(copiesNothing).install(update)).rejects.toThrow(/ENOENT/u);

    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('old');
    expect(await readdir(join(folder, 'Applications'))).toEqual(['PACHA.app']);
    expect(programs).toContain('hdiutil detach');
    expect(relaunched).toBe(0);
  });

  // A stand-in for a volume that Spotlight holds: a plain detach is refused with «Resource busy»,
  // and -force goes through when `forceWorks` is true.
  function busyVolume(programs: string[], forceWorks: boolean): RunProgram {
    return (program, args, env) => {
      programs.push(`${program} ${args.join(' ')}`.replace(/ \S*pacha-update-\S*/, ''));
      const detaching = program === 'hdiutil' && args[0] === 'detach';
      if (detaching && !(forceWorks && args[1] === '-force')) {
        return Promise.reject(new Error('Resource busy'));
      }
      return run(program, args, env);
    };
  }

  it('detaches with -force when a plain detach is refused, and still starts the new app', async () => {
    const programs: string[] = [];

    await installer(busyVolume(programs, true)).install(update);

    expect(programs.filter((step) => step.startsWith('hdiutil detach'))).toEqual([
      'hdiutil detach',
      'hdiutil detach -force',
    ]);
    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('new');
    expect(relaunched).toBe(1);
    expect((await readdir(folder)).sort()).toEqual(['Applications', 'PACHA-1.1.0-arm64.dmg']);
    expect(stderr).not.toHaveBeenCalled();
  });

  it('starts the new app and keeps the mount folder when no detach works, and says why', async () => {
    const programs: string[] = [];

    await installer(busyVolume(programs, false)).install(update);

    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('new');
    expect(relaunched).toBe(1);
    expect(programs.filter((step) => step.startsWith('hdiutil detach'))).toHaveLength(2);
    expect(await readdir(mounts[0] ?? '')).toEqual(['PACHA.app']);
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('Resource busy'));
  });

  it('leaves the copy error as the one thrown when the detach fails too', async () => {
    const failing: RunProgram = (program, args, env) => {
      if (program === 'ditto') {
        return Promise.reject(new Error('no room'));
      }
      return busyVolume([], false)(program, args, env);
    };

    await expect(installer(failing).install(update)).rejects.toThrow('no room');

    expect(await readFile(join(bundle, 'Contents', 'marker'), 'utf8')).toBe('old');
    expect(relaunched).toBe(0);
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('Resource busy'));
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
