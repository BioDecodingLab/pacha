import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { GLYPH_NAMES, Glyph } from './icons.tsx';

describe('Glyph', () => {
  it('draws every glyph as a decorative stroke in the colour of the text around it', () => {
    for (const name of GLYPH_NAMES) {
      const { container, unmount } = render(<Glyph name={name} />);

      const svg = container.querySelector('svg');
      expect(svg, name).toHaveAttribute('aria-hidden', 'true');
      expect(svg, name).toHaveAttribute('stroke', 'currentColor');
      expect(container.querySelector('path')?.getAttribute('d'), name).toMatch(/^M/u);
      unmount();
    }
  });

  it('lists its names in alphabetical order, with no name twice', () => {
    expect(GLYPH_NAMES).toEqual([...new Set(GLYPH_NAMES)].toSorted());
  });
});
