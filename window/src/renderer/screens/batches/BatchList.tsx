/**
 * The list of batches with their progress, the menu of each and the acts on them (frame 52:2737,
 * UC-06 main.4, V2, V6, V8, V9, V10).
 */

import { DropdownMenu } from 'radix-ui';
import { Fragment, type ReactNode, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import type { FailedCall } from '../../api/loaded.ts';
import {
  CallOutcome,
  type LocalApi,
  type OperationPath,
  type OperationResult,
} from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Dots } from '../../components/Dots.tsx';
import { DataTable, type DataColumn, Pagination } from '../../components/DataTable.tsx';
import { FilterMenu } from '../../components/FilterMenu.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { ProgressBar } from '../../components/ProgressBar.tsx';
import { WindowLayout } from '../../shell/layout.ts';
import { useWindowLayout } from '../../shell/use-window-layout.ts';
import type { components } from '../../../shared/api/schema.ts';
import { CancelDialog, DeleteDialog, DiscardDialog, type Cancellation } from './ActDialogs.tsx';
import { ChangeDialog } from './ChangeDialog.tsx';
import { WaitingDialog } from './CreatedBatches.tsx';
import { failureText } from './calls.ts';
import { ASSIGNMENT_STATES, DONE, FOLLOW, SEPARATOR } from './follow-texts.ts';
import {
  actsOf,
  type BatchActName,
  type BatchRow,
  dayRange,
  filterRows,
  hasKnownAnswers,
  isWorking,
  type LateAnswer,
  lateAnswerOf,
  namesOf,
  NO_ROW_FILTERS,
  pageOf,
  PAGE_SIZE,
  type RowFilters,
} from './follow-view.ts';
import { difficultyOf, DIFFICULTIES, minutesOf, percent } from './partition-view.ts';
import { LANDING, listWords } from './texts.ts';
import type { FollowData } from './use-follow.ts';
import {
  actFailure,
  type Followed,
  isUnmetPrecondition,
  readResult,
  type SentAct,
} from './verdicts.ts';
import './follow.css';
import { AssignDialog } from '../assign-batches/AssignDialog.tsx';
import { IdleDaysDialog } from '../assign-batches/IdleDaysDialog.tsx';
import { REPORT_SCREEN } from '../assignments-report/address.ts';
import { REPORT } from '../assignments-report/texts.ts';
import { PeopleDialog } from '../assign-batches/PeopleDialog.tsx';
import type { ActedAssignment } from '../assign-batches/PersonActDialog.tsx';
import { SilentBanner } from '../assign-batches/SilentBanner.tsx';
import { ASSIGN, IDLE, PEOPLE } from '../assign-batches/texts.ts';
import { dayWord } from '../assign-batches/view.ts';

type Schemas = components['schemas'];

/** The dialog the coordinator opened, and the control to give the focus back to. */
interface Opened {
  readonly act: BatchActName | 'see' | 'people';
  readonly batch: string;
  readonly opener: HTMLElement | null;
  /** The assignment to replace at once, when the band of a silent assignment opened 'people'. */
  readonly replacing?: ActedAssignment;
}

export interface BatchListProps {
  /** The text that the search starts with, such as the code of the batch she came for. */
  readonly initialSearch?: string | undefined;
  readonly coordinator: PersonId;
  readonly data: FollowData;
  /** How often the lock of a change is marked alive. */
  readonly heartbeatMs: number;
  /** What the page says between its header and the list: the verdicts and the reminders. */
  readonly notices: ReactNode;
  /** Reads the list again, after an act on the assignments of a batch. */
  readonly onReload: () => void;
  /** Judges an act that reached the core. */
  readonly onSent: (sent: SentAct) => Promise<undefined>;
  readonly onPartition: () => void;
}

/**
 * Draws the header, the filters, the table and the dialogs of the acts.
 *
 * @param props - The coordinator, the data, the lock's timing, the notices, the judging of an
 *   act and the way into the partition.
 * @returns The list.
 */
