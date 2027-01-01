/**
 * The right panel while she looks at an earlier sequence: her current answer, the answer panel
 * once she answers again, and what each field still needs once she has saved (UC-02 V10).
 */

import { type ReactNode, type RefObject, useEffect, useRef } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CurrentAnswer } from './CurrentAnswer.tsx';
import { FieldNeedsCard } from './FieldNeedsCard.tsx';
import { REVISE_TEXTS } from './revise-texts.ts';
import type { EarlierSequence } from './earlier-sequence.ts';
import type { Revision } from './use-revision.ts';

import './revise.css';

/** What the panel needs. */
export interface RevisionPanelProps {
  readonly revision: Revision;
  /** The sequence on view as the screen draws it, or undefined while the core has not given it. */
  readonly data: EarlierSequence | undefined;
  readonly annotator: string;
  /** The screen, whose keys the panels listen to. */
  readonly scope: RefObject<HTMLElement | null>;
  /** The answer panel of the sequence on view, which shows while she answers it again. */
  readonly answering: ReactNode;
  /** Goes back to the batch. */
  readonly onBack: () => void;
}

/**
 * Draws the panel of the view that changes an earlier answer.
 *
 * While the core has not given the sequence, the canvas says why and the panel stays empty.
 *
 * @param props - The view's state, its sequence, the person, the screen, the answer panel and the
 *     way back.
 * @returns The panel of the stage she is on.
 */
export function RevisionPanel({
  revision,
  data,
  annotator,
  scope,
  answering,
  onBack,
}: RevisionPanelProps): ReactNode {
  const { place, stage } = revision;
  if (data === undefined || place === undefined) {
    return null;
  }
  if (stage === 'answering') {
    return (
      <>
        <AnsweringBar onCancel={revision.cancel} />
        {answering}
      </>
    );
  }
  if (stage === 'saved') {
    return (
      <FieldNeedsCard
        annotator={annotator}
        sequence={data.view.sequence}
        fields={data.fields}
        onCarryOn={onBack}
      />
    );
  }
  return (
    <CurrentAnswer
      earlier={data}
      place={place}
      scope={scope}
      onAgain={revision.answerAgain}
      onStep={revision.step}
      onBack={onBack}
    />
  );
}

// «Responder de nuevo» leaves the page with the focus, so the line takes it, and her letter keys
// keep working on the screen (WCAG 2.2 criterion 2.4.3).
function AnsweringBar({ onCancel }: { readonly onCancel: () => void }): ReactNode {
  const line = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    line.current?.focus();
  }, []);
  return (
    <div className="revise-bar">
      <p ref={line} role="status" tabIndex={-1}>
        {REVISE_TEXTS.answering}
      </p>
      <Button variant={ButtonVariant.Text} onClick={onCancel}>
        {REVISE_TEXTS.cancel}
      </Button>
      {/* The core ends her answers on an animal as soon as she removes it, before any save, so
          she reads this before she does (UC-02 V14.3). */}
      <p className="revise-bar__note">{REVISE_TEXTS.removal}</p>
    </div>
  );
}
