/**
 * The result of an archive import (UC-14 V9.4 and V10.2): the figures of all its cards, what each
 * card brought, the models that run and the cards that wait for her, as frame 791:106368 draws
 * them. A cancelled import shows the cards that stay and the card that PACHA discarded in place of
 * the figures, as frame 886:115741 draws it (D-1117).
 */

import { type ReactNode, useLayoutEffect, useRef } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { DataTable } from '../../components/DataTable.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { ProgressBar } from '../../components/ProgressBar.tsx';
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
  const cancelled = ending === Ending.Cancelled;
  return (
    <div className="archive-proposal">
      {cancelled ? (
        <CancelledArchive job={job} result={result} onAgain={onAgain} />
      ) : (
        <section className="import-card" aria-labelledby="archive-ended">
          <h2 id="archive-ended" className="import-card__title">
            {ending === Ending.Stopped ? TEXTS.stoppedTitle : TEXTS.doneTitle}
          </h2>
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
      )}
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

// The ending of a cancelled archive, as frame 886:115741 draws it (UC-14 V10.2, D-574). The
// cards that finished stay, the card in progress goes whole, and the proposal hides the folders
// already imported (UC-14 V10.2).
function CancelledArchive({
  job,
  result,
  onAgain,
}: Pick<ArchiveResultProps, 'job' | 'result' | 'onAgain'>): ReactNode {
  // The folder's own name, since the whole path would not fit a title.
  const archive =
    job.source.top_folder
      .split(/[\\/]/)
      .filter((part) => part !== '')
      .at(-1) ?? '';
  const finished = result.imported_cards.length;
  const { discarded_card: discarded, removed_files: removed } = result;
  const heading = useRef<HTMLHeadingElement>(null);
  // The button that cancelled the import is gone, so the focus moves to the heading that says how
  // it ended (WCAG 2.2, 2.4.3 and 4.1.3, D-1106). It moves in the commit that draws the heading:
  // an effect that runs later leaves a moment in which the heading shows and nothing holds the
  // focus.
  useLayoutEffect(() => {
    heading.current?.focus();
  }, []);
  return (
    <>
      <div>
        <h2 id="archive-ended" className="import-card__title" ref={heading} tabIndex={-1}>
          {TEXTS.cancelledTitle(archive)}
        </h2>
        <p className="import-card__subtitle">{TEXTS.cancelledAt(discarded)}</p>
      </div>
      <div className="import-result">
        <section className="import-card" aria-label={TEXTS.archiveCards}>
          <CardHeader
            title={TEXTS.archiveCards}
            subtitle={TEXTS.archiveSize(archive, job.total)}
            icon={<Glyph name="check-circle" />}
            iconTone={TileTone.Warning}
            headingLevel={3}
          />
          <ul className="import-stages">
            {finished === 0 ? null : (
              <CardsStage
                label={TEXTS.finishedCards(finished)}
                state={TEXTS.stay(finished)}
                done={finished}
              />
            )}
            {discarded === null ? null : (
              <CardsStage label={TEXTS.discardedName(discarded)} state={TEXTS.discarded} done={0} />
            )}
          </ul>
        </section>
        {discarded === null ? null : (
          <section className="import-card" aria-label={TEXTS.removedTitle(discarded)}>
            <CardHeader
              title={TEXTS.removedTitle(discarded)}
              icon={<Glyph name="x-circle" />}
              iconTone={TileTone.Warning}
              headingLevel={3}
            />
            <p className="import-card__text">{TEXTS.removedFiles(discarded, removed)}</p>
          </section>
        )}
      </div>
      {finished === 0 ? null : (
        <Banner tone={BannerTone.Info} icon={<Glyph name="eye-slash" />}>
          {TEXTS.hidden(finished)}
        </Banner>
      )}
      <div>
        <Button variant={ButtonVariant.Soft} onClick={onAgain}>
          {TEXTS.again}
        </Button>
      </div>
    </>
  );
}

// One row of the archive's cards: full for the finished ones, and empty and red for the
// discarded one, which has no card done.
function CardsStage({
  label,
  state,
  done,
}: {
  readonly label: string;
  readonly state: string;
  readonly done: number;
}): ReactNode {
  return (
    <li className={done === 0 ? 'import-stage import-stage--discarded' : 'import-stage'}>
      <p className="import-stage__head">
        <span className="import-stage__label">{label}</span>
        <span className="import-stage__state">{state}</span>
      </p>
      <ProgressBar label={label} done={done} total={Math.max(done, 1)} />
    </li>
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
