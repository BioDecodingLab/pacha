/**
 * The list of deployments with its figures and its four filters (UC-13 Listing, frame
 * 718:100093): a coordinator sees each place at its exact position, and an expert at the
 * station's generalised position, with no act (QA-0, D-672).
 */

import { type ReactNode, useState } from 'react';

import { Badge } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { DataTable, Pagination, ToolsPlacement } from '../../components/DataTable.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { SelectField, type SelectOption } from '../../components/SelectField.tsx';
import { StatCard } from '../../components/StatCard.tsx';
import { TextField } from '../../components/TextField.tsx';
import { DEPLOYMENT_STATE_LABELS, formatCount } from '../surveys/texts.ts';
import {
  ANY,
  type CameraSummary,
  type DeploymentAccess,
  DeploymentAccess as Access,
  type DeploymentState,
  type DeploymentSummary,
  formatDayHere,
  formatDegrees,
  type ListFilters,
  listFigures,
  narrows,
  PeriodKind,
  type SurveyListItem,
} from './deployment-view.ts';
import { LIST_TEXTS } from './texts.ts';
import { STATE_TONES } from './tones.ts';
import { ACT_TEXTS } from './act-texts.ts';
import './deployments.css';

const PAGE_SIZE = 8;

const STATES: readonly DeploymentState[] = ['Active', 'Ended', 'Ingested', 'Archived'];

/** What the list shows and does. */
export interface DeploymentListProps {
  /** The deployments that match the filters. */
  readonly rows: readonly DeploymentSummary[];
  /** The cameras, which name the column «Cámara» and fill its filter. */
  readonly cameras: readonly CameraSummary[];
  /** The surveys, which fill the filter «Campaña». */
  readonly surveys: readonly SurveyListItem[];
  /** The filters as the person set them. */
  readonly filters: ListFilters;
  /** Called with the filters after the person changes one. */
  readonly onFilters: (filters: ListFilters) => void;
  /** What the person may do. */
  readonly access: DeploymentAccess;
  /** The deployment whose page shows under the list. */
  readonly selected: string | undefined;
  /** Called with the deployment that the person opens. */
  readonly onSelect: (deployment: string) => void;
  /** Opens the form of a new deployment. */
  readonly onNew: () => void;
  /** Whether the list of the deleted deployments shows below the table. */
  readonly showDeleted: boolean;
  readonly onToggleDeleted: () => void;
}

/**
 * Draws the figures and the table.
 *
 * @param props - The rows, the lookups, the filters and the handlers.
 * @returns The figures and the table of deployments.
 */
