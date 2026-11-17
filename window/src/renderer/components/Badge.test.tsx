import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { Badge, BadgeTone } from './Badge.tsx';
import { Glyph } from './icons.tsx';

describe('Badge', () => {
  it('says its meaning in text, whatever its tone', () => {
    for (const tone of Object.values(BadgeTone)) {
      const { unmount } = render(<Badge tone={tone}>Difícil</Badge>);

      expect(screen.getByText('Difícil').closest('.badge')).toHaveClass(`badge--${tone}`);
      unmount();
    }
  });

  it('hides its icon from a screen reader', () => {
    const { container } = render(
      <Badge tone={BadgeTone.Warning} icon={<Glyph name="paw" />}>
        Tu lote · fácil
      </Badge>,
    );

    expect(container.querySelector('.badge__icon')).toHaveAttribute('aria-hidden', 'true');
    expect(container).toHaveTextContent('Tu lote · fácil');
  });

  it('draws a dot before the text when asked, and no dot otherwise', () => {
    const { container, rerender } = render(
      <Badge tone={BadgeTone.Success} dot>
        Activo
      </Badge>,
    );

    expect(container.querySelector('.badge__dot')).toHaveAttribute('aria-hidden', 'true');

    rerender(<Badge tone={BadgeTone.Success}>Activo</Badge>);

    expect(container.querySelector('.badge__dot')).toBeNull();
  });
});