export function BatchList(props: BatchListProps): ReactNode {
  const { coordinator, data } = props;
  const api = useLocalApi();
  const layout = useWindowLayout();
  const narrow = layout === WindowLayout.Narrow;
  const [filters, setFilters] = useState<RowFilters>(() => ({
    ...NO_ROW_FILTERS,
    search: props.initialSearch ?? '',
  }));
  const [page, setPage] = useState(1);
  const [opened, setOpened] = useState<Opened>();
  // The batches she chose in the column «Elegir», and the dialog of the distribution that is open.
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  const [distributing, setDistributing] = useState<'assign' | 'idle'>();
  const [notice, setNotice] = useState<string>();
  // A batch that left the list, or that is complete, can no longer take people.
  const chosenRows = data.rows.filter(
    (item) => chosen.has(item.summary.batch) && item.summary.state !== 'Complete',
  );
  const toggle = (batch: string): void => {
    const next = new Set(chosen);
    if (!next.delete(batch)) {
      next.add(batch);
    }
    setChosen(next);
    setNotice(undefined);
  };
  const row = data.rows.find((item) => item.summary.batch === opened?.batch);
  const filtered = filterRows(data.rows, filters, data.cameras);
  const shown = pageOf(filtered, page);
  const surveys = [...new Set(data.rows.map((item) => item.summary.survey))];
  const change = (next: Partial<RowFilters>): void => {
    setFilters({ ...filters, ...next });
    setPage(1);
  };

  // A refusal of an act keeps the dialog open with its reason; the arrival closes it. The answer
  // of the core before the act tells apart a record that still waits from the act before it, so
  // an act is sent only once that answer is read.
  const send = async <P extends OperationPath>(
    call: () => Promise<OperationResult<P>>,
    sent: Omit<SentAct, 'before'>,
    failed: (failure: FailedCall) => string = actFailure,
  ): Promise<string | undefined> => {
    const read = await readResult(api, coordinator, sent.batch.batch);
    if (read.outcome !== CallOutcome.Done) {
      return failureText(read);
    }
    const done = await call();
    if (done.outcome !== CallOutcome.Done) {
      return failed(done);
    }
    await props.onSent({ ...sent, before: read.answer });
    setOpened(undefined);
    return undefined;
  };

  const dialog = (): ReactNode => {
    if (opened === undefined || row === undefined) {
      return null;
    }
    const { summary } = row;
    const close = (): void => {
      setOpened(undefined);
    };
    const common = { batch: summary, onClose: close, opener: opened.opener };
    switch (opened.act) {
      case 'people':
        return (
          <PeopleDialog
            coordinator={coordinator}
            row={row}
            onClose={close}
            opener={opened.opener}
            onChanged={props.onReload}
            replacing={opened.replacing}
          />
        );
      case 'see':
        return (
          <WaitingDialog
            coordinator={coordinator}
            batch={summary}
            fields={data.fields}
            people={data.people}
            onClose={close}
          />
        );
      case 'delete':
        return (
          <DeleteDialog
            {...common}
            send={() =>
              send(
                () => api.call('/annotation/delete_batch', { coordinator, batch: summary.batch }),
                {
                  batch: summary,
                  act: 'delete',
                  words: () => DONE.deleted(summary.code, summary.sequences),
                },
              )
            }
          />
        );
      case 'cancel':
        return (
          <CancelDialog
            {...common}
            people={data.people}
            readLate={() => readLateAnswer(api, coordinator, summary.batch)}
            send={({ free, answers, reason, warned }: Cancellation, onRefused) =>
              free === 'whole'
                ? send(
                    () =>
                      api.call('/annotation/cancel_batch', {
                        coordinator,
                        batch: summary.batch,
                        answers,
                        reason,
                      }),
                    {
                      batch: summary,
                      act: 'cancel',
                      words: (result) => DONE.cancelled(summary.code, summary.sequences, result),
                    },
                  )
                : send(
                    () =>
                      api.call('/annotation/free_unanswered_sequences', {
                        coordinator,
                        batch: summary.batch,
                        reason,
                        warning_confirmed: warned,
                      }),
                    {
                      batch: summary,
                      act: 'free',
                      words: (result, before) =>
                        DONE.freed(
                          summary.code,
                          result.sequences_freed - before.sequences_freed,
                          result,
                        ),
                    },
                    (failure) => {
                      if (isUnmetPrecondition(failure)) {
                        onRefused();
                      }
                      return actFailure(failure);
                    },
                  )
            }
          />
        );
      case 'discard':
        return (
          <DiscardDialog
            {...common}
            send={(reason) =>
              send(
                () =>
                  api.call('/annotation/discard_batch_answers', {
                    coordinator,
                    batch: summary.batch,
                    reason,
                  }),
                {
                  batch: summary,
                  act: 'discard',
                  words: (result) => DONE.discarded(summary.code, result),
                },
              )
            }
          />
        );
      case 'change':
        return (
          <ChangeDialog
            {...common}
            coordinator={coordinator}
            rows={data.rows}
            people={data.people}
            heartbeatMs={props.heartbeatMs}
            send={(call, { kind, partner }, failed) =>
              send(
                call,
                {
                  batch: summary,
                  act: kind,
                  partner,
                  words: (result) =>
                    DONE.changed(result.batches.map((batch) => batch.code).join(', ')),
                },
                failed,
              )
            }
          />
        );
    }
  };

  // The frames of UC-07 draw «Asignar personas» as the one primary action of the page.
  const assign = (
    <Button
      variant={ButtonVariant.Primary}
      icon={<Glyph name="user-plus" />}
      onClick={() => {
        if (chosenRows.length === 0) {
          setNotice(ASSIGN.chooseFirst);
          return;
        }
        setNotice(undefined);
        setDistributing('assign');
      }}
    >
      {ASSIGN.open}
    </Button>
  );
  // The way to «Seguimiento del trabajo» (frame 52:2737; UC-42).
  const report = (
    <Button
      variant={ButtonVariant.Soft}
      icon={<Glyph name="list-checks" />}
      onClick={() => {
        window.location.hash = `#/${REPORT_SCREEN}`;
      }}
    >
      {REPORT.title}
    </Button>
  );
  const partition = (
    <Button variant={ButtonVariant.Soft} icon={<Glyph name="plus" />} onClick={props.onPartition}>
      {LANDING.partition}
    </Button>
  );
  return (
    <>
      <PageHeader
        title={LANDING.title}
        description={FOLLOW.subtitle(
          surveys.length === 1 ? data.surveys.get(surveys[0] ?? '') : undefined,
          data.rows.length,
        )}
        // The narrow frame 157:15150 floats the two acts over the foot of the cards, so only the
        // way to the report stays in the header there.
        actions={
          narrow ? (
            report
          ) : (
            <>
              {report}
              {partition}
              {assign}
            </>
          )
        }
      />
      {props.notices}
      <SilentBanner
        coordinator={coordinator}
        rows={data.rows}
        people={data.people}
        onReplace={(batch, replacing, opener) => {
          setOpened({ act: 'people', batch, opener, replacing });
        }}
      />
      {notice === undefined ? null : (
        <p role="status" className="follow-note">
          {notice}
        </p>
      )}
      <div className="batch-list">
        <DataTable
          title={FOLLOW.tableTitle}
          tools={
            <div className="batch-list__filters">
              <label className="batch-list__search">
                <Glyph name="search" />
                <input
                  type="search"
                  aria-label={FOLLOW.search}
                  placeholder={FOLLOW.search}
                  value={filters.search}
                  onChange={(event) => {
                    change({ search: event.target.value });
                  }}
                />
              </label>
              <FilterMenu
                label={FOLLOW.survey}
                options={surveys.map((id) => ({
                  value: id,
                  label: data.surveys.get(id) ?? id.slice(0, 8),
                }))}
                selected={filters.surveys}
                onSelectedChange={(chosen) => {
                  change({ surveys: chosen });
                }}
              />
              <FilterMenu
                label={FOLLOW.difficulty}
                options={DIFFICULTIES.map(({ name }) => ({ value: name, label: name }))}
                selected={filters.difficulties}
                onSelectedChange={(chosen) => {
                  change({ difficulties: chosen });
                }}
              />
              <FilterMenu
                label={FOLLOW.holder}
                options={[...new Set(data.rows.flatMap((item) => item.summary.holders))].map(
                  (id) => ({ value: id, label: data.people.get(id) ?? FOLLOW.someone }),
                )}
                selected={filters.holders}
                onSelectedChange={(chosen) => {
                  change({ holders: chosen });
                }}
              />
              <button
                type="button"
                className="batch-list__attention"
                aria-pressed={filters.attention}
                onClick={() => {
                  change({ attention: !filters.attention });
                }}
              >
                <Glyph name="warning" />
                {FOLLOW.attention}
              </button>
              <button
                type="button"
                className="batch-list__attention"
                onClick={() => {
                  setDistributing('idle');
                }}
              >
                <Glyph name="clock" />
                {IDLE.open}
              </button>
            </div>
          }
          columns={columnsOf(data, setOpened, layout, { chosen, toggle })}
          renderCard={(item) => (
            <BatchCard row={item} data={data} onOpen={setOpened} choice={{ chosen, toggle }} />
          )}
          rows={shown.rows}
          rowKey={(item) => item.summary.batch}
          empty={<p>{FOLLOW.noMatch}</p>}
          footer={
            filtered.length === 0 ? null : (
              <div className="batch-list__footer">
                <span>
                  {FOLLOW.showing(
                    (shown.page - 1) * PAGE_SIZE + 1,
                    (shown.page - 1) * PAGE_SIZE + shown.rows.length,
                    filtered.length,
                  )}
                </span>
                {chosenRows.length === 0 ? null : (
                  <span role="status">{ASSIGN.chosen(chosenRows.length)}</span>
                )}
                {shown.pages === 1 ? null : (
                  <Pagination page={shown.page} pageCount={shown.pages} onPageChange={setPage} />
                )}
              </div>
            )
          }
        />
      </div>
      {narrow ? (
        <div className="batch-list__float">
          {partition}
          {assign}
        </div>
      ) : null}
      {dialog()}
      {distributing === 'assign' ? (
        <AssignDialog
          coordinator={coordinator}
          rows={chosenRows}
          data={data}
          onClose={(givenOut) => {
            // The batches she gave out leave the choice, or the next distribution would name
            // people on them again. A batch that got nobody stays chosen (UC-07 main.4).
            setChosen(new Set([...chosen].filter((batch) => !givenOut.includes(batch))));
            // Reading again shows who now holds each batch, whether she confirmed or not.
            setDistributing(undefined);
            props.onReload();
          }}
        />
      ) : null}
      {distributing === 'idle' ? (
        <IdleDaysDialog
          coordinator={coordinator}
          onClose={() => {
            setDistributing(undefined);
          }}
          onSaved={() => {
            setDistributing(undefined);
            setNotice(IDLE.saved);
            props.onReload();
          }}
        />
      ) : null}
    </>
  );
}

