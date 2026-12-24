/**
 * The list of the screen «Secuencias» (frame 975:186454) with its three tabs: all sequences, the
 * review queue (UC-52 V2) and the cards imported (UC-52 V1).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { type DataColumn, DataTable, Pagination } from '../../components/DataTable.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { FilterMenu } from '../../components/FilterMenu.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { REASONS } from '../batches/review-texts.ts';
import { openSequence } from './address.ts';
import {
  type FieldPlace,
  type Names,
  type Queue,
  readImports,
  readListing,
  readQueue,
} from './calls.ts';
import { appliedFilters, Filters } from './Filters.tsx';
import { type Doubt, PartitionDialog } from './PartitionDialog.tsx';
import type { Walk } from './SequencePage.tsx';
import { cameraName, stationCode } from './SidePanels.tsx';
import {
  FILTERS,
  IMPORTS,
  LIST,
  ORDERED_BY,
  ORDERS,
  PAGES,
  QUEUE,
  RUNS,
  TABLE,
  UNNAMED,
} from './texts.ts';
import {
  cameraDay,
  cameraTime,
  peopleWords,
  confidenceWords,
  dayOf,
  EMPTY_QUERY,
  fieldStateLines,
  millisecondsOf,
  ofSurvey,
  type Query,
  type Schemas,
  withDeployments,
  withoutFilter,
  withStations,
} from './view.ts';
import { type Tab, ViewTabs } from './ViewTabs.tsx';

/** The most lines that one page of the list draws. */
export const PAGE_SIZE = 50;

/** What the tabs share: who reads, the names, the list's query and what opens a sequence. */
export interface ListProps {
  readonly coordinator: PersonId;
  readonly names: Names;
  readonly query: Query;
  readonly tab: Tab;
  readonly onTab: (tab: Tab) => void;
  readonly onQuery: (query: Query) => void;
  readonly onOpen: (walk: Walk) => void;
  /** Starts reading one person's answers (UC-52 V8). */
  readonly onReadPerson: (person: string) => void;
}

// The deployments that a card of the survey came from, which are the ones that hold sequences.
function deploymentCodes(
  cards: readonly Schemas['ImportedCard'][],
  names: Names,
): ReadonlyMap<string, string> {
  return new Map(
    cards.map((each) => [each.deployment, names.deployments.get(each.deployment) ?? '']),
  );
}

function cardCodes(
  cards: readonly Schemas['ImportedCard'][],
  names: Names,
): ReadonlyMap<string, string> {
  return new Map(cards.map((each) => [each.card, names.deployments.get(each.deployment) ?? '']));
}

function surveyName(names: Names, query: Query): string {
  return names.surveys.find((each) => each.survey === query.survey)?.name ?? '';
}

// A page belongs to the list it was chosen on, so another list starts at its first page.
function usePage(list: string): readonly [number, (page: number) => void] {
  const [chosen, setChosen] = useState({ list, page: 1 });
  const choose = (page: number): void => {
    setChosen({ list, page });
  };
  return [chosen.list === list ? chosen.page : 1, choose];
}

function pageOf<Row>(rows: readonly Row[], page: number): readonly Row[] {
  return rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
}

// The foot of the frames' tables: which rows show, out of how many, and the pages.
function PagedFooter({
  page,
  count,
  total,
  onPageChange,
}: {
  readonly page: number;
  readonly count: number;
  /** The words of the whole count, such as «25 campos dudosos». */
  readonly total: string;
  readonly onPageChange: (page: number) => void;
}): ReactNode {
  const pages = Math.ceil(count / PAGE_SIZE);
  return (
    <>
      <span>
        {PAGES.range((page - 1) * PAGE_SIZE + 1, Math.min(page * PAGE_SIZE, count), total)}
      </span>
      {pages > 1 ? <Pagination page={page} pageCount={pages} onPageChange={onPageChange} /> : null}
    </>
  );
}

