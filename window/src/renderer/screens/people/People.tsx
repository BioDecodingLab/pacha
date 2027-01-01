/**
 * The screen «Personas» (UC-36), frame 53:2871: the listing of the organisation's people, with
 * the pages that it opens. A person who is no coordinator sees her own record only.
 */

import { type ReactNode, useRef, useState } from 'react';

import type { OperationAnswer } from '../../api/local-api.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { useSignedInPerson } from '../../api/sign-in.tsx';
import { Avatar, AvatarTone } from '../../components/Avatar.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { BriefNoticeProvider } from '../../components/BriefNotices.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { type DataColumn, DataTable, Pagination } from '../../components/DataTable.tsx';
import { FilterMenu } from '../../components/FilterMenu.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { SearchField } from '../../components/TextField.tsx';
import { read, withDisplayNames } from './calls.ts';
import { InviteDialog } from './InviteDialog.tsx';
import { OwnRecord } from './OwnRecord.tsx';
import {
  agoText,
  counts,
  isAnonymised,
  lastSynchronised,
  type Named,
  narrow,
  PAGE_SIZE,
  type PeopleFilter,
  type PersonDetail,
  type PersonListItem,
  type Role,
  ROLES,
  shownName,
} from './people-view.ts';
import { PersonPage } from './PersonPage.tsx';
import { RoleMatrix } from './RoleMatrix.tsx';
import { ROLE_NAMES, TEXTS } from './texts.ts';
import './people.css';

/** The page of the screen that shows. */
type View =
  | { readonly kind: 'list' }
  | { readonly kind: 'matrix' }
  | { readonly kind: 'own' }
  | { readonly kind: 'person'; readonly person: string };

const ROLE_TONES: Readonly<Record<Role, BadgeTone>> = {
  annotator: BadgeTone.Neutral,
  expert: BadgeTone.Info,
  specialist: BadgeTone.Violet,
  coordinator: BadgeTone.Success,
  'ML practitioner': BadgeTone.Warning,
};

const AVATAR_TONES = Object.values(AvatarTone);

/** What a test or a story fixes; the application passes nothing. */
export interface PeopleProps {
  /** The present, which a story fixes so its moments hold still. */
  readonly now?: Date | undefined;
}

/**
 * Draws the screen for the person who uses PACHA.
 *
 * @param props - The present.
 * @returns The listing and its pages for a coordinator, and her own record for anyone else.
 */
export function People({ now }: PeopleProps): ReactNode {
  const [opened] = useState(() => now ?? new Date());
  const page = useRef<HTMLDivElement>(null);
  // Another page of the screen starts at its top and takes the focus. Without both, it keeps
  // the listing's scroll, and the focus falls back to the window's start (WCAG 2.2, 2.4.3).
  const showTop = (): void => {
    page.current?.focus({ preventScroll: true });
    page.current?.scrollIntoView({ block: 'start' });
  };
  return (
    <BriefNoticeProvider>
      <div className="people" ref={page} tabIndex={-1}>
        <PeopleContent now={now ?? opened} onPageChange={showTop} />
      </div>
    </BriefNoticeProvider>
  );
}

/**
 * Draws «Tu registro» on its own address, which the person's card opens whatever her roles
 * (UC-36 V6, V8). A coordinator meets the listing at `#/personas`, so the card needs an address
 * of its own.
 *
 * @param props - The present.
 * @returns Her own record, with no way back to a listing.
 */
export function OwnRecordScreen({ now }: PeopleProps): ReactNode {
  const [opened] = useState(() => now ?? new Date());
  const member = useSignedInPerson();
  return (
    <BriefNoticeProvider>
      <div className="people">
        {member === undefined ? (
          <p role="status">{TEXTS.reading}</p>
        ) : (
          <OwnRecord
            person={member.person}
            roles={member.roles}
            thisComputer={member.thisComputer}
            now={opened}
          />
        )}
      </div>
    </BriefNoticeProvider>
  );
}

