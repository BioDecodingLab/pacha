import { render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { App } from './App.tsx';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('App', () => {
  it('draws the full sidebar in a window of 1600 px, with no screen yet', () => {
    vi.stubGlobal('innerWidth', 1600);

    render(<App />);

    // The full sidebar carries the 168 px lockup, and the rail the 44 px mark.
    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' });
    expect(within(navigation).getByRole('img', { name: 'PACHA' })).toHaveAttribute('width', '168');
    expect(screen.getByRole('main')).toBeEmptyDOMElement();
  });
});