// The heading and the tabs that every tab keeps.
function Frame({
  props,
  action,
  children,
}: {
  readonly props: ListProps;
  readonly action: ReactNode;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <div className="sequences">
      <PageHeader
        title={LIST.title}
        description={LIST.subtitle(surveyName(props.names, props.query))}
        actions={action}
      />
      <div className="seq-sheet">
        <ViewTabs value={props.tab} onValueChange={props.onTab} />
        {children}
      </div>
    </div>
  );
}

function PartitionButton({
  label,
  onClick,
  disabled,
}: {
  readonly label: string;
  readonly onClick: () => void;
  readonly disabled: boolean;
}): ReactNode {
  return (
    <Button
      variant={ButtonVariant.Soft}
      icon={<Glyph name="scissors" />}
      disabled={disabled}
      onClick={onClick}
    >
      {label}
    </Button>
  );
}

function OpenButton({
  sequence,
  label,
  onOpen,
}: {
  readonly sequence: string;
  readonly label: string;
  readonly onOpen: () => void;
}): ReactNode {
  return (
    <button
      type="button"
      className="seq-open"
      aria-label={label}
      onClick={() => {
        onOpen();
        openSequence(sequence);
      }}
    >
      <Glyph name="chevron-right" />
    </button>
  );
}

function lineColumns(
  props: ListProps,
  list: Schemas['SequenceList'],
  batches: ReadonlyMap<string, Schemas['BatchSummary']>,
  lines: readonly Schemas['SequenceLine'][],
): readonly DataColumn<Schemas['SequenceLine']>[] {
  const { names } = props;
  const fieldName = (field: string): string => names.fields.get(field) ?? UNNAMED.field;
  return [
    {
      key: 'code',
      header: TABLE.code,
      width: 200,
      render: (line) => (
        <>
          <span className="data-cell__main">{line.code}</span>
          <span className="data-cell__sub">{TABLE.media(line.media.length)}</span>
        </>
      ),
    },
    {
      key: 'station',
      header: TABLE.station,
      width: 140,
      render: (line) => (
        <>
          <span className="data-cell__main">{stationCode(names, line.station)}</span>
          <span className="data-cell__sub">{cameraName(names, line.camera)}</span>
        </>
      ),
    },
    {
      key: 'when',
      header: TABLE.when,
      width: 130,
      render: (line) => (
        <>
          <span className="data-cell__main">{cameraDay(line.captured_at)}</span>
          <span className="data-cell__sub">{cameraTime(line.captured_at)}</span>
        </>
      ),
    },
    {
      key: 'proposal',
      header: TABLE.proposal,
      width: 170,
      render: (line) =>
        line.best_proposal === null ? (
          <span className="data-cell__sub">{TABLE.noProposal}</span>
        ) : (
          <>
            <span className="data-cell__main">{line.best_proposal.value}</span>
            <Badge tone={BadgeTone.Warning}>{confidenceWords(line.best_proposal.confidence)}</Badge>
            {list.current_model_untested ? (
              <span className="data-cell__sub">{TABLE.untested}</span>
            ) : null}
          </>
        ),
    },
    {
      key: 'fields',
      header: TABLE.fields,
      width: 180,
      render: (line) =>
        fieldStateLines(line.field_states, fieldName).map((text) => (
          <span key={text} className="data-cell__sub">
            {text}
          </span>
        )),
    },
    {
      key: 'batch',
      header: TABLE.batch,
      width: 190,
      render: (line) => {
        const batch = line.open_batch === null ? undefined : batches.get(line.open_batch);
        if (line.open_batch === null) {
          return <span className="data-cell__sub">{TABLE.noBatch}</span>;
        }
        return (
          <>
            <span className="data-cell__main">{batch?.code ?? TABLE.none}</span>
            <span className="data-cell__sub">
              {peopleWords(
                (batch?.holders ?? []).map(
                  (person) => names.people.get(person)?.full_name ?? UNNAMED.person,
                ),
              )}
            </span>
          </>
        );
      },
    },
    {
      key: 'doubts',
      header: TABLE.doubts,
      width: 130,
      render: (line) =>
        line.doubtful_fields.length === 0
          ? TABLE.none
          : line.doubtful_fields.map(fieldName).join(', '),
    },
    {
      key: 'open',
      header: TABLE.open,
      headerHidden: true,
      width: 60,
      render: (line) => (
        <OpenButton
          sequence={line.sequence}
          label={TABLE.openSequence(line.code)}
          onOpen={() => {
            props.onOpen({ order: lines.map((each) => each.sequence) });
          }}
        />
      ),
    },
  ];
}

