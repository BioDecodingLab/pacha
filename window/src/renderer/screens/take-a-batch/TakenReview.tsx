/**
 * The page of a new review assignment (Figma frame 237:16511, UC-01 V1.4): the batch is hers, how
 * many doubtful fields wait for her and the button that starts the review.
 *
 * The frame also draws «Descargando…» with a bar and «Volver al inicio». The bar needs how much
 * of the batch's media arrived, which only the annotator role may read (`get_media_wait`), and
 * the link to the home waits for task W3-LINKS (#578), so the page leaves both out (D-1117).
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { type ReviewOffer, targetOfReview } from './take-flow.ts';
import { REVIEW, reviewTakenLead, takenTitle, TAKEN } from './texts.ts';
import './take-a-batch.css';

type Schemas = components['schemas'];

/** What the page shows and does. */
export interface TakenReviewProps {
  /** The review batch the expert took, as she saw it on the list. */
  readonly offer: ReviewOffer;
  /** The assignment that the take issued, or undefined when the core could not read it. */
  readonly assignment: Schemas['AssignmentSummary'] | undefined;
  /**
   * Called with the assignment when the expert starts the review. No button shows while no screen
   * can start the work, or while the core could not read the assignment to start it on.
   */
  readonly onStart?: ((assignment: Schemas['AssignmentSummary']) => void) | undefined;
}

/**
 * Draws the page of the new review assignment.
 *
 * @param props - The batch, the assignment and the optional start handler.
 * @returns The card with the badge, the title, the fields that wait and the button.
 */
export function TakenReview({ offer, assignment, onStart }: TakenReviewProps): ReactNode {
  return (
    <div className="taken">
      <section className="taken__card">
        <Badge tone={BadgeTone.Success} icon={<Glyph name="check-circle" />}>
          {TAKEN.badge}
        </Badge>
        <PageHeader title={takenTitle(targetOfReview(offer).code)} />
        <p className="taken__lead">{reviewTakenLead(offer.doubtful_fields.length)}</p>
        <p className="taken__owner">{REVIEW.owner}</p>
        {onStart === undefined || assignment === undefined ? null : (
          <div className="taken__actions">
            <Button
              variant={ButtonVariant.Primary}
              size={ButtonSize.Large}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                onStart(assignment);
              }}
            >
              {REVIEW.start}
            </Button>
          </div>
        )}
      </section>
    </div>
  );
}
