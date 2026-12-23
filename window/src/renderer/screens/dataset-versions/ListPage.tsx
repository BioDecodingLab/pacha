/**
 * The versions of the organisation and the sentence that starts a new one (UC-38 main, V3, E1;
 * UC-08 main 1; frames 58:4244 and 921:128763).
 */

import { type Dispatch, type ReactNode, type SetStateAction, useId, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { DataTable, ToolsPlacement } from '../../components/DataTable.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { FilterMenu } from '../../components/FilterMenu.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { SearchField, TextField } from '../../components/TextField.tsx';
import {
  failureText,
  type FieldOption,
  readDeployments,
  readFields,
  type Reader,
  useNames,
} from './calls.ts';
import { counted, day, EVIDENCE_TEXTS, figure, listed, TEXTS } from './texts.ts';
import { UnreadNames } from './UnreadNames.tsx';
import { VersionReport } from './VersionReport.tsx';
import {
  type Draft,
  draftProblem,
  type Names,
  type Report,
  scopeText,
  stationCodes,
  sumOf,
  usageText,
  valueName,
} from './version-view.ts';

type Schemas = components['schemas'];

/** What the list needs from the screen. */
export interface ListPageProps {
  readonly reader: Reader;
  readonly draft: Draft;
  /** Changes the sentence; a function changes the newest one, whatever a slow read saw. */
  readonly onDraftChange: Dispatch<SetStateAction<Draft>>;
  /** Opens the preview of a complete sentence, with the survey names that word it. */
  readonly onPreview: (surveys: ReadonlyMap<string, string>) => void;
}

interface Options {
  readonly surveys: readonly Schemas['SurveyListItem'][];
  readonly fields: readonly FieldOption[];
  /** The deployments that the coordination can choose; an ML practitioner reads none. */
  readonly deployments: readonly Schemas['DeploymentSummary'][];
  /** Why the fields could not be read, so that the sentence can ask for no version. */
  readonly fieldsProblem?: string | undefined;
  /** Why the deployments could not be read; the sentence then offers only surveys and dates. */
  readonly deploymentsProblem?: string | undefined;
}

const ALL = 'all';
const EVIDENCE_OFFERED = [
  'Final fields',
  'Final fields and expert answers',
  'every human answer',
] as const;
const SPECIES_NAMES = new Set(['especie', 'species']);

interface Filters {
  readonly survey: string;
  readonly field: string;
  readonly from: string;
  readonly to: string;
}

const NO_FILTERS: Filters = { survey: ALL, field: ALL, from: '', to: '' };

function filterInput(reader: Reader, filters: Filters) {
  return {
    member: reader.member,
    survey: filters.survey === ALL ? null : filters.survey,
    target_field: filters.field === ALL ? null : filters.field,
    period:
      filters.from === '' || filters.to === '' || filters.from > filters.to
        ? null
        : { start: filters.from, end: filters.to },
  };
}

function Sentence({
  draft,
  options,
  onDraftChange,
  problem,
}: {
  readonly draft: Draft;
  readonly options: Options;
  readonly onDraftChange: (draft: Draft) => void;
  readonly problem: string | undefined;
}): ReactNode {
  const chosen = options.surveys.filter((survey) => draft.surveys.includes(survey.survey));
  const deployed = options.deployments.filter((found) =>
    draft.deployments.includes(found.deployment),
  );
  const learnt = options.fields.filter((field) => draft.fields.includes(field.field));
  return (
    <section className="versions-card versions-new" aria-label={TEXTS.newTitle}>
      <CardHeader
        title={TEXTS.newTitle}
        subtitle={TEXTS.newNote}
        icon={<Glyph name="database" />}
        iconTone={TileTone.Success}
      />
      <div className="versions-sentence">
        <span>{TEXTS.sentenceStart}</span>
        <FilterMenu
          label={chosen.length === 0 ? TEXTS.surveys : listed(chosen.map((s) => s.name))}
          options={options.surveys.map((survey) => ({ value: survey.survey, label: survey.name }))}
          selected={draft.surveys}
          onSelectedChange={(surveys) => {
            onDraftChange({ ...draft, surveys });
          }}
        />
        {options.deployments.length === 0 ? null : (
          <FilterMenu
            label={
              deployed.length === 0
                ? TEXTS.deployments
                : listed(deployed.map((found) => found.code ?? TEXTS.unnamedDeployment))
            }
            options={options.deployments.map((found) => ({
              value: found.deployment,
              label: found.code ?? TEXTS.unnamedDeployment,
            }))}
            selected={draft.deployments}
            onSelectedChange={(deployments) => {
              onDraftChange({ ...draft, deployments });
            }}
          />
        )}
        <span>{TEXTS.sentenceFrom}</span>
        <TextField
          label={TEXTS.periodFrom}
          type="date"
          value={draft.from}
          onChange={(event) => {
            onDraftChange({ ...draft, from: event.target.value });
          }}
        />
        <span>{TEXTS.sentenceTo}</span>
        <TextField
          label={TEXTS.periodTo}
          type="date"
          value={draft.to}
          onChange={(event) => {
            onDraftChange({ ...draft, to: event.target.value });
          }}
        />
        <span>{TEXTS.sentenceLearn}</span>
        {/* The comma stays beside the field, so no line of the sentence starts with it. */}
        <div className="versions-sentence__joined">
          <FilterMenu
            label={
              learnt.length === 0 ? TEXTS.chooseField : listed(learnt.map((field) => field.name))
            }
            options={options.fields.map((field) => ({ value: field.field, label: field.name }))}
            selected={draft.fields}
            onSelectedChange={(fields) => {
              onDraftChange({ ...draft, fields });
            }}
          />
          <span>,</span>
        </div>
        <span>
          {TEXTS.sentenceNoPeople} {TEXTS.sentenceAnd}
        </span>
        <SelectField
          label={TEXTS.evidence}
          value={draft.evidence}
          options={EVIDENCE_OFFERED.map((level) => ({
            value: level,
            label: EVIDENCE_TEXTS[level],
          }))}
          onValueChange={(evidence) => {
            onDraftChange({ ...draft, evidence });
          }}
        />
      </div>
      <p className="versions-note">{TEXTS.sentenceHelp}</p>
      {problem === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {problem}
        </Banner>
      )}
    </section>
  );
}

