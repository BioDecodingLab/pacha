import { render, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it } from 'vitest';

import { CurrentPersonProvider, personId, useCurrentPerson } from './current-person.tsx';

function Reader(): ReactNode {
  return <p>{useCurrentPerson() ?? 'nadie'}</p>;
}

describe('current person', () => {
  it('accepts a canonical lower-case UUID and refuses any other text', () => {
    expect(personId('0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90')).toBe(
      '0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90',
    );
    expect(() => personId('0B7F2A54-3C1E-4D8A-9F6B-2E5D8C1A7B90')).toThrow(
      /canonical lower-case UUID/u,
    );
    expect(() => personId('nora')).toThrow(/no person's identifier/u);
  });

  it('gives the person of the nearest provider, and none outside a provider', () => {
    render(
      <>
        <CurrentPersonProvider person={personId('0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90')}>
          <Reader />
        </CurrentPersonProvider>
        <Reader />
      </>,
    );

    expect(screen.getByText('0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90')).toBeVisible();
    expect(screen.getByText('nadie')).toBeVisible();
  });
});
