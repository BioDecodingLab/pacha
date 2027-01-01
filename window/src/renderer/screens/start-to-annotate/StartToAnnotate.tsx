/**
 * The screen of the row «Anotar»: «Elige tu próximo lote» until the person starts, then the
 * annotation canvas on her assignment (UC-01 main flow, step 4 and E1; UC-02 step 2).
 *
 * «Empezar a anotar», on the page of her new assignment, and «Ir a mi lote», in the dialog of
 * the batch that she already holds, both give the assignment to this screen. The canvas lives
 * under the row «Anotar» (Figma frame 395:689 draws its trail as «Anotar › Lote … › Secuencia
 * …»). A person who leaves and returns to the row meets the dialog of E1 again, which leads back
 * to her batch. «Seguir anotando» of the home opens `#/seguir` instead, which reads the batch
 * that she holds and starts the canvas at once (UC-51 V1). When she ends her batch, «Tomar otro
 * lote» brings her back to «Elige tu próximo lote» (UC-02 V12).
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import {
  AnnotateSequence,
  type BatchOfAssignment,
} from '../annotate-sequence/AnnotateSequence.tsx';
import { TEXTS } from '../annotate-sequence/texts.ts';
import { HandBackDialog } from '../hand-back/HandBackDialog.tsx';
import type { OpenWork } from '../hand-back/hand-back-view.ts';
import { HOME } from '../home/texts.ts';
import { useAddressedRecord } from '../../shell/screen-route.ts';
import { readOpenAssignment } from '../take-a-batch/reading.ts';
import { TakeABatch, type TakeABatchProps } from '../take-a-batch/TakeABatch.tsx';

type Assignment = components['schemas']['AssignmentSummary'];

/** What the screen takes besides the core. */
export interface StartToAnnotateProps extends Pick<TakeABatchProps, 'settleMs' | 'retryMs'> {
  /** Whether the canvas opens at once on the batch that the person already holds. */
  readonly resume?: boolean | undefined;
  /**
   * The sequence that the address names, which opens the view of her earlier answer on it
   * (UC-51 V3).
   */
  readonly addressed?: string | undefined;
}

/**
 * Gives the batch that the canvas needs for its trail and its paws.
 *
 * @param assignment - The assignment that the person starts on.
 * @returns The batch's code, size and bytes of media, or undefined when the core left the code or
 *   the size unknown.
 */
export function batchOf(assignment: Assignment): BatchOfAssignment | undefined {
  const { code, sequence_count: size } = assignment;
  return code === null || size === null
    ? undefined
    : { code, size, mediaSize: assignment.media_size ?? undefined };
}

interface CanvasProps {
  readonly annotator: PersonId;
  readonly assignment: Assignment;
  readonly onTakeAnother: () => void;
  readonly onHandBack: (open: OpenWork) => void;
  readonly onContinue: (other: Assignment) => void;
  readonly handingBack: boolean;
  readonly addressed: string | undefined;
}

// The canvas takes the focus when it replaces the page, because the button that the person
// pressed leaves with the page and the focus would fall to the top of the window. Her letter keys
// then work at once, and her next Tab reaches the first control (WCAG 2.2, criterion 2.4.3).
// The wrapper draws no box, so the canvas keeps the height that the frame gives it.
function Canvas({
  annotator,
  assignment,
  onTakeAnother,
  onHandBack,
  onContinue,
  handingBack,
  addressed,
}: CanvasProps): ReactNode {
  const wrapper = useRef<HTMLDivElement>(null);
  useEffect(() => {
    wrapper.current?.querySelector<HTMLElement>(`[aria-label="${TEXTS.screenLabel}"]`)?.focus();
  }, []);
  return (
    <div ref={wrapper} style={{ display: 'contents' }}>
      <AnnotateSequence
        annotator={annotator}
        assignment={assignment.assignment}
        batch={batchOf(assignment)}
        onTakeAnother={onTakeAnother}
        onHandBack={onHandBack}
        onContinue={onContinue}
        handingBack={handingBack}
        addressed={addressed}
      />
    </div>
  );
}

/**
 * Draws the take-a-batch screen, or the canvas once the person has started.
 *
 * @param props - Whether to open the batch that the person holds, as `#/seguir` asks, and the
 *     waits of the take, which the window gives none of.
 * @returns The screen that the person is on.
 */
export function StartToAnnotate({
  resume = false,
  addressed,
  ...waits
}: StartToAnnotateProps): ReactNode {
  // The address names a sequence of the batch that she holds, so the next batch opens no view.
  const [named, setNamed] = useState(addressed);
  const person = useCurrentPerson();
  const api = useLocalApi();
  const [started, setStarted] = useState<Assignment | undefined>(undefined);
  const [resuming, setResuming] = useState(resume);
  // A person who holds no batch, or whose batch the core could not read, meets the take screen,
  // whose dialog of E1 still leads to a held batch.
  useEffect(() => {
    if (!resuming || person === undefined) {
      return undefined;
    }
    let live = true;
    void readOpenAssignment(api, person, 'annotation').then((assignment) => {
      if (live) {
        setStarted(assignment);
        setResuming(false);
      }
    });
    return () => {
      live = false;
    };
  }, [api, person, resuming]);
  // The dialog of UC-05 stands beside the canvas, which stays as she left it until she hands
  // the batch back (V3).
  const [leaving, setLeaving] = useState<OpenWork | undefined>(undefined);
  // After a closed assignment the canvas and the button that held the focus leave with it, so the
  // title of the take screen takes the focus (WCAG 2.2, criterion 2.4.3).
  const [leftBatch, setLeftBatch] = useState(false);
  if (started !== undefined && person !== undefined) {
    // «Tomar otro lote», on the dialog that follows the end of the batch, goes back to the choice
    // of a batch. «Volver al inicio» waits for task W3-LINKS (#578), which links it to the home.
    return (
      <>
        <Canvas
          // Another batch is another canvas, so nothing of the first one stays on it.
          key={started.assignment}
          annotator={person}
          assignment={started}
          onTakeAnother={() => {
            setNamed(undefined);
            setStarted(undefined);
          }}
          onHandBack={setLeaving}
          onContinue={(other) => {
            setNamed(undefined);
            setStarted(other);
          }}
          handingBack={leaving !== undefined}
          addressed={named}
        />
        {leaving === undefined ? null : (
          <HandBackDialog
            holder={person}
            assignment={started.assignment}
            code={started.code ?? undefined}
            kind="annotation"
            open={leaving}
            onWithdraw={() => {
              setLeaving(undefined);
            }}
            onLeave={() => {
              setLeaving(undefined);
              setLeftBatch(true);
              setNamed(undefined);
              setStarted(undefined);
            }}
          />
        )}
      </>
    );
  }
  if (resuming && person !== undefined) {
    return <p role="status">{HOME.resuming}</p>;
  }
  return <TakeABatch {...waits} takeFocus={leftBatch} onStart={setStarted} />;
}

/**
 * Draws the canvas on the batch that the person holds, the screen of `#/seguir` (UC-51 V1).
 *
 * @returns The screen that the person is on.
 */
export function ResumeToAnnotate(): ReactNode {
  // Another address is another visit, so a search result opens afresh while the screen is up.
  const named = useAddressedRecord();
  return <StartToAnnotate key={named ?? ''} resume addressed={named} />;
}
