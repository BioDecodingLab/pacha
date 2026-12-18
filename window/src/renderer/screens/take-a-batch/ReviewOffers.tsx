/**
 * The list and the detail pane of the review batches (UC-01 V1.2): each batch with its survey,
 * its period, its doubtful fields, the answers that each still needs and who holds it.
 *
 * The layout follows the annotation list of Figma frame 48:1817, because no frame draws the list
 * of review batches (D-1117). The core names a doubtful field and a holder by identifier only, so
 * the pane counts the fields by the answers they still need and counts the holders.
 */

import { RadioGroup } from 'radix-ui';
import type { ReactNode } from 'react';

import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Figure } from './Figure.tsx';
import type { Names } from './reading.ts';
import { needGroups, periodWords, type ReviewOffer, targetOfReview } from './take-flow.ts';
import {
  DETAIL,
  doubtfulFields,
  holdersRow,
  needLine,
  origin,
  peopleDetail,
  REVIEW,
} from './texts.ts';
import './take-a-batch.css';

// The survey's name and the period, in the words of a row; the offer names no camera.
function originOf(offer: ReviewOffer, names: Names): string {
  const survey = offer.survey === null ? undefined : names.surveys.get(offer.survey);
  const period = offer.period === null ? undefined : periodWords(offer.period);
  return origin(survey, [], period);
}

function ReviewRow({ offer, names }: ReviewRowProps): ReactNode {
  return (
    <RadioGroup.Item value={offer.batch} className="offer-row">
      <span className="offer-row__photo" aria-hidden="true">
        <Glyph name="camera" />
      </span>
      <span className="offer-row__name">
        <span className="offer-row__code">{targetOfReview(offer).code}</span>
        <span className="offer-row__origin">{originOf(offer, names)}</span>
      </span>
      <span className="offer-row__amount review-row__amount">
        <span className="offer-row__sequences">{doubtfulFields(offer.doubtful_fields.length)}</span>
      </span>
      <span className="offer-row__signals review-row__holders">
        <span className="offer-row__signal">
          <span className="offer-row__signal-icon" aria-hidden="true">
            <Glyph name="user" />
          </span>
          {holdersRow(offer.holders.length)}
        </span>
      </span>
    </RadioGroup.Item>
  );
}

interface ReviewRowProps {
  readonly offer: ReviewOffer;
  readonly names: Names;
}

/** What the list shows and does. */
export interface ReviewListProps {
  /** The review batches, those that nobody holds first. */
  readonly offers: readonly ReviewOffer[];
  /** The names of the surveys that are known. */
  readonly names: Names;
  /** The identifier of the batch that the detail pane shows. */
  readonly selected: string | undefined;
  /** Called with the identifier of the batch that the person chooses. */
  readonly onSelect: (batch: string) => void;
}

/**
 * Draws the review batches as one group of rows, the batches that nobody holds first.
 *
 * @param props - The offers, the known names, the chosen batch and the handler.
 * @returns The card with its radio group.
 */
export function ReviewList({ offers, names, selected, onSelect }: ReviewListProps): ReactNode {
  return (
    <div className="offer-list">
      <RadioGroup.Root
        className="offer-list__group"
        aria-label={REVIEW.listName}
        value={selected ?? ''}
        onValueChange={onSelect}
      >
        {offers.map((offer) => (
          <ReviewRow key={offer.batch} offer={offer} names={names} />
        ))}
      </RadioGroup.Root>
    </div>
  );
}

/** What the pane shows and does. */
export interface ReviewDetailProps {
  /** The review batch that the person chose. */
  readonly offer: ReviewOffer;
  /** The names of the surveys that are known. */
  readonly names: Names;
  /** Whether a take is under way or waits for the cloud store, which keeps the button off. */
  readonly busy: boolean;
  /** Called when the person takes the batch. */
  readonly onTake: () => void;
}

/**
 * Draws the pane of one review batch.
 *
 * @param props - The batch, the known names, the busy state and the handler.
 * @returns A card with the batch's figures and the button that takes it.
 */
export function ReviewDetail({ offer, names, busy, onTake }: ReviewDetailProps): ReactNode {
  const groups = needGroups(offer.doubtful_fields);
  return (
    <section className="offer-detail" aria-label={REVIEW.detailName}>
      <div className="offer-detail__body">
        <div className="offer-detail__title">
          <h2 className="offer-detail__code">{targetOfReview(offer).code}</h2>
        </div>
        <p className="offer-detail__origin">{originOf(offer, names)}</p>
        <dl className="offer-figures">
          <Figure label={REVIEW.fields}>{String(offer.doubtful_fields.length)}</Figure>
          <Figure label={DETAIL.people}>{peopleDetail(offer.holders.length)}</Figure>
          <Figure label={REVIEW.needs} note={REVIEW.needsMethod} wide>
            <ul className="review-needs">
              {groups.map((group) => (
                <li key={group.answers}>{needLine(group.fields, group.answers)}</li>
              ))}
            </ul>
          </Figure>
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
