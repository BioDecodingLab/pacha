import { render, screen, within } from '@testing-library/react';
import { userEvent } from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { AppShell, CONTENT_ID } from './AppShell.tsx';
import { WindowLayout } from './layout.ts';
import { type NavigationGroup, screenId } from './navigation.ts';

const groups: readonly NavigationGroup[] = [
  {
    label: 'Mi trabajo',
    entries: [
      { id: screenId('inicio'), label: 'Inicio', icon: <svg /> },
      { id: screenId('anotar'), label: 'Anotar', icon: <svg /> },
    ],
  },
];

function shell(layout: WindowLayout, onNavigate = vi.fn()): ReactNode {
  return (
    <AppShell
      layout={layout}
      groups={groups}
      activeId={screenId('inicio')}
      onNavigate={onNavigate}
      sidebarFooter={() => <p>Tarjeta de la persona</p>}
    >
      <h1>Pantalla de prueba</h1>
    </AppShell>
  );
}

function renderShell(layout: WindowLayout, onNavigate = vi.fn()): ReturnType<typeof vi.fn> {
  render(shell(layout, onNavigate));
  return onNavigate;
}

describe('AppShell in the wide layout', () => {
  it('shows the full sidebar with the group label, the labels and the footer', () => {
    renderShell(WindowLayout.Wide);

    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' });
    const list = within(navigation).getByRole('list', { name: 'Mi trabajo' });
    expect(
      within(list)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual(['Inicio', 'Anotar']);
    expect(within(navigation).getByText('Tarjeta de la persona')).toBeVisible();
  });

  it('marks the open screen as the current page and no other entry', () => {
    renderShell(WindowLayout.Wide);

    expect(screen.getByRole('button', { name: 'Inicio' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('button', { name: 'Anotar' })).not.toHaveAttribute('aria-current');
  });

  it('opens the screen of the entry that the person picks', async () => {
    const onNavigate = renderShell(WindowLayout.Wide);

    await userEvent.click(screen.getByRole('button', { name: 'Anotar' }));

    expect(onNavigate).toHaveBeenCalledExactlyOnceWith('anotar');
  });

  it('draws no top bar when the screen gives none', () => {
    renderShell(WindowLayout.Wide);

    expect(screen.queryByRole('banner')).toBeNull();
  });

  it('draws the top bar that the screen gives', () => {
    render(
      <AppShell
        layout={WindowLayout.Wide}
        groups={groups}
        onNavigate={vi.fn()}
        topBar={<p>Migas</p>}
      />,
    );

    expect(within(screen.getByRole('banner')).getByText('Migas')).toBeVisible();
  });
});

describe('AppShell in the medium layout', () => {
  it('names each rail button by its label and keeps the group label for screen readers', () => {
    renderShell(WindowLayout.Medium);

    const list = screen.getByRole('list', { name: 'Mi trabajo' });
    expect(within(list).getByRole('button', { name: 'Inicio' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    expect(within(list).getByRole('button', { name: 'Anotar' })).toBeVisible();
    expect(screen.getByText('Mi trabajo')).toHaveClass('visually-hidden');
  });

  it('keeps the footer of the full sidebar out of the rail, which has no room for it', () => {
    renderShell(WindowLayout.Medium);

    expect(screen.queryByText('Tarjeta de la persona')).toBeNull();
  });
});

describe('AppShell in the narrow layout', () => {
  it('hides the sidebar behind the menu button', () => {
    renderShell(WindowLayout.Narrow);

    expect(screen.queryByRole('navigation')).toBeNull();
    expect(screen.getByRole('button', { name: 'Abrir el menú' })).toHaveAttribute(
      'aria-expanded',
      'false',
    );
  });

  it('opens the menu, opens the picked screen and closes the menu', async () => {
    const onNavigate = renderShell(WindowLayout.Narrow);

    await userEvent.click(screen.getByRole('button', { name: 'Abrir el menú' }));
    const menu = screen.getByRole('dialog', { name: 'Menú' });
    await userEvent.click(within(menu).getByRole('button', { name: 'Anotar' }));

    expect(onNavigate).toHaveBeenCalledExactlyOnceWith('anotar');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('closes the menu with Escape and returns the focus to the menu button', async () => {
    renderShell(WindowLayout.Narrow);
    const menuButton = screen.getByRole('button', { name: 'Abrir el menú' });

    await userEvent.click(menuButton);
    await userEvent.keyboard('{Escape}');

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(menuButton).toHaveFocus();
  });

  it('keeps the menu closed after the window widens to the medium layout and narrows again', async () => {
    const { rerender } = render(shell(WindowLayout.Narrow));
    await userEvent.click(screen.getByRole('button', { name: 'Abrir el menú' }));
    expect(screen.getByRole('dialog', { name: 'Menú' })).toBeVisible();

    rerender(shell(WindowLayout.Medium));
    rerender(shell(WindowLayout.Narrow));

    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('button', { name: 'Abrir el menú' })).toHaveAttribute(
      'aria-expanded',
      'false',
    );
  });

  it('closes the menu with its close button', async () => {
    renderShell(WindowLayout.Narrow);

    await userEvent.click(screen.getByRole('button', { name: 'Abrir el menú' }));
    await userEvent.click(screen.getByRole('button', { name: 'Cerrar el menú' }));

    expect(screen.queryByRole('dialog')).toBeNull();
  });
});

describe('AppShell in every layout', () => {
  it.each(Object.values(WindowLayout))(
    'offers the skip link to the content first, in the %s layout',
    async (layout) => {
      renderShell(layout);

      await userEvent.tab();

      const skipLink = screen.getByRole('link', { name: 'Saltar al contenido' });
      expect(skipLink).toHaveFocus();
      expect(skipLink).toHaveAttribute('href', `#${CONTENT_ID}`);
      expect(screen.getByRole('main')).toHaveAttribute('id', CONTENT_ID);
      expect(within(screen.getByRole('main')).getByRole('heading', { level: 1 })).toBeVisible();
    },
  );

  it('moves the focus to the content and keeps the address of the open screen', async () => {
    window.location.hash = '#/tarjetas';
    try {
      renderShell(WindowLayout.Wide);
      await userEvent.tab();

      await userEvent.keyboard('{Enter}');

      expect(screen.getByRole('main')).toHaveFocus();
      expect(window.location.hash).toBe('#/tarjetas');
    } finally {
      window.location.hash = '';
    }
  });
});
