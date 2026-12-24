import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, fn, userEvent, waitFor, within } from 'storybook/test';

import '../../../.storybook/galleries.css';
import { Stage } from '../../../.storybook/stage.tsx';
import { Avatar, AvatarTone } from './Avatar.tsx';
import { Badge, BadgeTone } from './Badge.tsx';
import { Button, ButtonVariant } from './Button.tsx';
import { type DataColumn, DataTable, Pagination } from './DataTable.tsx';
import { EmptyState } from './EmptyState.tsx';
import { FilterMenu } from './FilterMenu.tsx';
import { Glyph } from './icons.tsx';
import { TileTone } from './IconTile.tsx';
import { ProgressBar, ProgressTone } from './ProgressBar.tsx';
import { StatCard } from './StatCard.tsx';
import { SearchField } from './TextField.tsx';

type BatchState = 'en-curso' | 'completo';

interface Batch {
  readonly code: string;
  readonly kind: string;
  readonly period: string;
  readonly state: BatchState;
  readonly answered: number;
  readonly people: readonly (readonly [name: string, tone: AvatarTone])[];
}

// The batches of the Figma's «Tabla», then five more for the pages; the people are invented
// (D-1082).
const BATCHES: readonly Batch[] = [
  {
    code: 'RIV25-1002-7f3a',
    kind: 'Con cajas',
    period: '1–31 may 2025',
    state: 'en-curso',
    answered: 55,
    people: [
      ['Marta Pons', AvatarTone.Amber],
      ['Leo', AvatarTone.Violet],
    ],
  },
  {
    code: 'RIV25-0915-77e0',
    kind: 'Completo',
    period: '1–15 abr 2025',
    state: 'completo',
    answered: 100,
    people: [['Abril', AvatarTone.Blue]],
  },
  ...['3c1d', '91b2', 'a07e', '5f48', 'e2c9'].map((suffix, index): Batch => ({
    code: `RIV25-08${String(index + 10)}-${suffix}`,
    kind: 'Sin cajas',
    period: `${String(index + 1)}–${String(index + 10)} mar 2025`,
    state: index % 2 === 0 ? 'en-curso' : 'completo',
    answered: index % 2 === 0 ? 20 + index * 10 : 100,
    people: [['Pía', AvatarTone.Leaf]],
  })),
];

const STATES = [
  { value: 'en-curso', label: 'En curso' },
  { value: 'completo', label: 'Completo' },
] as const;

const COLUMNS: readonly DataColumn<Batch>[] = [
  {
    key: 'code',
    header: 'Código',
    width: 300,
    render: (batch) => (
      <>
        <span className="data-cell__main">{batch.code}</span>
        <span className="data-cell__sub">{batch.kind}</span>
      </>
    ),
  },
  { key: 'period', header: 'Periodo', width: 240, render: (batch) => batch.period },
  {
    key: 'state',
    header: 'Estado',
    width: 220,
    render: (batch) =>
      batch.state === 'completo' ? (
        <Badge tone={BadgeTone.Success} icon={<Glyph name="check" />}>
          Completo
        </Badge>
      ) : (
        <Badge tone={BadgeTone.Warning} dot>
          En curso
        </Badge>
      ),
  },
  {
    key: 'progress',
    header: 'Avance',
    width: 300,
    render: (batch) => (
      <div className="data-cell__bar">
        <ProgressBar label={`Avance de ${batch.code}`} done={batch.answered} total={100} />
      </div>
    ),
  },
  {
    key: 'people',
    header: 'Personas',
    width: 180,
    render: (batch) => (
      <div className="data-cell__people">
        {batch.people.map(([name, tone]) => (
          <Avatar key={name} name={name} tone={tone} size={26} />
        ))}
      </div>
    ),
  },
];

const PAGE_SIZE = 2;

// A table with its search, its filter and its pages, which keeps its own state as a screen does.
function BatchTable({ initialPage = 1 }: { readonly initialPage?: number }): ReactNode {
  const [page, setPage] = useState(initialPage);
  const [query, setQuery] = useState('');
  const [states, setStates] = useState<readonly BatchState[]>([]);
  const kept = BATCHES.filter(
    (batch) =>
      batch.code.toLowerCase().includes(query.trim().toLowerCase()) &&
      (states.length === 0 || states.includes(batch.state)),
  );
  const pageCount = Math.max(1, Math.ceil(kept.length / PAGE_SIZE));
  const shownPage = Math.min(page, pageCount);
  const first = (shownPage - 1) * PAGE_SIZE;
  const rows = kept.slice(first, first + PAGE_SIZE);
  return (
    <DataTable
      title="Lotes"
      description="Barra con búsqueda y filtros; filas de 48 px o más"
      tools={
        <>
          <SearchField
            label="Buscar lote"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setPage(1);
            }}
          />
          <FilterMenu
            label="Estado"
            options={STATES}
            selected={states}
            onSelectedChange={(chosen) => {
              setStates(chosen);
              setPage(1);
            }}
          />
        </>
      }
      columns={COLUMNS}
      rows={rows}
      rowKey={(batch) => batch.code}
      empty={
        <EmptyState icon={<Glyph name="search" />} title="Ningún lote coincide" headingLevel={4}>
          Cambia la búsqueda o quita un filtro.
        </EmptyState>
      }
      footer={
        <>
          <p className="data-table__count">
            {kept.length === 0
              ? '0 de 0'
              : `${String(first + 1)}–${String(first + rows.length)} de ${String(kept.length)}`}
          </p>
          <Pagination page={shownPage} pageCount={pageCount} onPageChange={setPage} />
        </>
      }
    />
  );
}

