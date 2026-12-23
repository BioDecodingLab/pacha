/**
 * One individual: its photos by flank, characteristics, description, version and sightings, as
 * the frame «Un individuo» draws them (UC-49 main.retrieve, V3, E6).
 */

import { Fragment, type ReactNode, useEffect, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import {
  canCome,
  type Characteristic,
  type Detail,
  flanksWithNothingToSee,
  formatBand,
  formatSeen,
  leadMedium,
  markOf,
  newestFirst,
  photosOfFlank,
  shownInList,
  type Species,
  wordingsOf,
} from './catalogue-view.ts';
import { MediumPhoto } from './MediumPhoto.tsx';
import { FLANK_LABELS, FLANKS, TEXTS } from './texts.ts';

export interface IndividualDetailProps {
  readonly member: PersonId;
  readonly coordinator: boolean;
  readonly detail: Detail;
  readonly species: Species | undefined;
  readonly list: readonly Characteristic[];
  readonly onBack: () => void;
  readonly onEdit: () => void;
  readonly onDelete: () => void;
}

// The count of reads that each return of the connection raises, so media not yet here are asked
// for again (E6).
function useReconnections(): readonly [number, () => void] {
  const [attempt, setAttempt] = useState(0);
  const again = (): void => {
    setAttempt((current) => current + 1);
  };
  useEffect(() => {
    window.addEventListener('online', again);
    return () => {
      window.removeEventListener('online', again);
    };
  }, []);
  return [attempt, again];
}

/**
 * Draws the page of one individual.
 *
 * @param props - The individual's detail, its species and list, and the page's acts.
 * @returns The page.
 */
export function IndividualDetail(props: IndividualDetailProps): ReactNode {
  const { member, coordinator, detail, species, list, onBack, onEdit, onDelete } = props;
  const { view } = detail;
  const sightings = newestFirst(detail.sightings);
  const marks = wordingsOf(view.characteristics, list);
  const listed = shownInList(view.photos);
  const [attempt, again] = useReconnections();
  const [unopened, setUnopened] = useState<readonly string[]>([]);
  const noteRead = (medium: string, opened: boolean): void => {
    setUnopened((current) => {
      const others = current.filter((each) => each !== medium);
      return opened ? others : [...others, medium];
    });
  };
  return (
    <div className="individuals">
      <Button variant={ButtonVariant.Text} icon={<Glyph name="arrow-left" />} onClick={onBack}>
        {TEXTS.back}
      </Button>
      <PageHeader
        title={view.code}
        description={TEXTS.version(species?.name ?? '', view.version)}
        actions={
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="pencil" />} onClick={onEdit}>
            {TEXTS.edit}
          </Button>
        }
      />
      <div className="individual-detail">
        <div className="individual-detail__column">
          <section className="individual-panel">
            <CardHeader
              title={TEXTS.photos}
              icon={<Glyph name="image" />}
              iconTone={TileTone.Info}
            />
            <div className="individual-detail__flanks">
              {FLANKS.map((flank) => {
                const photos = photosOfFlank(view.photos, flank);
                return (
                  <figure key={flank}>
                    <figcaption>{FLANK_LABELS[flank]}</figcaption>
                    {photos.length === 0 ? (
                      <span className="individual-mark">{TEXTS.noFlankPhoto}</span>
                    ) : null}
                    {photos.map((photo) => (
                      <Fragment key={photo.medium}>
                        <MediumPhoto
                          member={member}
                          coordinator={coordinator}
                          medium={photo.medium}
                          state={photo.file_state}
                          eraseReason={photo.erase_reason}
                          label={`${TEXTS.mediumOf(view.code)}, ${FLANK_LABELS[flank].toLowerCase()}`}
                          onRead={(opened) => {
                            noteRead(photo.medium, opened);
                          }}
                        />
                        {photo.file_state === 'erased' ? (
                          <p className="individual-note">{TEXTS.erasedEveryVersion}</p>
                        ) : null}
                        {photo.medium === listed?.medium ? (
                          <span className="individual-best">
                            <span aria-hidden="true">
                              <Glyph name="star" />
                            </span>
                            {TEXTS.inList}
                          </span>
                        ) : markOf(photo.file_state, coordinator) === undefined ? (
                          <p className="individual-note">{TEXTS.notInList}</p>
                        ) : null}
                        {photo.file_public ? null : (
                          <p className="photo-chooser__error">{TEXTS.showsPerson}</p>
                        )}
                      </Fragment>
                    ))}
                  </figure>
                );
              })}
            </div>
            {flanksWithNothingToSee(
              detail.flanks_without_photo,
              view.photos,
              coordinator,
              unopened,
            ).map((flank) => (
              <Banner key={flank} tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
                <p>{TEXTS.lostFlank(flank)}</p>
              </Banner>
            ))}
            <p className="individual-note">{TEXTS.photosNote}</p>
          </section>
          <section className="individual-panel">
            <CardHeader
              title={TEXTS.marks}
              icon={<Glyph name="fingerprint" />}
              iconTone={TileTone.Info}
            />
            {marks.length === 0 ? (
              <p className="individual-note">{TEXTS.noCharacteristics}</p>
            ) : (
              <ul className="individual-chips">
                {marks.map((mark) => (
                  <li key={mark}>
                    <span aria-hidden="true">
                      <Glyph name="check" />
                    </span>
                    {mark}
                  </li>
                ))}
              </ul>
            )}
            <h3>{TEXTS.description}</h3>
            <p>{view.description === '' ? TEXTS.noDescription : view.description}</p>
          </section>
          <section className="individual-panel">
            <CardHeader
              title={TEXTS.versions}
              icon={<Glyph name="clock" />}
              iconTone={TileTone.Info}
            />
            <p>
              <strong>{TEXTS.currentVersion(view.version)}</strong>
            </p>
            {view.version > 1 ? <p className="individual-note">{TEXTS.olderVersions}</p> : null}
          </section>
          <Button variant={ButtonVariant.Text} icon={<Glyph name="trash" />} onClick={onDelete}>
            {TEXTS.delete}
          </Button>
        </div>
        <div className="individual-detail__column">
          <section className="individual-panel">
            <CardHeader
              title={TEXTS.sightings(sightings.length)}
              icon={<Glyph name="binoculars" />}
              iconTone={TileTone.Info}
            />
            {sightings.length === 0 ? (
              <p className="individual-note">{TEXTS.sightingsNone}</p>
            ) : (
              <ul className="individual-sightings">
                {sightings.map((sighting) => (
                  <Sighting
                    key={sighting.track}
                    member={member}
                    coordinator={coordinator}
                    sighting={sighting}
                    attempt={attempt}
                    onRetry={again}
                  />
                ))}
              </ul>
            )}
            <p className="individual-note">{TEXTS.sightingsNote}</p>
          </section>
          {detail.sequences_with_pending_answers === 0 ? null : (
            <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
              <p>{TEXTS.pending(detail.sequences_with_pending_answers, view.code)}</p>
            </Banner>
          )}
        </div>
      </div>
    </div>
  );
}

