import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import { EXPERT, fieldOf, MAIN, ReviewCore, VALUES } from './fixtures.ts';
import { useReviewAnswer } from './use-review-answer.ts';

describe('useReviewAnswer', () => {
  it('saves once when the save is asked twice before the core answers', async () => {
    const core = new ReviewCore();
    const wrapper = ({ children }: { readonly children: ReactNode }): ReactNode => (
      <LocalApiProvider api={core}>{children}</LocalApiProvider>
    );
    const { result } = renderHook(
      () =>
        useReviewAnswer({
          member: EXPERT,
          field: fieldOf(MAIN).field,
          observationField: fieldOf(MAIN).observation_field,
          fieldName: 'Especie',
          trackCount: 1,
          initial: undefined,
          remembered: undefined,
          tracks: [],
        }),
      { wrapper },
    );
    act(() => {
      result.current.choose({ kind: 'value', value: VALUES.margay });
    });

    act(() => {
      result.current.submit();
      result.current.submit();
    });

    await waitFor(() => {
      expect(result.current.reveal).toBeDefined();
    });
    expect(core.received).toHaveLength(1);
  });
});