// What the assignments of one batch say about a late answer; unsure when the core cannot list
// them, so that the core's own check still asks for the warning.
async function readLateAnswer(
  api: LocalApi,
  coordinator: PersonId,
  batch: string,
): Promise<LateAnswer> {
  const listed = await api.call('/annotation/list_assignments', {
    coordinator,
    filter: { batch, person: null, state: null, period: null, read_by: 'Batch' },
  });
  return listed.outcome === CallOutcome.Done ? lateAnswerOf(listed.answer) : 'unsure';
}

/**
 * Says where each act stands, until she closes it.
 *
 * @param props - The acts that the page follows and the way to close one.
 * @returns A banner for each act.
 */
export function OutcomeBanners({
  followed,
  onClose,
}: {
  readonly followed: readonly Followed[];
  readonly onClose: (batch: string) => void;
}): ReactNode {
  return followed.map(({ sent, verdict }) => {
    const look = VERDICT_LOOKS[verdict.kind];
    return (
      <Banner
        key={sent.batch.batch}
        tone={look.tone}
        icon={<Glyph name={look.icon} />}
        role={verdict.kind === 'refused' ? 'alert' : 'status'}
      >
        <div className="batches-notice">
          <span>{verdict.text}</span>
          <Button
            variant={ButtonVariant.Soft}
            onClick={() => {
              onClose(sent.batch.batch);
            }}
          >
            {DONE.close}
          </Button>
        </div>
      </Banner>
    );
  });
}