// E1: what leaves the rows out, and a way to take it off with the other choices kept.
function LeftOut({
  title,
  text,
  chip,
  onRemove,
}: {
  readonly title: string;
  readonly text: string;
  /** The words of the filter to take off, or undefined when no filter can be named. */
  readonly chip: string | undefined;
  readonly onRemove: () => void;
}): ReactNode {
  return (
    <EmptyState
      icon={<Glyph name="search" />}
      title={title}
      headingLevel={2}
      action={
        chip === undefined ? undefined : (
          <Button
            variant={ButtonVariant.Secondary}
            icon={<Glyph name="close" />}
            onClick={onRemove}
          >
            {FILTERS.remove(chip)}
          </Button>
        )
      }
    >
      {text}
    </EmptyState>
  );
}

function NothingMatches({
  nothing,
  props,
  label,
}: {
  readonly nothing: Schemas['NothingMatches'];
  readonly props: ListProps;
  readonly label: string | undefined;
}): ReactNode {
  return (
    <LeftOut
      title={TABLE.nothingTitle}
      text={
        label === undefined ? TABLE.emptyScope : TABLE.leftOut(label, nothing.matches_without_it)
      }
      chip={label}
      onRemove={() => {
        props.onQuery(withoutFilter(props.query, nothing.filter_leaving_out_most));
      }}
    />
  );
}

function AllTab(props: ListProps): ReactNode {
  const api = useLocalApi();
  const { coordinator, names, query } = props;
  const [page, setPage] = usePage(JSON.stringify(query));
  const [cutting, setCutting] = useState(false);
  const listing = useLoaded(() => readListing(api, coordinator, query), JSON.stringify(query));
  const imports = useLoaded(() => readImports(api, coordinator, query.survey), query.survey ?? '');
  const list = listing.kind === 'ready' ? listing.value.list : undefined;
  const batches = listing.kind === 'ready' ? listing.value.batches : new Map();
  const imported = imports.kind === 'ready' ? imports.value : [];
  const cards = cardCodes(imported, names);
  const applied = appliedFilters(query, names, batches, cards);
  const lines = list?.lines ?? [];
  const pages = Math.max(1, Math.ceil(lines.length / PAGE_SIZE));
  const { nothing_matches: nothing } = list ?? { nothing_matches: null };
  const answered = query.answeredBy;
  return (
    <Frame
      props={props}
      action={
        <PartitionButton
          label={LIST.partition}
          disabled={lines.length === 0}
          onClick={() => {
            setCutting(true);
          }}
        />
      }
    >
      <Filters
        query={query}
        names={names}
        batches={batches}
        cards={cards}
        deployments={deploymentCodes(imported, names)}
        onChange={props.onQuery}
      />
      {answered === undefined ? null : (
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="eye" />}
          onClick={() => {
            props.onReadPerson(answered);
          }}
        >
          {TABLE.readAnswers(names.people.get(answered)?.full_name ?? UNNAMED.person)}
        </Button>
      )}
      {listing.kind === 'failed' ? <p role="alert">{listing.message}</p> : null}
      {list === undefined ? (
        <p role="status">{listing.kind === 'loading' ? LIST.loading : ''}</p>
      ) : (
        <DataTable
          title={TABLE.count(list.match_count)}
          description={
            <span className="seq-figures">
              <Badge tone={BadgeTone.Info}>{TABLE.withProposal(list.with_proposals)}</Badge>
              <Badge tone={BadgeTone.Neutral}>{TABLE.inOpenBatch(list.in_open_batch)}</Badge>
              <Badge tone={BadgeTone.Warning}>{TABLE.doubtful(list.with_doubtful_fields)}</Badge>
            </span>
          }
          tools={
            <SelectField
              label={FILTERS.order}
              labelHidden
              options={Object.entries(ORDERS).map(([value, label]) => ({
                value,
                label: `${FILTERS.order}: ${label}`,
              }))}
              value={query.order}
              onValueChange={(order) => {
                props.onQuery({ ...query, order: order as Schemas['SequenceOrder'] });
              }}
            />
          }
          columns={lineColumns(props, list, batches, lines)}
          rows={pageOf(lines, page)}
          rowKey={(line) => line.sequence}
          empty={
            nothing === null ? null : (
              <NothingMatches
                nothing={nothing}
                props={props}
                label={applied.find((each) => each.name === nothing.filter_leaving_out_most)?.label}
              />
            )
          }
          footer={
            <>
              <span>{TABLE.footer(lines.length, ORDERED_BY[query.order])}</span>
              {pages === 1 ? null : (
                <Pagination page={page} pageCount={pages} onPageChange={setPage} />
              )}
            </>
          }
        />
      )}
      {cutting ? (
        <PartitionDialog
          coordinator={coordinator}
          query={query}
          applied={applied}
          names={names}
          doubt={undefined}
          onClose={() => {
            setCutting(false);
          }}
        />
      ) : null}
    </Frame>
  );
}

