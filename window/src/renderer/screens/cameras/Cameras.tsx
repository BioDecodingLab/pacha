/**
 * The cameras screen of UC-12: the list of cameras with their states, one camera's history, and
 * the coordinator's acts on them (frames 54:4113 and 688:93313, D-1117).
 *
 * The screen reads the core through the local API and keeps no camera of its own; every act is
 * a dialog of `CameraDialogs.tsx`, and a save makes the list and the history read again.
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { BriefNoticeProvider, useBriefNotices } from '../../components/BriefNotices.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { DataTable, Pagination } from '../../components/DataTable.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { FilterMenu } from '../../components/FilterMenu.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { Switch } from '../../components/Switch.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { isoDay } from '../surveys/survey-view.ts';
import { type CameraDialog, CameraDialogs, type DialogOutcome } from './CameraDialogs.tsx';
import { CameraHistory } from './CameraHistory.tsx';
import {
  CameraAccess,
  type CameraState,
  type CameraSummary,
  countByState,
  filterCameras,
  recordedNames,
  STATE_ORDER,
} from './camera-view.ts';
import { failureText, type Loaded, useLoaded } from './calls.ts';
import { legendEntry, makeAndModel, STATE_LABELS, TEXTS } from './texts.ts';
import { STATE_TONES } from './tones.ts';
import './cameras.css';

/** What the screen shows at its start, which the stories set. */
export interface CamerasProps {
  /** The person who uses PACHA, or none before she enters. */
  readonly member: PersonId | undefined;
  /** What the person may do; the core's enforcement point decides (D-190). */
  readonly access: CameraAccess;
  /** Today's day by the computer's calendar, such as «2026-10-19». */
  readonly today: string;
  /** The camera whose history shows at the start; the list's first camera when absent. */
  readonly selected?: string | undefined;
  /** Whether the deleted cameras show at the start. */
  readonly showDeleted?: boolean | undefined;
  /** The dialog on show at the start. */
  readonly dialog?: CameraDialog | undefined;
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * No operation yet gives the person's own roles, so the screen offers a coordinator's acts and
 * the core's one enforcement point refuses any act outside her role, which the screen words
 * (D-190).
 *
 * @returns The screen.
 */
export function CamerasScreen(): ReactNode {
  const member = useCurrentPerson();
  return <Cameras member={member} access={CameraAccess.Coordinator} today={isoDay(new Date())} />;
}

/**
 * Draws the cameras screen with its brief notices.
 *
 * @param props - The person, her access, today and the state at the start.
 * @returns The screen.
 */
export function Cameras(props: CamerasProps): ReactNode {
  return (
    <BriefNoticeProvider>
      <CamerasContent {...props} />
    </BriefNoticeProvider>
  );
}

// The list and the deleted cameras, read together so the header, the bar and the table agree.
interface CameraLists {
  readonly live: readonly CameraSummary[];
  readonly deleted: readonly { readonly camera: CameraSummary; readonly needs_fix: boolean }[];
}

function CamerasContent({
  member,
  access,
  today,
  selected: firstSelected,
  showDeleted = false,
  dialog: firstDialog,
}: CamerasProps): ReactNode {
  const api = useLocalApi();
  const notices = useBriefNotices();
  const coordinator = access === CameraAccess.Coordinator;
  const [selected, setSelected] = useState(firstSelected);
  const [deletedShown, setDeletedShown] = useState(showDeleted);
  const [dialog, setDialog] = useState(firstDialog);
  // A save raises the revision, so the list and the history read the core again.
  const [revision, setRevision] = useState(0);
  const [retries, setRetries] = useState(0);
  const withDeleted = coordinator && deletedShown;
  const lists: Loaded<CameraLists> = useLoaded(
    async () => {
      if (member === undefined) {
        return { kind: 'ready', value: { live: [], deleted: [] } };
      }
      const live = await api.call('/field_register/list_cameras', {
        member,
        owner: null,
        state: null,
      });
      if (live.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(live) };
      }
      if (!withDeleted) {
        return { kind: 'ready', value: { live: live.answer, deleted: [] } };
      }
      const deleted = await api.call('/field_register/list_deleted_cameras', {
        coordinator: member,
      });
      if (deleted.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(deleted) };
      }
      return { kind: 'ready', value: { live: live.answer, deleted: deleted.answer } };
    },
    `${member ?? ''}/${String(revision)}/${String(retries)}/${String(withDeleted)}`,
  );

  const handleDone = (outcome: DialogOutcome): void => {
    setDialog(undefined);
    setRevision((current) => current + 1);
    if (outcome.select !== undefined) {
      setSelected(outcome.select);
    }
    const { restored } = outcome;
    notices.show({
      text: outcome.notice,
      icon: <Glyph name="check-circle" />,
      action:
        restored === undefined
          ? undefined
          : {
              label: TEXTS.undo,
              onAction: () => {
                setDialog({ kind: 'undo-restore', camera: restored });
              },
            },
    });
  };

  const live = lists.kind === 'ready' ? lists.value.live : [];
  const counts = countByState(live);
  const actions =
    coordinator && member !== undefined ? (
      <>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="upload" />}
          onClick={() => {
            setDialog({ kind: 'many' });
          }}
        >
          {TEXTS.registerMany}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="plus" />}
          onClick={() => {
            setDialog({ kind: 'register' });
          }}
        >
          {TEXTS.registerOne}
        </Button>
      </>
    ) : undefined;

  let body: ReactNode;
  if (member === undefined) {
    body = (
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {TEXTS.noMember}
      </Banner>
    );
  } else if (lists.kind === 'loading') {
    body = <p className="cameras__loading">{TEXTS.loading}</p>;
  } else if (lists.kind === 'failed') {
    body = (
      <div className="cameras__failure">
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {lists.message}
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
    const shown = selected ?? live[0]?.camera;
    body = (
      <>
        <StateBar counts={counts} total={live.length} />
        <div className="cameras__columns">
          <CameraList
            lists={lists.value}
            access={access}
            selected={shown}
            deletedShown={deletedShown}
            onShowDeleted={setDeletedShown}
            onSelect={setSelected}
            onDialog={setDialog}
          />
          {shown === undefined ? null : (
            <CameraHistory
              key={`${shown}/${String(revision)}`}
              member={member}
              access={access}
              camera={shown}
              onDialog={setDialog}
              onDone={handleDone}
            />
          )}
        </div>
      </>
    );
  }
  return (
    <div className="cameras">
      <PageHeader
        title={TEXTS.screenTitle}
        {...(lists.kind === 'ready'
          ? { description: TEXTS.screenDescription(live.length, counts.Deployed) }
          : {})}
        actions={actions}
      />
      {body}
      {member === undefined ? null : (
        <CameraDialogs
          dialog={dialog}
          member={member}
          today={today}
          names={recordedNames(live)}
          onClose={() => {
            setDialog(undefined);
          }}
          onDialog={setDialog}
          onDone={handleDone}
          onCameraChanged={() => {
            setRevision((current) => current + 1);
          }}
        />
      )}
    </div>
  );
}