// How the banner of each verdict looks.
const VERDICT_LOOKS = {
  done: { tone: BannerTone.Success, icon: 'check' },
  refused: { tone: BannerTone.Warning, icon: 'warning' },
  waiting: { tone: BannerTone.Info, icon: 'clock' },
} as const;

function stacked(main: ReactNode, sub: ReactNode): ReactNode {
  return (
    <span className="proposal-stack">
      <span className="data-cell__main">{main}</span>
      <span className="data-cell__sub">{sub}</span>
    </span>
  );
}

function Progress({
  row,
  fields,
}: {
  readonly row: BatchRow;
  readonly fields: ReadonlyMap<string, string>;
}): ReactNode {
  const name = (id: string): string => fields.get(id) ?? id.slice(0, 8);
  const { summary } = row;
  // A review batch holds doubtful fields, so its rows count the doubts of each field.
  if (summary.kind === 'Review') {
    const counts = new Map<string, number>();
    for (const doubt of summary.doubtful_fields) {
      counts.set(doubt.field, (counts.get(doubt.field) ?? 0) + 1);
    }
    return (
      <dl className="batch-list__progress">
        {[...counts].map(([field, count]) => (
          <div key={field}>
            <dt>{name(field)}</dt>
            <dd>{FOLLOW.doubts(count)}</dd>
          </div>
        ))}
      </dl>
    );
  }
  return (
    <dl className="batch-list__progress">
      {summary.progress.map((figure) => (
        <div key={figure.field}>
          <dt>{name(figure.field)}</dt>
          <dd>
            <ProgressBar
              label={FOLLOW.progress(name(figure.field), figure.final, figure.asked)}
              done={figure.final}
              total={figure.asked}
            />
          </dd>
        </div>
      ))}
    </dl>
  );
}

