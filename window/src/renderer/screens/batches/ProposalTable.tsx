/**
 * The proposed batches, with the lock that holds while she adjusts them, and the changes of
 * UC-06 V1 and V7 (frame 52:3183).
 */

import { DropdownMenu } from 'radix-ui';
import { type ReactNode, useEffect, useState } from 'react';

import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { type DataColumn, DataTable } from '../../components/DataTable.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Switch } from '../../components/Switch.tsx';
import { WindowLayout } from '../../shell/layout.ts';
import { useWindowLayout } from '../../shell/use-window-layout.ts';
import type { SurveyPlaces } from './calls.ts';
import {
  DIFFICULTIES,
  difficultyOf,
  difficultyWords,
  lockTimeLeft,
  mayMerge,
  percent,
  periodLabel,
  type PartitionProposal,
  type PartitionRequest,
  type ProposedBatch,
  ScopeChoice,
  targetsFor,
} from './partition-view.ts';
import { TABLE } from './texts.ts';
import { REVIEW } from './review-texts.ts';
import { doubtsEntering, fieldLine, groupName, reasonLine } from './review-view.ts';

/** What the table shows and the changes that it asks for. */
export interface ProposalTableProps {
  readonly proposal: PartitionProposal;
  readonly request: PartitionRequest;
  readonly places: SurveyPlaces;
  readonly cameras: ReadonlyMap<string, string>;
  /** The name of the survey, which the reservation of a review request names. */
  readonly survey: string;
  /** The names of the fields, which each batch lists (UC-06 main.2). */
  readonly fields: ReadonlyMap<string, string>;
  /** When her lock was last marked, and the clock that counts down from it. */
  readonly markedAt: number;
  readonly clock: () => number;
  readonly onMove: (batch: ProposedBatch) => void;
  readonly onSplit: (batch: ProposedBatch) => void;
  readonly onMerge: (batches: readonly ProposedBatch[]) => void;
  readonly onDifficulty: (batch: ProposedBatch, share: number) => void;
  readonly onBlind: (batch: ProposedBatch, blind: boolean) => void;
}

interface Row {
  readonly batch: ProposedBatch;
  readonly name: string;
}

// The codes of the stations or deployments that her lock names; none for a whole survey or set.
function reservedLevels(request: PartitionRequest, places: SurveyPlaces): readonly string[] {
  const codes = new Map([
    ...places.stations.map((station) => [station.station, station.code] as const),
    ...places.deployments.map((item) => [item.deployment, item.code] as const),
  ]);
  return [...request.scope.stations, ...request.scope.deployments].map(
    (id) => codes.get(id) ?? id.slice(0, 8),
  );
}

// The countdown reads the clock each second; a heartbeat moves the mark and restarts it.
function Reservation({
  review,
  levels,
  set,
  markedAt,
  clock,
}: {
  /** The survey's name for a review request, or undefined for annotation. */
  readonly review: string | undefined;
  readonly levels: readonly string[];
  readonly set: boolean;
  readonly markedAt: number;
  readonly clock: () => number;
}): ReactNode {
  const [now, setNow] = useState(clock);
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(clock());
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, [clock]);
  const time = lockTimeLeft(markedAt, Math.max(now, markedAt));
  const { lead, rest, left } =
    review === undefined
      ? TABLE.reservedFor(levels, set, time)
      : REVIEW.reservedFor(levels, review, time);
  return (
    <span className="proposal-reservation">
      <Glyph name="lock" />
      <span>
        <strong>{lead}</strong> {rest} <strong>{left}</strong>.
      </span>
    </span>
  );
}