function Changes({
  versions,
  names,
}: {
  readonly versions: readonly Report[];
  readonly names: Names;
}): ReactNode {
  const newest = versions.find((version) => version.changes_from_parent !== null);
  const parent = versions.find((version) => version.name === newest?.parent);
  const changes = newest?.changes_from_parent;
  if (newest === undefined || parent === undefined || changes == null) {
    return null;
  }
  const added = changes.categories_added.map((value) => valueName(value, names));
  const addedNote = added.length === 0 ? '' : ` · se añadió ${listed(added)}`;
  // The core counts answers used only for a version with a parent, so a line's first has none.
  const before = parent.changes_from_parent?.answers_used;
  const rows: readonly (readonly [string, string, string])[] = [
    [
      TEXTS.changeCategories,
      figure(parent.categories.length),
      `${figure(newest.categories.length)}${addedNote}`,
    ],
    [
      TEXTS.changeTracks,
      figure(sumOf(parent.categories, 'tracks')),
      figure(sumOf(newest.categories, 'tracks')),
    ],
    [
      TEXTS.changeStations,
      listed(stationCodes(parent, 'Unseen')),
      listed(stationCodes(newest, 'Unseen')),
    ],
    [
      TEXTS.changeAnswers,
      before === undefined ? '—' : figure(before),
      figure(changes.answers_used),
    ],
  ];
  const title = `Qué cambió de ${parent.name} a ${newest.name}`;
  return (
    <section className="versions-card" aria-label={title}>
      <CardHeader title={title} icon={<Glyph name="arrows-clockwise" />} headingLevel={2} />
      <table className="versions-changes">
        <thead className="versions-hidden">
          <tr>
            <th scope="col">Dato</th>
            <th scope="col">{parent.name}</th>
            <th scope="col">{newest.name}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([term, before, after]) => (
            <tr key={term}>
              <th scope="row">{term}</th>
              <td>{before}</td>
              <td>
                <span aria-hidden="true">→ </span>
                {after}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function VersionTable({
  versions,
  leftOut,
  older,
  onShowOlder,
  selected,
  onSelect,
  surveys,
  filters,
  onFilters,
  options,
}: {
  readonly versions: readonly Report[];
  readonly leftOut: number;
  readonly older: boolean;
  readonly onShowOlder: () => void;
  readonly selected: string | undefined;
  readonly onSelect: (version: string) => void;
  readonly surveys: ReadonlyMap<string, string>;
  readonly filters: Filters;
  readonly onFilters: (filters: Filters) => void;
  readonly options: Options;
}): ReactNode {
  const [search, setSearch] = useState('');
  const shown = versions.filter((version) =>
    version.name.toLowerCase().includes(search.trim().toLowerCase()),
  );
  return (
    <DataTable<Report>
      title={TEXTS.versions}
      description={`${TEXTS.versionsNote}. ${TEXTS.listNote}`}
      toolsPlacement={ToolsPlacement.Below}
      tools={
        <div className="versions-filters">
          <SearchField
            label={TEXTS.search}
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
            }}
          />
          <SelectField
            label={TEXTS.filterSurvey}
            value={filters.survey}
            options={[
              { value: ALL, label: TEXTS.everySurvey },
              ...options.surveys.map((s) => ({ value: s.survey, label: s.name })),
            ]}
            onValueChange={(survey) => {
              onFilters({ ...filters, survey });
            }}
          />
          <SelectField
            label={TEXTS.filterField}
            value={filters.field}
            options={[
              { value: ALL, label: TEXTS.everyField },
              ...options.fields.map((f) => ({ value: f.field, label: f.name })),
            ]}
            onValueChange={(field) => {
              onFilters({ ...filters, field });
            }}
          />
          <TextField
            label={`Periodo ${TEXTS.periodFrom.toLowerCase()}`}
            type="date"
            value={filters.from}
            onChange={(event) => {
              onFilters({ ...filters, from: event.target.value });
            }}
          />
          <TextField
            label={`Periodo ${TEXTS.periodTo.toLowerCase()}`}
            type="date"
            value={filters.to}
            check={
              filters.from !== '' && filters.to !== '' && filters.from > filters.to
                ? { kind: 'error', message: TEXTS.backwardPeriod }
                : undefined
            }
            onChange={(event) => {
              onFilters({ ...filters, to: event.target.value });
            }}
          />
        </div>
      }
      rows={shown}
      rowKey={(version) => version.version}
      empty={
        <EmptyState icon={<Glyph name="database" />} title={TEXTS.emptyTitle} headingLevel={3}>
          {leftOut === 0 || older ? TEXTS.noneMatch : TEXTS.noneInUse}
        </EmptyState>
      }
      footer={
        leftOut === 0 || older ? undefined : (
          <>
            <span>
              {counted(
                leftOut,
                'versión que ya no se usa oculta',
                'versiones que ya no se usan ocultas',
              )}
            </span>
            <Button variant={ButtonVariant.Text} icon={<Glyph name="eye" />} onClick={onShowOlder}>
              {`Mostrar las antiguas (${figure(leftOut)})`}
            </Button>
          </>
        )
      }
      columns={[
        {
          key: 'version',
          header: TEXTS.version,
          width: 230,
          render: (version) => (
            <>
              <Button
                variant={ButtonVariant.Text}
                aria-pressed={selected === version.version}
                aria-label={`${TEXTS.showReport} ${version.name}`}
                onClick={() => {
                  onSelect(version.version);
                }}
              >
                {version.name}
              </Button>
              <span className="data-cell__sub">
                {`${day(version.generated_on)} · ${version.generated_by}`}
              </span>
              {version.no_longer_in_use ? (
                <span className="versions-tag">{TEXTS.noLongerInUse}</span>
              ) : null}
              {version.labels_changed === 0 ? null : (
                <span className="versions-tag versions-tag--warn">
                  <Glyph name="warning" />{' '}
                  {counted(version.labels_changed, 'etiqueta cambió', 'etiquetas cambiaron')} desde
                  que se guardó
                </span>
              )}
            </>
          ),
        },
        {
          key: 'scope',
          header: TEXTS.scope,
          width: 200,
          render: (version) => scopeText(version.scope, surveys),
        },
        {
          key: 'categories',
          header: TEXTS.categories,
          width: 160,
          render: (version) => (
            <>
              <span className="data-cell__main">
                {`${figure(version.categories.length)} · ${counted(sumOf(version.categories, 'frames'), 'foto', 'fotos')}`}
              </span>
              <span className="data-cell__sub">{`aprende ${listed(version.target_fields)}`}</span>
            </>
          ),
        },
        {
          key: 'places',
          header: TEXTS.testPlaces,
          width: 230,
          render: (version) => listed(stationCodes(version, 'Unseen')) || TEXTS.noTestPlaces,
        },
        {
          key: 'use',
          header: TEXTS.use,
          width: 200,
          render: (version) => (
            <span
              className={
                version.runs.length + version.evaluations.length === 0
                  ? 'versions-tag'
                  : 'versions-tag versions-tag--fine'
              }
            >
              {usageText(version)}
            </span>
          ),
        },
      ]}
    />
  );
}

interface Listing {
  readonly versions: readonly Report[];
  readonly leftOut: number;
}

function Versions({
  reader,
  options,
  surveys,
  sentence,
}: {
  readonly reader: Reader;
  readonly options: Options;
  readonly surveys: ReadonlyMap<string, string>;
  /** The sentence of a new version, which the frame 58:4244 places between changes and list. */
  readonly sentence: ReactNode;
}): ReactNode {
  const api = useLocalApi();
  const [filters, setFilters] = useState(NO_FILTERS);
  const [older, setOlder] = useState(false);
  const [selected, setSelected] = useState<string>();
  const [retries, setRetries] = useState(0);
  const listing: Loaded<Listing> = useLoaded(
    async () => {
      const input = filterInput(reader, filters);
      const result = await api.call('/models/get_dataset_version_listing', input);
      if (result.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(result) };
      }
      const { versions, versions_left_out: leftOut } = result.answer;
      if (!older) {
        return { kind: 'ready', value: { versions, leftOut } };
      }
      const hidden = await api.call('/models/list_dataset_versions_no_longer_in_use', input);
      if (hidden.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(hidden) };
      }
      // Newest first, as UC-38 main 2 lists them, across both answers.
      const all = [...versions, ...hidden.answer].sort((left, right) =>
        right.generated_on.localeCompare(left.generated_on),
      );
      return { kind: 'ready', value: { versions: all, leftOut } };
    },
    `${reader.member}/${JSON.stringify(filters)}/${String(older)}/${String(retries)}`,
  );
  const versions = listing.kind === 'ready' ? listing.value.versions : [];
  const names = useNames(
    api,
    reader,
    versions.flatMap((version) => version.categories.map((found) => found.category.field)),
    false,
  );
  // The sentence keeps one place in the tree in every state of the list, so React keeps its
  // open menu and focus when the versions arrive.
  let body: ReactNode;
  if (listing.kind === 'loading') {
    body = <p className="versions-loading">{TEXTS.loading}</p>;
  } else if (listing.kind === 'failed') {
    body = (
      <div className="versions-failure">
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {listing.message}
        </Banner>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="arrows-clockwise" />}
          onClick={() => {
            setRetries(retries + 1);
          }}
        >
          {TEXTS.retry}
        </Button>
      </div>
    );
  } else {
    const report = versions.find((version) => version.version === selected);
    body = (
      <>
        <VersionTable
          versions={versions}
          leftOut={listing.value.leftOut}
          older={older}
          onShowOlder={() => {
            setOlder(true);
          }}
          selected={selected}
          onSelect={setSelected}
          surveys={surveys}
          filters={filters}
          onFilters={setFilters}
          options={options}
        />
        {report === undefined || names === undefined ? (
          <p className="versions-note">
            {report === undefined ? TEXTS.reportEmpty : TEXTS.loading}
          </p>
        ) : (
          <VersionReport
            key={report.version}
            reader={reader}
            report={report}
            names={names}
            surveys={surveys}
          />
        )}
      </>
    );
  }
  return (
    <>
      {listing.kind === 'ready' && names !== undefined ? (
        <>
          <UnreadNames names={names} />
          <Changes versions={versions} names={names} />
        </>
      ) : null}
      {sentence}
      {body}
    </>
  );
}

