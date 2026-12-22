/**
 * Test of the read of the surveys that the form holds in its scope.
 */

import { renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import { LocalApiProvider } from '../../api/LocalApiContext.tsx';
import type { SurveyId } from './export-form.ts';
import { exportApi, IDS, MEMBER } from './fixtures.ts';
import { useSurveyFacts } from './use-export-reads.ts';

describe('useSurveyFacts', () => {
  it('reads again when one survey takes the place of another, though their number stays', async () => {
    const api = exportApi();
    const { result, rerender } = renderHook(
      (chosen: readonly SurveyId[]) => useSurveyFacts(MEMBER, chosen),
      {
        initialProps: [IDS.piloto],
        wrapper: ({ children }: { readonly children: ReactNode }) => (
          <LocalApiProvider api={api}>{children}</LocalApiProvider>
        ),
      },
    );
    await waitFor(() => {
      expect(result.current).toMatchObject({ value: [{ name: 'Piloto 2024' }] });
    });

    rerender([IDS.cobertura]);

    await waitFor(() => {
      expect(result.current).toMatchObject({ value: [{ name: 'Cobertura 2025' }] });
    });
  });
});
