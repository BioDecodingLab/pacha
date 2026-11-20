import { describe, expect, it, vi } from 'vitest';

import type { PachaBridge } from '../../shared/bridge.ts';
import { requestLocalApi } from './local-api.ts';

describe('requestLocalApi', () => {
  it('hands the call to the bridge and returns its reply', async () => {
    const request = vi.fn<PachaBridge['request']>(() =>
      Promise.resolve({ outcome: 'core-unavailable' as const }),
    );
    const bridge: PachaBridge = { request, onCoreMessage: () => () => undefined };

    const call = {
      method: 'POST',
      path: '/desktop_shell/list_background_tasks',
      body: { member: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182' },
    } as const;

    const reply = await requestLocalApi(call, bridge);

    expect(reply).toEqual({ outcome: 'core-unavailable' });
    expect(request).toHaveBeenCalledExactlyOnceWith(call);
  });
});
