/**
 * The deletion of one model, from the question of the screen to the answer of the cloud store
 * (frames 880:113885, 881:115051 and 881:115398, D-1117; UC-28 V1, E9 and E10).
 *
 * The flow keeps one deletion from start to end, so that a second model's deletion has a flow of
 * its own and neither forgets what it waits for.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useEffect, useRef, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ConfirmDialog, DialogTone } from '../../components/ConfirmDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { ACT_FAILURES, DELETION_TEXTS, keptText, refusedText } from './act-texts.ts';
import { failureText } from './calls.ts';
import { fullModelName, type ModelRemoval, type ModelUse } from './model-acts.ts';
import { modelId, type ModelRow } from './model-view.ts';
import { useRemovalWatch } from './use-removal-watch.ts';
import '../../components/dialog.css';
import './model-acts.css';

// Where a deletion stands. A model that something uses ends in «kept», whether the core refused
// it at once (E9) or the cloud store refused it on arrival (E10).
type Stage =
  | { readonly kind: 'asking' }
  | { readonly kind: 'waiting' }
  | { readonly kind: 'removed'; readonly removal: ModelRemoval }
  | {
      readonly kind: 'kept';
      readonly uses: readonly ModelUse[];
      readonly onArrival: boolean;
    };

/** What the flow deletes and whom it tells. */
export interface DeletionFlowProps {
  /** The practitioner who deletes. */
  readonly member: PersonId;
  /** The row of the model, as it was when she pressed the button. */
  readonly model: ModelRow;
  /**
   * Every model of the organisation, which names the classifiers that read its boxes and gives
   * their states.
   */
  readonly models: readonly ModelRow[];
  /**
   * Called once the list may be out of date: the model left, or the cloud store refused the
   * deletion because another computer used the model meanwhile (UC-28 E10).
   */
  readonly onListStale: () => void;
  /** Called with why the core did not delete the model, when nothing uses it. */
  readonly onFailed: (reason: string) => void;
  /** Called once the flow has nothing more to say. */
  readonly onClose: () => void;
}

/**
 * Draws the deletion of one model.
 *
 * @param props - The person, the model and the handlers.
 * @returns The question, the line of what waits or left, or the dialog that keeps the model.
 */
export function DeletionFlow({
  member,
  model,
  models,
  onListStale,
  onFailed,
  onClose,
}: DeletionFlowProps): ReactNode {
  const api = useLocalApi();
  const [stage, setStage] = useState<Stage>({ kind: 'asking' });
  const [busy, setBusy] = useState(false);
  // The row's button had the focus when the flow began. The dialog that keeps a model opens after
  // the question closed, so it cannot note that button itself.
  const [opener] = useState(() =>
    document.activeElement instanceof HTMLElement ? document.activeElement : null,
  );
  const label = fullModelName(model);

  const remove = async (): Promise<void> => {
    const input = { ml_practitioner: member, model: model.model };
    setBusy(true);
    const result = await api.call('/models/delete_model', input);
    if (result.outcome === CallOutcome.Done) {
      setStage({ kind: 'waiting' });
    } else if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
      // The one refusal of the contract is ModelInUse (UC-28 E9).
      const uses = await api.call('/models/list_model_uses', input);
      if (uses.outcome === CallOutcome.Done) {
        setStage({ kind: 'kept', uses: uses.answer, onArrival: false });
      } else {
        onFailed(failureText(uses, ACT_FAILURES));
      }
    } else {
      onFailed(failureText(result, ACT_FAILURES));
    }
    setBusy(false);
  };

  useRemovalWatch({
    member,
    model: modelId(model.model),
    waiting: stage.kind === 'waiting',
    onRemoved: (removal) => {
      setStage({ kind: 'removed', removal });
      onListStale();
    },
    onRefused: (uses) => {
      setStage({ kind: 'kept', uses, onArrival: true });
      onListStale();
    },
  });

  return (
    <>
      <ConfirmDialog
        open={stage.kind === 'asking'}
        onOpenChange={(open) => {
          if (!open && !busy) {
            onClose();
          }
        }}
        tone={DialogTone.Danger}
        icon={<Glyph name="trash" />}
        title={DELETION_TEXTS.confirmTitle(label)}
        description={DELETION_TEXTS.confirmText}
        confirmLabel={DELETION_TEXTS.confirmLabel}
        confirmIcon={<Glyph name="trash" />}
        busy={busy}
        onConfirm={() => {
          void remove();
        }}
      />
      {stage.kind === 'waiting' ? (
        <Notice kind={NoticeKind.Working} icon={<Glyph name="spinner" />} role="status">
          {DELETION_TEXTS.waiting(label)}
        </Notice>
      ) : null}
      {stage.kind === 'removed' ? (
        <RemovedNotice
          removal={stage.removal}
          rowLeft={!models.some((row) => row.model === model.model)}
        />
      ) : null}
      {stage.kind === 'kept' ? (
        <KeptDialog
          title={stage.onArrival ? DELETION_TEXTS.refusedTitle : DELETION_TEXTS.keptTitle(label)}
          description={
            stage.onArrival
              ? refusedText(stage.uses, model, models)
              : keptText(stage.uses, model, models)
          }
          opener={opener}
          onClose={onClose}
        />
      ) : null}
    </>
  );
}

// The line of frame 880:113885. The row that had the keyboard's focus leaves with its model, and
// the line takes the focus once that happens, so the focus is not lost (WCAG 2.2, 2.4.3).
function RemovedNotice({
  removal,
  rowLeft,
}: {
  readonly removal: ModelRemoval;
  readonly rowLeft: boolean;
}): ReactNode {
  const line = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // A focus that the person moved elsewhere stays where she put it.
    if (rowLeft && document.activeElement === document.body) {
      line.current?.focus();
    }
  }, [rowLeft]);
  return (
    <div className="model-acts__removed" tabIndex={-1} ref={line}>
      <Notice kind={NoticeKind.Quiet} icon={<Glyph name="check-circle" />} role="status">
        {DELETION_TEXTS.removed(removal)}
      </Notice>
    </div>
  );
}

// The dialog of frames 881:115051 and 881:115398: what keeps the model, and one button.
function KeptDialog({
  title,
  description,
  opener,
  onClose,
}: {
  readonly title: string;
  readonly description: string;
  readonly opener: HTMLElement | null;
  readonly onClose: () => void;
}): ReactNode {
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog model-acts__kept"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener?.focus();
            }}
          >
            <div className="dialog__form">
              <div className="dialog__head">
                <span className="dialog__icon" aria-hidden="true">
                  <Glyph name="warning" />
                </span>
                <div className="dialog__texts">
                  <Dialog.Title className="dialog__title">{title}</Dialog.Title>
                  <Dialog.Description className="dialog__description">
                    {description}
                  </Dialog.Description>
                </div>
              </div>
              <ActionBar placement={ActionBarPlacement.Screen}>
                <Dialog.Close asChild>
                  <Button variant={ButtonVariant.Primary} icon={<Glyph name="check" />}>
                    {DELETION_TEXTS.understood}
                  </Button>
                </Dialog.Close>
              </ActionBar>
            </div>
            <Dialog.Close className="dialog__close" aria-label={DELETION_TEXTS.close}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