// Where a doubtful field waits, naming the review batch that holds it.
function holdingWords(line: Schemas['DoubtfulFieldLine'], queue: Queue): string {
  switch (line.holding) {
    case 'HeldByOpenReviewBatch': {
      const code = queue.batches.get(line.review_batch ?? '')?.code;
      return code === undefined ? QUEUE.heldUnnamed : QUEUE.held(code);
    }
    case 'NeedsAnotherExpert':
      return QUEUE.another;
    case 'WaitingOutsideBatch':
      return QUEUE.waitingOutside;
  }
}

interface QueueLine {
  readonly line: Schemas['DoubtfulFieldLine'];
  readonly place: FieldPlace;
  // The core sends one line for each waiting entry, and a field may have several for one reason,
  // such as two experts’ doubts raised in an analysis (D-1014). No part of a line names its entry,
  // so the place in the core’s queue does. Her search and the pages leave that place unchanged.
  readonly position: number;
}

function queueColumns(
  props: ListProps,
  queue: Queue,
  shown: readonly QueueLine[],
  now: number,
): readonly DataColumn<QueueLine>[] {
  const fieldName = (field: string): string => props.names.fields.get(field) ?? UNNAMED.field;
  return [
    {
      key: 'sequence',
      header: QUEUE.sequence,
      width: 200,
      render: ({ place }) => <span className="data-cell__main">{place.code}</span>,
    },
    {
      key: 'field',
      header: QUEUE.field,
      width: 150,
      render: ({ place }) => fieldName(place.field),
    },
    {
      key: 'reason',
      header: QUEUE.reason,
      width: 250,
      render: ({ line }) => <Badge tone={BadgeTone.Warning}>{REASONS[line.reason]}</Badge>,
    },
    {
      key: 'since',
      header: QUEUE.since,
      width: 150,
      render: ({ line }) => dayOf(new Date(now - millisecondsOf(line.waiting_for)).toISOString()),
    },
    {
      key: 'where',
      header: QUEUE.where,
      width: 250,
      render: ({ line }) => holdingWords(line, queue),
    },
    {
      key: 'open',
      header: TABLE.open,
      headerHidden: true,
      width: 60,
      render: ({ place }) => (
        <OpenButton
          sequence={place.sequence}
          label={QUEUE.openField(place.code, fieldName(place.field))}
          onOpen={() => {
            props.onOpen({
              order: [...new Set(shown.map((each) => each.place.sequence))],
              marked: { sequence: place.sequence, field: place.field },
            });
          }}
        />
      ),
    },
  ];
}

