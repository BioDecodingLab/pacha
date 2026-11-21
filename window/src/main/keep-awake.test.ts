import { describe, expect, it, vi } from 'vitest';

import { AppPages } from './app-pages.ts';
import { KeepAwake, type PowerSaveBlocker } from './keep-awake.ts';

const ENTRY = 'file:///opt/pacha/renderer/index.html';

interface FakeBlocker {
  readonly blocker: PowerSaveBlocker;
  readonly start: ReturnType<typeof vi.fn<PowerSaveBlocker['start']>>;
  readonly stop: ReturnType<typeof vi.fn<PowerSaveBlocker['stop']>>;
}

function fakeBlocker(): FakeBlocker {
  let next = 7;
  const start = vi.fn<PowerSaveBlocker['start']>(() => next++);
  const stop = vi.fn<PowerSaveBlocker['stop']>(() => true);
  return { blocker: { start, stop }, start, stop };
}

describe('KeepAwake', () => {
  it('holds one blocker while heavy work runs and releases it when the work ends', () => {
    const blocker = fakeBlocker();
    const keeper = new KeepAwake(new AppPages(ENTRY), blocker.blocker);

    keeper.report(ENTRY, true);
    keeper.report(ENTRY, true);
    const heldDuringWork = keeper.holding;
    keeper.report(ENTRY, false);

    expect(heldDuringWork).toBe(true);
    expect(blocker.start).toHaveBeenCalledOnce();
    expect(blocker.start).toHaveBeenCalledWith('prevent-app-suspension');
    expect(blocker.stop).toHaveBeenCalledExactlyOnceWith(7);
    expect(keeper.holding).toBe(false);
  });

  it('ignores a report from a page that the window did not load', () => {
    const blocker = fakeBlocker();
    const keeper = new KeepAwake(new AppPages(ENTRY), blocker.blocker);

    keeper.report('https://example.org/', true);
    keeper.report(undefined, true);

    expect(blocker.start).not.toHaveBeenCalled();
    expect(keeper.holding).toBe(false);
  });

  it('ignores a report that is no boolean, such as a text from a faulty page', () => {
    const blocker = fakeBlocker();
    const keeper = new KeepAwake(new AppPages(ENTRY), blocker.blocker);

    keeper.report(ENTRY, 'true');
    keeper.report(ENTRY, 1);

    expect(blocker.start).not.toHaveBeenCalled();
  });

  it('releases nothing when no work was reported', () => {
    const blocker = fakeBlocker();
    const keeper = new KeepAwake(new AppPages(ENTRY), blocker.blocker);

    keeper.report(ENTRY, false);

    expect(blocker.stop).not.toHaveBeenCalled();
  });
});