// The share of night above which the frame 52:2737 draws the pill in violet.
const MOSTLY_NIGHT = 0.5;

// The second line of a row's code: what the batch holds, what it waits for and its state.
function About({
  row,
  people,
}: {
  readonly row: BatchRow;
  readonly people: ReadonlyMap<string, string>;
}): ReactNode {
  const { summary, figures } = row;
  // The frame draws a complete batch with its badge alone.
  if (summary.state === 'Complete') {
    return (
      <Badge tone={BadgeTone.Success} icon={<Glyph name="check" />}>
        {FOLLOW.complete}
      </Badge>
    );
  }
  return (
    <>
      {summary.kind === 'Review' ? (
        FOLLOW.doubtsIn(summary.doubtful_fields.length, summary.sequences)
      ) : (
        <>
          {[
            summary.carries_proposals ? FOLLOW.boxes : FOLLOW.noBoxes,
            difficultyOf(summary.difficulty).name.toLowerCase(),
          ].join(SEPARATOR)}
          {summary.priority === null ? null : (
            <>
              {SEPARATOR}
              <strong>{FOLLOW.rank(summary.priority)}</strong>
            </>
          )}
        </>
      )}
      {figures.open_fields.length > 0 ? (
        <span className="batch-list__waits">
          <Glyph name="warning" />
          {FOLLOW.waitsForOthers(figures.open_fields.length)}
        </span>
      ) : null}
      {figures.held_off === null ? null : (
        <span className="batch-list__waits">
          <Glyph name="warning" />
          {ASSIGN.heldOff(namesOf([figures.held_off.person], people), figures.held_off.note)}
        </span>
      )}
    </>
  );
}