/**
 * Draws the bar of frame 54:4113: how many cameras stand in each state.
 *
 * The legend writes each state and its count, so the colours of the bar carry no meaning alone
 * (D-1106).
 */
function StateBar({
  counts,
  total,
}: {
  readonly counts: Readonly<Record<CameraState, number>>;
  readonly total: number;
}): ReactNode {
  return (
    <section className="cameras__stats" aria-label={TEXTS.statsLabel}>
      <p className="cameras__stats-figure">
        <span className="cameras__stats-value">{total}</span>
        <span className="cameras__stats-note">{TEXTS.statsNote}</span>
      </p>
      <div className="cameras__bar" aria-hidden="true">
        {STATE_ORDER.filter((state) => counts[state] > 0).map((state) => (
          <span
            key={state}
            className={`cameras__bar-part cameras__bar-part--${state.toLowerCase()}`}
            style={{ flexGrow: counts[state] }}
          />
        ))}
      </div>
      <ul className="cameras__legend">
        {STATE_ORDER.map((state) => (
          <li key={state}>
            <span
              className={`cameras__legend-dot cameras__bar-part--${state.toLowerCase()}`}
              aria-hidden="true"
            />
            {legendEntry(state, counts[state])}
          </li>
        ))}
      </ul>
    </section>
  );
}

