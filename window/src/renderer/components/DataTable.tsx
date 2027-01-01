/**
 * The data table of the Figma frame «Sistema de diseño · Datos» [73:218]: a bar with the table's
 * title, a search field and filters, a header row, rows of 48 px or more, and a foot with the
 * count and the pages (D-1117).
 *
 * Below 1024 px the window shows one column (D-403), and the table shows each row as a card
 * that lists the row's values under the columns' names.
 */

import { Fragment, type ReactNode } from 'react';

import { WindowLayout } from '../shell/layout.ts';
import { useWindowLayout } from '../shell/use-window-layout.ts';
import { COMPONENT_TEXTS } from './component-texts.ts';
import { Glyph } from './icons.tsx';
import './data-table.css';

/** One column of a table. */
export interface DataColumn<Row> {
  /** A key unique within the table. */
  readonly key: string;
  /** The column's name in the header row and on each card. */
  readonly header: string;
  /** The column's width in the Figma, in px; the columns share the table's width in proportion. */
  readonly width: number;
  /** Draws the row's value in this column. */
  readonly render: (row: Row) => ReactNode;
  /**
   * Whether only a screen reader reads the column's name, as for a column of buttons that name
   * themselves, which the Figma draws without a header.
   */
  readonly headerHidden?: boolean | undefined;
  /** A control of the header row before the name, such as a box that marks every row. */
  readonly headerControl?: ReactNode;
}

/** Where the bar of a table puts its tools. */
export const ToolsPlacement = {
  /** At the end of the bar, beside the title. */
  End: 'end',
  /** Under the title and its line, at the start. */
  Below: 'below',
} as const;
/** One of the places of {@link ToolsPlacement}. */
export type ToolsPlacement = (typeof ToolsPlacement)[keyof typeof ToolsPlacement];

/** What a table shows. */
export interface DataTableProps<Row> {
  /** The table's title, such as «Lotes», which also names the table for a screen reader. */
  readonly title: string;
  /** A short line in capitals above the title, such as «3 campañas». */
  readonly eyebrow?: string | undefined;
  /** A glyph before the title, which a screen reader skips. */
  readonly icon?: ReactNode;
  /** A line under the title. */
  readonly description?: ReactNode;
  /** The search field and the filters of the bar. */
  readonly tools?: ReactNode;
  /** Where the bar puts the tools; at the end unless the Figma's frame stacks them. */
  readonly toolsPlacement?: ToolsPlacement | undefined;
  /** The columns, in order; the first one names the row. */
  readonly columns: readonly DataColumn<Row>[];
  /** The rows of the page on show. */
  readonly rows: readonly Row[];
  /** Gives the key that tells a row apart from the others. */
  readonly rowKey: (row: Row) => string;
  /** What the table shows when it has no row, such as an empty state. */
  readonly empty?: ReactNode;
  /** Whether the header row stays over `empty`, for a screen whose frame draws it so. */
  readonly keepsHeader?: boolean | undefined;
  /** The foot: the count of rows and the pages. */
  readonly footer?: ReactNode;
  /** What a row says under its cells, across every column; null draws nothing. */
  readonly below?: ((row: Row) => ReactNode) | undefined;
  /** The card of a row in the narrow layout, for a screen whose frame draws its own. */
  readonly renderCard?: ((row: Row) => ReactNode) | undefined;
}

/**
 * Draws the table, or its cards below 1024 px.
 *
 * The first cell of each row is a row header, so a screen reader names the row by it when it
 * reads another cell.
 *
 * @param props - The title, the tools, the columns, the rows and the foot.
 * @returns A card that holds the bar, the table or the cards, and the foot.
 */
