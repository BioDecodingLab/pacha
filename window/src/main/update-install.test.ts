import { afterEach, beforeEach, describe, expect, it, type MockInstance, vi } from 'vitest';

import { InstallUpdateOutcome, UpdateWait } from '../shared/bridge.ts';
import type { ReadyUpdate } from './ready-update.ts';
import { UpdateInstall } from './update-install.ts';

const READY: ReadyUpdate = {
  version: '1.1',
  packagePath: '/data/core/updates/1.1/PACHA-1.1.0-x86_64.AppImage',
  size: 10,
  sha512: 'c2hh',
};
const IDLE = { backgroundWorkRunning: 0, unsavedWork: false };

let steps: string[];
let stderr: MockInstance<typeof process.stderr.write>;

beforeEach(() => {
  steps = [];
  stderr = vi.spyOn(process.stderr, 'write').mockReturnValue(true);
});
afterEach(() => {
  stderr.mockRestore();
});

function install(options: { ready?: ReadyUpdate; failure?: Error } = {}): UpdateInstall {
  return new UpdateInstall({
    ask: () => {
      steps.push('ask');
      return Promise.resolve(options.ready);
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
});

describe('UpdateInstall on a request to restart', () => {
  it('waits while an exchange or another task runs, and asks nothing of the core', async () => {
    const answer = await install({ ready: READY }).restartNow({
      backgroundWorkRunning: 1,
      unsavedWork: false,
    });

    expect(answer).toEqual({
      outcome: InstallUpdateOutcome.Waiting,
      reason: UpdateWait.WorkRunning,
    });
    expect(steps).toEqual([]);
  });

  it('waits while a page holds work that is not saved', async () => {
    const answer = await install({ ready: READY }).restartNow({
      backgroundWorkRunning: 0,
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
});