// The rows of one page, as frame 54:4113 pages the list: «1–5 de 14».
const PAGE_SIZE = 5;

// One row of the table: a live camera, or a deleted one that a coordinator may restore.
type ListRow =
  | { readonly kind: 'live'; readonly camera: CameraSummary }
  | { readonly kind: 'deleted'; readonly camera: CameraSummary; readonly needsFix: boolean };

interface CameraListProps {
  readonly lists: CameraLists;
  readonly access: CameraAccess;
  readonly selected: string | undefined;
  readonly deletedShown: boolean;
  readonly onShowDeleted: (shown: boolean) => void;
  readonly onSelect: (camera: string) => void;
  readonly onDialog: (dialog: CameraDialog) => void;
}

/**
 * Draws the table «Todas las cámaras» with its search and filters (UC-12 Listing).
 *
 * The owner's column and filter show only to a coordinator, because a typed owner can name a
 * private person (D-616, D-635).
 */
function CameraList({
  lists,
  access,
  selected,
  deletedShown,
  onShowDeleted,
  onSelect,
  onDialog,
}: CameraListProps): ReactNode {
  const coordinator = access === CameraAccess.Coordinator;
  const [text, setText] = useState('');
  const [states, setStates] = useState<readonly CameraState[]>([]);
  const [owners, setOwners] = useState<readonly string[]>([]);
  const [page, setPage] = useState(1);
  const filter = { text, states, owners };
  const rows: ListRow[] = [
    ...filterCameras(lists.live, filter).map((camera): ListRow => ({ kind: 'live', camera })),
    ...lists.deleted
      .filter(({ camera }) => filterCameras([camera], filter).length > 0)
      .map(({ camera, needs_fix: needsFix }): ListRow => ({ kind: 'deleted', camera, needsFix })),
  ];
  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  // A narrower filter can leave fewer pages than the one on show, so the last page shows then.
  const shownPage = Math.min(page, pageCount);
  const first = (shownPage - 1) * PAGE_SIZE;
  const pageRows = rows.slice(first, first + PAGE_SIZE);
  const ownerNames = recordedNames(lists.live).owners;
  const noCameras = lists.live.length === 0 && lists.deleted.length === 0;
  return (
    <DataTable
      title={TEXTS.listTitle}
      tools={
        <div className="cameras__tools">
          <div className="cameras__search">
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
            label={TEXTS.stateFilter}
            options={STATE_ORDER.map((state) => ({ value: state, label: STATE_LABELS[state] }))}
            selected={states}
            onSelectedChange={(next) => {
              setStates(next);
              setPage(1);
            }}
          />
          {coordinator && ownerNames.length > 0 ? (
            <FilterMenu
              label={TEXTS.ownerFilter}
              options={ownerNames.map((owner) => ({ value: owner, label: owner }))}
              selected={owners}
              onSelectedChange={(next) => {
                setOwners(next);
                setPage(1);
              }}
            />
          ) : null}
          {coordinator ? (
            <Switch
              label={TEXTS.showDeleted}
              checked={deletedShown}
              onCheckedChange={onShowDeleted}
            />
          ) : null}
        </div>
      }
      columns={[
        {
          key: 'camera',
          header: TEXTS.columnCamera,
          width: 130,
          render: (row: ListRow) =>
            row.kind === 'live' ? (
              <button
                type="button"
                className="cameras__open data-cell__main"
                aria-label={TEXTS.openCamera(row.camera.identifier)}
                aria-pressed={row.camera.camera === selected}
                onClick={() => {
                  onSelect(row.camera.camera);
                }}
              >
                <Glyph name="camera" />
                {row.camera.identifier}
              </button>
            ) : (
              <span className="cameras__name data-cell__main">
                <Glyph name="camera" />
                {row.camera.identifier}
              </span>
            ),
        },
        {
          key: 'make',
          header: TEXTS.columnMakeModel,
          width: 170,
          render: (row: ListRow) => makeAndModel(row.camera.camera_make, row.camera.camera_model),
        },
        ...(coordinator
          ? [
              {
                key: 'owner',
                header: TEXTS.columnOwner,
                width: 130,
                render: (row: ListRow) => row.camera.owner ?? TEXTS.noOwner,
              },
            ]
          : []),
        {
          key: 'state',
          header: TEXTS.columnState,
          width: 130,
          render: (row: ListRow) =>
            row.kind === 'live' ? (
              <Badge tone={STATE_TONES[row.camera.state]} dot>
                {STATE_LABELS[row.camera.state]}
              </Badge>
            ) : (
              <Badge tone={BadgeTone.Neutral} icon={<Glyph name="trash" />}>
                {TEXTS.deleted}
              </Badge>
            ),
        },
        {
          key: 'where',
          header: TEXTS.columnWhere,
          width: 130,
          render: (row: ListRow) => whereOf(row),
        },
        ...(coordinator
          ? [
              {
                key: 'action',
                header: TEXTS.columnAction,
                headerHidden: true,
                width: 120,
                render: (row: ListRow) => rowAction(row, onDialog),
              },
            ]
          : []),
      ]}
      rows={pageRows}
      rowKey={(row) => `${row.kind}/${row.camera.camera}`}
      footer={
        <>
          <p className="data-table__count">
            {TEXTS.pageRange(first + 1, first + pageRows.length, rows.length)}
          </p>
          <Pagination page={shownPage} pageCount={pageCount} onPageChange={setPage} />
        </>
      }
      empty={
        noCameras ? (
          <EmptyState icon={<Glyph name="camera" />} title={TEXTS.emptyTitle} headingLevel={3}>
            {TEXTS.emptyText}
          </EmptyState>
        ) : (
          <EmptyState icon={<Glyph name="search" />} title={TEXTS.noMatchTitle} headingLevel={3}>
            {TEXTS.noMatchText}
          </EmptyState>
        )
      }
    />
  );
}

