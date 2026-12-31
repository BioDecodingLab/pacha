/**
 * The warning of the opening in each language of the page, which proves that a component shows
 * its texts through the pair of its text file (UC-50 V3.1, D-466).
 */

import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { OpeningChecks } from './opening-checks.ts';

// The core refused to recover the work, and nobody has closed the warning yet.
const REFUSED: OpeningChecks = {
  disk: undefined,
  opening: { kind: 'done', recovered: false },
  closed: new Set(),
  close: vi.fn(),
};

afterEach(() => {
  cleanup();
  window.history.replaceState(null, '', '/');
});

describe('OpeningNotice', () => {
  it.each([
    ['', /no pudo recuperar el trabajo/, 'Entendido'],
    ['?language=en', /could not recover the work/, 'Got it'],
  ])('warns on the page «%s» in its language', async (search, warning, button) => {
    window.history.replaceState(null, '', `/${search}`);
    // The texts take their language when the component loads, as they do when a page opens.
    vi.resetModules();
    const { OpeningNotice } = await import('./OpeningNotice.tsx');

    render(<OpeningNotice {...REFUSED} />);

    expect(screen.getByRole('alert')).toHaveTextContent(warning);
    expect(screen.getByRole('button', { name: button })).toBeVisible();
  });
});
