import { act, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import * as fc from 'fast-check';
import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  type DataColumn,
  DataTable,
  MAX_PAGE_BUTTONS,
  pageItems,
  Pagination,
  ToolsPlacement,
} from './DataTable.tsx';
import { EmptyState } from './EmptyState.tsx';
import { FilterMenu } from './FilterMenu.tsx';
import { TileTone } from './IconTile.tsx';
import { ProgressBar, ProgressTone, shareOf } from './ProgressBar.tsx';
import { StatCard } from './StatCard.tsx';

interface Row {
  readonly code: string;
  readonly period: string;
}

const COLUMNS: readonly DataColumn<Row>[] = [
  { key: 'code', header: 'Código', width: 300, render: (row) => row.code },
  { key: 'period', header: 'Periodo', width: 240, render: (row) => row.period },
];

const ROWS: readonly Row[] = [
  { code: 'L-1', period: '1–31 may 2025' },
  { code: 'L-2', period: '1–15 abr 2025' },
];

const startWidth = window.innerWidth;

function resizeTo(width: number): void {
  act(() => {
    window.innerWidth = width;
    window.dispatchEvent(new Event('resize'));
  });
}

afterEach(() => {
  resizeTo(startWidth);
});

describe('DataTable', () => {
  it('draws a named table whose first cell names each row from 1024 px', () => {
    resizeTo(1024);
    render(<DataTable title="Lotes" columns={COLUMNS} rows={ROWS} rowKey={(row) => row.code} />);

    const table = screen.getByRole('table', { name: 'Lotes' });
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['Código', 'Periodo']);
    expect(
      within(table)
        .getAllByRole('rowheader')
        .map((cell) => cell.textContent),
    ).toEqual(['L-1', 'L-2']);
  });

  it('draws each row as a card with the columns’ names below 1024 px (D-403)', () => {
    resizeTo(1023);
    render(<DataTable title="Lotes" columns={COLUMNS} rows={ROWS} rowKey={(row) => row.code} />);

    expect(screen.queryByRole('table')).toBeNull();
    const cards = within(screen.getByRole('list', { name: 'Lotes' })).getAllByRole('listitem');
    expect(cards).toHaveLength(2);
    expect(screen.getAllByRole('term').map((name) => name.textContent)).toEqual([
      'Periodo',
      'Periodo',
    ]);
    expect(screen.getAllByRole('definition').map((value) => value.textContent)).toEqual([
      '1–31 may 2025',
      '1–15 abr 2025',
    ]);
  });

  it('switches between the table and the cards when the window crosses 1024 px', () => {
    resizeTo(1440);
    render(<DataTable title="Lotes" columns={COLUMNS} rows={ROWS} rowKey={(row) => row.code} />);
    expect(screen.getByRole('table')).toBeInTheDocument();

    resizeTo(800);

    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.getByRole('list', { name: 'Lotes' })).toBeInTheDocument();
  });

  it('shows its empty state, its bar and its foot when no row is left', () => {
    render(
      <DataTable
        title="Lotes"
        description="Filas de 48 px o más"
        tools={<button type="button">Filtrar</button>}
        columns={COLUMNS}
        rows={[]}
        rowKey={(row) => row.code}
        empty={<p>Ningún lote coincide</p>}
        footer={<p>0 de 0</p>}
      />,
    );

    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.getByText('Ningún lote coincide')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Lotes' })).toBeInTheDocument();
    expect(screen.getByText('Filas de 48 px o más')).toBeInTheDocument();
    expect(screen.getByText('0 de 0')).toBeInTheDocument();
  });

  it('stacks its eyebrow, its titled heading and its tools as the stacked frames draw them', () => {
    const { container } = render(
      <DataTable
        title="Todas las campañas"
        eyebrow="3 campañas"
        icon={<svg data-testid="glyph" />}
        tools={<button type="button">Nueva campaña</button>}
        toolsPlacement={ToolsPlacement.Below}
        columns={COLUMNS}
        rows={ROWS}
        rowKey={(row) => row.code}
      />,
    );

    expect(screen.getByText('3 campañas')).toHaveClass('data-table__eyebrow');
    const heading = screen.getByRole('heading', { name: 'Todas las campañas' });
    expect(within(heading).getByTestId('glyph').parentElement).toHaveAttribute(
      'aria-hidden',
      'true',
    );
    expect(container.querySelector('.data-table__bar')).toHaveClass('data-table__bar--stacked');
  });

  it('keeps the tools at the end of the bar unless the table stacks them', () => {
    const { container } = render(
      <DataTable title="Lotes" columns={COLUMNS} rows={ROWS} rowKey={(row) => row.code} />,
    );

    expect(container.querySelector('.data-table__bar')).not.toHaveClass('data-table__bar--stacked');
    expect(container.querySelector('.data-table__eyebrow')).toBeNull();
  });

  it('lets a screen reader alone read a hidden header, in the table and on the cards', () => {
    const columns: readonly DataColumn<Row>[] = [
      ...COLUMNS,
      { key: 'act', header: 'Quitar', width: 120, render: () => 'x', headerHidden: true },
    ];
    resizeTo(1440);
    render(<DataTable title="Lotes" columns={columns} rows={ROWS} rowKey={(row) => row.code} />);
    const header = screen.getByRole('columnheader', { name: 'Quitar' });
    expect(within(header).getByText('Quitar')).toHaveClass('visually-hidden');

    resizeTo(800);

    const hidden = screen.getAllByRole('term').filter((name) => name.textContent === 'Quitar');
    expect(hidden).toHaveLength(2);
    for (const term of hidden) {
      expect(term).toHaveClass('visually-hidden');
    }
  });
});

