/**
 * Step 3 of the import, «Importar y verificar»: the copy under way, its result, or the copy cut.
 *
 * The cards follow Figma frame 56:3974 (UC-14 main.3 and main.4, light and dark) and the case
 * screen 886:116844 (UC-14 E3). The core records each file as it copies it, so the figures
 * grow while the copy runs and stay true when the copy stops halfway (UC-14 main.4, E16).
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { ProgressBar } from '../../components/ProgressBar.tsx';
import { countLabel } from './format.ts';
import { isRepeatedImport } from './import-flow.ts';
import { CANCELLED, COPY, RESULT, STOPPED, TIMESTAMP_ISSUES, UNREADABLE_REASONS } from './texts.ts';

type Schemas = components['schemas'];

/** One stage of the copy, with its own bar. */
function Stage({
  label,
  done,
  total,
  finished,
}: {
  readonly label: string;
  readonly done: number;
  readonly total: number;
  readonly finished: boolean;
}): ReactNode {
  const state = finished || (total > 0 && done >= total) ? COPY.ready : COPY.waiting;
  const shown = finished ? total : done;
  return (
    <li className="import-stage">
      <p className="import-stage__head">
        <span className="import-stage__label">{label}</span>
        <span className="import-stage__state">
          {finished || done >= total ? state : `${countLabel(shown)} / ${countLabel(total)}`}
        </span>
      </p>
      <ProgressBar label={label} done={shown} total={Math.max(total, 1)} />
    </li>
  );
}

/** What the card of the copy under way shows. */
export interface CopyCardProps {
  /** The files the card holds, as the preview counted them. */
  readonly fileCount: number;
  /** What the core recorded so far, once a first reading answered. */
  readonly progress: Schemas['CardImportResult'] | undefined;
  /** Whether the copy ended, so the sequences are made. */
  readonly finished: boolean;
}

/**
 * Shows how far the copy, the check of each fingerprint and the grouping have gone.
 *
 * @param props - The file count and the figures so far.
 * @returns The card.
 */
export function CopyCard({ fileCount, progress, finished }: CopyCardProps): ReactNode {
  return (
    <section className="import-card" aria-label={COPY.card}>
      <CardHeader
        title={COPY.card}
        subtitle={COPY.subtitle}
        icon={<Glyph name="check" />}
        iconTone={TileTone.Success}
      />
      <ul className="import-stages">
        <Stage
          label={COPY.copy}
          done={progress?.media_recorded ?? 0}
          total={fileCount}
          finished={finished}
        />
        <Stage
          label={COPY.verify}
          done={progress?.media_copied ?? 0}
          total={fileCount}
          finished={finished}
        />
        <Stage label={COPY.group} done={finished ? 1 : 0} total={1} finished={finished} />
      </ul>
      <p className="import-card__note">{COPY.resume}</p>
    </section>
  );
}

/** One list of files that the result names apart, such as the unverified ones. */
function FileList({
  title,
  note,
  files,
}: {
  readonly title: string;
  readonly note?: string;
  readonly files: readonly string[];
}): ReactNode {
  return files.length === 0 ? null : (
    <div className="import-files">
      <h3 className="import-card__label">{title}</h3>
      {note === undefined ? null : <p className="import-card__note">{note}</p>}
      <ul className="import-files__list">
        {files.map((file) => (
          <li key={file}>{file}</li>
        ))}
      </ul>
    </div>
  );
}

/** What the result shows and offers. */
export interface ResultCardsProps {
  /** What the import created (UC-14 main.4). */
  readonly result: Schemas['CardImportResult'];
  /** The card's name. */
  readonly card: string;
  /** Whether the card's files carry GPS coordinates, as the preview read. */
  readonly carriesGps: boolean;
}

/**
 * Shows the result of the import and the models that classify its sequences (UC-14 main.4).
 *
 * The models' task is followed and cancelled in the background work (UC-50), as the card's
 * subtitle says, so the card offers no button of its own (Figma 56:3974).
 *
 * @param props - The result.
 * @returns The card of the import, and the card of the models where the result names one.
 */
