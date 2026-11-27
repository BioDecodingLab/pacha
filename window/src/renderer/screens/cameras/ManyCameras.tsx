/**
 * The dialog that registers many cameras from a list pasted from a spreadsheet (UC-12 V3).
 *
 * PACHA first says what it will do with each row: register it, refuse it because a camera holds
 * its identifier (E1), or propose restoring the deleted camera of the same owner (D-789). A new
 * make, model or owner close to a recorded one waits for her answer (E6). Nothing is saved
 * before she confirms.
 */

import { type SyntheticEvent, type ReactNode, useId, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import {
  type DialogBaseProps,
  DialogActions,
  DialogFrame,
  FailureBanner,
  useAct,
} from './CameraDialogs.tsx';
import { CloseNameQuestion } from './CameraForm.tsx';
import {
  type CameraListKind,
  type CameraRow,
  newNamesOf,
  parseRows,
  type RecordedNames,
  withChosenNames,
} from './camera-view.ts';
import { failureText } from './calls.ts';
import { makeAndModel, STATE_LABELS, TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** What she decides for a row whose identifier belongs to a deleted camera (V3, D-789). */
export const RowChoice = {
  /** Restore the deleted camera with its history. */
  Restore: 'restore',
  /** Register the row as a new camera that keeps the identifier. */
  AsNew: 'as-new',
  /** Leave the row out. */
  LeaveOut: 'leave-out',
} as const;

/** One decision for a row. */
export type RowChoice = (typeof RowChoice)[keyof typeof RowChoice];

// A new name of the rows that resembles a recorded one, and her answer.
interface CloseName {
  readonly kind: CameraListKind;
  readonly name: string;
  readonly recorded: string;
  readonly answer: 'recorded' | 'kept' | undefined;
}

// What the second step shows: each row with its outcome, and the close names.
interface Review {
  readonly rows: readonly CameraRow[];
  readonly outcomes: ReadonlyMap<string, Schemas['RegistrationOutcome']>;
  readonly close: readonly CloseName[];
}

/**
 * Draws the dialog of V3: the pasted rows first, then what PACHA will do with each.
 *
 * @param props - The coordinator, the recorded names and the handlers.
 * @returns The dialog.
 */
export function ManyCamerasDialog({
  member,
  names,
  onClose,
  onDone,
}: DialogBaseProps & { readonly names: RecordedNames }): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const rowsId = useId();
  const [text, setText] = useState('');
  const [missing, setMissing] = useState(false);
  const [review, setReview] = useState<Review | undefined>();
  const [choices, setChoices] = useState<ReadonlyMap<string, RowChoice>>(new Map());

  const read = async (): Promise<void> => {
    const rows = parseRows(text);
    if (rows.length === 0) {
      setMissing(true);
      return;
    }
    const found = await act.run(async () => {
      const outcomes = await api.call('/field_register/list_registration_outcomes', {
        coordinator: member,
        identifiers: rows.map((row) => row.identifier),
      });
      if (outcomes.outcome !== CallOutcome.Done) {
        return failureText(outcomes);
      }
      const close: CloseName[] = [];
      for (const { kind, name } of newNamesOf(rows, names)) {
        const answer = await api.call('/field_register/get_close_recorded_name', {
          coordinator: member,
          kind,
          name,
        });
        if (answer.outcome !== CallOutcome.Done) {
          return failureText(answer);
        }
        if (answer.answer !== null && answer.answer !== name) {
          close.push({ kind, name, recorded: answer.answer, answer: undefined });
        }
      }
      return {
        rows,
        outcomes: new Map(outcomes.answer.map((outcome) => [outcome.identifier, outcome])),
        close,
      };
    });
    if (typeof found === 'string') {
      act.setFailure(found);
    } else {
      setReview(found);
    }
  };

  const save = async (current: Review): Promise<void> => {
    const chosen = new Map(
      current.close
        .filter((item) => item.answer === 'recorded')
        .map((item) => [`${item.kind}:${item.name}`, item.recorded]),
    );
    const outcomeOf = (row: CameraRow): Schemas['RegistrationOutcome'] | undefined =>
      current.outcomes.get(row.identifier);
    const registering = current.rows.filter((row) => {
      const outcome = outcomeOf(row)?.outcome ?? 'Registered';
      return (
        outcome === 'Registered' ||
        (outcome === 'RestoreProposed' && choices.get(row.identifier) === RowChoice.AsNew)
      );
    });
    const restoring = current.rows.flatMap((row) => {
      const holder = outcomeOf(row)?.holder;
      return outcomeOf(row)?.outcome === 'RestoreProposed' &&
        choices.get(row.identifier) === RowChoice.Restore &&
        holder !== null &&
        holder !== undefined
        ? [holder]
        : [];
    });
    const failed = await act.run(async () => {
      if (registering.length > 0) {
        const result = await api.call('/field_register/create_cameras', {
          coordinator: member,
          rows: [...withChosenNames(registering, chosen)],
        });
        if (result.outcome !== CallOutcome.Done) {
          return failureText(result);
        }
      }
      const notRestored: string[] = [];
      for (const holder of restoring) {
        const result = await api.call('/field_register/restore_camera', {
          coordinator: member,
          camera: holder.camera,
          fixes: [],
        });
        if (result.outcome !== CallOutcome.Done) {
          notRestored.push(TEXTS.rowsRestoreFailed(holder.identifier));
        }
      }
      return notRestored;
    });
    if (typeof failed === 'string') {
      act.setFailure(failed);
      return;
    }
    const refused = current.rows.length - registering.length - restoring.length;
    onDone({ notice: [TEXTS.rowsSaved(registering.length, refused), ...failed].join(' ') });
  };

  const undecided =
    review !== undefined &&
    (review.close.some((item) => item.answer === undefined) ||
      review.rows.some(
        (row) =>
          review.outcomes.get(row.identifier)?.outcome === 'RestoreProposed' &&
          !choices.has(row.identifier),
      ));
  const toRegister =
    review?.rows.filter((row) => {
      const outcome = review.outcomes.get(row.identifier)?.outcome ?? 'Registered';
      return (
        outcome === 'Registered' ||
        (outcome === 'RestoreProposed' && choices.get(row.identifier) !== RowChoice.LeaveOut)
      );
    }).length ?? 0;
  return (
    <DialogFrame
      onClose={onClose}
      title={TEXTS.manyTitle}
      description={TEXTS.manyDescription}
      icon={<Glyph name="upload" />}
      wide
    >
      <form
        className="dialog__form camera-dialog__form"
        noValidate
        onSubmit={(event: SyntheticEvent) => {
          event.preventDefault();
          if (review === undefined) {
            void read();
          } else if (!undecided) {
            void save(review);
          }
        }}
      >
        {review === undefined ? (
          <div className="camera-dialog__field">
            <label className="camera-dialog__label" htmlFor={rowsId}>
              {TEXTS.rowsLabel}
            </label>
            <textarea
              id={rowsId}
              className="camera-dialog__rows"
              rows={7}
              value={text}
              aria-invalid={missing}
              aria-describedby={`${rowsId}-hint`}
              onChange={(event) => {
                setText(event.target.value);
                setMissing(false);
              }}
            />
            <p
              id={`${rowsId}-hint`}
              className={missing ? 'camera-dialog__error' : 'camera-dialog__hint'}
            >
              {missing ? TEXTS.rowsMissing : TEXTS.rowsHint}
            </p>
          </div>
        ) : (
          <ReviewStep
            review={review}
            choices={choices}
            onChoice={(identifier, choice) => {
              setChoices(new Map(choices).set(identifier, choice));
            }}
            onAnswer={(index, answer) => {
              setReview({
                ...review,
                close: review.close.map((item, at) => (at === index ? { ...item, answer } : item)),
              });
            }}
          />
        )}
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={review === undefined ? TEXTS.readRows : TEXTS.rowsCount(toRegister)}
          confirmIcon={<Glyph name={review === undefined ? 'list-checks' : 'check'} />}
          busy={act.busy}
          extra={
            review === undefined ? null : (
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="arrow-left" />}
                onClick={() => {
                  setReview(undefined);
                  setChoices(new Map());
                }}
              >
                {TEXTS.backToRows}
              </Button>
            )
          }
        />
      </form>
    </DialogFrame>
  );
}

