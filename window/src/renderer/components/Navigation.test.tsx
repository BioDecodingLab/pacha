import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { AvatarTone } from './Avatar.tsx';
import { Breadcrumbs } from './Breadcrumbs.tsx';
import { PersonCard } from './PersonCard.tsx';

describe('Breadcrumbs', () => {
  it('shows a single crumb as the current place, with no caret', () => {
    const { container } = render(<Breadcrumbs crumbs={[{ label: 'Inicio' }]} />);

    expect(screen.getByText('Inicio')).toHaveAttribute('aria-current', 'page');
    expect(container.querySelector('.crumbs__caret')).toBeNull();
  });

  it('puts one caret between two crumbs and keeps it out of the accessibility tree', () => {
    const { container } = render(
      <Breadcrumbs crumbs={[{ label: 'Coordinar' }, { label: 'Lotes' }]} />,
    );

    expect(container.querySelectorAll('.crumbs__caret svg[aria-hidden="true"]')).toHaveLength(1);
    expect(screen.getByRole('list')).toHaveTextContent('CoordinarLotes');
  });
});

describe('PersonCard', () => {
  it('shows the name and the roles once, with the avatar left out of the accessibility tree', () => {
    render(
      <PersonCard name="Nora Salcedo" roles="Coordinadora · experta" tone={AvatarTone.Amber} />,
    );

    expect(screen.getByText('Nora Salcedo')).toBeVisible();
    expect(screen.getByText('Coordinadora · experta')).toBeVisible();
    expect(screen.queryByRole('img')).toBeNull();
  });
});
