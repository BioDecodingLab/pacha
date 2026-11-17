import { render, screen } from '@testing-library/react';
import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { AVATAR_SIZES, Avatar, AvatarTone, initialsOf } from './Avatar.tsx';

describe('initialsOf', () => {
  it('takes the first letter of the first two words, in capitals', () => {
    expect(initialsOf('Marta Paredes')).toBe('MP');
    expect(initialsOf('laura arias vega')).toBe('LA');
    expect(initialsOf('Nora')).toBe('N');
  });

  it('skips punctuation and extra spaces', () => {
    expect(initialsOf('  «Elisa»   (Vega) ')).toBe('EV');
  });

  it('gives nothing for a name without letters', () => {
    expect(initialsOf('')).toBe('');
    expect(initialsOf(' 42 - 7 ')).toBe('');
  });

  it('gives at most two capital letters for any name', () => {
    fc.assert(
      fc.property(fc.string(), (name) => {
        const initials = initialsOf(name);

        expect(Array.from(initials).length).toBeLessThanOrEqual(2);
        expect(initials).toBe(initials.toLocaleUpperCase());
      }),
    );
  });
});

describe('Avatar', () => {
  it('is an image that carries the person’s name, with the initials hidden from a screen reader', () => {
    render(<Avatar name="Marta Paredes" tone={AvatarTone.Amber} />);

    const avatar = screen.getByRole('img', { name: 'Marta Paredes' });

    expect(avatar).toHaveTextContent('MP');
    expect(avatar.firstElementChild).toHaveAttribute('aria-hidden', 'true');
  });

  it('leaves the accessibility tree when the name is written beside it', () => {
    const { container } = render(
      <Avatar name="Marta Paredes" tone={AvatarTone.Violet} decorative />,
    );

    expect(screen.queryByRole('img')).toBeNull();
    expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true');
  });

  it('draws the size and the tone it is given, 34 px by default', () => {
    const { container } = render(
      <>
        <Avatar name="Elisa Vega" tone={AvatarTone.Leaf} />
        <Avatar name="Laura Arias" tone={AvatarTone.Blue} size={26} />
      </>,
    );

    expect(container.children[0]).toHaveClass('avatar--leaf', 'avatar--34');
    expect(container.children[1]).toHaveClass('avatar--blue', 'avatar--26');
  });

  it('keeps every size of the Figma in ascending order', () => {
    expect(AVATAR_SIZES).toEqual([...AVATAR_SIZES].toSorted((a, b) => a - b));
  });
});
