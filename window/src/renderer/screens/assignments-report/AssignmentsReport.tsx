/**
 * The screen «Seguimiento del trabajo» of the Figma (frames 52:3857 and 934:152601): the
 * assignments by batch or by person, with their history, and the way into the acts of UC-07
 * (UC-42). The screen records nothing and offers no file, because the list carries people's
 * names (D-857).
 */

import { DropdownMenu } from 'radix-ui';
import { type MouseEvent, type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { type SignedInPerson, useSignedInPerson } from '../../api/sign-in.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { Avatar, AvatarTone } from '../../components/Avatar.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { DataTable, type DataColumn, Pagination } from '../../components/DataTable.tsx';
import { Dots } from '../../components/Dots.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { ProgressBar } from '../../components/ProgressBar.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { IdleDaysDialog } from '../assign-batches/IdleDaysDialog.tsx';
import { type Act, PersonActDialog } from '../assign-batches/PersonActDialog.tsx';
import type { Person } from '../assign-batches/reads.ts';
import { IDLE, PEOPLE, SILENT } from '../assign-batches/texts.ts';
import { WindowLayout } from '../../shell/layout.ts';
import { useWindowLayout } from '../../shell/use-window-layout.ts';
import { pageOf, PAGE_SIZE } from '../batches/follow-view.ts';
import { STATE_TEXTS } from '../hand-back/texts.ts';
import { ROLE_NAMES } from '../people/texts.ts';
import { ChoiceFilter } from './ChoiceFilter.tsx';
import { readActedBatch, readOfflineWarning, readReport, type Report } from './reads.ts';
import { BANNERS, KIND_TEXTS, MENU, REPORT, ROW } from './texts.ts';
import {
  EVERY_ASSIGNMENT,
  longestSilent,
  matchesSearch,
  monthChoices,
  noticeAfter,
  progressWords,
  reportDay,
  reportLines,
  type ReportLine,
  type ReportQuery,
  shortDay,
  silentSince,
  timeLeft,
} from './view.ts';
import './report.css';

type Schemas = components['schemas'];
type Row = Schemas['AssignmentRow'];

const TONES = [
  AvatarTone.Violet,
  AvatarTone.Amber,
  AvatarTone.Blue,
  AvatarTone.Leaf,
  AvatarTone.Red,
];

const STATE_TONES: Readonly<Record<Schemas['AssignmentState'], BadgeTone>> = {
  Issued: BadgeTone.Info,
  'Being worked': BadgeTone.Warning,
  Complete: BadgeTone.Success,
  'Handed back': BadgeTone.Neutral,
  Reassigned: BadgeTone.Neutral,
  Cancelled: BadgeTone.Neutral,
};

const STATES = Object.keys(STATE_TONES) as Schemas['AssignmentState'][];

// The roles that work batches: a coordinator may also annotate, so her name takes only these
// (UC-42 main.2).
const WORKING_ROLES: readonly Schemas['Role'][] = ['annotator', 'specialist', 'expert'];

// The widths in px of the columns. The wide ones keep the progress beside its bar, as frame
// 52:3857 draws it. The medium ones give each column the room of its longest word or pill, so
// that no text covers the next at 1024 px (D-1117).
const WIDE_COLUMNS = {
  batch: 176,
  person: 145,
  kind: 90,
  state: 130,
  progress: 210,
  issued: 170,
  last: 142,
  actions: 65,
};
const MEDIUM_COLUMNS: typeof WIDE_COLUMNS = {
  batch: 160,
  person: 118,
  kind: 80,
  state: 120,
  progress: 134,
  issued: 90,
  last: 128,
  actions: 56,
};

/** An act that she started from a row or from the band. */
interface Acting {
  readonly act: Act;
  readonly row: Row;
  readonly batch: string;
  /** The control that started the act, which gets the focus back. */
  readonly opener: HTMLElement | null;
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * @returns The screen.
 */
export function AssignmentsReportScreen(): ReactNode {
  return <AssignmentsReport person={useSignedInPerson()} />;
}

/** Whom the screen serves. */
export interface AssignmentsReportProps {
  /** The person who uses PACHA, or none before she enters with her account. */
  readonly person: SignedInPerson | undefined;
  /** The computer's day, which only words dates and months; a story sets it. */
  readonly today?: Date | undefined;
}

/**
 * Draws the report.
 *
 * @param props - The person and the day.
 * @returns The screen.
 */
export function AssignmentsReport({ person, today }: AssignmentsReportProps): ReactNode {
  if (person === undefined) {
    return (
      <div className="report">
        <PageHeader title={REPORT.title} description={REPORT.signIn} />
      </div>
    );
  }
  return <Following person={person} today={today ?? new Date()} />;
}

// The name, in lower case, of the first of these roles that the person holds.
function roleAmong(
  person: Person | undefined,
  fitting: readonly Schemas['Role'][],
): string | undefined {
  const role = fitting.find((each) => person?.roles.includes(each));
  return role === undefined ? undefined : ROLE_NAMES[role].toLocaleLowerCase('es');
}

// The role of one person that fits the kind of work.
function roleOf(person: Person | undefined, kind: Schemas['AssignmentKind']): string | undefined {
  return roleAmong(person, kind === 'annotation' ? ['annotator'] : ['specialist', 'expert']);
}

// A name with its role, as «Sara Lim (especialista)», or the name alone when no role is known.
function withRole(name: string, role: string | undefined): string {
  return role === undefined ? name : `${name} (${role})`;
}

function Following({
  person,
  today,
}: {
  readonly person: SignedInPerson;
  readonly today: Date;
}): ReactNode {
  const api = useLocalApi();
  const coordinator = person.person;
  const [query, setQuery] = useState<ReportQuery>(EVERY_ASSIGNMENT);
  const [search, setSearch] = useState('');
  const [silentOnly, setSilentOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [acting, setActing] = useState<Acting>();
  const [notice, setNotice] = useState<string>();
  const [idle, setIdle] = useState(false);
  const [revision, setRevision] = useState(0);
  const read = useLoaded(
    () => readReport(api, coordinator, query),
    `${coordinator} ${JSON.stringify(query)} ${String(revision)}`,
  );
  const warning = useLoaded(
    () => readOfflineWarning(api, person, today),
    `${coordinator} ${String(revision)}`,
  );
  const shown = read.kind === 'ready' ? read.value : undefined;
  const reload = (): void => {
    setRevision(revision + 1);
  };
  const ask = (change: Partial<ReportQuery>): void => {
    setQuery({ ...query, ...change });
    setPage(1);
  };
  const start = (act: Act, row: Row, opener: HTMLElement | null): void => {
    if (row.batch_id !== null) {
      setNotice(undefined);
      setActing({ act, row, batch: row.batch_id, opener });
    }
  };
  const actions = (
    <Button
      variant={ButtonVariant.Soft}
      icon={<Glyph name="clock" />}
      onClick={() => {
        setIdle(true);
      }}
    >
      {IDLE.open}
    </Button>
  );
  return (
    <div className="report">
      <PageHeader title={REPORT.title} description={REPORT.description} actions={actions} />
      {warning.kind === 'ready' && warning.value !== null ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="wifi-slash" />} role="status">
          {warning.value}
        </Banner>
      ) : null}
      {notice === undefined ? null : (
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />} role="status">
          {notice}
        </Banner>
      )}
      {acting === undefined || shown === undefined ? null : (
        <ActFlow
          coordinator={coordinator}
          acting={acting}
          people={shown.people}
          onBack={() => {
            setActing(undefined);
          }}
          onDone={() => {
            // The act counts when its record arrives, so the list may still show the old
            // assignment (D-370).
            setNotice(noticeAfter(acting.act));
            setActing(undefined);
            reload();
          }}
        />
      )}
      {idle ? (
        <IdleDaysDialog
          coordinator={coordinator}
          onClose={() => {
            setIdle(false);
          }}
          onSaved={() => {
            setIdle(false);
            setNotice(IDLE.saved);
            reload();
          }}
        />
      ) : null}
      {read.kind === 'loading' ? <p role="status">{REPORT.loading}</p> : null}
      {read.kind === 'failed' ? (
        <>
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {read.message}
          </Banner>
          <Button variant={ButtonVariant.Soft} onClick={reload}>
            {REPORT.retry}
          </Button>
        </>
      ) : null}
      {shown === undefined || read.kind !== 'ready' ? null : (
        <>
          <SilentBand report={shown} today={today} onReplace={start} />
          <ReportTable
            report={shown}
            query={query}
            onAsk={ask}
            search={search}
            onSearch={(typed) => {
              setSearch(typed);
              setPage(1);
            }}
            silentOnly={silentOnly}
            onSilentOnly={(pressed) => {
              setSilentOnly(pressed);
              setPage(1);
            }}
            page={page}
            onPage={setPage}
            today={today}
            onAct={start}
          />
        </>
      )}
    </div>
  );
}