function Code({ summary }: { readonly summary: Schemas['BatchSummary'] }): ReactNode {
  return (
    <span className="batch-list__code">
      {summary.kind === 'Review' ? <Badge tone={BadgeTone.Violet}>{FOLLOW.review}</Badge> : null}
      <span>{summary.code}</span>
    </span>
  );
}

function camerasOf({ summary }: BatchRow, data: FollowData): string {
  return summary.cameras.length > 1
    ? FOLLOW.several
    : (data.cameras.get(summary.cameras[0] ?? '') ?? summary.card_or_station ?? '—');
}

function Night({ summary }: { readonly summary: Schemas['BatchSummary'] }): ReactNode {
  if (summary.kind === 'Review') {
    return '—';
  }
  const tone = summary.night_share > MOSTLY_NIGHT ? BadgeTone.Violet : BadgeTone.Info;
  return <Badge tone={tone}>{FOLLOW.night(percent(summary.night_share))}</Badge>;
}

function completeOf({ summary }: BatchRow): { readonly done: number; readonly words: string } {
  const done = Math.round(summary.share_complete * summary.sequences);
  return { done, words: FOLLOW.completeOf(done, summary.sequences) };
}

// Who holds the batch, with what each assignment at work has answered and where it stands.
function holdingOf(
  { summary, figures, assignments }: BatchRow,
  people: ReadonlyMap<string, string>,
): { readonly who: string; readonly state: string | null } {
  const working = assignments.filter(isWorking);
  // PACHA marks the batch with each silent person and the date of her last answer (D-519).
  const silent = figures.silent_assignments
    .map((each) => FOLLOW.silentSince(namesOf([each.person], people), dayWord(each.since)))
    .join(SEPARATOR);
  const [first, ...others] = working;
  if (first === undefined) {
    if (summary.holders.length > 0) {
      return {
        who: namesOf(summary.holders, people),
        state: silent === '' ? null : silent,
      };
    }
    return {
      who: FOLLOW.nobody,
      state: hasKnownAnswers(summary, assignments) ? null : FOLLOW.noAnswers,
    };
  }
  const word = (state: string): string => ASSIGNMENT_STATES[state] ?? state;
  const alone = others.length === 0;
  const who = alone
    ? FOLLOW.answeredOf(first.person, first.progress.answered, first.progress.total)
    : listWords(working.map((item) => item.person));
  const states = alone
    ? FOLLOW.assignment(word(first.state))
    : working.map((item) => FOLLOW.ofPerson(item.person, word(item.state))).join(SEPARATOR);
  return { who, state: silent === '' ? states : `${states}${SEPARATOR}${silent}` };
}

// The column «Elegir» of the frames of UC-07, a little wider than its control.
const CHOOSE_WIDTH = 76;

/** The batches she chose and how she changes them. */
interface Choice {
  readonly chosen: ReadonlySet<string>;
  readonly toggle: (batch: string) => void;
}

// The box of one batch; a complete batch takes nobody, so its box stays off (UC-07 main.1).
function Choose({ row, choice }: { readonly row: BatchRow; readonly choice: Choice }): ReactNode {
  const { batch, code, state } = row.summary;
  return (
    <label className="batch-list__choose">
      <input
        type="checkbox"
        aria-label={ASSIGN.pick(code)}
        checked={choice.chosen.has(batch)}
        disabled={state === 'Complete'}
        onChange={() => {
          choice.toggle(batch);
        }}
      />
    </label>
  );
}