export function DeploymentList({
  rows,
  cameras,
  surveys,
  filters,
  onFilters,
  access,
  selected,
  onSelect,
  onNew,
  showDeleted,
  onToggleDeleted,
}: DeploymentListProps): ReactNode {
  const coordinator = access === Access.Coordinator;
  const [page, setPage] = useState(1);
  const figures = listFigures(rows);
  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  // A narrower filter can leave fewer pages than the one on show, so the last page shows then.
  const shownPage = Math.min(page, pageCount);
  const first = (shownPage - 1) * PAGE_SIZE;
  const pageRows = rows.slice(first, first + PAGE_SIZE);
  const cameraName = (camera: string | null): string =>
    cameras.find((candidate) => candidate.camera === camera)?.identifier ?? '—';
  const change = (patch: Partial<ListFilters>): void => {
    onFilters({ ...filters, ...patch });
    setPage(1);
  };
  return (
    <>
      <div className="deployments__figures">
        <StatCard
          label={LIST_TEXTS.statActive}
          icon={<Glyph name="check-circle" />}
          tone={TileTone.Success}
          value={formatCount(figures.active)}
          progress={<StatNote>{LIST_TEXTS.statActiveNote(figures.total)}</StatNote>}
        />
        <StatCard
          label={LIST_TEXTS.statNights}
          icon={<Glyph name="moon" />}
          tone={TileTone.Info}
          value={formatCount(figures.nights)}
          progress={<StatNote>{LIST_TEXTS.statNightsNote}</StatNote>}
        />
        <StatCard
          label={LIST_TEXTS.statStations}
          icon={<Glyph name="map-pin" />}
          tone={TileTone.Warning}
          value={formatCount(figures.stations)}
          progress={<StatNote>{LIST_TEXTS.statStationsNote}</StatNote>}
        />
      </div>
      <DataTable
        title={LIST_TEXTS.title}
        eyebrow={LIST_TEXTS.count(rows.length)}
        icon={<Glyph name="map-pin" />}
        description={coordinator ? LIST_TEXTS.coordinatorDescription : LIST_TEXTS.description}
        toolsPlacement={ToolsPlacement.Below}
        tools={
          <div className="deployments__tools">
            <Filters filters={filters} cameras={cameras} surveys={surveys} onChange={change} />
            {coordinator ? (
              <>
                <Button
                  variant={ButtonVariant.Soft}
                  icon={<Glyph name="eye" />}
                  aria-expanded={showDeleted}
                  onClick={onToggleDeleted}
                >
                  {showDeleted ? ACT_TEXTS.hideDeleted : ACT_TEXTS.showDeleted}
                </Button>
                <Button
                  variant={ButtonVariant.Primary}
                  icon={<Glyph name="plus" />}
                  onClick={onNew}
                >
                  {LIST_TEXTS.newDeployment}
                </Button>
              </>
            ) : null}
          </div>
        }
        columns={[
          {
            key: 'station',
            header: LIST_TEXTS.columnStation,
            width: 240,
            render: (row: DeploymentSummary) => (
              <button
                type="button"
                className="deployments__open data-cell__main"
                aria-pressed={row.deployment === selected}
                onClick={() => {
                  onSelect(row.deployment);
                }}
              >
                <span>{stationText(row, coordinator)}</span>
                <span className="deployments__code">{row.code ?? ''}</span>
              </button>
            ),
          },
          {
            key: 'camera',
            header: LIST_TEXTS.columnCamera,
            width: 130,
            render: (row: DeploymentSummary) => cameraName(row.camera),
          },
          {
            key: 'place',
            header: coordinator ? LIST_TEXTS.columnPlaceExact : LIST_TEXTS.columnPlaceGeneralised,
            width: 220,
            render: (row: DeploymentSummary) => placeText(row, coordinator),
          },
          {
            key: 'period',
            header: LIST_TEXTS.columnPeriod,
            width: 210,
            render: (row: DeploymentSummary) => periodText(row),
          },
          {
            key: 'state',
            header: LIST_TEXTS.columnState,
            width: 120,
            render: (row: DeploymentSummary) => (
              <Badge tone={STATE_TONES[row.state]} dot>
                {DEPLOYMENT_STATE_LABELS[row.state]}
              </Badge>
            ),
          },
          {
            key: 'nights',
            header: LIST_TEXTS.columnNights,
            width: 120,
            render: (row: DeploymentSummary) =>
              row.trap_nights === null ? '—' : formatCount(row.trap_nights),
          },
        ]}
        rows={pageRows}
        rowKey={(row) => row.deployment}
        footer={
          <>
            <p className="data-table__count">{LIST_TEXTS.pageOf(pageRows.length, rows.length)}</p>
            <Pagination page={shownPage} pageCount={pageCount} onPageChange={setPage} />
          </>
        }
        empty={
          narrows(filters) ? (
            <EmptyState icon={<Glyph name="search" />} title={LIST_TEXTS.noMatch} headingLevel={3}>
              {LIST_TEXTS.noMatchHint}
            </EmptyState>
          ) : (
            <EmptyState
              icon={<Glyph name="map-pin" />}
              title={LIST_TEXTS.noDeployments}
              headingLevel={3}
            >
              {LIST_TEXTS.noDeploymentsHint}
            </EmptyState>
          )
        }
      />
    </>
  );
}

// The Figma writes the figure's explanation in plain grey under it. The card's own «note» is a
// warning in red, so the explanation takes the slot under the figure and keeps the grey.
function StatNote({ children }: { readonly children: string }): ReactNode {
  return <p className="deployments__stat-note">{children}</p>;
}

