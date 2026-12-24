import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { REVIEW_PROPOSAL } from './follow-fixtures.ts';
import { REVIEW } from './review-texts.ts';
import { ReviewEntering } from './ReviewSentence.tsx';

describe('the words of one doubt', () => {
  it.each([
    [REVIEW.total(1), '1 duda entra'],
    [REVIEW.size('1'), '1 duda'],
    [REVIEW.title(1, 1), 'Propuesta: 1 lote de revisión, 1 duda'],
    [
      REVIEW.reminded(1),
      'PACHA te lo recordó: 1 campo dudoso espera fuera de un lote de revisión.',
    ],
  ])('words it in the singular: %s', (words, expected) => {
    expect(words).toBe(expected);
  });
});

describe('the counts of a review partition with no proposal (UC-06 E4)', () => {
  it('counts the doubts that enter, and cuts no batch', () => {
    render(
      <ReviewEntering
        state={{ kind: 'idle' }}
        size="90"
        badSize={false}
        figures={{
          batches: [],
          sequences_entering: 57,
          left_out: [
            { reason: 'OnCoordinatorsList', count: 2 },
            { reason: 'HeldByOpenBatch', count: 0 },
          ],
          model_unproven: false,
        }}
      />,
    );

    expect(screen.getByText('57 dudas entran')).toBeInTheDocument();
    expect(screen.getByText('59')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    // The coordinators' list reads once, under its own name, and a cause that keeps nothing out
    // stays off the panel.
    expect(screen.getByText('En «necesita otro experto o un especialista»')).toBeInTheDocument();
    expect(screen.queryByText('En la lista de la coordinación')).not.toBeInTheDocument();
    expect(screen.queryByText('Ya en un lote abierto')).not.toBeInTheDocument();
  });

  it('asks for the size to be corrected, and words no cut of the batches that linger', () => {
    render(
      <ReviewEntering
        state={{ kind: 'idle' }}
        size="0"
        badSize={true}
        figures={{ ...REVIEW_PROPOSAL, left_out: [] }}
      />,
    );

    expect(screen.getByText(/corrige el tamaño/)).toBeInTheDocument();
    expect(screen.queryByText(/de hasta/)).not.toBeInTheDocument();
  });
});
