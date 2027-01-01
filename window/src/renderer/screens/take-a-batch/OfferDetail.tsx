/**
 * The detail pane of Figma frame 48:1817: the batch's title and origin, the reasons of the
 * recommendation, its figures and the button that takes it (UC-01 main flow, steps 2 and 3).
 *
 * Each figure comes from `list_offered_batches` or from `get_room_check`; the time line names how
 * PACHA estimated the time, as the coding rules ask of every result (CODING_RULES, section 1).
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { DeploymentsLine } from './DeploymentsLine.tsx';
import { Figure } from './Figure.tsx';
import type { Names } from './reading.ts';
import {
  type BatchOffer,
  difficultyClass,
  estimateOf,
  nightPercent,
  periodWords,
  reasonsFor,
  roomWords,
  sizeWords,
  termsOf,
} from './take-flow.ts';
import {
  aboutDuration,
  askedWords,
  DETAIL,
  DIFFICULTY_LABELS,
  nightDetail,
  origin,
  peopleDetail,
  roomLeft,
  sequencesLeft,
  timeLine,
} from './texts.ts';
import './take-a-batch.css';

type Schemas = components['schemas'];

const DIFFICULTY_TONES = {
  Easy: BadgeTone.Success,
  Medium: BadgeTone.Warning,
  Hard: BadgeTone.Error,
} as const;

/** What the pane shows and does. */
export interface OfferDetailProps {
  /** The batch that the person chose. */
  readonly offer: BatchOffer;
  /** The names of the surveys and cameras that are known. */
  readonly names: Names;
  /** The media's size and the disk's figures, or undefined while the core reads them. */
  readonly room: Schemas['RoomCheck'] | undefined;
  /** Whether a take is under way, which keeps the button from running twice. */
  readonly busy: boolean;
  /** Called when the person takes the batch. */
  readonly onTake: () => void;
}

/**
 * Draws the pane of one batch.
 *
 * @param props - The batch, the known names, the room, the busy state and the handler.
 * @returns A card with the batch's figures and the button that takes it.
 */
export function OfferDetail({ offer, names, room, busy, onTake }: OfferDetailProps): ReactNode {
  const difficulty = difficultyClass(offer.difficulty);
  const duration = estimateOf(offer);
  const survey = names.surveys.get(offer.survey);
  const cameras = offer.cameras
    .map((camera) => names.cameras.get(camera))
    .filter((code): code is string => code !== undefined)
    .toSorted();
  const period = periodWords(offer.period);
  const reasons =
    offer.recommended_by === null ? undefined : reasonsFor(offer.recommended_by, offer.night_share);
  return (
    <section className="offer-detail" aria-label={DETAIL.name}>
      <div className="offer-detail__body">
        <div className="offer-detail__title">
          <h2 className="offer-detail__code">{offer.code}</h2>
          {offer.recommended_by === null ? null : (
            <Badge tone={BadgeTone.Warning} icon={<Glyph name="star" />}>
              {DETAIL.recommendedBadge}
            </Badge>
          )}
        </div>
        <p className="offer-detail__origin">{origin(survey, cameras, period)}</p>
        <p className="offer-detail__origin">
          <DeploymentsLine codes={offer.deployment_codes} />
        </p>
        {reasons === undefined ? null : (
          <div className="offer-reasons">
            <h3 className="offer-reasons__title">{DETAIL.why}</h3>
            <ol className="offer-reasons__list">
              {reasons.map((reason) => (
                <li key={reason.label} className="offer-reasons__item">
                  <span className="offer-reasons__icon" aria-hidden="true">
                    <Glyph name={reason.decides ? 'star' : 'check-circle'} />
                  </span>
                  <span>
                    <span className="offer-reasons__label">{reason.label}</span> {reason.rest}
                  </span>
                </li>
              ))}
            </ol>
          </div>
        )}
        <dl className="offer-figures">
          <Figure label={DETAIL.forYou}>{sequencesLeft(offer.sequences_left)}</Figure>
          <Figure label={DETAIL.time} note={timeLine(termsOf(offer.duration_terms))}>
            {duration === undefined ? '—' : aboutDuration(duration)}
          </Figure>
          <Figure label={DETAIL.night}>{nightDetail(nightPercent(offer.night_share))}</Figure>
          <Figure label={DETAIL.proposals}>
            {offer.carries_proposals ? DETAIL.withProposals : DETAIL.withoutProposals}
          </Figure>
          <Figure label={DETAIL.people}>{peopleDetail(offer.people_count)}</Figure>
          <Figure
            label={DETAIL.room}
            note={room === undefined ? undefined : roomLeft(roomWords(room.free_room))}
          >
            {room === undefined ? '—' : sizeWords(room.media_size)}
          </Figure>
          <Figure label={DETAIL.difficulty}>
            <Badge tone={DIFFICULTY_TONES[difficulty]}>{DIFFICULTY_LABELS[difficulty]}</Badge>
          </Figure>
          {offer.asked_fields.length === 0 ? null : (
            <Figure label={DETAIL.asks}>{askedWords(offer.asked_fields)}</Figure>
          )}
        </dl>
      </div>
      <div className="offer-detail__foot">
        <Button
          variant={ButtonVariant.Primary}
          size={ButtonSize.Large}
          icon={<Glyph name="hand" />}
          busy={busy}
          onClick={onTake}
        >
          {DETAIL.take}
        </Button>
        <p className="offer-detail__note">{DETAIL.takeNote}</p>
      </div>
    </section>
  );
}
