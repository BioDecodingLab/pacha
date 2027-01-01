/**
 * «Lote tomado» (Figma frame 48:2109, UC-01 main flow, step 4): the new assignment, what it
 * holds, how much of its media has arrived and what follows.
 *
 * The figures come from `get_open_assignment`, which reads the assignment that the take issued;
 * the time comes from the offer that the person took, which she saw before taking it. The media
 * that has arrived comes from `get_media_wait`, which the page reads again at each change of the
 * background work, as does the large photo. The chips of the fields come from
 * `list_fields_to_answer`. The button that starts the work never waits for the media, because
 * the person may start with the sequences that have arrived (UC-02).
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { ProgressBar } from '../../components/ProgressBar.tsx';
import {
  arrivalWords,
  type BatchOffer,
  estimateOf,
  type MediaArrival,
  sizeWords,
} from './take-flow.ts';
import {
  answerDetail,
  answerStep,
  arrivedDetail,
  arrivedText,
  arrivingDetail,
  downloadingText,
  STEP_STATE_WORDS,
  TAKEN,
  takenLead,
  takenTitle,
} from './texts.ts';
import { TakenPhoto } from './TakenPhoto.tsx';
import { useAskedFields } from './use-asked-fields.ts';
import { useMediaArrival } from './use-media-arrival.ts';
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
  /** The person who holds the assignment, whom the read of the media names. */
  readonly person: PersonId;
  /** The batch the person took, as she saw it on the list. */
  readonly offer: BatchOffer;
  /** The assignment that the take issued, or undefined when the core could not read it. */
  readonly assignment: Schemas['AssignmentSummary'] | undefined;
  /**
   * Called with the assignment when the person starts to annotate. No button shows while no
   * screen can start the work, or while the core could not read the assignment to start it on.
   */
  readonly onStart?: ((assignment: Schemas['AssignmentSummary']) => void) | undefined;
}

// The bar's track needs a whole above zero, and a batch with every medium on this computer
// shows a full bar even when its size is zero bytes.
function BarOf({ arrival }: { readonly arrival: MediaArrival }): ReactNode {
  const total = Math.max(arrival.total, 1);
  return (
    <ProgressBar
      label={TAKEN.arrivalBar}
      done={arrival.complete ? total : arrival.arrived}
      total={total}
    />
  );
}

// The line above the bar: the glyph, and the words for the media on their way or all arrived.
function Download({ arrival }: { readonly arrival: MediaArrival }): ReactNode {
  return (
    <div className="taken__download">
      <p className="taken__download-text">
        <span className="taken__download-icon" aria-hidden="true">
          <Glyph name="download" />
        </span>
        {arrival.complete
          ? arrivedText(sizeWords(arrival.total))
          : downloadingText(arrivalWords(arrival))}
      </p>
      <BarOf arrival={arrival} />
    </div>
  );
}

// The chips of the fields that the batch asks (frame 48:2109, node 521:92287), one per field.
function AskedFields({
  fields,
}: {
  readonly fields: readonly Schemas['FieldToAnswer'][];
}): ReactNode {
  if (fields.length === 0) {
    return null;
  }
  return (
    <div className="taken__asks">
      <p id="taken-asks" className="taken__asks-label">
        {TAKEN.asks}
      </p>
      <ul className="taken__chips" aria-labelledby="taken-asks">
        {fields.map((field) => (
          <li key={field.field} className="taken__chip">
            {field.name}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Draws the page of the new assignment.
 *
 * @param props - The person, the batch, the assignment and the optional start handler.
 * @returns The card of the assignment and the card of next steps, beside the large photo.
 */
export function TakenBatch({ person, offer, assignment, onStart }: TakenBatchProps): ReactNode {
  const arrival = useMediaArrival(person, assignment);
  const fields = useAskedFields(person, assignment);
  const code = assignment?.code ?? offer.code;
  const left = assignment?.sequences_left ?? offer.sequences_left;
  const size =
    assignment?.media_size === null || assignment?.media_size === undefined
      ? undefined
      : sizeWords(assignment.media_size);
  const arrived = arrival?.complete === true;
  // While the figures are unknown, the step gives the size alone.
  const arrivedFigures = arrival === undefined ? size : arrivalWords(arrival);
  const duration = estimateOf(offer);
  return (
    <div className="taken taken--photo">
      <div className="taken__main">
        <section className="taken__card">
          <Badge tone={BadgeTone.Success} icon={<Glyph name="check-circle" />}>
            {TAKEN.badge}
          </Badge>
          <PageHeader title={takenTitle(code)} />
          <p className="taken__lead">{takenLead(left, size, arrived)}</p>
          {arrival === undefined ? null : <Download arrival={arrival} />}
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
                {TAKEN.start}
              </Button>
            </div>
          )}
        </section>
        <section className="taken__card" aria-labelledby="taken-next">
          <h2 id="taken-next" className="taken__next">
            {TAKEN.next}
          </h2>
          <ol className="take-steps" aria-labelledby="taken-next">
            <Step state={StepState.Done} title={TAKEN.issued} detail={TAKEN.issuedDetail} />
            <Step
              state={arrived ? StepState.Done : StepState.Doing}
              title={arrived ? TAKEN.arrived : TAKEN.arriving}
              detail={
                arrived && size !== undefined ? arrivedDetail(size) : arrivingDetail(arrivedFigures)
              }
            />
            <Step
              state={StepState.Waiting}
              title={answerStep(left)}
              detail={answerDetail(duration)}
            />
            <Step state={StepState.Waiting} title={TAKEN.finish} detail={TAKEN.finishDetail} />
          </ol>
          <AskedFields fields={fields} />
        </section>
      </div>
      <TakenPhoto person={person} assignment={assignment} />
    </div>
  );
}
