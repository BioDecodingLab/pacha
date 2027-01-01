/**
 * The media of one card (UC-14 V3 and V12, Figma frame 137:13475): its media by day, the detail
 * of one medium, and the move of some or all of them to another deployment.
 *
 * The view reads a card's sequences once and the media of a page of sequences at a time, because
 * a card holds thousands of files and each picture opens its whole file.
 */

import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome, type LocalApi } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { Slider } from '../../components/Slider.tsx';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { countLabel, dayLabel } from '../import-card/format.ts';
import { type Deployments, failureText } from './calls.ts';
import {
  type CardMedium,
  type CardSequence,
  datesOutsidePeriod,
  dayGroups,
  deploymentName,
  type SequenceMedia,
  stationName,
  timeOfDay,
  weekdayLabel,
} from './card-view.ts';
import { clipLength, Picture } from './MediaTile.tsx';
import { MoveDialog, type Moved, MovedSummary } from './MoveDialog.tsx';
import { CARD_TEXTS, FAILURE_TEXTS } from './texts.ts';
import { type Waiting, WaitingFiles } from './WaitingFiles.tsx';

type ImportedCard = components['schemas']['ImportedCard'];

/** What the view needs of the card that she opened. */
export type ShownCard = Pick<ImportedCard, 'card' | 'deployment' | 'media_unverified'> & {
  /** Set for a waiting card of an archive, whose files she decides on. */
  readonly waiting?: Waiting;
};

/** How many sequences the view shows before she asks for more. */
export const SEQUENCES_PER_PAGE = 12;

const SMALLEST_TILE = 140;
const LARGEST_TILE = 260;

async function mediaOf(
  api: LocalApi,
  member: string,
  sequences: readonly CardSequence[],
): Promise<Loaded<readonly SequenceMedia[]>> {
  const found: SequenceMedia[] = [];
  for (const { sequence } of sequences) {
    const result = await api.call('/media/list_sequence_media', { member, sequence });
    if (result.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(result) };
    }
    found.push({ sequence, media: result.answer });
  }
  return { kind: 'ready', value: found };
}

// Frame 137:13475 draws the card's name after «Tarjetas y medios» in the top bar's trail.
function useCardCrumb(station: string): void {
  const bar = useMemo(() => ({ crumbs: [{ label: station }] }), [station]);
  useScreenBar(bar);
}

/** What the card view needs. */
export interface CardMediaProps {
  /** The coordinator. */
  readonly person: string;
  /** The card, as the list of imports or an archive's result names it. */
  readonly card: ShownCard;
  /** Every deployment, so the view names them. */
  readonly deployments: Deployments;
  /** Called when she goes back to the list. */
  readonly onBack: () => void;
}

/**
 * Draws the media of one card.
 *
 * @param props - The card and who looks.
 * @returns The view.
 */