// The widths of the columns: those of frame 52:2737, and narrower ones that still hold their
// content between 1024 and 1439 px (D-402, D-403), in the order of the columns.
const WIDTHS = {
  [WindowLayout.Wide]: [200, 150, 60, 120, 230, 100, 130, 160, 48],
  [WindowLayout.Medium]: [140, 104, 40, 100, 124, 74, 98, 120, 54],
  [WindowLayout.Narrow]: [200, 150, 60, 120, 230, 100, 130, 160, 48],
} as const;

function columnsOf(
  data: FollowData,
  open: (opened: Opened) => void,
  layout: WindowLayout,
  choice: Choice,
): readonly DataColumn<BatchRow>[] {
  const [code, cameras, sequences, night, progress, complete, missing, holder, menu] =
    WIDTHS[layout];
  return [
    {
      key: 'choose',
      header: ASSIGN.column,
      width: CHOOSE_WIDTH,
      render: (row) => <Choose row={row} choice={choice} />,
    },
    {
      key: 'code',
      header: FOLLOW.columns.code,
      width: code,
      render: (row) =>
        stacked(<Code summary={row.summary} />, <About row={row} people={data.people} />),
    },
    {
      key: 'cameras',
      header: FOLLOW.columns.cameras,
      width: cameras,
      render: (row) => stacked(camerasOf(row, data), dayRange(row.summary.period)),
    },
    {
      key: 'sequences',
      header: FOLLOW.columns.sequences,
      width: sequences,
      render: ({ summary }) => summary.sequences,
    },
    {
      key: 'night',
      header: FOLLOW.columns.night,
      width: night,
      render: ({ summary }) => <Night summary={summary} />,
    },
    {
      key: 'progress',
      header: FOLLOW.columns.progress,
      width: progress,
      render: (row) => <Progress row={row} fields={data.fields} />,
    },
    {
      key: 'complete',
      header: FOLLOW.columns.complete,
      width: complete,
      render: (row) => {
        const { done, words } = completeOf(row);
        return (
          <span className="proposal-stack">
            <span>{words}</span>
            <ProgressBar
              label={`${FOLLOW.columns.complete}: ${words}`}
              done={done}
              total={row.summary.sequences}
            />
          </span>
        );
      },
    },
    {
      key: 'missing',
      header: FOLLOW.columns.missing,
      width: missing,
      render: ({ figures, summary }) =>
        summary.answers_still_needed === 0
          ? FOLLOW.nothingMissing
          : stacked(
              FOLLOW.answers(summary.answers_still_needed),
              FOLLOW.minutes(minutesOf(figures.expected_minutes)),
            ),
    },
    {
      key: 'holder',
      header: FOLLOW.columns.holder,
      width: holder,
      render: (row) => {
        const { who, state } = holdingOf(row, data.people);
        return stacked(who, state);
      },
    },
    {
      key: 'menu',
      header: FOLLOW.columns.menu,
      headerHidden: true,
      width: menu,
      render: (row) => <RowMenu row={row} people={data.people} onOpen={open} />,
    },
  ];
}

