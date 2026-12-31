import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Tooltip } from 'radix-ui';
import { describe, expect, it, vi } from 'vitest';

import { AvatarTone } from './Avatar.tsx';
import { Breadcrumbs } from './Breadcrumbs.tsx';
import { PersonCard, PersonRailButton } from './PersonCard.tsx';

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
      <PersonCard
        name="Nora Salcedo"
        roles="Coordinadora · experta"
        tone={AvatarTone.Amber}
        pageName="Tu registro"
        onOpen={vi.fn()}
      />,
    );

    expect(screen.getByText('Nora Salcedo')).toBeVisible();
    expect(screen.getByText('Coordinadora · experta')).toBeVisible();
    expect(screen.queryByRole('img')).toBeNull();
    // The button's name keeps the words on screen and ends with the page that a press opens.
    expect(
      screen.getByRole('button', { name: 'Nora Salcedo Coordinadora · experta Tu registro' }),
    ).toBeVisible();
  });
});

describe('PersonRailButton', () => {
  // The icon rail shows her initials alone, so the button's name and its tooltip say what a
  // press opens (D-1106).
  it('is named after the page and the person, and shows the page in its tooltip', async () => {
    const user = userEvent.setup();
    render(
      <Tooltip.Provider>
        <PersonRailButton
          name="Nora Salcedo"
          roles="Coordinadora · experta"
          tone={AvatarTone.Amber}
          pageName="Tu registro"
          onOpen={vi.fn()}
        />
      </Tooltip.Provider>,
    );

    await user.tab();

    expect(screen.getByRole('button', { name: 'Tu registro: Nora Salcedo' })).toHaveFocus();
    expect(await screen.findByRole('tooltip')).toHaveTextContent(/^Tu registro$/u);
  });
});
