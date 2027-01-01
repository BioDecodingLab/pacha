/**
 * The notices screen «Avisos» of the Figma frame «Avisos: lo que te espera» [128:13338]: the
 * person's notices, unread first, with the filter «Solo sin leer» or «Todos» and the marks of
 * reading (UC-51 V2).
 *
 * A read mark stays on this computer and never becomes a record file, so nobody else sees it
 * (D-992). The list changes as the core's socket announces new notices (D-1059).
 *
 * A coordinator also gets the dialog «Avisos para coordinadoras» of the bell when she opens the
 * screen with cards unread, and the list of the acts that do not count, apart from the acts that
 * count (UC-10 V6, E9.1, E12, E15, E18, E23, E27).
 */

import { ToggleGroup } from 'radix-ui';
import { type ReactNode, useCallback, useEffect, useState } from 'react';

import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useCurrentPerson } from '../../api/current-person.tsx';
import { useSignedInPerson } from '../../api/sign-in.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import '../../components/choice-chips.css';
import type { components } from '../../../shared/api/schema.ts';
import { ShellList } from '../../../shared/api/shell-lists.ts';
import { CoordinatorDialog } from './CoordinatorDialog.tsx';
import { peopleNamedIn, type WordsContext } from './notice-kinds.ts';
import { type Listing, NoticeList, RefusedList } from './NoticeList.tsx';
import { NOTICES } from './texts.ts';
import { useCoordinatorDialog } from './use-coordinator-dialog.ts';
import { useNetworkDrive } from './use-network-drive.ts';
import { usePeopleNames } from './use-people-names.ts';
import { useRefusedActs } from './use-refused-acts.ts';
import './background-work.css';

type NoticeFilter = components['schemas']['NoticeFilter'];

const FILTERS: readonly { readonly value: NoticeFilter; readonly label: string }[] = [
  { value: 'Unread', label: NOTICES.unreadOnly },
  { value: 'All', label: NOTICES.all },
];

function isNoticeFilter(value: string): value is NoticeFilter {
  return value === 'Unread' || value === 'All';
}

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
  const signedIn = useSignedInPerson();
  const coordinator = signedIn?.roles.includes('coordinator') === true ? member : undefined;
  const present = now ?? new Date();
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

  const notices = listing.state === 'ready' ? listing.notices : [];
  const unread = notices.filter((notice) => !notice.read && notice.notice !== null);
  const refusals = useRefusedActs(coordinator);
  const files = refusals.state === 'ready' ? refusals.files : [];
  const nameOf = usePeopleNames(coordinator, [
    ...peopleNamedIn(notices),
    ...files.map((file) => file.author),
  ]);
  const onDrive = useNetworkDrive(
    coordinator,
    notices.some((notice) => notice.kind === 'FolderAccess'),
  );
  const context: WordsContext = { now: present, nameOf, onDrive };

  const coordinators = useCoordinatorDialog({
    coordinator,
    notices,
    settled: listing.state === 'ready' && refusals.state !== 'loading',
    files,
    context,
    markRead: (notice) => void markRead([notice]),
  });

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
        context={context}
        onMark={(notice) => void markRead([notice])}
        onReview={coordinators.review}
        mayReview={coordinator !== undefined}
      />
      <RefusedList refusals={refusals} context={context} />
      <p className="notices__footnote">{NOTICES.footnote}</p>
      {signedIn !== undefined && coordinators.cards.length > 0 ? (
        <CoordinatorDialog
          name={signedIn.displayName}
          cards={coordinators.cards}
          markFailed={markFailed}
          onClose={coordinators.close}
        />
      ) : null}
    </div>
  );
}
