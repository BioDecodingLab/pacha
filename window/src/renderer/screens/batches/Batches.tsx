/**
 * The screen «Lotes» of the Figma: its loading and first-time states (frames 143:14309 and
 * 136:13449), the list of batches (frame 52:2737) with the reminders of UC-06 V5 and V11, and
 * the way into the partition of UC-06.
 */

import { type ReactNode, useEffect, useMemo, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useCurrentPerson } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { IconTile, TileSize, TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { BatchList, OutcomeBanners } from './BatchList.tsx';
import { FOLLOW } from './follow-texts.ts';
import { Partition } from './Partition.tsx';
import { EMPTY_DRAFT, type PartitionDraft } from './partition-view.ts';
import { takePartition, waitingPartition } from './handover.ts';
import { LANDING, listWords, PHRASE } from './texts.ts';
import { type FollowData, readFollow } from './use-follow.ts';
import { LOCK_TIMING, type LockTiming } from './use-partition.ts';
import { useVerdicts, type Verdicts } from './verdicts.ts';
import './batches.css';

/** How the partition starts when a reminder of the list opens it. */
interface PartitionEntry {
  readonly draft?: PartitionDraft;
  readonly reminded?: number;
}

/** Whom the screen serves and where it starts. */
export interface BatchesProps {
  /** The person who uses PACHA, or none before she enters with her account. */
  readonly coordinator: PersonId | undefined;
  /** How her lock is kept, which the stories and tests set. */
  readonly timing?: LockTiming | undefined;
  /** The page at the start. */
  readonly page?: 'landing' | 'partition' | undefined;
  /** The sentence at the start of the partition. */
  readonly draft?: PartitionDraft | undefined;
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * @returns The screen.
 */
export function BatchesScreen(): ReactNode {
  return <Batches coordinator={useCurrentPerson()} />;
}

/**
 * Draws the page «Lotes», or the partition.
 *
 * @param props - The person and the state at the start.
 * @returns The screen.
 */
export function Batches({
  coordinator,
  timing = LOCK_TIMING,
  page: firstPage = 'landing',
  draft,
}: BatchesProps): ReactNode {
  // Another screen may hand a sentence over, such as «Secuencias» (UC-52 V3).
  const [handed] = useState(waitingPartition);
  useEffect(takePartition, []);
  const [page, setPage] = useState(handed === undefined ? firstPage : 'partition');
  // The sentence that a reminder of the list opens, and the figure it counted.
  const [entry, setEntry] = useState<PartitionEntry>(handed === undefined ? {} : { draft: handed });
  const bar = useMemo<ScreenBar | undefined>(
    () => (page === 'partition' ? { crumbs: [{ label: PHRASE.title }] } : undefined),
    [page],
  );
  useScreenBar(bar);
  // Kept above both pages, so that an act still waiting is judged while she partitions.
  const verdicts = useVerdicts(coordinator, timing.heartbeatMs);
  if (coordinator === undefined) {
    return (
      <div className="batches">
        <PageHeader title={LANDING.title} description={LANDING.signIn} />
      </div>
    );
  }
  return (
    <div className="batches">
      {page === 'partition' ? (
        <Partition
          coordinator={coordinator}
          timing={timing}
          draft={entry.draft ?? draft}
          reminded={entry.reminded}
          onDone={() => {
            setPage('landing');
          }}
        />
      ) : (
        <Landing
          coordinator={coordinator}
          timing={timing}
          verdicts={verdicts}
          onPartition={(chosen) => {
            setEntry(chosen);
            setPage('partition');
          }}
        />
      )}
    </div>
  );
}

// The skeleton of the table that the list will fill, which assistive tools do not read.
function Skeleton(): ReactNode {
  return (
    <div className="batches-skeleton" aria-hidden="true">
      {Array.from({ length: 8 }, (_, row) => (
        <div key={row}>
          {Array.from({ length: 6 }, (_, cell) => (
            <span key={cell} />
          ))}
        </div>
      ))}
    </div>
  );
}

// The reminders of UC-06 V5 and V11, each with the way into the partition that answers it.
function Reminders({
  data,
  onPartition,
}: {
  readonly data: FollowData;
  readonly onPartition: (entry: PartitionEntry) => void;
}): ReactNode {
  const { review, reopened } = data;
  const reminder = (text: string, action: string, entry: PartitionEntry): ReactNode => (
    <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="status">
      <div className="batches-notice">
        <span>{text}</span>
        <Button
          variant={ButtonVariant.Soft}
          onClick={() => {
            onPartition(entry);
          }}
        >
          {action}
        </Button>
      </div>
    </Banner>
  );
  const surveys = listWords(
    (reopened?.surveys ?? []).map((id) => data.surveys.get(id) ?? id.slice(0, 8)),
  );
  return (
    <>
      {data.unread > 0 ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {FOLLOW.unreadRows(data.unread)}
        </Banner>
      ) : null}
      {data.remindersFailed ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {FOLLOW.reminderFailed}
        </Banner>
      ) : null}
      {review === null
        ? null
        : reminder(
            FOLLOW.reviewReminder(review.fields_waiting, review.longest_wait),
            FOLLOW.makeReview,
            {
              draft: { ...EMPTY_DRAFT, kind: 'Review', criterion: 'BySpeciesGroup' },
              reminded: review.fields_waiting,
            },
          )}
      {reopened === null
        ? null
        : reminder(
            FOLLOW.reopenedReminder(reopened.fields_waiting, surveys, reopened.cause),
            FOLLOW.cutReopened,
            { draft: { ...EMPTY_DRAFT, survey: reopened.surveys[0] } },
          )}
    </>
  );
}

