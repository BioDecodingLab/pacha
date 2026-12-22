import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import {
  type OperationInput,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { EXPERT, ReviewCore } from './fixtures.ts';
import { useReviewFlow } from './use-review-flow.ts';

// A core whose answers to get_next_doubtful_field wait for the test to open them one by one, in
// the order that the test chooses, as a slow network answers requests out of order.
class OrderedCore extends ReviewCore {
  readonly gates: (() => void)[] = [];

  override async call<P extends OperationPath>(
    path: P,
    input: OperationInput<P>,
  ): Promise<OperationResult<P>> {
    const result = await super.call(path, input);
    if (path === '/annotation/get_next_doubtful_field') {
      await new Promise<void>((open) => {
        this.gates.push(open);
      });
    }
    return result;
  }
}

describe('useReviewFlow', () => {
  it('keeps the field of the latest request when an older answer arrives after it', async () => {
    const core = new OrderedCore();
    const wrapper = ({ children }: { readonly children: ReactNode }): ReactNode => (
      <LocalApiProvider api={core}>{children}</LocalApiProvider>
    );
    const { result } = renderHook(() => useReviewFlow(EXPERT, undefined), { wrapper });
    await waitFor(() => {
      expect(core.gates).toHaveLength(1);
    });
    // She asks again before the first answer came back.
    act(() => {
      result.current.next();
    });
    await waitFor(() => {
      expect(core.gates).toHaveLength(2);
    });

    // The newer request answers first, and the older one answers after it.
    act(() => {
      core.gates[1]?.();
    });
    await waitFor(() => {
      expect(result.current.stage.kind).toBe('field');
    });
    await act(async () => {
      core.gates[0]?.();
      await Promise.resolve();
    });

    expect(result.current.stage.kind).toBe('field');
  });
});
