import { fireEvent, render, screen, within } from '@testing-library/react';
import { userEvent } from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { WindowLayout } from './layout.ts';
import { TopBar } from './TopBar.tsx';

const trail = [
  { label: 'Anotar', onOpen: vi.fn() },
  { label: 'Lote RIV03-0516' },
  { label: 'Secuencia 14 de 120' },
];

describe('TopBar from 1024 px', () => {
  it('shows the breadcrumbs, with the last one as the current place', () => {
    render(<TopBar layout={WindowLayout.Wide} trail={trail} />);

    const crumbs = screen.getByRole('navigation', { name: 'Migas de pan' });
    expect(
      within(crumbs)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['Anotar', 'Lote RIV03-0516', 'Secuencia 14 de 120']);
    expect(within(crumbs).getByText('Secuencia 14 de 120')).toHaveAttribute('aria-current', 'page');
  });

  it('climbs a level when the person presses a crumb that leads to it', async () => {
    const climb = vi.fn();
    render(
      <TopBar
        layout={WindowLayout.Medium}
        trail={[{ label: 'Anotar', onOpen: climb }, { label: 'Lote RIV03-0516' }]}
      />,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Anotar' }));

    expect(climb).toHaveBeenCalledOnce();
    // A level without a screen of its own, such as the batch above, is text, not a control.
    expect(screen.queryByRole('button', { name: 'Lote RIV03-0516' })).toBeNull();
  });

  it('shows the search box with its shortcut, and no search without a handler', () => {
    const { rerender } = render(<TopBar layout={WindowLayout.Wide} trail={trail} />);
    expect(screen.queryByRole('button', { name: 'Buscar en PACHA' })).toBeNull();

    rerender(<TopBar layout={WindowLayout.Wide} trail={trail} onSearch={vi.fn()} />);

    const search = screen.getByRole('button', { name: 'Buscar en PACHA' });
    expect(search).toHaveAttribute('aria-keyshortcuts', 'Control+K');
    expect(search).toHaveTextContent('Ctrl K');
  });

  // Shift and Caps Lock make the browser report the key as «K», so the shortcut must still match.
  it.each([
    ['{Control>}k{/Control}', 1],
    ['{Control>}{Shift>}K{/Shift}{/Control}', 1],
    ['{Meta>}k{/Meta}', 1],
    ['{Control>}{Alt>}k{/Alt}{/Control}', 0],
    ['k', 0],
  ])('opens the search with %s %i times', async (keys, times) => {
    const onSearch = vi.fn();
    render(<TopBar layout={WindowLayout.Wide} trail={trail} onSearch={onSearch} />);

    await userEvent.keyboard(keys);

    expect(onSearch).toHaveBeenCalledTimes(times);
  });

  it('cancels the default action of Ctrl K in a field, and not of a plain k', () => {
    render(
      <>
        <input aria-label="Nombre del lote" />
        <TopBar layout={WindowLayout.Wide} trail={trail} onSearch={vi.fn()} />
      </>,
    );
    const field = screen.getByRole('textbox', { name: 'Nombre del lote' });

    // fireEvent answers false when a listener cancelled the event. user-event cannot show the
    // cancelled action, since it types no character while Control is down.
    const ctrlKActs = fireEvent.keyDown(field, { key: 'k', ctrlKey: true });
    const kActs = fireEvent.keyDown(field, { key: 'k' });

    expect(ctrlKActs).toBe(false);
    expect(kActs).toBe(true);
  });

  it('leaves Ctrl K to the field once the search goes away', () => {
    const { rerender } = render(
      <>
        <input aria-label="Nombre del lote" />
        <TopBar layout={WindowLayout.Wide} trail={trail} onSearch={vi.fn()} />
      </>,
    );
    const field = screen.getByRole('textbox', { name: 'Nombre del lote' });
    const ctrlKActsWithSearch = fireEvent.keyDown(field, { key: 'k', ctrlKey: true });

    rerender(
      <>
        <input aria-label="Nombre del lote" />
        <TopBar layout={WindowLayout.Wide} trail={trail} />
      </>,
    );
    // A bar without a search calls nothing on Ctrl K either way, so only the event's own answer
    // shows whether the listener still cancels the field's action.
    const ctrlKActsWithoutSearch = fireEvent.keyDown(field, { key: 'k', ctrlKey: true });

    expect(ctrlKActsWithSearch).toBe(false);
    expect(ctrlKActsWithoutSearch).toBe(true);
  });

  it('places the screen’s tools after the search', () => {
    render(
      <TopBar
        layout={WindowLayout.Wide}
        trail={trail}
        onSearch={vi.fn()}
        tools={<button type="button">Avisos</button>}
      />,
    );

    expect(screen.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Anotar',
      'Buscar en PACHACtrl K',
      'Avisos',
    ]);
  });

  it('places the controls that the screen hands up after the window’s own tools', () => {
    render(
      <TopBar
        layout={WindowLayout.Wide}
        trail={trail}
        tools={<button type="button">Avisos</button>}
        screenTools={<button type="button">Atajos</button>}
      />,
    );

    expect(screen.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Anotar',
      'Avisos',
      'Atajos',
    ]);
  });

  it('leaves the search box out beside a screen’s own controls, where Ctrl K still searches', () => {
    const onSearch = vi.fn();
    render(
      <TopBar
        layout={WindowLayout.Wide}
        trail={trail}
        onSearch={onSearch}
        screenTools={<button type="button">Atajos</button>}
      />,
    );

    expect(screen.queryByRole('button', { name: /Buscar en PACHA/u })).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    expect(onSearch).toHaveBeenCalledOnce();
  });

  it('draws the screen’s status right after the crumbs and before the search', () => {
    render(
      <TopBar
        layout={WindowLayout.Medium}
        trail={trail}
        status={<span>106 por responder</span>}
        onSearch={vi.fn()}
      />,
    );

    const status = screen.getByText('106 por responder');
    const crumbs = screen.getByRole('navigation', { name: 'Migas de pan' });
    const search = screen.getByRole('button', { name: /Buscar en PACHA/ });
    expect(crumbs.compareDocumentPosition(status) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(status.compareDocumentPosition(search) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe('TopBar below 1024 px', () => {
  it('names the screen with its detail, and keeps the magnifying glass alone', async () => {
    const onSearch = vi.fn();
    render(
      <TopBar
        layout={WindowLayout.Narrow}
        trail={[{ label: 'Coordinar' }, { label: 'Lotes' }]}
        detail="7 lotes"
        onSearch={onSearch}
      />,
    );

    expect(screen.queryByRole('navigation', { name: 'Migas de pan' })).toBeNull();
    expect(screen.getByText('Lotes')).toHaveClass('top-bar__name');
    expect(screen.getByText('7 lotes')).toHaveClass('top-bar__detail');
    const search = screen.getByRole('button', { name: 'Buscar en PACHA' });
    expect(search).toHaveTextContent('');
    await userEvent.click(search);
    expect(onSearch).toHaveBeenCalledOnce();
  });
});