function Landing({
  coordinator,
  timing,
  verdicts,
  onPartition,
}: {
  readonly coordinator: PersonId;
  readonly timing: LockTiming;
  readonly verdicts: Verdicts;
  readonly onPartition: (entry: PartitionEntry) => void;
}): ReactNode {
  // A batch in the address is the one that «Secuencias» asks to see (UC-52 V6).
  const [addressed] = useState(() => window.location.hash.split('/')[2]);
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  // useLoaded keeps the last answer while a new key loads, so the rows stay on the screen while
  // the list is read again after an act.
  const read = useLoaded(
    () => readFollow(api, coordinator),
    `${coordinator} ${String(attempt)} ${String(verdicts.version)}`,
  );
  const reload = (): void => {
    setAttempt(attempt + 1);
  };
  const shown = read.kind === 'ready' ? read.value : undefined;
  if (read.kind === 'loading') {
    return (
      <div role="status" aria-label={LANDING.loadingLabel}>
        <PageHeader title={LANDING.title} description={LANDING.loading} />
        <p className="batches-loading-note">
          <Glyph name="download" />
          {LANDING.loadingNote}
        </p>
        <Skeleton />
      </div>
    );
  }
  const word = <OutcomeBanners followed={verdicts.followed} onClose={verdicts.dismiss} />;
  if (shown === undefined) {
    return (
      <>
        <PageHeader title={LANDING.title} description={LANDING.subtitle} />
        {word}
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {read.kind === 'failed' ? read.message : null}
        </Banner>
        <Button variant={ButtonVariant.Soft} onClick={reload}>
          {LANDING.retry}
        </Button>
      </>
    );
  }
  const partition = (
    <Button
      variant={ButtonVariant.Primary}
      icon={<Glyph name="plus" />}
      onClick={() => {
        onPartition({});
      }}
    >
      {LANDING.partition}
    </Button>
  );
  const reminders = <Reminders data={shown} onPartition={onPartition} />;
  const sought = shown.rows.find((row) => row.summary.batch === addressed)?.summary.code;
  const gone =
    addressed !== undefined && sought === undefined ? (
      <Notice kind={NoticeKind.Quiet} icon={<Glyph name="info" />}>
        {LANDING.goneBatch}
      </Notice>
    ) : null;
  if (shown.rows.length > 0) {
    return (
      <BatchList
        coordinator={coordinator}
        data={shown}
        initialSearch={sought}
        heartbeatMs={timing.heartbeatMs}
        notices={
          <>
            {gone}
            {word}
            {reminders}
          </>
        }
        onReload={reload}
        onSent={verdicts.follow}
        onPartition={() => {
          onPartition({});
        }}
      />
    );
  }
  return (
    <>
      <PageHeader title={LANDING.title} description={LANDING.subtitle} />
      {word}
      {reminders}
      {gone}
      <div className="batches-empty">
        <EmptyState
          title={LANDING.emptyTitle}
          headingLevel={2}
          illustration={
            <span className="batches-illustration">
              <IconTile tone={TileTone.Info} size={TileSize.Large}>
                <Glyph name="film" />
              </IconTile>
              <IconTile tone={TileTone.Success} size={TileSize.Large}>
                <Glyph name="stack" />
              </IconTile>
              <IconTile tone={TileTone.Warning} size={TileSize.Large}>
                <Glyph name="users" />
              </IconTile>
            </span>
          }
          action={
            <span className="batches-empty__actions">
              {partition}
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="upload" />}
                onClick={() => {
                  window.location.hash = '#/tarjetas';
                }}
              >
                {LANDING.importCard}
              </Button>
            </span>
          }
        >
          {LANDING.emptyText}
        </EmptyState>
      </div>
    </>
  );
}
