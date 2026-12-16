import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { UpdateWait } from '../shared/bridge.ts';
import { decideInstall } from './update-gate.ts';

describe('decideInstall', () => {
  it('lets the install go on when no exchange runs and no page holds unsaved work', () => {
    expect(decideInstall({ exchangeRunning: false, unsavedWork: false })).toEqual({
      install: true,
    });
  });

  it('waits while an exchange runs', () => {
    expect(decideInstall({ exchangeRunning: true, unsavedWork: false })).toEqual({
      install: false,
      waitingFor: UpdateWait.ExchangeRunning,
    });
  });

  it('waits while a page holds work that is not saved', () => {
    expect(decideInstall({ exchangeRunning: false, unsavedWork: true })).toEqual({
      install: false,
      waitingFor: UpdateWait.UnsavedWork,
    });
  });

  it('names the running exchange first when both hold, since it ends by itself', () => {
    expect(decideInstall({ exchangeRunning: true, unsavedWork: true })).toEqual({
      install: false,
      waitingFor: UpdateWait.ExchangeRunning,
    });
  });

  it('installs exactly when no exchange runs and nothing is unsaved', () => {
    fc.assert(
      fc.property(fc.boolean(), fc.boolean(), (exchange, unsaved) => {
        const decision = decideInstall({ exchangeRunning: exchange, unsavedWork: unsaved });

        expect(decision.install).toBe(!exchange && !unsaved);
      }),
    );
  });
});