// Where a camera stands: the station of a deployed one, or what its state allows.
function whereOf(row: ListRow): ReactNode {
  if (row.kind === 'deleted') {
    return row.needsFix ? (
      <Badge tone={BadgeTone.Warning} icon={<Glyph name="warning" />}>
        {TEXTS.needsFix}
      </Badge>
    ) : (
      '—'
    );
  }
  if (row.camera.state === 'Deployed') {
    return row.camera.station ?? '—';
  }
  return row.camera.state === 'Registered' ? TEXTS.ready : TEXTS.noPlace;
}

function rowAction(row: ListRow, onDialog: (dialog: CameraDialog) => void): ReactNode {
  if (row.kind === 'deleted') {
    return (
      <Button
        variant={ButtonVariant.Text}
        icon={<Glyph name="arrows-clockwise" />}
        aria-label={TEXTS.restoreOf(row.camera.identifier)}
        onClick={() => {
          onDialog({ kind: 'restore', camera: row.camera });
        }}
      >
        {TEXTS.restore}
      </Button>
    );
  }
  return (
    <Button
      variant={ButtonVariant.Text}
      icon={<Glyph name="flag" />}
      aria-label={TEXTS.eventOf(row.camera.identifier)}
      onClick={() => {
        onDialog({ kind: 'event', camera: row.camera });
      }}
    >
      {TEXTS.event}
    </Button>
  );
}