function PeopleContent({
  now,
  onPageChange,
}: {
  readonly now: Date;
  readonly onPageChange: () => void;
}): ReactNode {
  const member = useSignedInPerson();
  const [view, setView] = useState<View>({ kind: 'list' });
  const show = (next: View): void => {
    setView(next);
    onPageChange();
  };
  if (member === undefined) {
    return <p role="status">{TEXTS.reading}</p>;
  }
  if (!member.roles.includes('coordinator')) {
    return (
      <OwnRecord
        person={member.person}
        roles={member.roles}
        thisComputer={member.thisComputer}
        now={now}
      />
    );
  }
  return (
    <Coordination
      coordinator={member.person}
      roles={member.roles}
      organisation={member.organisationName}
      thisComputer={member.thisComputer}
      now={now}
      view={view}
      onView={show}
    />
  );
}

interface CoordinationProps {
  readonly coordinator: string;
  /** Her roles in force, which «Tu registro» reads. */
  readonly roles: readonly Role[];
  readonly organisation: string;
  readonly thisComputer: string;
  readonly now: Date;
  readonly view: View;
  readonly onView: (view: View) => void;
}

function Coordination({
  coordinator,
  roles,
  organisation,
  thisComputer,
  now,
  view,
  onView,
}: CoordinationProps): ReactNode {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const listing = useLoaded(
    () =>
      read(api, '/synchronisation/get_people_listing', { coordinator, role: null, status: null }),
    `${coordinator} ${String(revision)}`,
  );
  const reload = (): void => {
    setRevision((current) => current + 1);
  };
  const back = (): void => {
    onView({ kind: 'list' });
  };
  const open = (person: string): void => {
    setNotice(null);
    onView({ kind: 'person', person });
  };
  if (view.kind === 'matrix') {
    return <RoleMatrix coordinator={coordinator} onBack={back} />;
  }
  if (view.kind === 'own') {
    return (
      <OwnRecord
        person={coordinator}
        roles={roles}
        thisComputer={thisComputer}
        now={now}
        onBack={back}
      />
    );
  }
  if (view.kind === 'person') {
    return (
      <PersonPage
        key={view.person}
        coordinator={coordinator}
        person={view.person}
        thisComputer={thisComputer}
        now={now}
        onBack={back}
        onChanged={reload}
        onDeleted={(words) => {
          setNotice(words);
          reload();
          back();
        }}
      />
    );
  }
  return (
    <Listing
      coordinator={coordinator}
      organisation={organisation}
      now={now}
      listing={listing}
      revision={revision}
      notice={notice}
      onReload={reload}
      onOpen={open}
      onView={onView}
    />
  );
}

/** A person of the listing, with her display name once the screen has read it. */
type ListedPerson = PersonListItem & Named;

interface ListingProps {
  readonly coordinator: string;
  readonly organisation: string;
  readonly now: Date;
  readonly listing: Loaded<OperationAnswer<'/synchronisation/get_people_listing'>>;
  readonly revision: number;
  /** What the last deletion withdrew. */
  readonly notice: string | null;
  readonly onReload: () => void;
  readonly onOpen: (person: string) => void;
  readonly onView: (view: View) => void;
}

