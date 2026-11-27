/**
 * «Lote tomado» (Figma frame 48:2109, UC-01 main flow, step 4): the new assignment, what it
 * holds and what follows.
 *
 * The figures come from `get_open_assignment`, which reads the assignment that the take issued;
 * the time comes from the offer that the person took, which she saw before taking it.
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { type BatchOffer, expectedWords, sizeWords } from './take-flow.ts';
import {
  answerDetail,
  answerStep,
  arrivingDetail,
  STEP_STATE_WORDS,
  TAKEN,
  takenLead,
  takenTitle,
} from './texts.ts';
import './take-a-batch.css';

type Schemas = components['schemas'];

/** How far one step of «Qué sigue» has come. */
const StepState = {
  /** The step is over. */
  Done: 'done',
  /** The step is under way. */
  Doing: 'doing',
  /** The step waits for the earlier ones. */
  Waiting: 'waiting',
} as const;

type StepState = (typeof StepState)[keyof typeof StepState];

interface StepProps {
  readonly state: StepState;
  readonly title: string;
  readonly detail: string;
}

// The icon differs by shape, so colour never carries the state alone, and a screen reader hears
// the state in a hidden word before the title (D-1106).
function Step({ state, title, detail }: StepProps): ReactNode {
  return (
    <li className={`take-step take-step--${state}`}>
      <span className="take-step__icon" aria-hidden="true">
        {state === StepState.Done ? <Glyph name="check-circle" /> : null}
        {state === StepState.Doing ? <Glyph name="arrows-clockwise" /> : null}
      </span>
      <span className="take-step__text">
        <span className="take-step__title">
          <span className="visually-hidden">{STEP_STATE_WORDS[state]}</span>
          {title}
        </span>
        <span className="take-step__detail">{detail}</span>
      </span>
    </li>
  );
}

/** What the page shows and does. */
export interface TakenBatchProps {
  /** The batch the person took, as she saw it on the list. */
  readonly offer: BatchOffer;
  /** The assignment that the take issued, or undefined when the core could not read it. */
  readonly assignment: Schemas['AssignmentSummary'] | undefined;
  /** Called when the person starts to annotate; no button shows while no screen can start it. */
  readonly onStart?: (() => void) | undefined;
}

/**
 * Draws the page of the new assignment.
 *
 * @param props - The batch, the assignment and the optional start handler.
 * @returns The header, the card of the assignment and the card of next steps.
 */
export function TakenBatch({ offer, assignment, onStart }: TakenBatchProps): ReactNode {
  const code = assignment?.code ?? offer.code;
  const left = assignment?.sequences_left ?? offer.sequences_left;
  const size =
    assignment?.media_size === null || assignment?.media_size === undefined
      ? undefined
      : sizeWords(assignment.media_size);
  const duration = expectedWords(offer.expected_duration);
  return (
    <div className="taken">
      <section className="taken__card">
        <Badge tone={BadgeTone.Success} icon={<Glyph name="check-circle" />}>
          {TAKEN.badge}
        </Badge>
        <PageHeader title={takenTitle(code)} />
        <p className="taken__lead">{takenLead(left, size)}</p>
        {onStart === undefined ? null : (
          <div className="taken__actions">
            <Button
              variant={ButtonVariant.Primary}
              size={ButtonSize.Large}
              icon={<Glyph name="arrow-right" />}
              onClick={onStart}
            >
              {TAKEN.start}
            </Button>
          </div>
        )}
      </section>
      <section className="taken__card" aria-labelledby="taken-next">
        <h2 id="taken-next" className="taken__next">
          {TAKEN.next}
        </h2>
        <ol className="take-steps">
          <Step state={StepState.Done} title={TAKEN.issued} detail={TAKEN.issuedDetail} />
          <Step state={StepState.Doing} title={TAKEN.arriving} detail={arrivingDetail(size)} />
          <Step
            state={StepState.Waiting}
            title={answerStep(left)}
            detail={answerDetail(duration)}
          />
          <Step state={StepState.Waiting} title={TAKEN.finish} detail={TAKEN.finishDetail} />
        </ol>
      </section>
    </div>
  );
}
