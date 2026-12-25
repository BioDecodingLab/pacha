import { EventEmitter } from 'node:events';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { type LocalApiReply, ReplyOutcome } from '../shared/bridge.ts';
import { AppPages } from './app-pages.ts';
import {
  CHECK_EVERY_MS,
  ClosedWindowWatch,
  type CoreCalls,
  watchWhileNoWindow,
} from './closed-window-watch.ts';
import { KeepAwake, type PowerSaveBlocker } from './keep-awake.ts';

const PERSON = '0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90';

const answered = (body: unknown, status = 200): LocalApiReply => ({
  outcome: ReplyOutcome.Answered,
  status,
  body,
});

const task = (kind: string, state: string, waits = false): object => ({
  kind,
  state,
  waits_for_other_person: waits,
});

/** A core that answers who uses PACHA and lists what the test sets. */
class FakeCore implements CoreCalls {
  tasks: object[] = [];
  person: object | null = { person: PERSON };
  /** Replaces the answer to every call. */
  reply: LocalApiReply | undefined;
  /** Replaces the answer to the list alone, so the core still names the person. */
  listReply: LocalApiReply | undefined;
  readonly asked: unknown[] = [];

  send(call: unknown): Promise<LocalApiReply> {
    this.asked.push(call);
    if (this.reply !== undefined) {
      return Promise.resolve(this.reply);
    }
    const { path } = call as { path: string };
    return Promise.resolve(
      path === '/synchronisation/get_signed_in_person'
        ? answered(this.person)
        : (this.listReply ?? answered(this.tasks)),
    );
  }
}

interface World {
  readonly core: FakeCore;
  readonly watch: ClosedWindowWatch;
  readonly keeper: KeepAwake;
  readonly start: () => number;
  readonly stop: () => boolean;
  readonly connect: (core: FakeCore | undefined) => void;
}

function world(): World {
  const core = new FakeCore();
  let connected: FakeCore | undefined = core;
  const start = vi.fn(() => 3);
  const stop = vi.fn(() => true);
  const blocker: PowerSaveBlocker = { start, stop };
  const keeper = new KeepAwake(new AppPages('file:///opt/pacha/renderer/index.html'), blocker);
  return {
    core,
    keeper,
    start,
    stop,
    watch: new ClosedWindowWatch(() => connected, keeper),
    connect: (next) => {
      connected = next;
    },
  };
}

// Lets the watch's look end, and then the given time pass.
const pass = async (ms: number): Promise<void> => {
  await vi.advanceTimersByTimeAsync(ms);
};

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('ClosedWindowWatch', () => {
  it('holds the computer awake while a heavy task runs and releases it after the task ends', async () => {
    const { core, watch, keeper, start, stop } = world();
    core.tasks = [task('Training', 'Running')];

    watch.start();
    await pass(0);
    const heldWhileRunning = keeper.holding;
    core.tasks = [task('Training', 'Finished')];
    await pass(CHECK_EVERY_MS);

    expect(heldWhileRunning).toBe(true);
    expect(keeper.holding).toBe(false);
    expect(start).toHaveBeenCalledOnce();
    expect(stop).toHaveBeenCalledOnce();
    expect(core.asked).toContainEqual({
      method: 'POST',
      path: '/desktop_shell/list_background_tasks',
      body: { member: PERSON },
    });
  });

  it('holds the computer awake for a queued run that starts while the window stays closed', async () => {
    const { core, watch, keeper } = world();
    core.tasks = [task('Evaluation', 'Queued')];

    watch.start();
    await pass(0);
    const heldWhileQueued = keeper.holding;
    core.tasks = [task('Evaluation', 'Running')];
    await pass(CHECK_EVERY_MS);

    expect(heldWhileQueued).toBe(false);
    expect(keeper.holding).toBe(true);
  });

  const unanswered = { outcome: ReplyOutcome.CoreUnavailable } as const;
  const refused = answered({ exception: 'CoreFault' }, 500);

  it.each([
    ['no core answers who uses PACHA', 'reply', unanswered],
    ['the core refuses to say who uses PACHA', 'reply', refused],
    ['no core answers the list of tasks', 'listReply', unanswered],
    ['the core refuses to list the tasks', 'listReply', refused],
  ] as const)('keeps the last state while %s', async (_case, failing, reply) => {
    const { core, watch, keeper } = world();
    core.tasks = [task('Inference', 'Running')];
    watch.start();
    await pass(0);

    core[failing] = reply;
    await pass(CHECK_EVERY_MS);

    expect(keeper.holding).toBe(true);
  });

  it('lets the computer sleep while the run waits behind another person', async () => {
    const { core, watch, keeper } = world();
    core.tasks = [task('Training', 'Running', true)];

    watch.start();
    await pass(0);

    expect(keeper.holding).toBe(false);
  });

  it('releases the computer once the core has ended', async () => {
    const { core, watch, keeper, connect } = world();
    core.tasks = [task('Training', 'Stopping')];
    watch.start();
    await pass(0);

    connect(undefined);
    await pass(CHECK_EVERY_MS);

    expect(keeper.holding).toBe(false);
  });

  it('releases the computer on a computer without a person, and lists no work', async () => {
    const { core, watch, keeper } = world();
    keeper.set(true);
    core.person = null;

    watch.start();
    await pass(0);

    expect(keeper.holding).toBe(false);
    expect(core.asked).toHaveLength(1);
  });

  it('drops the answer that arrives after a window opened, and looks no more', async () => {
    const { core, watch, keeper } = world();
    core.tasks = [task('Training', 'Running')];

    watch.start();
    watch.stop();
    await pass(3 * CHECK_EVERY_MS);

    expect(keeper.holding).toBe(false);
    // The look under way asks its two questions to the end, and no other look starts.
    expect(core.asked).toHaveLength(2);
  });

  it('looks no more once a window opened between two looks', async () => {
    const { core, watch } = world();
    watch.start();
    await pass(0);
    core.asked.length = 0;

    watch.stop();
    await pass(3 * CHECK_EVERY_MS);

    expect(core.asked).toHaveLength(0);
  });

  it('starts no second look while the core has not answered the first', async () => {
    const asked: unknown[] = [];
    const silent: CoreCalls = {
      send: (call) => {
        asked.push(call);
        return new Promise<never>(() => undefined);
      },
    };
    const watch = new ClosedWindowWatch(() => silent, { set: vi.fn() });

    watch.start();
    await pass(3 * CHECK_EVERY_MS);

    expect(asked).toHaveLength(1);
  });

  it('asks once per period, however many times the window closed', async () => {
    const { core, watch } = world();

    watch.start();
    watch.start();
    await pass(0);
    core.asked.length = 0;
    await pass(CHECK_EVERY_MS);

    // One look asks who uses PACHA and lists the person's work.
    expect(core.asked).toHaveLength(2);
  });
});

describe('watchWhileNoWindow', () => {
  it('watches from the close of the last window until a window opens or PACHA quits', () => {
    const app = new EventEmitter();
    const orders: string[] = [];
    watchWhileNoWindow(app, {
      start: () => orders.push('start'),
      stop: () => orders.push('stop'),
    });

    app.emit('window-all-closed');
    app.emit('browser-window-created');
    app.emit('before-quit');

    expect(orders).toEqual(['start', 'stop', 'stop']);
  });
});