// The band of the longest silence, which names the assignment and offers to replace (UC-07 V6).
// PACHA changes nothing by itself (D-519). An escalation without a batch has no dialog to open,
// so the band skips it.
function SilentBand({
  report,
  today,
  onReplace,
}: {
  readonly report: Report;
  readonly today: Date;
  readonly onReplace: (act: Act, row: Row, opener: HTMLElement | null) => void;
}): ReactNode {
  const silent = longestSilent(report.every.filter((row) => row.batch_id !== null));
  if (silent === undefined) {
    return null;
  }
  return (
    <Banner tone={BannerTone.Warning} icon={<Glyph name="clock" />}>
      <div className="report-silent">
        <span>
          <strong>
            {SILENT.title(silent.person, silent.batch, shortDay(silentSince(silent), today))}
          </strong>
          <span className="report-silent__note">{BANNERS.silentNote}</span>
        </span>
        <Button
          variant={ButtonVariant.Secondary}
          icon={<Glyph name="arrow-right" />}
          onClick={(event: MouseEvent<HTMLButtonElement>) => {
            onReplace('replace', silent, event.currentTarget);
          }}
        >
          {PEOPLE.replace(silent.person)}
        </Button>
      </div>
    </Banner>
  );
}

// The dialog of an act needs the batch, which the report's rows do not carry.
function ActFlow({
  coordinator,
  acting,
  people,
  onBack,
  onDone,
}: {
  readonly coordinator: PersonId;
  readonly acting: Acting;
  readonly people: ReadonlyMap<string, Person>;
  readonly onBack: () => void;
  readonly onDone: () => void;
}): ReactNode {
  const api = useLocalApi();
  const read = useLoaded(
    () => readActedBatch(api, coordinator, acting.batch),
    `${acting.row.assignment} ${acting.act}`,
  );
  if (read.kind === 'loading') {
    return null;
  }
  if (read.kind === 'failed') {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
        <div className="report-silent">
          <span>{read.message}</span>
          <Button variant={ButtonVariant.Soft} onClick={onBack}>
            {REPORT.close}
          </Button>
        </div>
      </Banner>
    );
  }
  return (
    <PersonActDialog
      coordinator={coordinator}
      batch={read.value}
      act={acting.act}
      assignment={{ assignment: acting.row.assignment, holder: acting.row.holder }}
      people={people}
      holders={read.value.holders}
      opener={acting.opener}
      onBack={onBack}
      onDone={onDone}
    />
  );
}