function QueueTab(props: ListProps & { readonly now: number }): ReactNode {
  const api = useLocalApi();
  const { coordinator, names, query, now } = props;
  const [doubt, setDoubt] = useState<Omit<Doubt, 'code'>>({
    reason: undefined,
    field: undefined,
  });
  const [code, setCode] = useState('');
  const [cutting, setCutting] = useState(false);
  const loaded = useLoaded(
    () => readQueue(api, coordinator, query, doubt),
    JSON.stringify([query, doubt]),
  );
  const queue = loaded.kind === 'ready' ? loaded.value : undefined;
  const sought = code.trim().toLocaleLowerCase('es');
  const placed =
    queue?.queue.lines.flatMap((line, position) => {
      const place = queue.places.get(line.sequence_field);
      return place === undefined ? [] : [{ line, place, position }];
    }) ?? [];
  const shown = placed.filter((each) => each.place.code.toLocaleLowerCase('es').includes(sought));
  const [page, setPage] = usePage(JSON.stringify([query, doubt, sought]));
  const nothing = queue?.queue.nothing_matches;
  const narrowed: Readonly<Record<string, string>> = { reason: QUEUE.reason, field: QUEUE.field };
  const label = nothing?.filter_leaving_out_most
    ? narrowed[nothing.filter_leaving_out_most]
    : undefined;
  const outside = shown.filter((each) => each.line.holding === 'WaitingOutsideBatch').length;
  return (
    <Frame
      props={props}
      action={
        <PartitionButton
          label={LIST.reviewPartition}
          disabled={shown.length === 0}
          onClick={() => {
            setCutting(true);
          }}
        />
      }
    >
      <div className="seq-filters__row">
        <SearchField
          label={FILTERS.code}
          value={code}
          onChange={(event) => {
            setCode(event.target.value);
          }}
        />
        <FilterMenu
          label={
            doubt.reason === undefined ? QUEUE.reason : `${QUEUE.reason}: ${REASONS[doubt.reason]}`
          }
          namesChoice
          options={Object.entries(REASONS).map(([value, text]) => ({ value, label: text }))}
          selected={doubt.reason === undefined ? [] : [doubt.reason]}
          onSelectedChange={(selected) => {
            const reason = selected.find((each) => each !== doubt.reason);
            setDoubt({ ...doubt, reason: reason as Schemas['ReviewReason'] | undefined });
          }}
        />
        <FilterMenu
          label={
            doubt.field === undefined
              ? QUEUE.field
              : `${QUEUE.field}: ${names.fields.get(doubt.field) ?? UNNAMED.field}`
          }
          namesChoice
          options={[...names.fields].map(([value, text]) => ({ value, label: text }))}
          selected={doubt.field === undefined ? [] : [doubt.field]}
          onSelectedChange={(selected) => {
            setDoubt({ ...doubt, field: selected.find((each) => each !== doubt.field) });
          }}
        />
        <FilterMenu
          label={
            query.stations.length === 0
              ? FILTERS.stations
              : `${FILTERS.stations}: ${query.stations
                  .map((station) => names.stations.get(station) ?? '')
                  .join(', ')}`
          }
          namesChoice
          options={[...names.stations].map(([value, text]) => ({ value, label: text }))}
          selected={query.stations}
          onSelectedChange={(stations) => {
            props.onQuery(withStations(query, stations));
          }}
        />
        {query.deployments.length === 0 ? null : (
          <Button
            variant={ButtonVariant.Secondary}
            icon={<Glyph name="close" />}
            onClick={() => {
              props.onQuery(withDeployments(query, []));
            }}
          >
            {FILTERS.removeDeployments}
          </Button>
        )}
        {query.from === '' && query.to === '' ? null : (
          <Button
            variant={ButtonVariant.Secondary}
            icon={<Glyph name="close" />}
            onClick={() => {
              props.onQuery({ ...query, from: '', to: '' });
            }}
          >
            {FILTERS.removePeriod}
          </Button>
        )}
      </div>
      {loaded.kind === 'failed' ? <p role="alert">{loaded.message}</p> : null}
      {queue === undefined ? (
        <p role="status">{loaded.kind === 'loading' ? LIST.loading : ''}</p>
      ) : (
        <DataTable
          title={QUEUE.count(shown.length)}
          description={
            <span className="seq-figures">
              <Badge tone={BadgeTone.Neutral}>{QUEUE.outside(outside)}</Badge>
              <span>{QUEUE.note}</span>
            </span>
          }
          columns={queueColumns(props, queue, shown, now)}
          rows={pageOf(shown, page)}
          rowKey={(row) => String(row.position)}
          footer={
            shown.length === 0 ? undefined : (
              <PagedFooter
                page={page}
                count={shown.length}
                total={QUEUE.count(shown.length)}
                onPageChange={setPage}
              />
            )
          }
          empty={
            placed.length > 0 ? (
              // The queue has lines, so only her search leaves them out.
              <LeftOut
                title={QUEUE.nothingTitle}
                text={QUEUE.leftOut(`${FILTERS.code}: ${code.trim()}`, placed.length)}
                chip={`${FILTERS.code}: ${code.trim()}`}
                onRemove={() => {
                  setCode('');
                }}
              />
            ) : (
              <LeftOut
                title={QUEUE.nothingTitle}
                text={
                  !nothing || label === undefined
                    ? TABLE.emptyScope
                    : QUEUE.leftOut(label, nothing.matches_without_it)
                }
                chip={label}
                onRemove={() => {
                  setDoubt({ ...doubt, [nothing?.filter_leaving_out_most ?? '']: undefined });
                }}
              />
            )
          }
        />
      )}
      {cutting ? (
        <PartitionDialog
          coordinator={coordinator}
          query={query}
          // The list's filters play no part here, so only the code of the queue can stay behind.
          applied={appliedFilters({ ...EMPTY_QUERY, code }, names, new Map(), new Map())}
          names={names}
          doubt={{ ...doubt, code }}
          onClose={() => {
            setCutting(false);
          }}
        />
      ) : null}
    </Frame>
  );
}

