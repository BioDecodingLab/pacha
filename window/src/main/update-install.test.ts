import { afterEach, beforeEach, describe, expect, it, type MockInstance, vi } from 'vitest';

import { InstallUpdateOutcome, UpdateWait } from '../shared/bridge.ts';
import type { ReadyUpdate } from './ready-update.ts';
import type { UpdateFeed } from './update-feed.ts';
import { UpdateInstall } from './update-install.ts';
import { InstallError, UpdaterInstaller } from './update-installers.ts';

const READY: ReadyUpdate = {
  version: '1.1',
  packagePath: '/data/core/updates/1.1/PACHA-1.1.0-x86_64.AppImage',
  size: 10,
  sha512: 'c2hh',
};
const IDLE = { exchangeRunning: false, unsavedWork: false };

let steps: string[];
let stderr: MockInstance<typeof process.stderr.write>;

beforeEach(() => {
  steps = [];
  stderr = vi.spyOn(process.stderr, 'write').mockReturnValue(true);
});
afterEach(() => {
  stderr.mockRestore();
});

function install(
  options: { ready?: ReadyUpdate; failure?: Error; askFailure?: Error } = {},
): UpdateInstall {
  return new UpdateInstall({
    ask: () => {
      steps.push('ask');
      return options.askFailure === undefined
        ? Promise.resolve(options.ready)
        : Promise.reject(options.askFailure);
    },
    installer: {
      install: () => {
        steps.push('install');
        return options.failure === undefined ? Promise.resolve() : Promise.reject(options.failure);
      },
    },
    stopCore: () => {
      steps.push('stop core');
      return Promise.resolve();
    },
    startCore: () => {
      steps.push('start core');
      return Promise.resolve();
    },
  });
}

describe('UpdateInstall at the start', () => {
  it('installs the version that the core names, before any core runs', async () => {
    expect(await install({ ready: READY }).atStart()).toBe(true);

    expect(steps).toEqual(['ask', 'install']);
  });

  it('installs nothing and lets PACHA start when the core names no version', async () => {
    expect(await install().atStart()).toBe(false);

    expect(steps).toEqual(['ask']);
  });

  it('lets PACHA start as it is when the install fails, and says why', async () => {
    const started = await install({ ready: READY, failure: new Error('no room') }).atStart();

    expect(started).toBe(false);
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('no room'));
  });

  it('lets PACHA start as it is when the question to the core fails, and says why', async () => {
    const started = await install({
      ready: READY,
      askFailure: new Error('public-half.txt is locked'),
    }).atStart();

    expect(started).toBe(false);
    expect(steps).toEqual(['ask']);
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('public-half.txt is locked'));
  });
});

describe('UpdateInstall on a request to restart', () => {
  it('waits while an exchange runs, and asks nothing of the core', async () => {
    const answer = await install({ ready: READY }).restartNow({
      exchangeRunning: true,
      unsavedWork: false,
    });

    expect(answer).toEqual({
      outcome: InstallUpdateOutcome.Waiting,
      reason: UpdateWait.ExchangeRunning,
    });
    expect(steps).toEqual([]);
  });

  it('waits while a page holds work that is not saved', async () => {
    const answer = await install({ ready: READY }).restartNow({
      exchangeRunning: false,
      unsavedWork: true,
    });

    expect(answer).toEqual({
      outcome: InstallUpdateOutcome.Waiting,
      reason: UpdateWait.UnsavedWork,
    });
    expect(steps).toEqual([]);
  });

  it('stops the core before it installs, so no second core opens the same files', async () => {
    const answer = await install({ ready: READY }).restartNow(IDLE);

    expect(answer).toEqual({ outcome: InstallUpdateOutcome.Started });
    expect(steps).toEqual(['ask', 'stop core', 'install']);
  });

  it('leaves the core running when no downloaded version passes the core check', async () => {
    const answer = await install().restartNow(IDLE);

    expect(answer).toEqual({ outcome: InstallUpdateOutcome.NothingReady });
    expect(steps).toEqual(['ask']);
  });

  it('starts the core again when the install fails, so the old version works on', async () => {
    const answer = await install({ ready: READY, failure: new Error('no room') }).restartNow(IDLE);

    expect(answer).toEqual({ outcome: InstallUpdateOutcome.Failed });
    expect(steps).toEqual(['ask', 'stop core', 'install', 'start core']);
  });

  it('answers Failed and leaves the core running when the question to the core fails', async () => {
    const answer = await install({
      ready: READY,
      askFailure: new Error('the folder updates is locked'),
    }).restartNow(IDLE);

    expect(answer).toEqual({ outcome: InstallUpdateOutcome.Failed });
    expect(steps).toEqual(['ask']);
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('the folder updates is locked'));
  });
});

describe('UpdateInstall with an updater whose install does not start', () => {
  // electron-updater downloads the version and then cannot replace the program, such as an
  // AppImage in a folder that only an administrator writes. The real installer turns that into
  // an InstallError, and PACHA must go on as it was.
  function withFailingUpdater(): UpdateInstall {
    const installer = new UpdaterInstaller({
      updater: {
        configure: () => undefined,
        check: () => Promise.resolve('1.1.0'),
        download: () => {
          steps.push('download');
          return Promise.resolve();
        },
        quitAndInstall: () => {
          steps.push('quitAndInstall');
          throw new InstallError('The updater could not start the install: EACCES');
        },
      },
      startFeed: () =>
        Promise.resolve({
          url: 'http://127.0.0.1:4000/',
          close: () => Promise.resolve(),
        } as UpdateFeed),
      beforeQuit: () => {
        steps.push('release lock');
      },
      afterFailedInstall: () => {
        steps.push('retake lock');
      },
    });
    return new UpdateInstall({
      ask: () => Promise.resolve(READY),
      installer,
      stopCore: () => {
        steps.push('stop core');
        return Promise.resolve();
      },
      startCore: () => {
        steps.push('start core');
        return Promise.resolve();
      },
    });
  }

  it('lets PACHA start as it is at the start, with the lock taken again', async () => {
    expect(await withFailingUpdater().atStart()).toBe(false);

    expect(steps).toEqual(['download', 'release lock', 'quitAndInstall', 'retake lock']);
    expect(stderr).toHaveBeenCalledWith(expect.stringContaining('EACCES'));
  });

  it('starts the core again on a request to restart, and answers Failed', async () => {
    const answer = await withFailingUpdater().restartNow(IDLE);

    expect(answer).toEqual({ outcome: InstallUpdateOutcome.Failed });
    expect(steps).toEqual([
      'stop core',
      'download',
      'release lock',
      'quitAndInstall',
      'retake lock',
      'start core',
    ]);
  });
});