/**
 * Draws the list page: the header, the sentence of a new version and the versions.
 *
 * @param props - The person, the sentence's draft and what opens the preview.
 * @returns The page.
 */
export function ListPage({ reader, draft, onDraftChange, onPreview }: ListPageProps): ReactNode {
  const api = useLocalApi();
  const [problem, setProblem] = useState<string>();
  const sentence = useRef<HTMLDivElement>(null);
  const sentenceId = useId();
  const options: Loaded<Options> = useLoaded(
    async () => {
      const [surveys, { fields, problem: fieldsProblem }, deployments] = await Promise.all([
        api.call('/field_register/list_surveys', { member: reader.member }),
        readFields(api, reader),
        readDeployments(api, reader),
      ]);
      if (surveys.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(surveys) };
      }
      // The sentence starts at the species, as UC-08 main 1 says, when the organisation's field
      // bears that name; no read marks which field it is.
      const species = fields.find((field) => SPECIES_NAMES.has(field.name.trim().toLowerCase()));
      if (species !== undefined) {
        onDraftChange((current) =>
          current.fields.length > 0 ? current : { ...current, fields: [species.field] },
        );
      }
      return {
        kind: 'ready',
        value: {
          surveys: surveys.answer,
          fields,
          fieldsProblem,
          deployments: deployments.found,
          deploymentsProblem: deployments.problem,
        },
      };
    },
    `${reader.member}/${String(reader.coordinator)}`,
  );
  const ready: Options =
    options.kind === 'ready' ? options.value : { surveys: [], fields: [], deployments: [] };
  const unread = options.kind === 'failed' ? options.message : ready.fieldsProblem;
  const surveys = new Map(ready.surveys.map((survey) => [survey.survey, survey.name]));
  const generate = (): void => {
    const found = draftProblem(draft);
    setProblem(found);
    if (found === undefined) {
      onPreview(surveys);
    } else {
      sentence.current?.querySelector<HTMLElement>('button, input')?.focus();
    }
  };
  return (
    <>
      <PageHeader
        title={TEXTS.title}
        description={TEXTS.subtitle}
        actions={
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="plus" />}
            disabled={options.kind !== 'ready' || unread !== undefined}
            aria-controls={sentenceId}
            onClick={generate}
          >
            {TEXTS.generate}
          </Button>
        }
      />
      {unread === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {unread}
        </Banner>
      )}
      {ready.deploymentsProblem === undefined ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
          {TEXTS.unreadDeployments} {ready.deploymentsProblem}
        </Banner>
      )}
      <Versions
        reader={reader}
        options={ready}
        surveys={surveys}
        sentence={
          <div ref={sentence} id={sentenceId}>
            <Sentence
              draft={draft}
              options={ready}
              problem={problem}
              onDraftChange={(next) => {
                setProblem(undefined);
                onDraftChange(next);
              }}
            />
          </div>
        }
      />
    </>
  );
}
