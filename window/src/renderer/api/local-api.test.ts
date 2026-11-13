import { describe, expect, it, vi } from 'vitest';

import type { PachaBridge } from '../../shared/bridge.ts';
import { requestLocalApi } from './local-api.ts';

describe('requestLocalApi', () => {
  it('hands the call to the bridge and returns its reply', async () => {
    const request = vi.fn<PachaBridge['request']>(() =>
      Promise.resolve({ outcome: 'core-unavailable' as const }),
    );
    const bridge: PachaBridge = { request, onCoreMessage: () => () => undefined };

    const reply = await requestLocalApi({ method: 'GET', path: '/list_cards' }, bridge);

    expect(reply).toEqual({ outcome: 'core-unavailable' });
    expect(request).toHaveBeenCalledExactlyOnceWith({ method: 'GET', path: '/list_cards' });
  });
});