// The menu of a row. Its acts follow the state (UC-42 V2): a working assignment is replaced or
// cancelled, and a Complete one has its answers discarded. An escalation has no field of a batch
// to discard, and one without a batch has no dialog to open.
function RowMenu({
  row,
  onAct,
}: {
  readonly row: Row;
  readonly onAct: (act: Act, row: Row, opener: HTMLElement | null) => void;
}): ReactNode {
  // The trigger as state, so the item handlers hold the element and read no ref while drawing.
  const [trigger, setTrigger] = useState<HTMLButtonElement | null>(null);
  const working = row.state === 'Issued' || row.state === 'Being worked';
  const discardable = row.state === 'Complete' && row.kind !== 'escalation';
  if (row.batch_id === null || !(working || row.state === 'Complete')) {
    return null;
  }
  const batch = row.batch_id;
  const note = working ? MENU.note : discardable ? MENU.discardNote : undefined;
  const item = (text: string, icon: 'user-switch' | 'prohibit' | 'trash', act: Act): ReactNode => (
    <DropdownMenu.Item
      className={act === 'replace' ? 'menu__item' : 'menu__item report-menu__danger'}
      onSelect={() => {
        onAct(act, row, trigger);
      }}
    >
      <Glyph name={icon} />
      {text}
    </DropdownMenu.Item>
  );
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger
        ref={setTrigger}
        className="report-more"
        aria-label={ROW.acts(row.person, row.batch)}
      >
        <Dots />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className="menu report-menu" align="end" sideOffset={6}>
          {working ? item(MENU.replace(row.person), 'user-switch', 'replace') : null}
          {working ? item(MENU.cancel, 'prohibit', 'cancel') : null}
          {discardable ? item(MENU.discard, 'trash', 'discard') : null}
          {note === undefined ? null : (
            <DropdownMenu.Separator className="report-menu__separator" />
          )}
          <DropdownMenu.Item
            className="menu__item"
            onSelect={() => {
              window.location.hash = `#/lotes/${batch}`;
            }}
          >
            <Glyph name="arrow-right" />
            {MENU.see(row.batch)}
          </DropdownMenu.Item>
          {note === undefined ? null : <p className="report-menu__note">{note}</p>}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function columnsOf(
  report: Report,
  widths: typeof WIDE_COLUMNS,
  today: Date,
  onAct: (act: Act, row: Row, opener: HTMLElement | null) => void,
): DataColumn<ReportLine>[] {
  const holders = [...new Set(report.every.map((row) => row.holder))].sort();
  const assignment = (render: (row: Row) => ReactNode) => (line: ReportLine) =>
    line.kind === 'assignment' ? render(line.row) : null;
  return [
    {
      key: 'batch',
      header: REPORT.columns.batch,
      width: widths.batch,
      render: (line) =>
        line.kind === 'history' ? (
          <span className="report-cell">
            <strong>{line.code}</strong>
          </span>
        ) : (
          <span className="report-cell">
            <strong>{line.row.batch === '' ? ROW.escalated : line.row.batch}</strong>
            {line.row.kind === 'review' ? (
              <Badge tone={BadgeTone.Violet}>{ROW.review(line.row.progress.total)}</Badge>
            ) : (
              <span className="report-muted">
                {line.row.kind === 'escalation'
                  ? ROW.escalation(line.row.progress.total)
                  : ROW.annotationBatch}
              </span>
            )}
          </span>
        ),
    },
    {
      key: 'person',
      header: REPORT.columns.person,
      width: widths.person,
      render: assignment((row) => {
        const role = roleOf(report.people.get(row.holder), row.kind);
        return (
          <span className="report-person">
            <Avatar
              name={row.person}
              tone={TONES[holders.indexOf(row.holder) % TONES.length] ?? AvatarTone.Leaf}
              size={32}
              decorative
            />
            <span className="report-cell">
              <strong>{row.person}</strong>
              {role === undefined ? null : <span className="report-muted">{role}</span>}
            </span>
          </span>
        );
      }),
    },
    {
      key: 'kind',
      header: REPORT.columns.kind,
      width: widths.kind,
      render: assignment((row) => KIND_TEXTS[row.kind]),
    },
    {
      key: 'state',
      header: REPORT.columns.state,
      width: widths.state,
      render: assignment((row) => (
        <Badge
          tone={STATE_TONES[row.state]}
          icon={row.state === 'Complete' ? <Glyph name="check" /> : undefined}
        >
          {STATE_TEXTS[row.state]}
        </Badge>
      )),
    },
    {
      key: 'progress',
      header: REPORT.columns.progress,
      width: widths.progress,
      render: assignment((row) => (
        <span className="report-progress">
          <ProgressBar
            label={`${REPORT.columns.progress}: ${row.person}`}
            done={row.progress.answered}
            total={row.progress.total}
          />
          <span>{progressWords(row.kind, row.progress)}</span>
        </span>
      )),
    },
    {
      key: 'issued',
      header: REPORT.columns.issued,
      width: widths.issued,
      // A person who took the batch from the offer issued it herself (UC-42 main.2).
      render: assignment(
        (row) =>
          `${row.issued_by === row.person ? ROW.fromOffer : row.issued_by} · ${shortDay(row.issued_on, today)}`,
      ),
    },
    {
      key: 'last',
      header: REPORT.columns.last,
      width: widths.last,
      render: assignment((row) => (
        <span className="report-cell">
          {row.past_notice ? (
            <>
              <Badge tone={BadgeTone.Warning} icon={<Glyph name="clock" />}>
                {ROW.silent}
              </Badge>
              <span className="report-muted">{ROW.since(shortDay(silentSince(row), today))}</span>
            </>
          ) : row.last_answer_on !== null ? (
            <span>{reportDay(row.last_answer_on, today)}</span>
          ) : row.time_left === null ? (
            <span>{ROW.none}</span>
          ) : null}
          {row.time_left === null ? null : <TimeLimit left={row.time_left} />}
        </span>
      )),
    },
    {
      key: 'actions',
      header: REPORT.columns.actions,
      headerHidden: true,
      width: widths.actions,
      render: assignment((row) => <RowMenu row={row} onAct={onAct} />),
    },
  ];
}

// The days that a specialist's limit leaves, under the date of her last answer when she has one.
function TimeLimit({ left }: { readonly left: string }): ReactNode {
  const { words, note } = timeLeft(left);
  return (
    <>
      <span>{words}</span>
      {note === null ? null : <span className="report-muted">{note}</span>}
    </>
  );
}

interface TableProps {
  readonly report: Report;
  readonly query: ReportQuery;
  readonly onAsk: (change: Partial<ReportQuery>) => void;
  readonly search: string;
  readonly onSearch: (typed: string) => void;
  readonly silentOnly: boolean;
  readonly onSilentOnly: (pressed: boolean) => void;
  readonly page: number;
  readonly onPage: (page: number) => void;
  readonly today: Date;
  readonly onAct: (act: Act, row: Row, opener: HTMLElement | null) => void;
}

// The history gives names only, so it says a role only when exactly one person has the name. The
// role is one that works batches, because a coordinator may also annotate (UC-42 main.2).
function namerOf(people: ReadonlyMap<string, Person>): (name: string) => string {
  return (name) => {
    const found = [...people.values()].filter((each) => each.full_name === name);
    return withRole(name, found.length === 1 ? roleAmong(found[0], WORKING_ROLES) : undefined);
  };
}

function ReportTable(props: TableProps): ReactNode {
  const { report, query } = props;
  const layout = useWindowLayout();
  const matching = report.rows.filter(
    (row) => matchesSearch(row, props.search) && (!props.silentOnly || row.past_notice),
  );
  // A search or the silent chip narrows the rows, so only the histories of their batches stay.
  const narrowed = props.search.trim() !== '' || props.silentOnly;
  const histories = narrowed
    ? report.histories.filter((each) => matching.some((row) => row.batch === each.batch))
    : report.histories;
  const lines = reportLines(matching, histories, namerOf(report.people), props.today);
  const shown = pageOf(lines, props.page);
  const silent = report.rows.filter((row) => row.past_notice).length;
  const batches = new Map(
    report.every.flatMap((row) =>
      row.batch_id === null ? [] : [[row.batch_id, row.batch] as const],
    ),
  );
  const people = new Map(report.every.map((row) => [row.holder, row.person]));
  const oldestIssue = report.every.map((row) => row.issued_on).sort()[0];
  return (
    <DataTable
      title={REPORT.rows(lines.length)}
      description={REPORT.hint}
      tools={
        <div className="report-tools">
          <label className="report-search">
            <Glyph name="search" />
            <input
              type="search"
              aria-label={REPORT.search}
              placeholder={REPORT.search}
              value={props.search}
              onChange={(event) => {
                props.onSearch(event.target.value);
              }}
            />
          </label>
          <SegmentedControl
            label={REPORT.readBy}
            options={[
              { value: 'Batch', label: REPORT.byBatch },
              { value: 'Person', label: REPORT.byPerson },
            ]}
            value={query.readBy}
            onValueChange={(readBy) => {
              props.onAsk({ readBy });
            }}
          />
          <ChoiceFilter
            label={REPORT.batch}
            anyLabel={REPORT.anyBatch}
            options={[...batches].map(([value, label]) => ({ value, label }))}
            value={query.batch}
            onValueChange={(batch) => {
              props.onAsk({ batch });
            }}
          />
          <ChoiceFilter
            label={REPORT.person}
            anyLabel={REPORT.anyPerson}
            options={[...people].map(([value, name]) => ({
              value,
              label: withRole(name, roleAmong(report.people.get(value), WORKING_ROLES)),
            }))}
            value={query.person}
            onValueChange={(person) => {
              props.onAsk({ person });
            }}
          />
          <ChoiceFilter
            label={REPORT.state}
            anyLabel={REPORT.anyState}
            options={STATES.map((value) => ({ value, label: STATE_TEXTS[value] }))}
            value={query.state}
            onValueChange={(state) => {
              props.onAsk({ state: STATES.find((each) => each === state) ?? null });
            }}
          />
          <ChoiceFilter
            label={REPORT.period}
            anyLabel={REPORT.anyPeriod}
            options={monthChoices(props.today, oldestIssue)}
            value={query.month}
            onValueChange={(month) => {
              props.onAsk({ month });
            }}
          />
          {silent === 0 && !props.silentOnly ? null : (
            <button
              type="button"
              className="report-silent-chip"
              aria-pressed={props.silentOnly}
              onClick={() => {
                props.onSilentOnly(!props.silentOnly);
              }}
            >
              <Glyph name="clock" />
              {REPORT.silentOnly(silent)}
            </button>
          )}
        </div>
      }
      columns={columnsOf(
        report,
        layout === WindowLayout.Wide ? WIDE_COLUMNS : MEDIUM_COLUMNS,
        props.today,
        props.onAct,
      )}
      rows={shown.rows}
      rowKey={(line) => line.key}
      below={(line) =>
        line.history.length === 0 ? null : (
          <ul className="report-history">
            {line.history.map((each) => (
              <li key={each.key}>
                <Glyph name="arrow-u-up-left" />
                {each.text}
              </li>
            ))}
          </ul>
        )
      }
      keepsHeader
      empty={
        <div className="report-empty">
          <Glyph name="funnel" />
          <p>{REPORT.empty}</p>
        </div>
      }
      footer={
        <div className="report-footer">
          <span>
            {lines.length === 0
              ? REPORT.rows(0)
              : REPORT.showing(
                  (shown.page - 1) * PAGE_SIZE + 1,
                  (shown.page - 1) * PAGE_SIZE + shown.rows.length,
                  lines.length,
                )}
          </span>
          {shown.pages === 1 ? null : (
            <Pagination page={shown.page} pageCount={shown.pages} onPageChange={props.onPage} />
          )}
        </div>
      }
    />
  );
}
