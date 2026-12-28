/**
 * The card that returns an escalated field to the review queue (UC-19 E8, frame 947:157078),
 * which only a specialist sees.
 */
import { type ReactNode, useId, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { failure } from '../review-field/review-failure.ts';
import { EscalationBand } from './EscalationBand.tsx';
import { GIVE_BACK_TEXTS } from './texts.ts';

import './escalation.css';

export interface GiveBackCardProps {
  readonly specialist: string;
  readonly field: string;
  readonly onGivenBack: () => void;
}

/**
 * Draws the reason and the act that give a field back.
 *
 * @param props - The specialist, the field and what follows the act.
 * @returns The card.
 */
export function GiveBackCard({ specialist, field, onGivenBack }: GiveBackCardProps): ReactNode {
  const api = useLocalApi();
  const [reason, setReason] = useState('');
  const [problem, setProblem] = useState<string | undefined>(undefined);
  const running = useRef(false);
  const reasonId = useId();
  const titleId = useId();
  const give = (): void => {
    if (running.current) {
      return;
    }
    running.current = true;
    setProblem(undefined);
    void api
      .call('/annotation/give_back_field', {
        specialist,
        field_of_a_sequence: field,
        reason: reason.trim(),
      })
      .then((result) => {
        running.current = false;
        if (result.outcome === CallOutcome.Done) {
          onGivenBack();
          return;
        }
        const status = result.outcome === CallOutcome.Refused ? result.refusal.status : undefined;
        if (status === 409) {
          setProblem(GIVE_BACK_TEXTS.lost);
          return;
        }
        setProblem(
          status === 503 || status === 507
            ? GIVE_BACK_TEXTS.offline
            : `${GIVE_BACK_TEXTS.failed} ${failure(result)}`,
        );
      });
  };
  return (
    <section
      className="answer-card answer-card--field escalation-give-back"
      aria-labelledby={titleId}
    >
      <h2 id={titleId} className="escalation__subtitle">
        {GIVE_BACK_TEXTS.title}
      </h2>
      <div className="escalation__message">
        <label className="field__label" htmlFor={reasonId}>
          {GIVE_BACK_TEXTS.reason}
        </label>
        <textarea
          id={reasonId}
          className="field__box"
          rows={3}
          value={reason}
          onChange={(event) => {
            setReason(event.target.value);
          }}
        />
      </div>
      <p className="escalation__note">{GIVE_BACK_TEXTS.note}</p>
      {problem === undefined ? null : (
        <EscalationBand
          glyph={problem === GIVE_BACK_TEXTS.offline ? 'wifi-slash' : 'warning'}
          role="alert"
        >
          <p>{problem}</p>
        </EscalationBand>
      )}
      <div className="escalation__give-act">
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="arrow-right" />}
          disabled={reason.trim() === ''}
          onClick={give}
        >
          {GIVE_BACK_TEXTS.act}
        </Button>
        <Badge tone={BadgeTone.Error}>{GIVE_BACK_TEXTS.needsConnection}</Badge>
      </div>
    </section>
  );
}
