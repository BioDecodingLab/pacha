/**
 * The import of an external model as one dialog that changes its content: the form of frame
 * 61:6711, then the registered model of frame 885:114890 (UC-28 main step 2), or the notice of
 * frame 237:60482 when the model is registered already (UC-28 E2).
 *
 * One dialog serves the three, so the focus stays inside it from the first control to the last
 * button, and a click outside never discards what she typed (D-1106). The dialog never closes
 * while the import runs: the answer of the core must reach her.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Glyph } from '../../components/icons.tsx';
import { AlreadyRegistered } from './AlreadyRegistered.tsx';
import { importFailureText } from './calls.ts';
import { ImportForm } from './ImportForm.tsx';
import type { ImportedContext, ImportedModel, ModelImportDeclaration } from './import-model.ts';
import { IMPORT_TEXTS } from './import-texts.ts';
import type { ModelRow } from './model-view.ts';
import { RegisteredModel } from './RegisteredModel.tsx';
import '../../components/dialog.css';
import './import-model.css';

type Stage =
  | { readonly kind: 'form' }
  | {
      readonly kind: 'registered';
      readonly model: ImportedModel;
      readonly context: ImportedContext;
    }
  | { readonly kind: 'already'; readonly model: ImportedModel };

/** What the flow needs. */
export interface ImportFlowProps {
  /** The ML practitioner who imports. */
  readonly member: PersonId;
  /** The organisation's models, from which a classifier picks its detector. */
  readonly models: readonly ModelRow[];
  /** Called once the core registered the model, so the list reads the models again. */
  readonly onRegistered: () => void;
  /** Called when the dialog closes, whichever stage it was in. */
  readonly onClose: () => void;
}

// The control that opens the import, wherever the screen draws it: the header's button while
// models exist and the empty card's button while none does. The list may change under the dialog,
// so the focus goes back to the button that exists when the dialog closes (WCAG 2.2, 2.4.3).
const OPENER = '[data-import-opener]';

/**
 * Draws the dialog of the import, open from the start.
 *
 * @param props - The person, the models, and the two calls that tell the screen what happened.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function ImportFlow({ member, models, onRegistered, onClose }: ImportFlowProps): ReactNode {
  const api = useLocalApi();
  const [stage, setStage] = useState<Stage>({ kind: 'form' });
  const [busy, setBusy] = useState(false);

  // Sends the declaration. A failure comes back as words for the form, which stays open; a
  // success or a model registered already changes the stage.
  const submit = async (
    declaration: ModelImportDeclaration,
    context: ImportedContext,
  ): Promise<string | undefined> => {
    setBusy(true);
    const result = await api.call('/models/import_external_model', {
      ml_practitioner: member,
      declaration,
      warning_confirmed: false,
    });
    setBusy(false);
    const model: ImportedModel = {
      name: declaration.model_to_import.model_name,
      version: declaration.model_to_import.model_version,
      size: declaration.model_to_import.model_size,
    };
    if (result.outcome === CallOutcome.Done) {
      onRegistered();
      setStage({ kind: 'registered', model, context });
      return undefined;
    }
    if (
      result.outcome === CallOutcome.Refused &&
      result.refusal.status === 409 &&
      result.refusal.body.exception === 'ModelAlreadyRegistered'
    ) {
      setStage({ kind: 'already', model });
      return undefined;
    }
    return importFailureText(result);
  };

  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open && !busy) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil import-model__veil">
          <Dialog.Content
            className="dialog import-model"
            data-stage={stage.kind}
            // A click on the veil is no way to leave: it would discard the whole form.
            onInteractOutside={(event) => {
              event.preventDefault();
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              document.querySelector<HTMLElement>(OPENER)?.focus();
            }}
          >
            {stage.kind === 'form' ? (
              <ImportForm
                member={member}
                models={models}
                busy={busy}
                onSubmit={submit}
                onCancel={onClose}
              />
            ) : null}
            {stage.kind === 'registered' ? (
              <RegisteredModel
                member={member}
                model={stage.model}
                context={stage.context}
                onDone={onClose}
              />
            ) : null}
            {stage.kind === 'already' ? (
              <AlreadyRegistered member={member} model={stage.model} onDone={onClose} />
            ) : null}
            {stage.kind === 'already' ? null : (
              <Dialog.Close className="dialog__close" aria-label={IMPORT_TEXTS.close}>
                <Glyph name="close" />
              </Dialog.Close>
            )}
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
