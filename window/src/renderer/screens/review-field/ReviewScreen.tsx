/**
 * The screen of the row «Revisar»: the review of the person who uses PACHA on this computer from
 * her first doubtful field on, and the review batches on offer when no field waits (UC-16 main
 * flow and step 1; UC-01 V1).
 *
 * The window keeps no address for a field or an offer, so both live under the row «Revisar». The
 * core chooses her review work, so the row first asks for the first doubtful field of all her
 * review batches and escalations; escalated fields come first. When none waits, an expert chooses
 * her next review batch, takes it and reviews it here. A person who already holds a batch with no
 * field left for her meets the dialog of UC-01 E1, which leads to the canvas, where she is asked
 * whether she ends it (UC-16 V6). Closing the card of an ended batch starts the row again, so the
 * offers show when no field waits. Only the expert role takes a review batch (D-413), so a
 * specialist without it never sees the offers.
 */

import { type ReactNode, useState } from 'react';

import { type SignedInPerson, useSignedInPerson } from '../../api/sign-in.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { TakeABatch, type TakeABatchProps } from '../take-a-batch/TakeABatch.tsx';
import { ReviewDoubtfulField } from './ReviewDoubtfulField.tsx';
import { ROUTE_TEXTS } from './review-texts.ts';

/** What the row takes besides the core: the waits of the take, which tests give 0. */
export type ReviewScreenProps = Pick<TakeABatchProps, 'settleMs' | 'retryMs'>;

// What the row shows. `visit` counts each time the canvas starts again, so that the canvas begins
// with no memory of the field, the answers or the end of the visit before.
type RowView =
  | {
      readonly kind: 'canvas';
      readonly visit: number;
      /** The batch that she took, or undefined to read her review work as a whole. */
      readonly assignment: string | undefined;
    }
  | {
      readonly kind: 'offers';
      readonly visit: number;
      /** Whether the control that held the focus left with the screen before. */
      readonly takeFocus: boolean;
    };

const FIRST_VIEW: RowView = { kind: 'canvas', visit: 0, assignment: undefined };

/**
 * Draws the review for the person who uses PACHA, the offers of review batches, or asks who she
 * is.
 *
 * @param props - The waits of the take; the window gives none.
 * @returns The screen of the row, or the empty state that asks who the person is.
 */
export function ReviewScreen(props: ReviewScreenProps): ReactNode {
  const person = useSignedInPerson();
  if (person === undefined) {
    return (
      <div className="take-screen">
        <PageHeader title={ROUTE_TEXTS.label} />
        <EmptyState icon={<Glyph name="user" />} title={ROUTE_TEXTS.noPersonTitle} headingLevel={2}>
          {ROUTE_TEXTS.noPersonText}
        </EmptyState>
      </div>
    );
  }
  return <Row person={person} {...props} />;
}

function Row({
  person,
  ...waits
}: ReviewScreenProps & { readonly person: SignedInPerson }): ReactNode {
  const [view, setView] = useState<RowView>(FIRST_VIEW);
  if (view.kind === 'offers') {
    const { visit, takeFocus } = view;
    return (
      <TakeABatch
        {...waits}
        kind="review"
        takeFocus={takeFocus}
        onStart={({ assignment }) => {
          setView({ kind: 'canvas', visit: visit + 1, assignment });
        }}
      />
    );
  }
  const { visit, assignment } = view;
  // Only the expert role takes a review batch (D-413), so no other role gets the offers.
  const offer = person.roles.includes('expert')
    ? (movedHere: boolean): void => {
        setView({ kind: 'offers', visit, takeFocus: movedHere });
      }
    : undefined;
  return (
    <ReviewDoubtfulField
      key={visit}
      member={person.person}
      assignment={assignment}
      takeFocus={visit > 0}
      onNoFieldWaits={offer}
      onEndedCardClosed={() => {
        setView({ kind: 'canvas', visit: visit + 1, assignment: undefined });
      }}
    />
  );
}