function cardColumns(
  props: ListProps,
  onSee: (card: string) => void,
): readonly DataColumn<Schemas['ImportedCard']>[] {
  const { names } = props;
  const code = (card: Schemas['ImportedCard']): string =>
    names.deployments.get(card.deployment) ?? TABLE.none;
  return [
    {
      key: 'card',
      header: IMPORTS.card,
      width: 170,
      render: (card) => (
        <>
          <span className="data-cell__main">{code(card)}</span>
          <span className="data-cell__sub">{names.places.get(card.deployment)}</span>
        </>
      ),
    },
    {
      key: 'period',
      header: IMPORTS.period,
      width: 170,
      render: (card) => `${cameraDay(card.period_start)} – ${cameraDay(card.period_end)}`,
    },
    {
      key: 'imported',
      header: IMPORTS.imported,
      width: 260,
      render: (card) => (
        <>
          <span className="data-cell__main">
            {`${dayOf(card.imported_at)} · ${names.people.get(card.imported_by)?.full_name ?? UNNAMED.person}`}
          </span>
          <span className="data-cell__sub">{IMPORTS.computer(card.computer)}</span>
        </>
      ),
    },
    { key: 'sequences', header: IMPORTS.sequences, width: 100, render: (card) => card.sequences },
    {
      key: 'unverified',
      header: IMPORTS.unverified,
      width: 140,
      render: (card) =>
        card.media_unverified === 0 ? (
          card.media_unverified
        ) : (
          <Badge tone={BadgeTone.Warning}>{IMPORTS.unverifiedCount(card.media_unverified)}</Badge>
        ),
    },
    {
      key: 'model',
      header: IMPORTS.model,
      width: 180,
      render: (card) =>
        card.model_run === null ? (
          <Badge tone={BadgeTone.Neutral}>{IMPORTS.notRun}</Badge>
        ) : (
          RUNS[card.model_run]
        ),
    },
    {
      key: 'see',
      header: IMPORTS.see,
      headerHidden: true,
      width: 100,
      render: (card) => (
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="chevron-right" />}
          aria-label={IMPORTS.seeCard(code(card))}
          onClick={() => {
            onSee(card.card);
          }}
        >
          {IMPORTS.see}
        </Button>
      ),
    },
  ];
}