// The card of a batch in the narrow layout, as frame 157:15150 draws it.
function BatchCard({
  row,
  data,
  onOpen,
  choice,
}: {
  readonly row: BatchRow;
  readonly data: FollowData;
  readonly onOpen: (opened: Opened) => void;
  readonly choice: Choice;
}): ReactNode {
  const { summary, figures } = row;
  const { who, state } = holdingOf(row, data.people);
  const missing =
    summary.answers_still_needed === 0
      ? FOLLOW.nothingMissing
      : `${FOLLOW.answers(summary.answers_still_needed)}${SEPARATOR}${FOLLOW.minutes(minutesOf(figures.expected_minutes))}`;
  return (
    <div className="batch-card">
      <div className="batch-card__head">
        <Choose row={row} choice={choice} />
        {stacked(<Code summary={summary} />, <About row={row} people={data.people} />)}
        <RowMenu row={row} people={data.people} onOpen={onOpen} />
      </div>
      <p className="batch-card__line">
        <span>
          {[
            camerasOf(row, data),
            dayRange(summary.period),
            FOLLOW.sequencesShort(summary.sequences),
          ].join(SEPARATOR)}
        </span>
        {summary.kind === 'Review' ? null : <Night summary={summary} />}
      </p>
      <Progress row={row} fields={data.fields} />
      <p className="batch-card__line">
        <span>
          <strong>{FOLLOW.completeCard(completeOf(row).words)}</strong>
          {`${SEPARATOR}${FOLLOW.missing(missing)}`}
        </span>
      </p>
      <p className="batch-card__line batch-card__line--held">
        <Glyph name="user" />
        <span>
          <strong>{who}</strong>
          {state === null ? null : `${SEPARATOR}${state}`}
        </span>
      </p>
    </div>
  );
}

// The icon of each act in the menu, as frame 52:2737 draws it.
const ACT_ICONS = {
  change: 'pencil',
  delete: 'trash',
  cancel: 'prohibit',
  discard: 'trash',
} as const;

// The menu of one batch, whose items grey out with the reason why (frame 52:2737).
function RowMenu({
  row,
  people,
  onOpen,
}: {
  readonly row: BatchRow;
  readonly people: ReadonlyMap<string, string>;
  readonly onOpen: (opened: Opened) => void;
}): ReactNode {
  const { summary } = row;
  const trigger = useRef<HTMLButtonElement>(null);
  // Set by the item she picks, so that the menu leaves the focus to the dialog.
  const picked = useRef(false);
  const pick = (act: Opened['act']): void => {
    picked.current = true;
    onOpen({ act, batch: summary.batch, opener: trigger.current });
  };
  return (
    // A modal menu hides the page from assistive tools while its focusable controls stay in the
    // page, which axe reports, so the menu is not modal.
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger
        ref={trigger}
        className="batch-list__menu"
        aria-label={FOLLOW.menu(summary.code)}
      >
        <Dots />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          className="menu batch-menu"
          align="end"
          sideOffset={6}
          onCloseAutoFocus={(event) => {
            if (picked.current) {
              event.preventDefault();
              picked.current = false;
            }
          }}
        >
          <DropdownMenu.Item
            className="menu__item batch-menu__item"
            onSelect={() => {
              pick('see');
            }}
          >
            <Glyph name="chart-bar" />
            <span className="batch-menu__words">
              <span>{FOLLOW.see}</span>
              <span className="batch-menu__hint">{FOLLOW.seeHint}</span>
            </span>
          </DropdownMenu.Item>
          {actsOf(row, people).map(({ act, blocked }) => (
            <Fragment key={act}>
              {act === 'cancel' ? (
                <DropdownMenu.Separator className="batch-menu__separator" />
              ) : null}
              <DropdownMenu.Item
                className={
                  act === 'cancel'
                    ? 'menu__item batch-menu__item batch-menu__item--danger'
                    : 'menu__item batch-menu__item'
                }
                disabled={blocked !== undefined}
                onSelect={() => {
                  pick(act);
                }}
              >
                <Glyph name={ACT_ICONS[act]} />
                <span className="batch-menu__words">
                  <span>{FOLLOW.acts[act]}</span>
                  {blocked === undefined ? null : (
                    <span className="batch-menu__hint">{blocked}</span>
                  )}
                </span>
              </DropdownMenu.Item>
            </Fragment>
          ))}
          <DropdownMenu.Item
            className="menu__item batch-menu__item"
            onSelect={() => {
              pick('people');
            }}
          >
            <Glyph name="users" />
            <span className="batch-menu__words">
              <span>{PEOPLE.menu}</span>
              <span className="batch-menu__hint">{PEOPLE.menuHint}</span>
            </span>
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