// The words of a holder: «la Browning Recon Force Elite HP5, Dañada».
function holderWords(holder: Schemas['CameraSummary']): string {
  return `la ${makeAndModel(holder.camera_make, holder.camera_model)}, ${STATE_LABELS[holder.state]}`;
}

function ReviewStep({
  review,
  choices,
  onChoice,
  onAnswer,
}: {
  readonly review: Review;
  readonly choices: ReadonlyMap<string, RowChoice>;
  readonly onChoice: (identifier: string, choice: RowChoice) => void;
  readonly onAnswer: (index: number, answer: 'recorded' | 'kept') => void;
}): ReactNode {
  return (
    <>
      {review.close.map((item, index) =>
        item.answer === undefined ? (
          <CloseNameQuestion
            key={`${item.kind}:${item.name}`}
            typed={item.name}
            recorded={item.recorded}
            onRecorded={() => {
              onAnswer(index, 'recorded');
            }}
            onKeep={() => {
              onAnswer(index, 'kept');
            }}
          />
        ) : null,
      )}
      <div className="camera-dialog__table">
        <table className="camera-table">
          <thead>
            <tr>
              <th scope="col">{TEXTS.columnRow}</th>
              <th scope="col">{TEXTS.columnMakeModel}</th>
              <th scope="col">{TEXTS.columnOutcome}</th>
            </tr>
          </thead>
          <tbody>
            {review.rows.map((row) => {
              const outcome = review.outcomes.get(row.identifier);
              return (
                <tr key={row.identifier}>
                  <th scope="row">{row.identifier}</th>
                  <td>{makeAndModel(row.camera_make, row.camera_model)}</td>
                  <td>
                    <RowOutcome
                      row={row}
                      outcome={outcome}
                      choice={choices.get(row.identifier)}
                      onChoice={(choice) => {
                        onChoice(row.identifier, choice);
                      }}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

function RowOutcome({
  row,
  outcome,
  choice,
  onChoice,
}: {
  readonly row: CameraRow;
  readonly outcome: Schemas['RegistrationOutcome'] | undefined;
  readonly choice: RowChoice | undefined;
  readonly onChoice: (choice: RowChoice) => void;
}): ReactNode {
  switch (outcome?.outcome ?? 'Registered') {
    case 'Registered':
      return TEXTS.rowWillRegister;
    case 'LeftOut':
      return TEXTS.rowLeftOut;
    case 'Refused':
      return outcome?.holder === null || outcome?.holder === undefined
        ? TEXTS.rowLeftOut
        : TEXTS.rowRefused(holderWords(outcome.holder));
    case 'RestoreProposed':
      return (
        <SelectField
          label={TEXTS.rowChoice(row.identifier)}
          options={[
            { value: RowChoice.Restore, label: TEXTS.rowRestore(row.identifier) },
            { value: RowChoice.AsNew, label: TEXTS.rowAsNew },
            { value: RowChoice.LeaveOut, label: TEXTS.rowLeaveOut },
          ]}
          value={choice}
          onValueChange={onChoice}
        />
      );
  }
}