describe('pageItems', () => {
  it('lists every page when seven or fewer exist', () => {
    expect(pageItems(2, 3)).toEqual([1, 2, 3]);
    expect(pageItems(1, 7)).toEqual([1, 2, 3, 4, 5, 6, 7]);
  });

  it('keeps the first, the last and the current pages, with gaps, near each end and between', () => {
    expect(pageItems(1, 10)).toEqual([1, 2, 3, 4, 5, 'gap', 10]);
    expect(pageItems(6, 12)).toEqual([1, 'gap', 5, 6, 7, 'gap', 12]);
    expect(pageItems(10, 10)).toEqual([1, 'gap', 6, 7, 8, 9, 10]);
  });

  it('always holds the current page, the ends and ordered pages, in at most seven items', () => {
    fc.assert(
      fc.property(
        fc
          .integer({ min: 1, max: 500 })
          .chain((count) => fc.tuple(fc.integer({ min: 1, max: count }), fc.constant(count))),
        ([page, count]) => {
          const items = pageItems(page, count);
          const pages = items.filter((item): item is number => item !== 'gap');

          expect(items.length).toBeLessThanOrEqual(MAX_PAGE_BUTTONS);
          expect(pages).toContain(page);
          expect(pages[0]).toBe(1);
          expect(pages.at(-1)).toBe(count);
          pages.slice(1).forEach((value, index) => {
            const before = pages[index] ?? 0;
            // A gap stands where pages are skipped, and only there.
            const gapBetween = items[items.indexOf(value) - 1] === 'gap';
            expect(value).toBeGreaterThan(before);
            expect(gapBetween).toBe(value - before > 1);
          });
        },
      ),
    );
  });
});

