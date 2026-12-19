/**
 * The screen of the row «Revisar»: the review of the person who uses PACHA on this computer,
 * from her first doubtful field on (UC-16 main flow).
 *
 * The window keeps no address for a field, so the review lives under the row «Revisar». The core
 * chooses her review work, so the screen gives no assignment and reads the first doubtful field
 * of all her review batches and escalations; the assignment that field names then carries the
 * rest of the session. Escalated fields come first, then the least certain (UC-16 step 1).
 */

import type { ReactNode } from 'react';

import { useCurrentPerson } from '../../api/current-person.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { ReviewDoubtfulField } from './ReviewDoubtfulField.tsx';
import { ROUTE_TEXTS } from './review-texts.ts';

/**
 * Draws the review for the person who uses PACHA, or asks who she is.
 *
 * @returns The review screen, or the empty state that asks who the person is.
 */
export function ReviewScreen(): ReactNode {
  const person = useCurrentPerson();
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
  return <ReviewDoubtfulField member={person} />;
}
