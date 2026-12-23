/**
 * The card «Todos los modelos» of frames 60:4739 and 249:42604: the organisation's models with
 * their kind, state, origin and weights, a search, and the filters «Tipo» and «Estado» (D-1117).
 *
 * The list keeps no model of its own. It draws the rows that `list_registered_models` gave and
 * tells the screen which one the person chose, so the acts on a model start from this list
 * (UC-27 main step 1, UC-28 V1.1 and V4.1).
 */

import { type ReactNode, useState } from 'react';

import { Badge } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { DataTable, Pagination } from '../../components/DataTable.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { FilterMenu } from '../../components/FilterMenu.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { DELETION_TEXTS, MAPPING_TEXTS } from './act-texts.ts';
import { canBeDeleted, fullModelName } from './model-acts.ts';
import {
  filterModels,
  KIND_ORDER,
  type ModelId,
  type ModelKind,
  modelId,
  type ModelRow,
  type ModelState,
  originOf,
  STATE_ORDER,
} from './model-view.ts';
import { KIND_LABELS, kindAndSize, originText, STATE_LABELS, TEXTS } from './texts.ts';
import { STATE_TONES } from './tones.ts';

// The rows of one page; frame 60:4739 is cut at 960 px, so its foot is not drawn, and the table
// takes the design system's foot with a page of ten rows (D-1117).
const PAGE_SIZE = 10;

/** What the list shows and does. */
export interface ModelListProps {
  /** Every model of the organisation, in the core's order. */
  readonly models: readonly ModelRow[];
  /** The identifier of the model that the person chose, or none. */
  readonly selected: ModelId | undefined;
  /** Called with the identifier of the model that the person chooses. */
  readonly onSelect: (model: ModelId) => void;
  /** Called with the row whose mapping the person wants to change (UC-28 V4). */
  readonly onChangeMapping: (model: ModelRow) => void;
  /** Called with the row whose model the person wants to delete (UC-28 V1). */
  readonly onDelete: (model: ModelRow) => void;
}

/**
 * Draws the table of the models with its search and filters.
 *
 * @param props - The models, the chosen one and the handlers of a choice and of the two acts.
 * @returns The card of the table.
 */
export function ModelList({
  models,
  selected,
  onSelect,
  onChangeMapping,
  onDelete,
}: ModelListProps): ReactNode {
  const [text, setText] = useState('');
  const [kinds, setKinds] = useState<readonly ModelKind[]>([]);
  const [states, setStates] = useState<readonly ModelState[]>([]);
  const [page, setPage] = useState(1);
  const rows = filterModels(models, { text, kinds, states });
  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  // A narrower filter can leave fewer pages than the one on show, so the last page shows then.
  const shownPage = Math.min(page, pageCount);
  const first = (shownPage - 1) * PAGE_SIZE;
  const pageRows = rows.slice(first, first + PAGE_SIZE);
  return (
    <div className="models__list">
      <DataTable
        title={TEXTS.listTitle}
        tools={
          <div className="models__tools">
            <div className="models__search">
              <SearchField
                label={TEXTS.search}
                value={text}
                onChange={(event) => {
                  setText(event.target.value);
                  setPage(1);
                }}
              />
            </div>
            <FilterMenu
              label={TEXTS.kindFilter}
              options={KIND_ORDER.map((kind) => ({ value: kind, label: KIND_LABELS[kind] }))}
              selected={kinds}
              onSelectedChange={(next) => {
                setKinds(next);
                setPage(1);
              }}
            />
            <FilterMenu
              label={TEXTS.stateFilter}
              options={STATE_ORDER.map((state) => ({ value: state, label: STATE_LABELS[state] }))}
              selected={states}
              onSelectedChange={(next) => {
                setStates(next);
                setPage(1);
              }}
            />
          </div>
        }
        columns={[
          {
            key: 'model',
            header: TEXTS.columnModel,
            width: 240,
            render: (row: ModelRow) => (
              // The button's name is its visible text, which holds the model's name, version and
              // kind, so a screen reader and a voice command say what the eye reads (WCAG 2.5.3).
              <button
                type="button"
                className="models__open"
                aria-pressed={row.model === selected}
                onClick={() => {
                  onSelect(modelId(row.model));
                }}
              >
                <span className="data-cell__main">
                  {row.model_name} {row.model_version}
                </span>{' '}
                <span className="data-cell__sub">
                  {kindAndSize(row.model_kind, row.model_size)}
                </span>
              </button>
            ),
          },
          {
            key: 'state',
            header: TEXTS.columnState,
            width: 160,
            render: (row: ModelRow) => (
              <>
                <Badge tone={STATE_TONES[row.state]} dot>
                  {STATE_LABELS[row.state]}
                </Badge>
                {row.untested ? <span className="data-cell__sub">{TEXTS.untested}</span> : null}
              </>
            ),
          },
          {
            key: 'origin',
            header: TEXTS.columnOrigin,
            width: 260,
            render: (row: ModelRow) => originText(originOf(row)),
          },
          {
            key: 'weights',
            header: TEXTS.columnWeights,
            width: 150,
            render: (row: ModelRow) =>
              row.weights_retired ? TEXTS.weightsRetired : TEXTS.weightsKept,
          },
          {
            key: 'acts',
            // Frames 881:115051 and 881:115398 draw the acts in a column of their own after the
            // weights, without a header.
            header: TEXTS.columnActs,
            headerHidden: true,
            // Wide enough for both acts on one line at 1440 px, so a row keeps its height.
            width: 318,
            render: (row: ModelRow) => (
              <div className="model-acts__row">
                <Button
                  variant={ButtonVariant.Text}
                  icon={<Glyph name="tag" />}
                  aria-label={MAPPING_TEXTS.rowLabel(fullModelName(row))}
                  onClick={() => {
                    onChangeMapping(row);
                  }}
                >
                  {MAPPING_TEXTS.row}
                </Button>
                {canBeDeleted(row) ? (
                  <span className="model-acts__delete">
                    <Button
                      variant={ButtonVariant.Text}
                      icon={<Glyph name="trash" />}
                      aria-label={DELETION_TEXTS.rowLabel(fullModelName(row))}
                      onClick={() => {
                        onDelete(row);
                      }}
                    >
                      {DELETION_TEXTS.row}
                    </Button>
                  </span>
                ) : null}
              </div>
            ),
          },
        ]}
        rows={pageRows}
        rowKey={(row) => row.model}
        footer={
          <>
            <p className="data-table__count">
              {TEXTS.pageRange(first + 1, first + pageRows.length, rows.length)}
            </p>
            <Pagination page={shownPage} pageCount={pageCount} onPageChange={setPage} />
          </>
        }
        empty={
          <EmptyState icon={<Glyph name="search" />} title={TEXTS.noMatchTitle} headingLevel={3}>
            {TEXTS.noMatchText}
          </EmptyState>
        }
      />
    </div>
  );
}