export function ResultCards({ result, card, carriesGps }: ResultCardsProps): ReactNode {
  const ingested = result.deployment_state === 'Ingested';
  const { classification } = result;
  const repeated = isRepeatedImport(result);
  const modelsTitle = repeated ? RESULT.modelsAgain : RESULT.models;
  return (
    <div className="import-result">
      <section className="import-card" aria-label={RESULT.card}>
        <CardHeader
          title={RESULT.card}
          subtitle={RESULT.cardSubtitle(card, result.media_recorded, result.sequence_count)}
          icon={<Glyph name="check" />}
          iconTone={TileTone.Warning}
        />
        <dl className="import-facts">
          <dt>{RESULT.deployment}</dt>
          <dd>
            <Badge tone={ingested ? BadgeTone.Success : BadgeTone.Info} dot>
              {ingested ? RESULT.ingested : RESULT.active}
            </Badge>{' '}
            <span className="import-card__note">
              {result.visit.action === 'retrieval' ? RESULT.retrieval : RESULT.revision}
            </span>
          </dd>
          <dt>{RESULT.night}</dt>
          <dd>{RESULT.nightShare(result.night_share, result.visit.station)}</dd>
          {carriesGps ? (
            <>
              <dt>{RESULT.gps}</dt>
              <dd>{RESULT.gpsNote}</dd>
            </>
          ) : null}
        </dl>
        <FileList
          title={RESULT.unverified(result.unverified_files.length)}
          note={RESULT.unverifiedNote}
          files={result.unverified_files.map(({ file_name }) => file_name)}
        />
        <FileList
          title={RESULT.unreadable(result.unreadable_videos.length)}
          note={RESULT.unreadableNote(result.unreadable_videos.length)}
          files={result.unreadable_videos.map(
            ({ file_name, reason }) => `${file_name}: ${UNREADABLE_REASONS[reason] ?? reason}`,
          )}
        />
        <FileList
          title={RESULT.timestamps(result.timestamp_issues.length)}
          files={result.timestamp_issues.map(
            ({ file_name, issue }) => `${file_name}: ${TIMESTAMP_ISSUES[issue] ?? issue}`,
          )}
        />
        <FileList
          title={RESULT.leftOut(result.files_left_out.length)}
          files={result.files_left_out.map(({ file_name }) => file_name)}
        />
      </section>
      {/* With no model in use no run exists, so no card names one (UC-14 step 4). */}
      {classification.models.length === 0 ? null : (
        <section className="import-card" aria-label={modelsTitle}>
          <CardHeader
            title={modelsTitle}
            subtitle={
              repeated
                ? RESULT.modelsAgainSubtitle
                : RESULT.modelsSubtitle(classification.sequence_count)
            }
            icon={<Glyph name="film" />}
            iconTone={TileTone.Warning}
          />
          <ul className="import-models">
            {classification.models.map((model) => (
              <li key={model.job} className="import-models__model">
                <span className="import-models__name">{model.name}</span>
                {model.untested ? <Badge tone={BadgeTone.Error}>{RESULT.untested}</Badge> : null}
              </li>
            ))}
          </ul>
          {classification.models.some((model) => model.untested) ? (
            <p className="import-card__note">{RESULT.untestedNote}</p>
          ) : null}
        </section>
      )}
    </div>
  );
}

/** What the card of a cut copy shows. */
export interface StoppedCardProps {
  /** What arrived before the cut (UC-14 E3.1). */
  readonly result: Schemas['CardImportResult'];
  /** The card's name. */
  readonly card: string;
}

/**
 * Shows the files that passed their check, those that arrived unchecked and the missing ones.
 *
 * @param props - The figures of the cut copy.
 * @returns The card.
 */