// The columns of the proposal of review batches (frame 237:23053).
function reviewColumns(
  fields: ReadonlyMap<string, string>,
  marked: ReadonlySet<string>,
  setMarked: (next: ReadonlySet<string>) => void,
  markAll: ReactNode,
): readonly DataColumn<Row>[] {
  return [
    {
      key: 'batch',
      header: TABLE.columns.batch,
      headerControl: markAll,
      width: 210,
      render: ({ batch, name }) => (
        <label className="proposal-mark">
          <input
            type="checkbox"
            aria-label={TABLE.mark(name)}
            checked={marked.has(batch.key)}
            onChange={(event) => {
              const next = new Set(marked);
              if (event.target.checked) {
                next.add(batch.key);
              } else {
                next.delete(batch.key);
              }
              setMarked(next);
            }}
          />
          <Badge tone={BadgeTone.Violet}>{REVIEW.badge}</Badge>
          <span className="data-cell__main">{name}</span>
        </label>
      ),
    },
    {
      key: 'group',
      header: REVIEW.columns.group,
      width: 150,
      render: ({ batch }) => groupName(batch),
    },
    {
      key: 'doubts',
      header: REVIEW.columns.doubts,
      width: 60,
      render: ({ batch }) => batch.doubtful_fields.length,
    },
    {
      key: 'sequences',
      header: REVIEW.columns.sequences,
      width: 100,
      render: ({ batch }) => batch.sequences.length,
    },
    {
      key: 'fields',
      header: REVIEW.columns.fields,
      width: 210,
      render: ({ batch }) => fieldLine(batch, fields),
    },
    {
      key: 'reasons',
      header: REVIEW.columns.reasons,
      width: 240,
      render: ({ batch }) => reasonLine(batch),
    },
  ];
}

// The pill's colour of each class, in the order of DIFFICULTIES.
const PILL_TONES = ['easy', 'medium', 'hard'] as const;

function DifficultyMenu({
  row,
  onDifficulty,
}: {
  readonly row: Row;
  readonly onDifficulty: ProposalTableProps['onDifficulty'];
}): ReactNode {
  const current = difficultyOf(row.batch.difficulty);
  return (
    <div className="proposal-difficulty">
      <DropdownMenu.Root>
        <DropdownMenu.Trigger
          className={`proposal-pill proposal-pill--${PILL_TONES[DIFFICULTIES.indexOf(current)] ?? ''}`}
          aria-label={TABLE.difficultyMenu(row.name, current.name)}
        >
          {current.name}
          <Glyph name="caret-down" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content className="phrase-popover" align="start" sideOffset={4}>
            {DIFFICULTIES.map((difficulty) => (
              <DropdownMenu.Item
                key={difficulty.name}
                className="proposal-menu-item"
                onSelect={() => {
                  onDifficulty(row.batch, difficulty.share);
                }}
              >
                {difficulty.name}
              </DropdownMenu.Item>
            ))}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <span className="data-cell__sub">{difficultyWords(row.batch)}</span>
    </div>
  );
}

/**
 * Draws the proposal: its lock, its actions and one row per batch.
 *
 * @param props - The proposal, the codes of its levels and the callbacks.
 * @returns The table.
 */
