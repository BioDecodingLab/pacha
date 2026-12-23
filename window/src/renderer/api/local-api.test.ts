import { describe, expect, it, vi } from 'vitest';

import type { LocalApiReply, PachaBridge } from '../../shared/bridge.ts';
import { bridgeLocalApi, CallOutcome } from './local-api.ts';
import { ShellList } from '../../shared/api/shell-lists.ts';

const INPUT = { member: '0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182', filter: 'All' } as const;

interface BridgeDouble {
  readonly bridge: PachaBridge;
  readonly request: ReturnType<typeof vi.fn<PachaBridge['request']>>;
  readonly push: (message: string) => void;
  readonly listeners: Set<(message: string) => void>;
}

function bridgeAnswering(reply: LocalApiReply): BridgeDouble {
  const listeners = new Set<(message: string) => void>();
  const request = vi.fn<PachaBridge['request']>(() => Promise.resolve(reply));
  const bridge: PachaBridge = {
    request,
    onCoreMessage: (listener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    keepAwake: vi.fn<PachaBridge['keepAwake']>(),
    installUpdate: vi.fn<PachaBridge['installUpdate']>(),
    reportUnsavedWork: vi.fn<PachaBridge['reportUnsavedWork']>(),
    pathOfFile: vi.fn<PachaBridge['pathOfFile']>(),
  };
  const push = (message: string): void => {
    for (const listener of listeners) {
      listener(message);
    }
  };
  return { bridge, request, push, listeners };
}

describe('bridgeLocalApi.call', () => {
  it('posts the input to the operation’s address through the bridge', async () => {
    const { bridge, request } = bridgeAnswering({ outcome: 'answered', status: 200, body: [] });

    await bridgeLocalApi(bridge).call('/desktop_shell/list_notices', INPUT);

    expect(request).toHaveBeenCalledExactlyOnceWith({
      method: 'POST',
      path: '/desktop_shell/list_notices',
      body: INPUT,
    });
  });

  it.each([200, 204])('gives the answer of a call that ends with status %i', async (status) => {
    const body = status === 200 ? [] : undefined;
    const { bridge } = bridgeAnswering({ outcome: 'answered', status, body });

    const result = await bridgeLocalApi(bridge).call('/desktop_shell/list_notices', INPUT);

    expect(result).toEqual({ outcome: CallOutcome.Done, answer: body });
  });

  it.each([
    [403, { exception: 'ActOutsideRole' }],
    [422, { exception: 'InvalidInput', problems: [] }],
    [501, { exception: 'OperationNotBuilt' }],
  ])('gives the refusal of status %i with its body', async (status, body) => {
    const { bridge } = bridgeAnswering({ outcome: 'answered', status, body });

    const result = await bridgeLocalApi(bridge).call('/desktop_shell/list_notices', INPUT);

    expect(result).toEqual({ outcome: CallOutcome.Refused, refusal: { status, body } });
  });

  it('says that no core answers when the main process has none', async () => {
    const { bridge } = bridgeAnswering({ outcome: 'core-unavailable' });

    const result = await bridgeLocalApi(bridge).call('/desktop_shell/list_notices', INPUT);

    expect(result).toEqual({ outcome: CallOutcome.CoreUnavailable });
  });

  it('says why the main process refused to send the call', async () => {
    const { bridge } = bridgeAnswering({ outcome: 'refused', reason: 'unknown-page' });

    const result = await bridgeLocalApi(bridge).call('/desktop_shell/list_notices', INPUT);

    expect(result).toEqual({ outcome: CallOutcome.NotSent, reason: 'unknown-page' });
  });
});

describe('bridgeLocalApi.onListChanged', () => {
  it('hands on each list that a core message names and drops every other message', () => {
    const { bridge, push } = bridgeAnswering({ outcome: 'core-unavailable' });
    const heard = vi.fn();
    bridgeLocalApi(bridge).onListChanged(heard);

    push('{"list": "notices"}');
    push('{"list": "recipes"}');
    push('not json');
    push('{"list": "background_tasks"}');

    expect(heard.mock.calls).toEqual([[ShellList.Notices], [ShellList.BackgroundTasks]]);
  });

  it('stops listening when the returned function runs', () => {
    const { bridge, listeners } = bridgeAnswering({ outcome: 'core-unavailable' });
    const stop = bridgeLocalApi(bridge).onListChanged(vi.fn());

    stop();

    expect(listeners.size).toBe(0);
  });
});
