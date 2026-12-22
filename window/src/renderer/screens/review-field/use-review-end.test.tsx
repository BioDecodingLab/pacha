import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { EXPERT, REVIEW_ASSIGNMENT, ReviewCore } from './fixtures.ts';
import { useEndAct, useEndFacts } from './use-review-end.ts';

const FACTS = { answered: 59, escalated: 3, code: 'MPC25-1003-5b02' } as const;

describe('useEndAct', () => {
  it('calls end_batch once when the end is asked twice before the core answers', async () => {
    const core = new ReviewCore();
    const onEnded = vi.fn();
    const wrapper = ({ children }: { readonly children: ReactNode }): ReactNode => (
      <LocalApiProvider api={core}>{children}</LocalApiProvider>
    );
    const { result } = renderHook(() => useEndAct(EXPERT, REVIEW_ASSIGNMENT, FACTS, onEnded), {
      wrapper,
    });

    act(() => {
      result.current.end();
      result.current.end();
    });

    await waitFor(() => {
      expect(onEnded).toHaveBeenCalledTimes(1);
    });
    expect(core.calls.filter((call) => call.path === '/annotation/end_batch')).toHaveLength(1);
  });
});

describe('useEndFacts', () => {
  it('shows the reading state at once when the question reads again, never the earlier counts', async () => {
    const core = new ReviewCore();
    const wrapper = ({ children }: { readonly children: ReactNode }): ReactNode => (
      <LocalApiProvider api={core}>{children}</LocalApiProvider>
    );
    const { result, rerender } = renderHook(
      ({ attempt }) => useEndFacts(EXPERT, REVIEW_ASSIGNMENT, attempt),
      { wrapper, initialProps: { attempt: 0 } },
    );
    await waitFor(() => {
      expect(result.current.kind).toBe('ready');
    });
    const release = core.hold('/annotation/get_review_progress');

    rerender({ attempt: 1 });

    expect(result.current.kind).toBe('loading');
    release();
    await waitFor(() => {
      expect(result.current.kind).toBe('ready');
    });
  });
});
