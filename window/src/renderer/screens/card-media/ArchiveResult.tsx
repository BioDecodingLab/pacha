/**
 * The result of an archive import (UC-14 V9.4 and V10.2, Figma frame 791:106368): the figures of
 * all its cards, what each card brought, the models that run and the cards that wait for her.
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { DataTable } from '../../components/DataTable.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { StatCard } from '../../components/StatCard.tsx';
import { countLabel, shareLabel } from '../import-card/format.ts';
import { RESULT } from '../import-card/texts.ts';
import type { ArchiveJob } from './archive-memory.ts';
import type { ShownCard } from './CardMedia.tsx';
import { ARCHIVE_TEXTS as TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type Card = Schemas['CardImportResult'];
type Waiting = Schemas['WaitingCard'];

/** How an archive import ended. */
export const Ending = { Done: 'done', Cancelled: 'cancelled', Stopped: 'stopped' } as const;
/** One of the ways an archive import ends. */
export type Ending = (typeof Ending)[keyof typeof Ending];

/** What the result needs. */
export interface ArchiveResultProps {
  /** The import whose result shows. */
  readonly job: ArchiveJob;
  /** How it ended. */
  readonly ending: Ending;
  /** What get_archive_import_result gave. */
  readonly result: Schemas['ArchiveImportResult'];
  /** Called when she decides on the files of a waiting card. */
  readonly onOpenCard: (card: ShownCard) => void;
  /** Called when she imports another archive. */
  readonly onAgain: () => void;
}

/**
 * Draws the result of an archive import.
 *
 * @param props - The import, its ending and its result.
 * @returns The figures, the cards and the waiting cards.
 */
