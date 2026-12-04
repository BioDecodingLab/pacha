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
import { tasksRunningFrom, UpdateRestart } from './update-restart.ts';

const ENTRY = 'file:///opt/pacha/renderer/index.html';
const MEMBER = '7f0f1d1e-5d8a-4a52-8c67-0d5a0a1d9b11';

function offer(running: unknown): LocalApiReply {
  return {
    outcome: ReplyOutcome.Answered,
    status: 200,
    body: {
      is_latest: false,
      new_version: '1.1',
      records_not_sent: 3,
      background_work_running: running,
    },
  };
}

describe('tasksRunningFrom', () => {
  it('reads the count of tasks that run from the offer', () => {
    expect(tasksRunningFrom(offer(2))).toBe(2);
    expect(tasksRunningFrom(offer(0))).toBe(0);
  });

  it.each([
    ['a count that is no number', offer('2')],
    ['a negative count', offer(-1)],
    ['a count with a fraction', offer(1.5)],
    ['an answer with another status', { outcome: ReplyOutcome.Answered, status: 503, body: {} }],
    ['an answer without a body', { outcome: ReplyOutcome.Answered, status: 200, body: null }],
    ['an answer without the count', { outcome: ReplyOutcome.Answered, status: 200, body: {} }],
    ['no core', { outcome: ReplyOutcome.CoreUnavailable }],
    ['a refusal', { outcome: ReplyOutcome.Refused, reason: RefusalReason.InvalidCall }],
  ] satisfies [string, LocalApiReply][])('cannot tell from %s', (_name, reply) => {
    expect(tasksRunningFrom(reply)).toBeUndefined();
  });
});

describe('UpdateRestart', () => {
  function arrange(running: number | 'unknown'): {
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

  it('installs when no task runs and no page holds unsaved work', async () => {
    const { restart, restartNow } = arrange(0);

    expect(await restart.answer(ENTRY, MEMBER)).toEqual({ outcome: InstallUpdateOutcome.Started });
    expect(restartNow).toHaveBeenCalledExactlyOnceWith({
      backgroundWorkRunning: 0,
      unsavedWork: false,
    });
  });

  it('hands the count of running tasks to the install, so an exchange makes it wait', async () => {
    const { restart, restartNow } = arrange(1);

    await restart.answer(ENTRY, MEMBER);

    expect(restartNow).toHaveBeenCalledWith({ backgroundWorkRunning: 1, unsavedWork: false });
  });

  it("hands a page's unsaved work to the install, so the work makes it wait", async () => {
    const { restart, restartNow } = arrange(0);
    restart.reportUnsavedWork(ENTRY, true);

    await restart.answer(ENTRY, MEMBER);

    expect(restartNow).toHaveBeenCalledWith({ backgroundWorkRunning: 0, unsavedWork: true });
  });

  it('forgets the unsaved work once the page reports that it saved it', async () => {
    const { restart, restartNow } = arrange(0);
    restart.reportUnsavedWork(ENTRY, true);
    restart.reportUnsavedWork(ENTRY, false);

    await restart.answer(ENTRY, MEMBER);

    expect(restartNow).toHaveBeenCalledWith({ backgroundWorkRunning: 0, unsavedWork: false });
  });

  it('answers with the reason of the wait', async () => {
    const waiting = { outcome: InstallUpdateOutcome.Waiting, reason: UpdateWait.WorkRunning };
    const restart = new UpdateRestart(
      new AppPages(ENTRY),
      { restartNow: () => Promise.resolve(waiting) } as unknown as UpdateInstall,
      () => Promise.resolve(1),
    );

    expect(await restart.answer(ENTRY, MEMBER)).toEqual(waiting);
  });

  it('counts a core that does not say how many tasks run as work that is in the way', async () => {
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
    const { restart, restartNow } = arrange(0);

    expect(await restart.answer(sender, member)).toEqual({
      outcome: InstallUpdateOutcome.Refused,
    });
    expect(restartNow).not.toHaveBeenCalled();
  });

  it('ignores a report of unsaved work from a foreign page or a report that is no boolean', async () => {
    const { restart, restartNow } = arrange(0);

    restart.reportUnsavedWork('https://example.org/index.html', true);
    restart.reportUnsavedWork(undefined, true);
    restart.reportUnsavedWork(ENTRY, 'yes');
    await restart.answer(ENTRY, MEMBER);

    expect(restart.unsavedWork).toBe(false);
    expect(restartNow).toHaveBeenCalledWith({ backgroundWorkRunning: 0, unsavedWork: false });
  });
});