export function ProposalTable(props: ProposalTableProps): ReactNode {
  const { proposal, request, places, cameras } = props;
  const [marked, setMarked] = useState<ReadonlySet<string>>(new Set());
  const rows: readonly Row[] = proposal.batches.map((batch, index) => ({
    batch,
    name: TABLE.batch(index),
  }));
  const chosen = rows.filter((row) => marked.has(row.batch.key));
  const only = chosen.length === 1 ? chosen[0]?.batch : undefined;
  const layout = useWindowLayout();
  const markAll = (
    <input
      type="checkbox"
      className="proposal-mark-all"
      aria-label={TABLE.markAll}
      checked={chosen.length === rows.length}
      ref={(box) => {
        if (box !== null) {
          box.indeterminate = chosen.length > 0 && chosen.length < rows.length;
        }
      }}
      onChange={() => {
        setMarked(
          chosen.length === rows.length ? new Set() : new Set(rows.map((row) => row.batch.key)),
        );
      }}
    />
  );
  const review = request.scope.kind === 'Review';
  const columns: readonly DataColumn<Row>[] = review
    ? reviewColumns(props.fields, marked, setMarked, markAll)
    : [
        {
          key: 'batch',
          header: TABLE.columns.batch,
          headerControl: markAll,
          width: 190,
          render: ({ batch, name }) => (
            <label className="proposal-mark">
              <input
                type="checkbox"
                aria-label={TABLE.mark(name)}
                checked={marked.has(batch.key)}
                onChange={(event) => {
                  const next = new Set(marked);
                  if (event.target.checked) {
                    next.add(batch.key);
                  } else {
                    next.delete(batch.key);
                  }
                  setMarked(next);
                }}
              />
              <span className="proposal-stack">
                <span className="data-cell__main">{name}</span>
                <span className="data-cell__sub">
                  {TABLE.asks(batch.fields.map((id) => props.fields.get(id) ?? id.slice(0, 8)))}
                </span>
              </span>
            </label>
          ),
        },
        {
          key: 'card',
          header: TABLE.columns.card,
          width: 180,
          render: ({ batch }) => (
            <span className="proposal-stack">
              <span>{batch.card_or_station ?? TABLE.noCard}</span>
              <span className="data-cell__sub">
                {TABLE.camera(
                  batch.cameras.map((id) => cameras.get(id) ?? id.slice(0, 8)).join(', '),
                )}
              </span>
            </span>
          ),
        },
        {
          key: 'period',
          header: TABLE.columns.period,
          width: 110,
          render: ({ batch }) => periodLabel(batch.period),
        },
        {
          key: 'sequences',
          header: TABLE.columns.sequences,
          width: 64,
          render: ({ batch }) => batch.sequences.length,
        },
        {
          key: 'proposals',
          header: TABLE.columns.proposals,
          width: 116,
          render: ({ batch }) => {
            if (batch.blind) {
              return (
                <span className="proposal-hidden">
                  <Glyph name="eye-slash" />
                  {TABLE.hidden}
                </span>
              );
            }
            return batch.carries_proposals ? TABLE.yes : TABLE.no;
          },
        },
        {
          key: 'night',
          header: TABLE.columns.night,
          width: 80,
          render: ({ batch }) => percent(batch.night_share),
        },
        {
          key: 'difficulty',
          header: TABLE.columns.difficulty,
          width: 240,
          render: (row) => <DifficultyMenu row={row} onDifficulty={props.onDifficulty} />,
        },
        {
          key: 'priority',
          header: TABLE.columns.priority,
          width: 110,
          render: ({ batch }) =>
            batch.priority === null ? TABLE.none : TABLE.rank(batch.priority),
        },
        {
          key: 'blind',
          header: TABLE.columns.blind,
          width: 72,
          render: ({ batch, name }) => (
            <span className="proposal-blind">
              <Switch
                label={TABLE.blindSwitch(name)}
                checked={batch.blind}
                onCheckedChange={(blind) => {
                  props.onBlind(batch, blind);
                }}
              />
            </span>
          ),
        },
      ];
  const waitingOnList =
    proposal.left_out.find((group) => group.reason === 'OnCoordinatorsList')?.count ?? 0;
  return (
    <DataTable
      title={
        review
          ? REVIEW.title(proposal.batches.length, doubtsEntering(proposal))
          : TABLE.title(proposal.batches.length, proposal.sequences_entering)
      }
      description={
        <>
          {review && waitingOnList > 0 ? (
            <span className="proposal-waiting">{REVIEW.waitingOnList(waitingOnList)}</span>
          ) : null}
          <Reservation
            review={review ? props.survey : undefined}
            levels={reservedLevels(request, places)}
            set={request.scope.level === ScopeChoice.Set}
            markedAt={props.markedAt}
            clock={props.clock}
          />
          {proposal.model_unproven ? (
            <span className="proposal-unproven">{TABLE.unproven}</span>
          ) : null}
        </>
      }
      tools={
        <div className="proposal-actions" role="group" aria-label={TABLE.actions}>
          {/* The cards of the narrow layout have no header row to hold the box (D-403). */}
          {layout === WindowLayout.Narrow ? (
            <label className="proposal-mark">
              {markAll}
              {TABLE.markAll}
            </label>
          ) : null}
          <span role="status" className="proposal-actions__marked">
            {chosen.length === 0
              ? TABLE.nothingMarked
              : TABLE.marked(chosen.map((row) => row.name).join(', '))}
          </span>
          <Button
            variant={ButtonVariant.Secondary}
            icon={<Glyph name="shuffle" />}
            disabled={only === undefined || targetsFor(proposal.batches, only).length === 0}
            onClick={() => {
              if (only !== undefined) {
                props.onMove(only);
              }
            }}
          >
            {TABLE.move}
          </Button>
          <Button
            variant={ButtonVariant.Secondary}
            icon={<Glyph name="scissors" />}
            disabled={only === undefined || only.sequences.length < 2}
            onClick={() => {
              if (only !== undefined) {
                props.onSplit(only);
              }
            }}
          >
            {TABLE.split}
          </Button>
          <Button
            variant={ButtonVariant.Secondary}
            icon={<Glyph name="merge" />}
            disabled={!mayMerge(chosen.map((row) => row.batch))}
            onClick={() => {
              props.onMerge(chosen.map((row) => row.batch));
              setMarked(new Set());
            }}
          >
            {TABLE.merge}
          </Button>
        </div>
      }
      columns={columns}
      rows={rows}
      rowKey={(row) => row.batch.key}
    />
  );
}