function Listing({
  coordinator,
  organisation,
  now,
  listing,
  revision,
  notice,
  onReload,
  onOpen,
  onView,
}: ListingProps): ReactNode {
  const api = useLocalApi();
  const [inviting, setInviting] = useState(false);
  const [filter, setFilter] = useState<PeopleFilter>({ query: '', roles: [], statuses: [] });
  const [page, setPage] = useState(1);
  const listed = listing.kind === 'ready' ? listing.value.people : [];

  // A person whom another computer recorded has no full name here until an exchange reads her
  // person file (D-770). Until then, her own record is read for her display name, which the
  // search and each row use.
  const nameless = listed.filter((one) => one.full_name === '');
  const named = useLoaded(
    async () => ({
      kind: 'ready' as const,
      value: await withDisplayNames(api, coordinator, nameless),
    }),
    `${nameless.map((one) => one.person).join(' ')} ${String(revision)}`,
  );
  const displayNames = new Map(
    named.kind === 'ready' ? named.value.map((one) => [one.person, one.display_name]) : [],
  );
  const people: readonly ListedPerson[] = listed.map((one) => ({
    ...one,
    display_name: displayNames.get(one.person),
  }));

  // A contact is in the coordinators' folder only, so the core matches it.
  const typed = filter.query.trim();
  const byContact = useLoaded(async () => {
    if (!typed.includes('@')) {
      return { kind: 'ready' as const, value: null };
    }
    const found = await read(api, '/synchronisation/get_person_by_contact', {
      coordinator,
      contact: typed,
    });
    return found.kind === 'ready'
      ? { kind: 'ready' as const, value: found.value?.person ?? null }
      : found;
  }, typed);
  const found = narrow(people, filter, byContact.kind === 'ready' ? byContact.value : null);
  const pageCount = Math.max(1, Math.ceil(found.length / PAGE_SIZE));
  const shownPage = Math.min(page, pageCount);
  const rows = found.slice((shownPage - 1) * PAGE_SIZE, shownPage * PAGE_SIZE);

  // The listing gives no contact and no computer, so the screen reads each person of the page.
  const shown = rows.map((one) => one.person).join(' ');
  const details = useLoaded(
    async () => {
      const reads = await Promise.all(
        rows.map((one) =>
          read(api, '/synchronisation/get_person', { coordinator, person: one.person }),
        ),
      );
      return {
        kind: 'ready' as const,
        value: new Map<string, PersonDetail>(
          reads.flatMap((one) =>
            one.kind === 'ready' ? [[one.value.person, one.value] as const] : [],
          ),
        ),
      };
    },
    `${shown} ${String(revision)}`,
  );
  const detailOf = (person: string): PersonDetail | undefined =>
    details.kind === 'ready' ? details.value.get(person) : undefined;

  const columns: readonly DataColumn<ListedPerson>[] = [
    {
      key: 'person',
      header: TEXTS.columns.person,
      width: 440,
      render: (one) => (
        <div className="people__who">
          <Avatar
            name={shownName(one)}
            tone={AVATAR_TONES[people.indexOf(one) % AVATAR_TONES.length] ?? AvatarTone.Leaf}
            decorative
          />
          <div>
            <button
              type="button"
              className="people__name data-cell__main"
              onClick={() => {
                onOpen(one.person);
              }}
            >
              {shownName(one)}
            </button>
            <span className="data-cell__sub">{detailOf(one.person)?.contact}</span>
          </div>
        </div>
      ),
    },
    {
      key: 'roles',
      header: TEXTS.columns.roles,
      width: 340,
      render: (one) => (
        <span className="people__badges">
          {one.roles.length === 0 && !isAnonymised(one) ? (
            <Badge tone={BadgeTone.Warning}>{TEXTS.awaitsRole}</Badge>
          ) : null}
          {one.roles.map((role) => (
            <Badge key={role} tone={ROLE_TONES[role]}>
              {ROLE_NAMES[role]}
            </Badge>
          ))}
        </span>
      ),
    },
    {
      key: 'status',
      header: TEXTS.columns.status,
      width: 180,
      render: (one) => (
        <div>
          <Badge tone={one.status === 'Active' ? BadgeTone.Success : BadgeTone.Neutral} dot>
            {TEXTS.status[one.status]}
          </Badge>
          {one.open_load > 0 && (
            <span className="data-cell__sub people__load">{TEXTS.openLoad(one.open_load)}</span>
          )}
        </div>
      ),
    },
    {
      key: 'devices',
      header: TEXTS.columns.devices,
      width: 250,
      render: (one) => {
        const live = detailOf(one.person)?.devices.filter((device) => !device.revoked).length;
        return live === undefined || live === 0 ? '—' : TEXTS.computers(live);
      },
    },
    {
      key: 'synchronised',
      header: TEXTS.columns.synchronised,
      width: 250,
      render: (one) => {
        const moment = lastSynchronised(detailOf(one.person)?.devices ?? []);
        return moment === null ? '—' : agoText(moment, now);
      },
    },
  ];

  const sole =
    listing.kind === 'ready' && listing.value.only_active_coordinator
      ? people.find((one) => one.status === 'Active' && one.roles.includes('coordinator'))
      : undefined;
  const active = people.filter((one) => one.status === 'Active').length;

  return (
    <>
      <PageHeader
        title={TEXTS.screenTitle}
        {...(listing.kind === 'ready' && {
          description: `${TEXTS.lead(active, organisation)} ${TEXTS.folderHolders(listing.value.coordinators_folder_holders)}`,
        })}
        actions={
          <>
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="user" />}
              onClick={() => {
                onView({ kind: 'own' });
              }}
            >
              {TEXTS.ownButton}
            </Button>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="shield-check" />}
              onClick={() => {
                onView({ kind: 'matrix' });
              }}
            >
              {TEXTS.rolesButton}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="user-plus" />}
              onClick={() => {
                setInviting(true);
              }}
            >
              {TEXTS.invite}
            </Button>
          </>
        }
      />
      {notice === null ? null : (
        <Banner tone={BannerTone.Success} icon={<Glyph name="check-circle" />} role="status">
          {notice}
        </Banner>
      )}
      {listing.kind === 'loading' && <p role="status">{TEXTS.reading}</p>}
      {listing.kind === 'failed' && (
        <>
          <p role="alert">{listing.message}</p>
          <Button variant={ButtonVariant.Secondary} onClick={onReload}>
            {TEXTS.retry}
          </Button>
        </>
      )}
      {listing.kind === 'ready' && (
        <>
          <ul className="people__counts">
            {counts(people).map((one) => (
              <li key={one.key}>
                <strong>{one.value}</strong> <span>{one.label}</span>
              </li>
            ))}
          </ul>
          {sole === undefined ? null : (
            <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
              {TEXTS.onlyCoordinator(shownName(sole))}
            </Banner>
          )}
          <DataTable
            title={TEXTS.tableTitle}
            tools={
              <div className="people__tools">
                <SearchField
                  label={TEXTS.search}
                  value={filter.query}
                  onChange={(event) => {
                    setFilter({ ...filter, query: event.target.value });
                    setPage(1);
                  }}
                />
                <FilterMenu
                  label={TEXTS.filterRole}
                  options={ROLES.map((role) => ({ value: role, label: ROLE_NAMES[role] }))}
                  selected={filter.roles}
                  onSelectedChange={(roles) => {
                    setFilter({ ...filter, roles });
                    setPage(1);
                  }}
                />
                <FilterMenu
                  label={TEXTS.filterStatus}
                  options={(['Active', 'Inactive'] as const).map((status) => ({
                    value: status,
                    label: TEXTS.status[status],
                  }))}
                  selected={filter.statuses}
                  onSelectedChange={(statuses) => {
                    setFilter({ ...filter, statuses });
                    setPage(1);
                  }}
                />
              </div>
            }
            columns={columns}
            rows={rows}
            rowKey={(one) => one.person}
            empty={
              // A search that the core did not answer must not read as one that found nobody.
              byContact.kind === 'failed' ? (
                <p role="alert">{byContact.message}</p>
              ) : (
                <p>{TEXTS.noMatch}</p>
              )
            }
            footer={
              found.length === 0 ? undefined : (
                <div className="people__pages">
                  <span>
                    {TEXTS.range(
                      (shownPage - 1) * PAGE_SIZE + 1,
                      (shownPage - 1) * PAGE_SIZE + rows.length,
                      found.length,
                    )}
                  </span>
                  <Pagination page={shownPage} pageCount={pageCount} onPageChange={setPage} />
                </div>
              )
            }
          />
        </>
      )}
      {inviting && (
        <InviteDialog
          coordinator={coordinator}
          onClose={() => {
            setInviting(false);
          }}
          onInvited={onReload}
          onOpenPerson={onOpen}
        />
      )}
    </>
  );
}