export function DataTable<Row>({
  title,
  eyebrow,
  icon,
  description,
  tools,
  toolsPlacement = ToolsPlacement.End,
  columns,
  rows,
  rowKey,
  empty,
  keepsHeader = false,
  footer,
  renderCard,
  below,
}: DataTableProps<Row>): ReactNode {
  const layout = useWindowLayout();
  const total = columns.reduce((sum, column) => sum + column.width, 0);
  const [first, ...rest] = columns;
  let body: ReactNode;
  // The cards of the narrow layout have no header row to keep.
  const headed = keepsHeader && layout !== WindowLayout.Narrow;
  if (first === undefined || (rows.length === 0 && !headed)) {
    body = empty;
  } else if (layout === WindowLayout.Narrow) {
    body = (
      <ul className="data-cards" aria-label={title}>
        {rows.map((row) => (
          <li key={rowKey(row)} className="data-card">
            {renderCard === undefined ? (
              <>
                <div className="data-card__head">{first.render(row)}</div>
                <dl className="data-card__values">
                  {rest.map((column) => (
                    <div key={column.key} className="data-card__pair">
                      <dt
                        className={
                          column.headerHidden === true ? 'visually-hidden' : 'data-card__name'
                        }
                      >
                        {column.header}
                      </dt>
                      <dd className="data-card__value">{column.render(row)}</dd>
                    </div>
                  ))}
                </dl>
              </>
            ) : (
              renderCard(row)
            )}
            {below?.(row)}
          </li>
        ))}
      </ul>
    );
  } else {
    const table = (
      <table className="data-table__table" aria-label={title}>
        <colgroup>
          {columns.map((column) => (
            <col key={column.key} style={{ width: `${String((column.width / total) * 100)}%` }} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key} scope="col" className="data-table__header">
                {column.headerControl}
                {column.headerHidden === true ? (
                  <span className="visually-hidden">{column.header}</span>
                ) : (
                  column.header
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const detail = below?.(row);
            return (
              <Fragment key={rowKey(row)}>
                <tr className="data-table__row">
                  <th scope="row" className="data-table__cell">
                    {first.render(row)}
                  </th>
                  {rest.map((column) => (
                    <td key={column.key} className="data-table__cell">
                      {column.render(row)}
                    </td>
                  ))}
                </tr>
                {detail === undefined || detail === null ? null : (
                  <tr className="data-table__below">
                    <td colSpan={columns.length} className="data-table__cell">
                      {detail}
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    );
    body =
      rows.length === 0 ? (
        <>
          {table}
          {empty}
        </>
      ) : (
        table
      );
  }
  return (
    <section className="data-table" aria-label={title}>
      <div
        className={
          toolsPlacement === ToolsPlacement.Below
            ? 'data-table__bar data-table__bar--stacked'
            : 'data-table__bar'
        }
      >
        <div className="data-table__titles">
          {eyebrow === undefined ? null : <p className="data-table__eyebrow">{eyebrow}</p>}
          <h3 className="data-table__title">
            {icon === undefined ? null : (
              <span className="data-table__icon" aria-hidden="true">
                {icon}
              </span>
            )}
            {title}
          </h3>
          {description === undefined ? null : (
            <p className="data-table__description">{description}</p>
          )}
        </div>
        {tools === undefined ? null : <div className="data-table__tools">{tools}</div>}
      </div>
      {body}
      {footer === undefined ? null : <div className="data-table__foot">{footer}</div>}
    </section>
  );
}

/** One place in the row of page buttons: a page number, or a gap that stands for skipped pages. */
export type PageItem = number | 'gap';

/** How many page buttons fit before the row shortens with gaps. */
export const MAX_PAGE_BUTTONS = 7;

/**
 * Lists the page buttons to draw: every page when they fit, otherwise the first, the last and
 * the pages next to the current one, with a gap for each run of skipped pages.
 *
 * @param page - The current page, from 1.
 * @param pageCount - The number of pages, at least 1.
 * @returns The pages and gaps in order, at most seven items long.
 */
export function pageItems(page: number, pageCount: number): readonly PageItem[] {
  if (pageCount <= MAX_PAGE_BUTTONS) {
    return Array.from({ length: pageCount }, (_, index) => index + 1);
  }
  // Near an end, five pages show on that side so the row keeps seven items.
  const start = Math.max(2, Math.min(page - 1, pageCount - 4));
  const end = Math.min(pageCount - 1, Math.max(page + 1, 5));
  const middle = Array.from({ length: end - start + 1 }, (_, index) => start + index);
  return [
    1,
    ...(start > 2 ? (['gap'] as const) : []),
    ...middle,
    ...(end < pageCount - 1 ? (['gap'] as const) : []),
    pageCount,
  ];
}

/** What the row of page buttons shows and does. */
export interface PaginationProps {
  /** The current page, from 1. */
  readonly page: number;
  /** The number of pages, at least 1. */
  readonly pageCount: number;
  /** Called with the page that the person asks for. */
  readonly onPageChange: (page: number) => void;
}

/**
 * Draws the buttons that move between pages: the previous page, the pages and the next page.
 *
 * The Figma draws one caret button before the pages; a caret pointing down reads as a menu, so
 * the code draws a caret to the left before the pages and one to the right after them (D-1117).
 *
 * @param props - The current page, the number of pages and the handler.
 * @returns A navigation landmark named «Páginas».
 */
export function Pagination({ page, pageCount, onPageChange }: PaginationProps): ReactNode {
  return (
    <nav className="pagination" aria-label={COMPONENT_TEXTS.pages}>
      <button
        type="button"
        className="pagination__step"
        aria-label={COMPONENT_TEXTS.previousPage}
        disabled={page <= 1}
        onClick={() => {
          onPageChange(page - 1);
        }}
      >
        <Glyph name="caret-left" />
      </button>
      {pageItems(page, pageCount).map((item, index) =>
        item === 'gap' ? (
          // Two gaps can share a row, so the key takes the gap's place in it.
          <span key={`gap-${String(index)}`} className="pagination__gap" aria-hidden="true">
            …
          </span>
        ) : (
          <button
            key={item}
            type="button"
            className="pagination__page"
            aria-label={COMPONENT_TEXTS.page(item)}
            aria-current={item === page ? 'page' : undefined}
            onClick={() => {
              onPageChange(item);
            }}
          >
            {item}
          </button>
        ),
      )}
      <button
        type="button"
        className="pagination__step pagination__step--next"
        aria-label={COMPONENT_TEXTS.nextPage}
        disabled={page >= pageCount}
        onClick={() => {
          onPageChange(page + 1);
        }}
      >
        <Glyph name="caret-left" />
      </button>
    </nav>
  );
}
