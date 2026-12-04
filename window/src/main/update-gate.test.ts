import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { UpdateWait } from '../shared/bridge.ts';
import { decideInstall } from './update-gate.ts';

describe('decideInstall', () => {
  it('lets the install go on when no task runs and no page holds unsaved work', () => {
    expect(decideInstall({ backgroundWorkRunning: 0, unsavedWork: false })).toEqual({
      install: true,
    });
  });

  it('waits while an exchange or another task runs', () => {
    expect(decideInstall({ backgroundWorkRunning: 1, unsavedWork: false })).toEqual({
      install: false,
      waitingFor: UpdateWait.WorkRunning,
    });
  });

  it('waits while a page holds work that is not saved', () => {
    expect(decideInstall({ backgroundWorkRunning: 0, unsavedWork: true })).toEqual({
      install: false,
      waitingFor: UpdateWait.UnsavedWork,
    });
  });

  it('names the running work first when both hold, since it ends by itself', () => {
    expect(decideInstall({ backgroundWorkRunning: 3, unsavedWork: true })).toEqual({
      install: false,
      waitingFor: UpdateWait.WorkRunning,
    });
  });

  it('installs exactly when nothing runs and nothing is unsaved', () => {
    fc.assert(
      fc.property(fc.nat({ max: 50 }), fc.boolean(), (running, unsaved) => {
        const decision = decideInstall({ backgroundWorkRunning: running, unsavedWork: unsaved });

        expect(decision.install).toBe(running === 0 && !unsaved);
      }),
    );
  });
});