function Sighting({
  member,
  coordinator,
  sighting,
  attempt,
  onRetry,
}: {
  readonly member: PersonId;
  readonly coordinator: boolean;
  readonly sighting: Detail['sightings'][number];
  readonly attempt: number;
  readonly onRetry: () => void;
}): ReactNode {
  const [open, setOpen] = useState(false);
  const [away, setAway] = useState(false);
  const when = formatSeen(sighting.seen_at);
  const place =
    sighting.height_band === null
      ? sighting.station
      : `${sighting.station} · ${formatBand(sighting.height_band)}`;
  const lead = leadMedium(sighting.media, coordinator);
  const picture = (
    medium: (typeof sighting.media)[number],
    short: boolean,
    onRead?: (opened: boolean) => void,
  ): ReactNode => (
    <MediumPhoto
      key={medium.medium}
      member={member}
      coordinator={coordinator}
      short={short}
      medium={medium.medium}
      state={medium.file_state}
      eraseReason={medium.erase_reason}
      label={TEXTS.sightingMedium(sighting.station, when)}
      attempt={attempt}
      onRead={onRead}
      failed={
        medium.on_this_computer ? undefined : (
          <span className="individual-mark__icon" aria-hidden="true">
            <Glyph name="wifi-slash" />
          </span>
        )
      }
    />
  );
  const readLead = (opened: boolean): void => {
    // Only a file that the connection can still bring is one that she waits for (E6).
    setAway(!opened && lead?.on_this_computer === false && canCome(lead.file_state));
  };
  return (
    <li className="individual-sighting">
      <div className="individual-sighting__row">
        <span className="individual-sighting__thumb">
          {lead === undefined ? (
            <span className="individual-mark">{TEXTS.noPhoto}</span>
          ) : (
            picture(lead, true, readLead)
          )}
        </span>
        <span className="individual-sighting__texts">
          <strong>{place}</strong>
          <span>{`${when} · ${TEXTS.mediaCount(sighting.media.length)}`}</span>
          {away ? <span className="individual-sighting__missing">{TEXTS.notHere}</span> : null}
        </span>
        <button
          type="button"
          className="individual-sighting__toggle"
          aria-expanded={open}
          aria-label={TEXTS.showMedia(sighting.station, when)}
          onClick={() => {
            setOpen((current) => !current);
          }}
        >
          <Glyph name="caret-down" />
        </button>
      </div>
      {away ? (
        <div className="individual-sighting__away">
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="arrows-clockwise" />}
            onClick={onRetry}
          >
            {TEXTS.retry}
          </Button>
        </div>
      ) : null}
      {open ? (
        <div className="individual-sighting__media">
          {sighting.media.map((medium) => picture(medium, false))}
        </div>
      ) : null}
    </li>
  );
}
