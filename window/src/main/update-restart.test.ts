import { describe, expect, it, vi } from 'vitest';

import {
  InstallUpdateOutcome,
  type LocalApiReply,
  RefusalReason,
  ReplyOutcome,
  UpdateWait,
} from '../shared/bridge.ts';
import { AppPages } from './app-pages.ts';
import type { UpdateInstall } from './update-install.ts';
import { exchangeRunningFrom, UpdateRestart } from './update-restart.ts';

const ENTRY = 'file:///opt/pacha/renderer/index.html';
const MEMBER = '7f0f1d1e-5d8a-4a52-8c67-0d5a0a1d9b11';

function task(kind: string, state: string): Record<string, unknown> {
  return { task: '5b8a4c0e-3d8e-4a41-9d0a-2f3d9a0c6e11', kind, state, units_done: 1 };
}

function tasks(...list: unknown[]): LocalApiReply {
  return { outcome: ReplyOutcome.Answered, status: 200, body: list };
}

describe('exchangeRunningFrom', () => {
  it('finds a synchronisation that runs among other tasks', () => {
    const reply = tasks(task('Import', 'Running'), task('Synchronisation', 'Running'));

    expect(exchangeRunningFrom(reply)).toBe(true);
  });

  it('counts a synchronisation that is stopping, since it has not reached a safe point', () => {
    expect(exchangeRunningFrom(tasks(task('Synchronisation', 'Stopping')))).toBe(true);
  });

  it.each(['Queued', 'WaitingForDailyLimit', 'Finished', 'Failed', 'Interrupted', 'Cancelled'])(
    'does not count a synchronisation that is %s',
    (state) => {
      expect(exchangeRunningFrom(tasks(task('Synchronisation', state)))).toBe(false);
    },
  );

  it('lets other work that runs through, since the person decides after the warning', () => {
    const reply = tasks(
      task('Import', 'Running'),
      task('Training', 'Running'),
      task('Upload', 'Running'),
    );

    expect(exchangeRunningFrom(reply)).toBe(false);
  });

  it('finds no exchange in an empty list', () => {
    expect(exchangeRunningFrom(tasks())).toBe(false);
  });

  it.each([
    ['a body that is no list', { outcome: ReplyOutcome.Answered, status: 200, body: {} }],
    ['an answer without a body', { outcome: ReplyOutcome.Answered, status: 200, body: null }],
    ['an item that is no object', tasks(task('Import', 'Running'), 'Synchronisation')],
    ['an item without a kind', tasks({ state: 'Running' })],
    ['an item without a state', tasks({ kind: 'Synchronisation' })],
    [
      'an answer with another status',
      { outcome: ReplyOutcome.Answered, status: 503, body: [task('Import', 'Running')] },
    ],
    ['no core', { outcome: ReplyOutcome.CoreUnavailable }],
    ['a refusal', { outcome: ReplyOutcome.Refused, reason: RefusalReason.InvalidCall }],
  ] satisfies [string, LocalApiReply][])('cannot tell from %s', (_name, reply) => {
    expect(exchangeRunningFrom(reply)).toBeUndefined();
  });
});

describe('UpdateRestart', () => {
  function arrange(running: boolean | 'unknown'): {
    readonly restart: UpdateRestart;
    readonly restartNow: ReturnType<typeof vi.fn>;
  } {
    const restartNow = vi.fn(() => Promise.resolve({ outcome: InstallUpdateOutcome.Started }));
    const restart = new UpdateRestart(
      new AppPages(ENTRY),
      { restartNow } as unknown as UpdateInstall,
      () => Promise.resolve(running === 'unknown' ? undefined : running),
    );
    return { restart, restartNow };
  }

  it('installs when no exchange runs and no page holds unsaved work', async () => {
    const { restart, restartNow } = arrange(false);

    expect(await restart.answer(ENTRY, MEMBER)).toEqual({ outcome: InstallUpdateOutcome.Started });
    expect(restartNow).toHaveBeenCalledExactlyOnceWith({
      exchangeRunning: false,
      unsavedWork: false,
    });
  });

  it('asks the core about the person who asks', async () => {
    const asked: string[] = [];
    const restart = new UpdateRestart(
      new AppPages(ENTRY),
      {
        restartNow: () => Promise.resolve({ outcome: InstallUpdateOutcome.Started }),
      } as unknown as UpdateInstall,
      (member) => {
        asked.push(member);
        return Promise.resolve(false);
      },
    );

    await restart.answer(ENTRY, MEMBER);

    expect(asked).toEqual([MEMBER]);
  });

  it('hands a running exchange to the install, so the exchange makes it wait', async () => {
    const { restart, restartNow } = arrange(true);

    await restart.answer(ENTRY, MEMBER);

    expect(restartNow).toHaveBeenCalledWith({ exchangeRunning: true, unsavedWork: false });
  });

  it("hands a page's unsaved work to the install, so the work makes it wait", async () => {
    const { restart, restartNow } = arrange(false);
    restart.reportUnsavedWork(ENTRY, true);

    await restart.answer(ENTRY, MEMBER);

    expect(restartNow).toHaveBeenCalledWith({ exchangeRunning: false, unsavedWork: true });
  });

  it('forgets the unsaved work once the page reports that it saved it', async () => {
    const { restart, restartNow } = arrange(false);
    restart.reportUnsavedWork(ENTRY, true);
    restart.reportUnsavedWork(ENTRY, false);

    await restart.answer(ENTRY, MEMBER);

    expect(restartNow).toHaveBeenCalledWith({ exchangeRunning: false, unsavedWork: false });
  });

  it('answers with the reason of the wait', async () => {
    const waiting = { outcome: InstallUpdateOutcome.Waiting, reason: UpdateWait.ExchangeRunning };
    const restart = new UpdateRestart(
      new AppPages(ENTRY),
      { restartNow: () => Promise.resolve(waiting) } as unknown as UpdateInstall,
      () => Promise.resolve(true),
    );

    expect(await restart.answer(ENTRY, MEMBER)).toEqual(waiting);
  });

  it('counts a core that does not say whether an exchange runs as work that is in the way', async () => {
    const { restart, restartNow } = arrange('unknown');

    expect(await restart.answer(ENTRY, MEMBER)).toEqual({
      outcome: InstallUpdateOutcome.CoreUnavailable,
    });
    expect(restartNow).not.toHaveBeenCalled();
  });

  it.each([
    ['a page that the window did not load', 'https://example.org/index.html', MEMBER],
    ['a call without a page', undefined, MEMBER],
    ['a call without a person', ENTRY, 42],
  ])('refuses %s', async (_name, sender, member) => {
    const { restart, restartNow } = arrange(false);

    expect(await restart.answer(sender, member)).toEqual({
      outcome: InstallUpdateOutcome.Refused,
    });
    expect(restartNow).not.toHaveBeenCalled();
  });

  it('ignores a report of unsaved work from a foreign page or a report that is no boolean', async () => {
    const { restart, restartNow } = arrange(false);

    restart.reportUnsavedWork('https://example.org/index.html', true);
    restart.reportUnsavedWork(undefined, true);
    restart.reportUnsavedWork(ENTRY, 'yes');
    await restart.answer(ENTRY, MEMBER);

    expect(restart.unsavedWork).toBe(false);
    expect(restartNow).toHaveBeenCalledWith({ exchangeRunning: false, unsavedWork: false });
  });
});
