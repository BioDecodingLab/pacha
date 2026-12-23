/**
 * The deployments that visit changes would rebuild, each before and after, and their
 * confirmation (UC-13 V14 and V16). PACHA changes nothing until she confirms (D-363).
 */

import { type ReactNode, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { type FailedCall, type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { computerOffset, parseOffsetMinutes } from '../deployments/deployment-view.ts';
import { failureText, isRefusedInput } from './calls.ts';
import { DoubtControls } from './DoubtControls.tsx';
import { TEXTS } from './texts.ts';
import { type Answer, confirmable, dayAt, offsetSuffix, resolutionsOf } from './view.ts';

type Rebuild = components['schemas']['DeploymentRebuild'];
type Snapshot = components['schemas']['DeploymentSnapshot'];
export type VisitChanges = components['schemas']['VisitChanges'];

interface Rebuilt {
  readonly rebuild: Rebuild;
  /** The deployment's code and station, such as «D26-0302 · MPC03». */
  readonly name: string;
  /** The offset of the deployment's place, in minutes, which its days are written in. */
  readonly offset: number;
}

interface Read {
  /** The changes that this answer is for, since the last answer stays while a new one loads. */
  readonly key: string;
  readonly rebuilt: readonly Rebuilt[];
}

export interface RebuildReviewProps {
  readonly member: PersonId;
  /** The changes, without the resolutions of the doubts that the rebuild shows. */
  readonly changes: VisitChanges;
  /** What she reads when the core refuses these changes: what can cause it and what to do. */
  readonly refusal: string;
  readonly onDone: () => void;
}

function rows(snapshot: Snapshot, offset: number): readonly string[] {
  const end = snapshot.end === null ? TEXTS.rebuild.ongoing : dayAt(snapshot.end, offset);
  return [
    `${dayAt(snapshot.start, offset)} – ${end}`,
    snapshot.cards.length === 0 ? TEXTS.rebuild.noCards : snapshot.cards.join(', '),
    String(snapshot.trap_nights),
  ];
}

// One rebuilt deployment before and after, with its doubts (frame 789:106371).
function Card({
  rebuilt,
  answers,
  onAnswer,
  children,
}: {
  readonly rebuilt: Rebuilt;
  readonly answers: ReadonlyMap<string, Answer>;
  readonly onAnswer: (doubt: string, answer: Answer) => void;
  readonly children: ReactNode;
}): ReactNode {
  const { rebuild, name, offset } = rebuilt;
  const before = rows(rebuild.before, offset);
  const after = rows(rebuild.after, offset);
  return (
    <section className="register-card">
      <table className="register-table">
        <caption>{TEXTS.rebuild.heading(name)}</caption>
        <thead>
          <tr>
            <td />
            <th scope="col">{TEXTS.rebuild.before}</th>
            <th scope="col">{TEXTS.rebuild.after}</th>
          </tr>
        </thead>
        <tbody>
          {[TEXTS.rebuild.dates, TEXTS.rebuild.cards, TEXTS.rebuild.nights].map((label, index) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td data-label={TEXTS.rebuild.before}>{before[index]}</td>
              <td data-label={TEXTS.rebuild.after}>
                {after[index] === before[index]
                  ? TEXTS.rebuild.same(after[index] ?? '')
                  : after[index]}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rebuild.doubts.map((doubt) => (
        <DoubtControls
          key={doubt.doubt}
          doubt={doubt}
          answer={answers.get(doubt.doubt)}
          // The core ends a rebuilt deployment only on a date that she gives.
          lastPhoto={false}
          onAnswer={(answer) => {
            onAnswer(doubt.doubt, answer);
          }}
        />
      ))}
      <p>{TEXTS.rebuild.rules}</p>
      {children}
    </section>
  );
}

/**
 * Draws the rebuilt deployments and confirms the changes.
 *
 * @param props - The coordinator, the changes and what follows the confirmation.
 * @returns The review.
 */
export function RebuildReview({ member, changes, refusal, onDone }: RebuildReviewProps): ReactNode {
  const api = useLocalApi();
  const wording = (failed: FailedCall): string =>
    isRefusedInput(failed) ? refusal : failureText(failed);
  const key = JSON.stringify(changes);
  const [answers, setAnswers] = useState<ReadonlyMap<string, Answer>>(new Map());
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();
  const loaded: Loaded<Read> = useLoaded(async () => {
    const result = await api.call('/field_register/list_deployment_rebuilds', {
      coordinator: member,
      visit_changes: changes,
    });
    if (result.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: wording(result) };
    }
    const rebuilt = await Promise.all(
      result.answer.map(async (rebuild) => {
        const detail = await api.call('/field_register/get_deployment', {
          deployment: rebuild.deployment,
          member,
        });
        // The review still shows the change when the deployment cannot be read.
        return detail.outcome === CallOutcome.Done
          ? {
              rebuild,
              name: `${detail.answer.code} · ${detail.answer.place.code}`,
              offset: parseOffsetMinutes(detail.answer.utc_offset),
            }
          : {
              rebuild,
              name: TEXTS.rebuild.unnamed,
              offset: computerOffset(new Date(rebuild.before.start)),
            };
      }),
    );
    return { kind: 'ready', value: { key, rebuilt } };
  }, key);
  if (loaded.kind === 'failed') {
    return <p role="alert">{loaded.message}</p>;
  }
  if (loaded.kind === 'loading' || loaded.value.key !== key) {
    return null;
  }
  const { rebuilt } = loaded.value;
  const unanswered = !confirmable(
    rebuilt.flatMap(({ rebuild }) => rebuild.doubts),
    answers,
    new Set(),
  );
  const confirm = async (): Promise<void> => {
    setBusy(true);
    setFailure(undefined);
    const result = await api.call('/field_register/confirm_visit_changes', {
      coordinator: member,
      visit_changes: {
        ...changes,
        doubt_resolutions: rebuilt.flatMap(({ rebuild, offset }) =>
          resolutionsOf(rebuild.doubts, answers, offsetSuffix(offset)),
        ),
      },
    });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      onDone();
    } else {
      setFailure(wording(result));
    }
  };
  // The frame draws «Confirmar» inside the last card; a change that rebuilds none has no card.
  const footer = (
    <>
      {failure === undefined ? null : <p role="alert">{failure}</p>}
      <Button
        variant={ButtonVariant.Primary}
        icon={<Glyph name="check-circle" />}
        disabled={unanswered}
        busy={busy}
        onClick={() => {
          void confirm();
        }}
      >
        {TEXTS.changed.confirm}
      </Button>
    </>
  );
  return (
    <div className="register-rebuilds">
      {rebuilt.length === 0 ? footer : null}
      {rebuilt.map((one, index) => (
        <Card
          key={one.rebuild.deployment}
          rebuilt={one}
          answers={answers}
          onAnswer={(doubt, answer) => {
            setAnswers(new Map(answers).set(doubt, answer));
          }}
        >
          {index === rebuilt.length - 1 ? footer : null}
        </Card>
      ))}
    </div>
  );
}