// The badges, figures, table and empty state of the Figma frame «Datos» [73:218]. The badges
// and avatars have their own galleries, so the figures show the people as the Figma does.
function Gallery(): ReactNode {
  return (
    <div className="stage__stack">
      <h2 className="data-gallery__heading">Cifras, avance y personas</h2>
      <div className="data-gallery__figures">
        <StatCard
          label="Lotes activos"
          icon={<Glyph name="stack" />}
          tone={TileTone.Success}
          value="7"
          progress={<ProgressBar label="Lotes activos respondidos" done={62} total={100} />}
        />
        <StatCard
          label="Dudas sin lote de revisión"
          icon={<Glyph name="flag" />}
          tone={TileTone.Warning}
          value="62"
          note="la más antigua: 4 días"
        />
        <div className="data-gallery__people">
          <div className="data-gallery__avatars">
            <Avatar name="Marta Pons" tone={AvatarTone.Amber} size={36} />
            <Avatar name="Leo" tone={AvatarTone.Violet} size={36} />
            <Avatar name="Pía" tone={AvatarTone.Leaf} size={36} />
            <Avatar name="Abril" tone={AvatarTone.Blue} size={36} />
          </div>
          <ProgressBar label="Secuencias respondidas" done={62} total={100} />
          <ProgressBar
            label="Dudas fuera de un lote de revisión"
            done={92}
            total={100}
            tone={ProgressTone.Error}
          />
        </div>
      </div>
      <h2 className="data-gallery__heading">Tabla</h2>
      <BatchTable />
      <section className="data-table" aria-label="Lotes para ti">
        <EmptyState
          icon={<Glyph name="paw" />}
          title="Por ahora no hay lotes para ti"
          headingLevel={3}
          action={
            <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-right" />}>
              Volver al inicio
            </Button>
          }
        >
          Todos están terminados o ya los respondiste. La coordinación crea lotes nuevos cuando
          llegan tarjetas.
        </EmptyState>
      </section>
    </div>
  );
}

const meta = {
  title: 'Components/Data',
  component: Pagination,
  args: { page: 1, pageCount: 3, onPageChange: fn() },
  decorators: [
    (Story) => (
      <Stage surface="page">
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof Pagination>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The figures, the table and the empty state of the Figma frame, in the light mode. */
export const All: Story = {
  render: () => <Gallery />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // The table's first page shows the Figma's two batches and the count of all seven.
    await expect(canvas.getByText('1–2 de 7')).toBeInTheDocument();
    await expect(canvas.getByRole('button', { name: 'Página 1' })).toHaveAttribute(
      'aria-current',
      'page',
    );
    await expect(canvas.getByRole('heading', { name: 'Por ahora no hay lotes para ti' })).toBe(
      canvas.getByRole('heading', { level: 3, name: 'Por ahora no hay lotes para ti' }),
    );
  },
};

/** The same gallery in the dark mode. */
export const AllDark: Story = { render: () => <Gallery />, globals: { mode: 'oscuro' } };

/** A figure with a neutral fact under it, as a saved dataset version counts its categories. */
export const FigureWithDetail: Story = {
  render: () => (
    <StatCard
      label="Fotos"
      icon={<Glyph name="stack" />}
      tone={TileTone.Info}
      value="30 000"
      detail="10 categorías"
    />
  ),
};

/** The row of page buttons alone; the first page has no previous page. */
export const Pages: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('button', { name: 'Página anterior' })).toBeDisabled();
    await userEvent.click(canvas.getByRole('button', { name: 'Página 3' }));
    await expect(args.onPageChange).toHaveBeenCalledWith(3);
  },
};

/** Many pages shorten the row with gaps around the current page. */
export const ManyPages: Story = {
  args: { page: 6, pageCount: 12 },
  play: async ({ canvasElement }) => {
    const pages = within(canvasElement)
      .getAllByRole('button', { name: /^Página \d+$/u })
      .map((button) => button.textContent);
    await expect(pages).toEqual(['1', '5', '6', '7', '12']);
  },
};

/** A filter whose label names the value that is set, which takes the dark fill (D-1106). */
export const FilterThatNamesItsValue: Story = {
  render: () => (
    <FilterMenu
      label="Estado: Completo"
      namesChoice
      options={STATES}
      selected={['completo']}
      onSelectedChange={fn()}
    />
  ),
};

/** The search, the filter and the pages change the rows and the count together. */
export const SearchFilterAndPages: Story = {
  render: () => <BatchTable />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Página siguiente' }));
    await expect(canvas.getByText('3–4 de 7')).toBeInTheDocument();
    await userEvent.click(canvas.getByRole('button', { name: 'Estado' }));
    const menu = await within(document.body).findByRole('menu');
    await userEvent.click(within(menu).getByRole('menuitemcheckbox', { name: 'Completo' }));
    await userEvent.keyboard('{Escape}');
    await waitFor(() => expect(canvas.getByText('1–2 de 3')).toBeInTheDocument());
    await expect(canvas.getByRole('button', { name: 'Estado · 1' })).toHaveFocus();
    await userEvent.type(canvas.getByRole('searchbox', { name: 'Buscar lote' }), 'zzz');
    await expect(canvas.getByRole('heading', { name: 'Ningún lote coincide' })).toBeVisible();
    await expect(canvas.getByText('0 de 0')).toBeInTheDocument();
  },
};
