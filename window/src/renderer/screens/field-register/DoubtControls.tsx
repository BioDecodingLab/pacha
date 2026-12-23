/**
 * The choices of one doubt of the import, each as the core takes it (UC-13 E14, D-652).
 */

import type { ReactNode } from 'react';

import { TextField } from '../../components/TextField.tsx';
import { Choice } from './Choice.tsx';
import { TEXTS } from './texts.ts';
import { type Answer, canRefuse, canResolve, type Doubt, lacksDeployment } from './view.ts';

export interface DoubtControlsProps {
  readonly doubt: Doubt;
  readonly answer: Answer | undefined;
  /** Whether the deployment's last photo can end it, instead of a date she gives. */
  readonly lastPhoto: boolean;
  readonly onAnswer: (answer: Answer) => void;
}

// A missing retrieval is answered by how the deployment ends (UC-13 E14.1): at its last photo
// where it holds one, else on a date she must give. A photo without a confirmed time ends
// none, which the screen cannot see beforehand, so it says so beside the choice.
function Retrieval({ answer, lastPhoto, doubt, onAnswer }: DoubtControlsProps): ReactNode {
  const dated = !lastPhoto || answer?.endDay !== undefined;
  return (
    <>
      {lastPhoto ? (
        <>
          <Choice
            label={doubt.reason}
            options={[
              { value: 'last', label: TEXTS.preview.atLastPhoto },
              { value: 'date', label: TEXTS.preview.byDate },
            ]}
            value={answer === undefined ? undefined : dated ? 'date' : 'last'}
            onChange={(value) => {
              onAnswer(value === 'last' ? { accepted: true } : { accepted: true, endDay: '' });
            }}
          />
          <p>{TEXTS.preview.lastPhotoNeeds}</p>
        </>
      ) : null}
      {dated && (!lastPhoto || answer !== undefined) ? (
        <TextField
          type="date"
          label={TEXTS.preview.endDate}
          value={answer?.endDay ?? ''}
          onChange={(event) => {
            onAnswer({ accepted: true, endDay: event.target.value });
          }}
        />
      ) : null}
    </>
  );
}

// The fix of any other doubt is accepted or refused, as far as the core records either.
function Fix({ doubt, answer, onAnswer }: DoubtControlsProps): ReactNode {
  // The frame words the far station as two ways of placing it (frame 61:6425).
  const far = doubt.kind === 'NewStationFarFromName';
  return (
    <>
      <Choice
        label={doubt.reason}
        options={[
          { value: 'accept', label: far ? TEXTS.preview.asNew : TEXTS.preview.accept },
          ...(canRefuse(doubt)
            ? [{ value: 'refuse', label: far ? TEXTS.preview.listed : TEXTS.preview.refuse }]
            : []),
        ]}
        value={answer === undefined ? undefined : answer.accepted ? 'accept' : 'refuse'}
        onChange={(value) => {
          onAnswer({ accepted: value === 'accept' });
        }}
      />
      {far && answer?.accepted === false ? <p>{TEXTS.preview.listedHelp}</p> : null}
    </>
  );
}

/**
 * Draws a doubt's reason, its proposed fix and her choice.
 *
 * @param props - The doubt, her answer and what a choice does.
 * @returns The doubt.
 */
export function DoubtControls(props: DoubtControlsProps): ReactNode {
  const { doubt } = props;
  // The core's proposed fix joins the visit to a deployment that does not exist, so she reads
  // why there is none in its place.
  if (lacksDeployment(doubt)) {
    return (
      <div className="register-doubt">
        <p>{doubt.reason}</p>
        <p>{TEXTS.changed.noDeployment}</p>
      </div>
    );
  }
  const Control = doubt.kind === 'MissingRetrieval' ? Retrieval : Fix;
  return (
    <div className="register-doubt">
      <p>{doubt.reason}</p>
      <p>{doubt.proposed_fix}</p>
      {canResolve(doubt) ? <Control {...props} /> : <p>{TEXTS.preview.waitsCamera}</p>}
    </div>
  );
}