export function ArchiveResult(props: ArchiveResultProps): ReactNode {
  const { job, ending, result, onOpenCard, onAgain } = props;
  const cards = result.imported_cards;
  const total = (read: (card: Card) => number): number =>
    cards.reduce((sum, card) => sum + read(card), 0);
  const media = total((card) => card.media_recorded);
  const night = media === 0 ? 0 : total((card) => card.night_share * card.media_recorded) / media;
  const unverified = total((card) => card.unverified_files.length);
  const labels = new Map(Object.entries(job.cards).map(([label, { visit }]) => [visit, label]));
  const models = [
    ...new Map(
      cards.flatMap((card) => card.classification.models).map((model) => [model.model, model]),
    ).values(),
  ];
  return (
    <div className="archive-proposal">
      <section className="import-card" aria-labelledby="archive-ended">
        <h2 id="archive-ended" className="import-card__title">
          {ending === Ending.Stopped ? TEXTS.stoppedTitle : TEXTS.doneTitle}
        </h2>
        {ending === Ending.Cancelled ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="status">
            {TEXTS.cancelled(result.discarded_card, result.removed_files)}
          </Banner>
        ) : null}
        <div className="archive-proposal__figures">
          <StatCard
            label={TEXTS.media}
            icon={<Glyph name="stack" />}
            tone={TileTone.Info}
            value={countLabel(media)}
            detail={TEXTS.mediaDetail(cards.length, result.waiting_cards.length)}
          />
          <StatCard
            label={TEXTS.sequences}
            icon={<Glyph name="film" />}
            tone={TileTone.Info}
            value={countLabel(total((card) => card.sequence_count))}
            detail={TEXTS.sequencesDetail}
          />
          <StatCard
            label={TEXTS.night}
            icon={<Glyph name="moon" />}
            tone={TileTone.Info}
            value={shareLabel(night)}
            detail={TEXTS.nightDetail}
          />
          <StatCard
            label={TEXTS.unverified}
            icon={<Glyph name="check" />}
            tone={unverified === 0 ? TileTone.Success : TileTone.Warning}
            value={countLabel(unverified)}
            detail={TEXTS.unverifiedDetail(unverified)}
          />
        </div>
        <div>
          <Button variant={ButtonVariant.Soft} onClick={onAgain}>
            {TEXTS.again}
          </Button>
        </div>
      </section>
      {cards.length === 0 ? null : (
        <DataTable<Card>
          title={TEXTS.byCardTitle}
          rows={cards}
          rowKey={(card) => card.card}
          columns={[
            {
              key: 'card',
              header: TEXTS.card,
              width: 160,
              render: (card) => labels.get(card.visit.visit) ?? card.visit.station,
            },
            {
              key: 'state',
              header: RESULT.deployment,
              width: 120,
              // The state is the one of today, so a later swap or backup shows too.
              render: ({ deployment_state: state }) => (
                <Badge tone={state === 'Ingested' ? BadgeTone.Success : BadgeTone.Info} dot>
                  {TEXTS.states[state]}
                </Badge>
              ),
            },
            {
              key: 'media',
              header: TEXTS.mediaColumn,
              width: 90,
              render: (card) => countLabel(card.media_recorded),
            },
            {
              key: 'sequences',
              header: TEXTS.sequences,
              width: 100,
              render: (card) => countLabel(card.sequence_count),
            },
            { key: 'notes', header: TEXTS.notes, width: 260, render: notesOf },
          ]}
        />
      )}
      {models.length === 0 ? null : (
        <section className="import-card" aria-labelledby="archive-models">
          <h2 id="archive-models" className="import-card__title">
            {RESULT.models}
          </h2>
          <ul className="archive-proposal__list">
            {models.map((model) => (
              <li key={model.model}>
                <span>{model.name}</span>
                {model.untested ? <Badge tone={BadgeTone.Error}>{RESULT.untested}</Badge> : null}
              </li>
            ))}
          </ul>
          {models.some((model) => model.untested) ? <p>{RESULT.untestedNote}</p> : null}
        </section>
      )}
      {result.waiting_cards.length === 0 ? null : (
        <DataTable<Waiting>
          title={TEXTS.waitingTitle(result.waiting_cards.length)}
          description={TEXTS.waitingText}
          rows={result.waiting_cards}
          rowKey={(row) => row.card_label}
          columns={[
            { key: 'card', header: TEXTS.card, width: 160, render: (row) => row.card_label },
            {
              key: 'problem',
              header: TEXTS.problem,
              width: 320,
              render: (row) => TEXTS.reasons[row.reason],
            },
            {
              key: 'action',
              header: TEXTS.action,
              width: 240,
              render: (row) => actionOf(row, job, cards, onOpenCard),
            },
          ]}
        />
      )}
    </div>
  );
}

// What the import says about a card beyond its counts (UC-14 step 4).
function notesOf(card: Card): string {
  const notes = TEXTS.cardNotes(
    card.timestamp_issues.length,
    card.unreadable_videos.length,
    card.files_left_out.length,
    card.missing_files.length,
    card.unverified_files.length,
  );
  return notes === '' ? TEXTS.noNotes : notes;
}

// Moving files ends a wait for another camera's files or for files outside the period (E7, E2).
// Only a corrected clock ends a wait for a failed clock (E4), and no screen corrects it yet.
function actionOf(
  waiting: Waiting,
  job: ArchiveJob,
  cards: readonly Card[],
  onOpenCard: (card: ShownCard) => void,
): ReactNode {
  const { reason } = waiting;
  if (reason === 'ClockFailed') {
    return TEXTS.noClockScreen;
  }
  const kept = job.cards[waiting.card_label];
  const found = cards.find((card) => card.visit.visit === kept?.visit);
  // A card of an earlier import carries no label in the result, so the list of imports opens it.
  return kept === undefined || found === undefined ? (
    TEXTS.openFromList
  ) : (
    <Button
      variant={ButtonVariant.Soft}
      aria-label={TEXTS.decideName(waiting.card_label)}
      onClick={() => {
        onOpenCard({
          card: found.card,
          deployment: found.visit.deployment,
          media_unverified: found.unverified_files.length,
          waiting: { reason, folder: kept.folder },
        });
      }}
    >
      {TEXTS.decide}
    </Button>
  );
}