export function StoppedCard({ result, card }: StoppedCardProps): ReactNode {
  const unchecked = result.unverified_files.length;
  const missing = result.missing_files.length;
  const figures: readonly [number, string, string][] = [
    [result.media_copied, STOPPED.passed, 'success'],
    [unchecked, STOPPED.unchecked, 'warning'],
    [missing, STOPPED.missing, 'neutral'],
  ];
  return (
    <section className="import-card" aria-label={STOPPED.card}>
      <CardHeader
        title={STOPPED.card}
        subtitle={STOPPED.cardSubtitle(card, result.media_recorded)}
        icon={<Glyph name="warning" />}
        iconTone={TileTone.Warning}
      />
      <dl className="import-cut">
        {figures.map(([count, label, tone]) => (
          <div key={label} className={`import-cut__figure import-cut__figure--${tone}`}>
            <dt className="import-cut__label">{label}</dt>
            <dd className="import-cut__value">{countLabel(count)}</dd>
          </div>
        ))}
      </dl>
      <Banner tone={BannerTone.Info} icon={<Glyph name="arrows-clockwise" />}>
        {STOPPED.resume(unchecked, missing)}
      </Banner>
    </section>
  );
}

/** What a cancel removed and what it kept (UC-14 V15.2). */
export type Cancellation =
  /** Only this computer recorded the card, so PACHA discarded it whole. */
  | { readonly kind: 'whole'; readonly copied: number | undefined }
  /** Another computer may have recorded files of the card, which stay (UC-14 E16.1). */
  | { readonly kind: 'shared' }
  /**
   * An earlier import recorded part of the card, which stays (UC-14 V1.2). `added` counts the
   * new files that the card still holds, or is undefined when PACHA could not read it.
   */
  | { readonly kind: 'repeated'; readonly added: number | undefined };

/** A cancelled copy, as its card tells it. */
export interface CancelledCopy {
  /** The card's name. */
  readonly card: string;
  /** The files the card holds, as the preview counted them. */
  readonly fileCount: number;
  /** The station of the deployment that took the card. */
  readonly station: string;
  /** What the cancel removed and kept. */
  readonly left: Cancellation;
}

// The words that a cancel's card gives each case.
function cancelledWords(
  left: Cancellation,
  station: string,
): { readonly title: string; readonly removed: string; readonly next: string } {
  switch (left.kind) {
    case 'whole':
      return {
        title: CANCELLED.card,
        removed: CANCELLED.removed(left.copied),
        next: CANCELLED.next(station),
      };
    case 'shared':
      return {
        title: CANCELLED.sharedCard,
        removed: CANCELLED.sharedRemoved,
        next: CANCELLED.keptNext,
      };
    case 'repeated':
      return {
        title: CANCELLED.keptCard,
        removed: CANCELLED.keptRemoved(left.added),
        next: CANCELLED.keptNext,
      };
  }
}

/**
 * Draws what the cancel of a copy did, as frame 886:115989 draws it.
 *
 * A first import that no other computer shares discards the card whole. A repeated import keeps
 * the files of the earlier imports, and a cancel while it copies the failed files again keeps its
 * new files too (UC-14 V1.2, V15.2, D-574).
 *
 * @param props - The cancelled copy.
 * @returns The card.
 */
export function CancelledCard({ cancelled }: { readonly cancelled: CancelledCopy }): ReactNode {
  const { card, fileCount, station, left } = cancelled;
  const words = cancelledWords(left, station);
  // Only a card discarded whole has a count of its own: the reading of the copy also counts the
  // files of earlier imports and of other computers.
  const copied = left.kind === 'whole' ? left.copied : undefined;
  return (
    <section className="import-card" aria-label={words.title}>
      <CardHeader
        title={words.title}
        subtitle={CANCELLED.cardSubtitle(card, fileCount)}
        icon={<Glyph name="x-circle" />}
        iconTone={TileTone.Warning}
      />
      {copied === undefined ? null : (
        <div className="import-stage import-stage--cancelled">
          <p className="import-stage__head">
            <span className="import-stage__label">{CANCELLED.stage}</span>
            <span className="import-stage__state">{CANCELLED.stageState(copied)}</span>
          </p>
          <ProgressBar label={CANCELLED.stage} done={copied} total={Math.max(fileCount, 1)} />
        </div>
      )}
      <p className="import-card__text">{words.removed}</p>
      <p className="import-card__text">{words.next}</p>
    </section>
  );
}