function ImportsTab(props: ListProps): ReactNode {
  const api = useLocalApi();
  const { coordinator, names, query } = props;
  const [sought, setSought] = useState('');
  const loaded = useLoaded(() => readImports(api, coordinator, query.survey), query.survey ?? '');
  const all = loaded.kind === 'ready' ? loaded.value : [];
  const needle = sought.trim().toLocaleLowerCase('es');
  const cards = all.filter((card) =>
    (names.deployments.get(card.deployment) ?? '').toLocaleLowerCase('es').includes(needle),
  );
  const [page, setPage] = usePage(JSON.stringify([query.survey, needle]));
  const chip = `${IMPORTS.search}: ${sought.trim()}`;
  return (
    <Frame props={props} action={null}>
      <div className="seq-filters__row">
        <SearchField
          label={IMPORTS.search}
          value={sought}
          onChange={(event) => {
            setSought(event.target.value);
          }}
        />
        <SelectField
          label={FILTERS.survey}
          labelHidden
          options={names.surveys.map((each) => ({
            value: each.survey,
            label: `${FILTERS.survey}: ${each.name}`,
          }))}
          value={query.survey}
          onValueChange={(survey) => {
            props.onQuery(ofSurvey(query, survey));
          }}
        />
      </div>
      {loaded.kind === 'failed' ? <p role="alert">{loaded.message}</p> : null}
      {loaded.kind !== 'ready' ? (
        <p role="status">{loaded.kind === 'loading' ? LIST.loading : ''}</p>
      ) : (
        <DataTable
          title={IMPORTS.count(cards.length)}
          description={IMPORTS.note}
          columns={cardColumns(props, (card) => {
            // The card is the whole scope of what she asks next (UC-52 V1).
            props.onQuery({ ...EMPTY_QUERY, survey: query.survey, card });
            props.onTab('all');
          })}
          rows={pageOf(cards, page)}
          rowKey={(card) => card.card}
          footer={
            cards.length === 0 ? undefined : (
              <PagedFooter
                page={page}
                count={cards.length}
                total={IMPORTS.count(cards.length)}
                onPageChange={setPage}
              />
            )
          }
          empty={
            all.length > 0 ? (
              <LeftOut
                title={IMPORTS.nothingTitle}
                text={IMPORTS.leftOut(chip, all.length)}
                chip={chip}
                onRemove={() => {
                  setSought('');
                }}
              />
            ) : (
              <EmptyState icon={<Glyph name="upload" />} title={IMPORTS.empty} headingLevel={2}>
                {LIST.noSurvey}
              </EmptyState>
            )
          }
        />
      )}
    </Frame>
  );
}

/**
 * Draws the tab she chose.
 *
 * @param props - What the tabs share, and the time the review queue counts back from.
 * @returns The list page.
 */
export function ListPage(props: ListProps & { readonly now: number }): ReactNode {
  switch (props.tab) {
    case 'all':
      return <AllTab {...props} />;
    case 'queue':
      return <QueueTab {...props} />;
    case 'imports':
      return <ImportsTab {...props} />;
  }
}