// A coordinator reads the station's code with the place's name; every other role reads the code
// alone, since the place's name never leaves the coordinators' folder (D-672, D-874).
function stationText(row: DeploymentSummary, coordinator: boolean): string {
  const code = row.place?.code ?? '—';
  const name = coordinator ? row.place?.location_name : null;
  return name === null || name === undefined ? code : `${code} · ${name}`;
}

// The exact position for a coordinator, and the generalised one for everyone else, which the
// core leaves empty when the station has no position (QA-0).
function placeText(row: DeploymentSummary, coordinator: boolean): string {
  const place = row.place;
  const position = coordinator ? place?.exact_coordinates : place?.generalised_position;
  if (position === null || position === undefined) {
    return '—';
  }
  const text = `${formatDegrees(position.latitude)} · ${formatDegrees(position.longitude)}`;
  return coordinator ? text : `≈ ${text}`;
}

function periodText(row: DeploymentSummary): string {
  const end = row.end === null ? LIST_TEXTS.inProgress : formatDayHere(row.end);
  return `${formatDayHere(row.start)} – ${end}`;
}

interface FiltersProps {
  readonly filters: ListFilters;
  readonly cameras: readonly CameraSummary[];
  readonly surveys: readonly SurveyListItem[];
  readonly onChange: (patch: Partial<ListFilters>) => void;
}

// The four filters of frame 718:100093: campaña, cámara, estado and periodo. Each one that sends
// no condition reads «Todas», «Todos» or «Cualquiera».
function Filters({ filters, cameras, surveys, onChange }: FiltersProps): ReactNode {
  const surveyOptions: readonly SelectOption<string>[] = [
    { value: ANY, label: LIST_TEXTS.all },
    ...surveys.map((survey) => ({ value: survey.survey, label: survey.name })),
  ];
  const cameraOptions: readonly SelectOption<string>[] = [
    { value: ANY, label: LIST_TEXTS.all },
    ...cameras
      .filter((camera) => !camera.deleted)
      .map((camera) => ({ value: camera.camera, label: camera.identifier })),
  ];
  const stateOptions: readonly SelectOption<string>[] = [
    { value: ANY, label: LIST_TEXTS.allMasculine },
    ...STATES.map((state) => ({ value: state, label: DEPLOYMENT_STATE_LABELS[state] })),
  ];
  const periodOptions: readonly SelectOption<PeriodKind>[] = [
    { value: PeriodKind.Any, label: LIST_TEXTS.anyPeriod },
    { value: PeriodKind.Between, label: LIST_TEXTS.betweenDates },
  ];
  return (
    <div className="deployments__filters">
      <SelectField
        label={LIST_TEXTS.filterSurvey}
        options={surveyOptions}
        value={filters.survey}
        onValueChange={(survey) => {
          onChange({ survey });
        }}
        optional
      />
      <SelectField
        label={LIST_TEXTS.filterCamera}
        options={cameraOptions}
        value={filters.camera}
        onValueChange={(camera) => {
          onChange({ camera });
        }}
        optional
      />
      <SelectField
        label={LIST_TEXTS.filterState}
        options={stateOptions}
        value={filters.state}
        onValueChange={(state) => {
          onChange({ state: STATES.find((candidate) => candidate === state) ?? ANY });
        }}
        optional
      />
      <SelectField
        label={LIST_TEXTS.filterPeriod}
        options={periodOptions}
        value={filters.periodKind}
        onValueChange={(periodKind) => {
          onChange({ periodKind });
        }}
        optional
      />
      {filters.periodKind === PeriodKind.Between ? (
        <>
          <TextField
            label={LIST_TEXTS.from}
            type="date"
            value={filters.from}
            onChange={(event) => {
              onChange({ from: event.target.value });
            }}
          />
          <TextField
            label={LIST_TEXTS.to}
            type="date"
            value={filters.to}
            onChange={(event) => {
              onChange({ to: event.target.value });
            }}
          />
        </>
      ) : null}
    </div>
  );
}