describe('Pagination', () => {
  it('marks the current page and moves to the page the person asks for', async () => {
    const onPageChange = vi.fn();
    render(<Pagination page={2} pageCount={3} onPageChange={onPageChange} />);
    const pages = within(screen.getByRole('navigation', { name: 'Páginas' }));

    await userEvent.click(pages.getByRole('button', { name: 'Página anterior' }));
    await userEvent.click(pages.getByRole('button', { name: 'Página siguiente' }));
    await userEvent.click(pages.getByRole('button', { name: 'Página 3' }));

    expect(pages.getByRole('button', { name: 'Página 2' })).toHaveAttribute('aria-current', 'page');
    expect(onPageChange.mock.calls).toEqual([[1], [3], [3]]);
  });

  it('turns off the steps that lead outside the pages', () => {
    render(<Pagination page={1} pageCount={1} onPageChange={vi.fn()} />);

    expect(screen.getByRole('button', { name: 'Página anterior' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Página siguiente' })).toBeDisabled();
  });
});

describe('FilterMenu', () => {
  it('ticks values in the order of the options and counts them on its button', async () => {
    const onSelectedChange = vi.fn();
    render(
      <FilterMenu
        label="Estado"
        options={[
          { value: 'en-curso', label: 'En curso' },
          { value: 'completo', label: 'Completo' },
        ]}
        selected={['completo']}
        onSelectedChange={onSelectedChange}
      />,
    );
    const trigger = screen.getByRole('button', { name: 'Estado · 1' });
    // Only a button whose label names its value takes the dark fill of a set filter.
    expect(trigger).not.toHaveAttribute('data-set');

    fireEvent.keyDown(trigger, { key: 'Enter' });
    await userEvent.click(await screen.findByRole('menuitemcheckbox', { name: 'En curso' }));
    await userEvent.click(screen.getByRole('menuitemcheckbox', { name: 'Completo' }));

    expect(onSelectedChange.mock.calls).toEqual([[['en-curso', 'completo']], [[]]]);
    // A tick keeps the menu open, so the person can tick several values.
    expect(screen.getByRole('menu')).toBeInTheDocument();
  });
});

describe('ProgressBar', () => {
  it('tells a screen reader its label and the share done as a percentage', () => {
    render(<ProgressBar label="Avance del lote" done={55} total={100} tone={ProgressTone.Error} />);

    const bar = screen.getByRole('progressbar', { name: 'Avance del lote' });
    expect(bar).toHaveAttribute('aria-valuenow', '55');
    expect(bar).toHaveAttribute('aria-valuetext', '55 %');
  });

  it('reads 99 % while a sliver of the whole is left', () => {
    render(<ProgressBar label="Espacio usado" done={254.9} total={256} />);

    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '99');
  });

  it('keeps the share between 0 and 1 for any count and whole', () => {
    fc.assert(
      fc.property(fc.double({ noNaN: true }), fc.double({ noNaN: true }), (done, total) => {
        const share = shareOf(done, total);

        expect(share).toBeGreaterThanOrEqual(0);
        expect(share).toBeLessThanOrEqual(1);
      }),
    );
    expect(shareOf(3, 4)).toBe(0.75);
    expect(shareOf(5, 0)).toBe(0);
    expect(shareOf(120, 100)).toBe(1);
    // The property draws this pair in about one run of 1,700, so the check states it every run.
    expect(shareOf(Number.POSITIVE_INFINITY, Number.POSITIVE_INFINITY)).toBe(1);
  });
});

describe('StatCard and EmptyState', () => {
  it('names the card by its label and shows its figure and note', () => {
    render(
      <StatCard label="Dudas" icon={<span />} tone={TileTone.Warning} value="62" note="4 días" />,
    );

    const card = screen.getByRole('region', { name: 'Dudas' });
    expect(card).toHaveTextContent('624 días');
  });

  it('gives the empty state’s title the heading level of the screen', () => {
    render(
      <EmptyState icon={<span />} title="Sin lotes" headingLevel={4}>
        Vuelve más tarde.
      </EmptyState>,
    );

    expect(screen.getByRole('heading', { level: 4, name: 'Sin lotes' })).toBeInTheDocument();
  });

  it('draws the picture of a frame in place of the green circle, and hides it from a reader', () => {
    const { container } = render(
      <EmptyState illustration={<span>imagen</span>} title="Sin modelos" headingLevel={2}>
        Importa uno.
      </EmptyState>,
    );

    expect(container.querySelector('.empty-state__icon')).toBeNull();
    expect(container.querySelector('.empty-state__illustration')).toHaveAttribute(
      'aria-hidden',
      'true',
    );
    expect(screen.getByText('imagen')).toBeInTheDocument();
  });
});
