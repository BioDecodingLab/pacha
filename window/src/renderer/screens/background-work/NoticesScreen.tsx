/**
 * The notices screen «Avisos» of the Figma frame «Avisos: lo que te espera» [128:13338]: the
 * person's notices, unread first, with the filter «Solo sin leer» or «Todos» and the marks of
 * reading (UC-51 V2).
 *
 * A read mark stays on this computer and never becomes a record file, so nobody else sees it
 * (D-992). The list changes as the core's socket announces new notices (D-1059).
 */

import { ToggleGroup } from 'radix-ui';
import { type ReactNode, useCallback, useEffect, useState } from 'react';

import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import '../../components/choice-chips.css';
import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { WorkGlyph } from './glyphs.tsx';
import { groupByDay, type NoticeDay } from './notice-view.ts';
import { NOTICES } from './texts.ts';
import './background-work.css';

type Notice = components['schemas']['Notice'];
type NoticeFilter = components['schemas']['NoticeFilter'];

const FILTERS: readonly { readonly value: NoticeFilter; readonly label: string }[] = [
  { value: 'Unread', label: NOTICES.unreadOnly },
  { value: 'All', label: NOTICES.all },
];

function isNoticeFilter(value: string): value is NoticeFilter {
  return value === 'Unread' || value === 'All';
}

/** What the screen knows of the list. */
type Listing =
  | { readonly state: 'loading' }
  | { readonly state: 'unavailable' }
  | { readonly state: 'ready'; readonly notices: readonly Notice[] };

/** What the screen needs besides the core. */
export interface NoticesScreenProps {
  /** The present, which tells «Hoy» from «Ayer»; tests fix it. */
  readonly now?: Date | undefined;
}

/**
 * Draws the notices screen.
 *
 * @param props - The present.
 * @returns The page header, the filter and the list.
 */
export function NoticesScreen({ now }: NoticesScreenProps): ReactNode {
  const api = useLocalApi();
  const member = useCurrentPerson();
  const [filter, setFilter] = useState<NoticeFilter>('Unread');
  const [listing, setListing] = useState<Listing>({ state: 'loading' });
  const [markFailed, setMarkFailed] = useState(false);

  // Each announcement of the core, and each mark of reading, raises the revision, and the
  // effect reads the list again.
  const [revision, setRevision] = useState(0);
  const reread = useCallback(() => {
    setRevision((count) => count + 1);
  }, []);

  useEffect(() => {
    if (member === undefined) {
      return undefined;
    }
    // An answer that arrives after a newer read started is dropped, so a slow answer under the
    // old filter never replaces the list of the new one.
    let current = true;
    void api.call('/desktop_shell/list_notices', { member, filter }).then((result) => {
      if (current) {
        setListing(
          result.outcome === CallOutcome.Done
            ? { state: 'ready', notices: result.answer }
            : { state: 'unavailable' },
        );
      }
    });
    return () => {
      current = false;
    };
  }, [api, member, filter, revision]);
  useListChanges(ShellList.Notices, reread);

  const markRead = async (notices: readonly string[]): Promise<void> => {
    if (member === undefined || notices.length === 0) {
      return;
    }
    const result = await api.call('/desktop_shell/mark_notices_read', {
      member,
      notices: [...notices],
    });
    setMarkFailed(result.outcome !== CallOutcome.Done);
    reread();
  };

  const unread =
    listing.state === 'ready'
      ? listing.notices.filter((notice) => !notice.read && notice.notice !== null)
      : [];
  return (
    <div className="notices">
      <PageHeader
        title={NOTICES.title}
        description={NOTICES.description}
        actions={
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="arrow-right" />}
            disabled={unread.length === 0}
            onClick={() => void markRead(unread.map((notice) => notice.notice ?? ''))}
          >
            {NOTICES.markAll}
          </Button>
        }
      />
      <ToggleGroup.Root
        type="single"
        className="choice-chips"
        aria-label={NOTICES.filterLabel}
        value={filter}
        onValueChange={(value) => {
          // A click on the chosen chip would leave no chip chosen, so the filter stays.
          if (isNoticeFilter(value)) {
            setFilter(value);
          }
        }}
      >
        {FILTERS.map(({ value, label }) => (
          <ToggleGroup.Item key={value} value={value} className="choice-chip">
            {label}
          </ToggleGroup.Item>
        ))}
      </ToggleGroup.Root>
      {markFailed ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {NOTICES.markFailed}
        </Banner>
      ) : null}
      <NoticeList
        member={member}
        listing={listing}
        filter={filter}
        now={now ?? new Date()}
        onMark={(notice) => void markRead([notice])}
      />
      <p className="notices__footnote">{NOTICES.footnote}</p>
    </div>
  );
}

interface NoticeListProps {
  readonly member: PersonId | undefined;
  readonly listing: Listing;
  readonly filter: NoticeFilter;
  readonly now: Date;
  readonly onMark: (notice: string) => void;
}

/**
 * Draws the notices by day, or what the screen knows instead of them.
 *
 * @param props - The person, the list, the filter, the present and the mark of reading.
 * @returns The list or a line that says why no list shows.
 */
function NoticeList({ member, listing, filter, now, onMark }: NoticeListProps): ReactNode {
  if (member === undefined) {
    return <p className="notices__status">{NOTICES.noPerson}</p>;
  }
  if (listing.state === 'loading') {
    return (
      <p className="notices__status" role="status">
        {NOTICES.loading}
      </p>
    );
  }
  if (listing.state === 'unavailable') {
    return (
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {NOTICES.coreUnavailable}
      </Banner>
    );
  }
  if (listing.notices.length === 0) {
    return (
      <p className="notices__status">{filter === 'Unread' ? NOTICES.noneUnread : NOTICES.none}</p>
    );
  }
  return (
    <section className="notices__list" aria-label={NOTICES.listLabel}>
      {groupByDay(listing.notices, now).map((day, index) => (
        <NoticeGroup key={`${day.label}-${index.toString()}`} day={day} onMark={onMark} />
      ))}
    </section>
  );
}

/**
 * Draws the notices of one day under its heading, «Hoy», «Ayer» or the date.
 *
 * @param props - The day and the mark of reading.
 * @param props.day - The day's heading and notices.
 * @param props.onMark - Marks one notice read.
 * @returns The heading and the day's list.
 */
function NoticeGroup({
  day,
  onMark,
}: {
  readonly day: NoticeDay;
  readonly onMark: (notice: string) => void;
}): ReactNode {
  return (
    <>
      <h2 className="notices__day">{day.label}</h2>
      <ul className="notices__day-list">
        {day.notices.map((notice, index) => (
          <li key={notice.notice ?? `${day.label}-${index.toString()}`} className="notice-row">
            <span className="notice-row__tile" aria-hidden="true">
              <WorkGlyph name="bell" />
            </span>
            <div className="notice-row__texts">
              <p className="notice-row__title">{notice.text ?? NOTICES.untitled}</p>
              <p className="notice-row__state">{notice.read ? NOTICES.read : NOTICES.unread}</p>
            </div>
            {!notice.read && notice.notice !== null ? (
              <Button
                variant={ButtonVariant.Soft}
                aria-label={`${NOTICES.markOne}: ${notice.text ?? NOTICES.untitled}`}
                onClick={() => {
                  onMark(notice.notice ?? '');
                }}
              >
                {NOTICES.markOne}
              </Button>
            ) : null}
            <span
              className={
                notice.read ? 'notice-row__dot' : 'notice-row__dot notice-row__dot--unread'
              }
              aria-hidden="true"
            />
          </li>
        ))}
      </ul>
    </>
  );
}