export function CardMedia({ person, card, deployments, onBack }: CardMediaProps): ReactNode {
  const api = useLocalApi();
  // Each move changes what the card holds, so it counts up and the view reads again.
  const [revision, setRevision] = useState(0);
  const [pages, setPages] = useState(1);
  const [holder, setHolder] = useState(card.deployment);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [looked, setLooked] = useState<string>();
  const [moving, setMoving] = useState(false);
  const [moved, setMoved] = useState<Moved>();
  // No read gives the deployment of one medium, so the view remembers where she sent each one.
  const [away, setAway] = useState<ReadonlyMap<string, string>>(new Map());
  const [size, setSize] = useState(180);
  const view = useRef<HTMLDivElement>(null);

  // The list replaces itself with this view, so the title takes the focus (WCAG 2.4.3, D-1106).
  useEffect(() => {
    const title = view.current?.querySelector('h1');
    if (title !== null && title !== undefined) {
      title.tabIndex = -1;
      title.focus();
    }
  }, []);

  const sequences = useLoaded(
    async (): Promise<Loaded<readonly CardSequence[]>> => {
      const result = await api.call('/media/list_card_sequences', {
        coordinator: person,
        card: card.card,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${card.card}:${String(revision)}`,
  );
  const all = sequences.kind === 'ready' ? sequences.value : [];
  const shown = all.slice(0, pages * SEQUENCES_PER_PAGE);
  const media = useLoaded(
    () => mediaOf(api, person, shown),
    shown.map((each) => each.sequence).join() + String(revision),
  );

  const deployment = deployments.get(holder);
  const station = stationName(deployment);
  useCardCrumb(station);
  const files = all.reduce((total, each) => total + each.media_count, 0);
  const days = media.kind === 'ready' ? dayGroups(media.value) : [];
  const labels = labelsOf(days.flatMap((group) => group.media));
  const focused =
    days.flatMap((group) => group.media).find((each) => each.medium.medium === looked) ??
    days[0]?.media[0];

  function placeOf(medium: string): string {
    return away.get(medium) ?? holder;
  }

  function toggle(medium: string): void {
    const next = new Set(selected);
    if (!next.delete(medium)) {
      next.add(medium);
    }
    setSelected(next);
  }

  async function wholeCard(): Promise<Loaded<readonly string[]>> {
    const read = await mediaOf(api, person, all);
    return read.kind === 'ready'
      ? {
          kind: 'ready',
          value: read.value.flatMap((each) => each.media.map((medium) => medium.medium)),
        }
      : read;
  }

  function finishMove(done: Moved): void {
    setMoving(false);
    setMoved(done);
    setSelected(new Set());
    if (done.cardMoved) {
      setHolder(done.target);
      setAway(new Map());
    } else {
      setAway(sentAway(away, done, holder));
    }
    setRevision((count) => count + 1);
  }

  const starts = all.map((each) => each.start).sort();
  const ends = all.map((each) => each.end).sort();
  // Until the sequences arrive, the header says nothing about what the card holds.
  const summary =
    sequences.kind !== 'ready'
      ? {}
      : {
          description:
            files === 0
              ? CARD_TEXTS.empty
              : CARD_TEXTS.summary(
                  files,
                  all.length,
                  dayLabel(starts[0] ?? ''),
                  dayLabel(ends.at(-1) ?? ''),
                ),
        };
  return (
    <div className="card-media" ref={view}>
      <PageHeader
        title={CARD_TEXTS.title(station)}
        {...summary}
        actions={
          <>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-left" />}
              onClick={onBack}
            >
              {CARD_TEXTS.back}
            </Button>
            {files === 0 ? null : (
              <Button
                variant={ButtonVariant.Soft}
                onClick={() => {
                  setSelected(new Set());
                  setMoving(true);
                }}
              >
                {CARD_TEXTS.moveAll}
              </Button>
            )}
          </>
        }
      />
      {moved === undefined ? null : <MovedSummary moved={moved} deployments={deployments} />}
      {/* The core judges the files outside a period by confirmed times, so no clock is in doubt. */}
      {deployment !== undefined &&
      card.waiting?.reason !== 'FilesOutsidePeriod' &&
      datesOutsidePeriod(all, deployment) ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          {CARD_TEXTS.clock(deploymentName(deployment))}
        </Banner>
      ) : null}
      {card.media_unverified > 0 ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning-circle" />}>
          {CARD_TEXTS.unverified(card.media_unverified)}
        </Banner>
      ) : null}
      {card.waiting === undefined ? null : (
        <WaitingFiles person={person} waiting={card.waiting} deployment={card.deployment} />
      )}
      {sequences.kind === 'failed' || media.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {sequences.kind === 'failed' ? sequences.message : null}
          {media.kind === 'failed' ? media.message : null}
        </Banner>
      ) : null}
      {sequences.kind === 'loading' ? <p role="status">{FAILURE_TEXTS.loading}</p> : null}
      {files === 0 ? null : (
        <div className="card-media__body">
          <div className="card-media__days">
            <div className="card-media__size">
              <Slider
                label={CARD_TEXTS.size}
                value={size}
                onValueChange={setSize}
                min={SMALLEST_TILE}
                max={LARGEST_TILE}
                step={20}
                formatValue={(value) => `${String(value)} px`}
              />
            </div>
            {days.map((group) => (
              <section key={group.day} aria-labelledby={`day-${group.day}`}>
                <h2 id={`day-${group.day}`} className="card-media__day">
                  {CARD_TEXTS.day(weekdayLabel(group.day))}
                </h2>
                <ul
                  className="card-media__grid"
                  style={{
                    gridTemplateColumns: `repeat(auto-fill, minmax(${String(size)}px, 1fr))`,
                  }}
                >
                  {group.media.map(({ medium }) => {
                    const name = labels.get(medium.medium) ?? '';
                    const lookId = `look-${medium.medium}`;
                    const noteId = `note-${medium.medium}`;
                    return (
                      <li
                        key={medium.medium}
                        className="media-tile"
                        data-selected={selected.has(medium.medium)}
                      >
                        <button
                          type="button"
                          className="media-tile__look"
                          // The tile's name also holds the words that stand in place of the
                          // picture, such as «Abriendo…», because WCAG 2.5.3 asks that a name
                          // hold the text that a control shows (D-1106).
                          aria-labelledby={`${lookId} ${noteId}`}
                          aria-pressed={focused?.medium.medium === medium.medium}
                          onClick={() => {
                            setLooked(medium.medium);
                          }}
                        >
                          <span id={lookId} hidden>
                            {CARD_TEXTS.look(name)}
                          </span>
                          <Picture person={person} medium={medium} name={name} noteId={noteId} />
                        </button>
                        <label className="media-tile__name">
                          <input
                            type="checkbox"
                            aria-label={CARD_TEXTS.select(name)}
                            checked={selected.has(medium.medium)}
                            onChange={() => {
                              toggle(medium.medium);
                            }}
                          />
                          <span>{name}</span>
                          <span className="media-tile__length">{clipLength(medium.duration)}</span>
                        </label>
                        {away.has(medium.medium) ? (
                          <p className="media-tile__away">
                            {CARD_TEXTS.away(stationName(deployments.get(placeOf(medium.medium))))}
                          </p>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
            {shown.length < all.length ? (
              <div className="card-media__more">
                <p>{CARD_TEXTS.shown(shown.length, all.length)}</p>
                <Button
                  variant={ButtonVariant.Soft}
                  onClick={() => {
                    setPages(pages + 1);
                  }}
                >
                  {CARD_TEXTS.more}
                </Button>
              </div>
            ) : null}
          </div>
          {focused === undefined ? null : (
            <Detail
              person={person}
              shown={focused}
              name={labels.get(focused.medium.medium) ?? ''}
              deployment={deploymentName(deployments.get(placeOf(focused.medium.medium)))}
            />
          )}
        </div>
      )}
      {selected.size === 0 ? null : (
        <div className="card-media__bar">
          <ActionBar
            placement={ActionBarPlacement.Screen}
            label={CARD_TEXTS.actions}
            leading={<p role="status">{CARD_TEXTS.selected(selected.size)}</p>}
          >
            <Button
              variant={ButtonVariant.Soft}
              onClick={() => {
                setSelected(new Set());
              }}
            >
              {CARD_TEXTS.clear}
            </Button>
            {/* The one amber button comes last in the group at the end (D-1106). */}
            <Button
              variant={ButtonVariant.Primary}
              onClick={() => {
                setMoving(true);
              }}
            >
              {CARD_TEXTS.move}
            </Button>
          </ActionBar>
        </div>
      )}
      {moving ? (
        <MoveDialog
          person={person}
          station={station}
          holder={holder}
          away={away}
          deployments={deployments}
          selected={[...selected]}
          files={files}
          wholeCard={wholeCard}
          onClose={() => {
            setMoving(false);
          }}
          onMoved={finishMove}
        />
      ) : null}
    </div>
  );
}

// A medium that moves back to the card's own deployment is no longer away from it.
function sentAway(
  away: ReadonlyMap<string, string>,
  { media, target }: Moved,
  holder: string,
): ReadonlyMap<string, string> {
  const next = new Map(away);
  for (const medium of media) {
    if (target === holder) {
      next.delete(medium);
    } else {
      next.set(medium, target);
    }
  }
  return next;
}

// A burst can give two media the same kind and second, so a repeated name takes its place number.
function labelsOf(media: readonly CardMedium[]): ReadonlyMap<string, string> {
  const seen = new Map<string, number>();
  return new Map(
    media.map(({ medium }) => {
      const base = CARD_TEXTS.mediumLabel(
        medium.kind === 'clip' ? CARD_TEXTS.clip : CARD_TEXTS.still,
        timeOfDay(medium.taken_at),
      );
      const times = (seen.get(base) ?? 0) + 1;
      seen.set(base, times);
      return [medium.medium, times === 1 ? base : `${base} (${countLabel(times)})`];
    }),
  );
}

interface DetailProps {
  readonly person: string;
  readonly shown: CardMedium;
  readonly name: string;
  readonly deployment: string;
}

function Detail({ person, shown, name, deployment }: DetailProps): ReactNode {
  const { medium, sequence } = shown;
  const clips = sequence.media.filter((each) => each.kind === 'clip').length;
  const rows: readonly (readonly [string, string])[] = [
    [
      CARD_TEXTS.time,
      medium.taken_at === null
        ? CARD_TEXTS.noTime
        : CARD_TEXTS.timeValue(dayLabel(medium.taken_at), timeOfDay(medium.taken_at)),
    ],
    [CARD_TEXTS.sequence, CARD_TEXTS.inSequence(sequence.media.length - clips, clips)],
    [CARD_TEXTS.deployment, deployment],
    [
      CARD_TEXTS.state,
      medium.status === null ? CARD_TEXTS.here : CARD_TEXTS.statuses[medium.status],
    ],
    ...(medium.kind === 'clip'
      ? [[CARD_TEXTS.duration, clipLength(medium.duration)] as const]
      : []),
  ];
  return (
    <aside className="card-media__detail" aria-label={CARD_TEXTS.detail}>
      <h2>{name}</h2>
      {/* The key reads the new file when she looks at another medium. */}
      <Picture key={medium.medium} person={person} medium={medium} name={name} />
      <dl>
        {rows.map(([term, value]) => (
          <div key={term} className="card-media__fact">
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </aside>
  );
}
