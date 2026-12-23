/**
 * The screen «Lotes» of the Figma: its loading and first-time states (frames 143:14309 and
 * 136:13449), and the way into the partition of UC-06.
 *
 * The list of batches and what happens to them belong to the screens of UC-07 and of the
 * batch follow-up, so this screen only says how many are open.
 */

import { type ReactNode, useMemo, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useCurrentPerson } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { IconTile, TileSize, TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { failureText } from './calls.ts';
import { Partition } from './Partition.tsx';
import type { PartitionDraft } from './partition-view.ts';
import { LANDING, PHRASE } from './texts.ts';
import { LOCK_TIMING, type LockTiming } from './use-partition.ts';
import './batches.css';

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
  const [page, setPage] = useState(firstPage);
  const bar = useMemo<ScreenBar | undefined>(
    () => (page === 'partition' ? { crumbs: [{ label: PHRASE.title }] } : undefined),
    [page],
  );
  useScreenBar(bar);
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
          draft={draft}
          onDone={() => {
            setPage('landing');
          }}
        />
      ) : (
        <Landing
          coordinator={coordinator}
          onPartition={() => {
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

function Landing({
  coordinator,
  onPartition,
}: {
  readonly coordinator: PersonId;
  readonly onPartition: () => void;
}): ReactNode {
  const api = useLocalApi();
  const [attempt, setAttempt] = useState(0);
  const open = useLoaded(
    async (): Promise<Loaded<number>> => {
      const listed = await api.call('/annotation/list_batches_to_distribute', { coordinator });
      return listed.outcome === CallOutcome.Done
        ? { kind: 'ready', value: listed.answer.length }
        : { kind: 'failed', message: failureText(listed) };
    },
    `${coordinator} ${String(attempt)}`,
  );
  if (open.kind === 'loading') {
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
  const partition = (
    <Button variant={ButtonVariant.Primary} icon={<Glyph name="plus" />} onClick={onPartition}>
      {LANDING.partition}
    </Button>
  );
  if (open.kind === 'failed') {
    return (
      <>
        <PageHeader title={LANDING.title} description={LANDING.subtitle} />
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {open.message}
        </Banner>
        <Button
          variant={ButtonVariant.Soft}
          onClick={() => {
            setAttempt(attempt + 1);
          }}
        >
          {LANDING.retry}
        </Button>
      </>
    );
  }
  if (open.value > 0) {
    return (
      <PageHeader
        title={LANDING.title}
        description={LANDING.open(open.value)}
        actions={partition}
      />
    );
  }
  return (
    <>
      <PageHeader title={LANDING.title} description={LANDING.subtitle} />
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
