/**
 * The import of an external model as one dialog that changes its content: the form of frame
 * 61:6711, then the registered model of frame 885:114890 (UC-28 main step 2), or a notice: the
 * model is registered already (E2), it is not runnable or a category is unmapped (E1), a category
 * names a value that the organisation lacks (E5), the weights do not fit (E6) or the download
 * failed (E7).
 *
 * One dialog serves all of them, so the focus stays inside it, and the draft lives here, so a
 * notice that returns her to step 1 keeps what she typed (D-1106). A click outside never
 * discards it, and the dialog never closes while a call runs: the answer of the core must reach
 * her. Closing it at a warning registers nothing and keeps no weights, because nothing was sent
 * yet (UC-28 E11).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Glyph } from '../../components/icons.tsx';
import { AlreadyRegistered } from './AlreadyRegistered.tsx';
import { exceptionOf, type ImportFailure, importFailureText } from './calls.ts';
import { ImportForm, type Unmatched } from './ImportForm.tsx';
import {
  confirmedImport,
  type DownloadOutcome,
  EMPTY_DRAFT,
  type ImportDraft,
  type ImportedContext,
  type ImportedModel,
  ImportRefusal,
  type ImportWarnings,
  type InvalidCause,
  type ModelImportDeclaration,
  modelLabel,
  modelToImport,
  refusalOf,
  type ValidationFailure,
  warningsKey,
  type WeightsRoom,
} from './import-model.ts';
import {
  readDownloadOutcome,
  readValidationFailures,
  readWarnings,
  readWeightsRoom,
} from './import-reads.ts';
import { IMPORT_FAILURES, IMPORT_TEXTS } from './import-texts.ts';
import { DownloadStopped, InvalidModel, NoRoom, UnmatchedCategories } from './ImportNotices.tsx';
import type { ModelRow } from './model-view.ts';
import { RegisteredModel } from './RegisteredModel.tsx';
import '../../components/dialog.css';
import './import-model.css';

type Stage =
  | { readonly kind: 'form'; readonly returned: boolean }
  | {
      readonly kind: 'registered';
      readonly model: ImportedModel;
      readonly context: ImportedContext;
    }
  | { readonly kind: 'already'; readonly model: ImportedModel }
  | {
      readonly kind: 'invalid';
      readonly cause: InvalidCause;
      readonly failures: readonly ValidationFailure[] | undefined;
      readonly name: string;
    }
  | { readonly kind: 'unmatched'; readonly unmatched: Unmatched }
  | {
      readonly kind: 'no-room';
      readonly label: string;
      readonly room: WeightsRoom | undefined;
    }
  | {
      readonly kind: 'download';
      // The model's name and version, as the title writes them.
      readonly label: string;
      readonly outcome: DownloadOutcome | undefined;
      readonly declaration: ModelImportDeclaration;
      readonly context: ImportedContext;
    };

// The warnings that she has seen, with the licence and the model that they speak of.
interface Asked {
  readonly key: string;
  readonly warnings: ImportWarnings;
}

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

// The stages that draw the prototype's case card, which has its own measures and no close cross
// (frames 237:60482, 237:60348, 237:60616 and 237:60750).
const CASE_CARDS: ReadonlySet<Stage['kind']> = new Set([
  'already',
  'invalid',
  'unmatched',
  'no-room',
]);

// The name of the file or of the model, as the notice of UC-28 E1 writes it.
function importedName(declaration: ModelImportDeclaration): string {
  const { weights_file, model_name, model_version, model_size } = declaration.model_to_import;
  return weights_file === null
    ? modelLabel(model_name, model_version, model_size)
    : (weights_file.split(/[\\/]/u).pop() ?? weights_file);
}

/**
 * Draws the dialog of the import, open from the start.
 *
 * @param props - The person, the models, and the two calls that tell the screen what happened.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function ImportFlow({ member, models, onRegistered, onClose }: ImportFlowProps): ReactNode {
  const api = useLocalApi();
  const [stage, setStage] = useState<Stage>({ kind: 'form', returned: false });
  const [draft, setDraft] = useState<ImportDraft>(EMPTY_DRAFT);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();
  const [asked, setAsked] = useState<Asked>();

  const keyOf = (of: ImportDraft): string => warningsKey(of.licence.trim(), modelToImport(of));
  // The read of the warnings takes a moment, and she may type meanwhile, so a warning shows only
  // beside the licence and the model that it speaks of.
  const warnings = asked?.key === keyOf(draft) ? asked.warnings : undefined;

  // A change of the licence or of the model withdraws the warnings for good, so typing the old
  // text again neither brings them back nor takes the focus from the field.
  const change = (patch: Partial<ImportDraft>): void => {
    const next = { ...draft, ...patch };
    setDraft(next);
    if (asked !== undefined && asked.key !== keyOf(next)) {
      setAsked(undefined);
    }
  };

  const back = (): void => {
    setStage({ kind: 'form', returned: true });
  };

  const showFailure = (message: string): void => {
    setFailure(message);
    setStage((before) => (before.kind === 'form' ? before : { kind: 'form', returned: true }));
  };

  // Shows why the core refused: a dialog of its own for E1, E2, E6 and E7, and words in the form
  // for the rest.
  const refuse = async (
    result: ImportFailure,
    declaration: ModelImportDeclaration,
    context: ImportedContext,
  ): Promise<void> => {
    const to = declaration.model_to_import;
    const label = modelLabel(to.model_name, to.model_version, to.model_size);
    const refused =
      result.outcome === CallOutcome.Refused
        ? refusalOf(result.refusal.status, exceptionOf(result.refusal.body))
        : undefined;
    switch (refused) {
      case ImportRefusal.Registered:
        setStage({
          kind: 'already',
          model: { name: to.model_name, version: to.model_version, size: to.model_size },
        });
        return;
      case ImportRefusal.NotRunnable:
      case ImportRefusal.Unmapped: {
        const read = await readValidationFailures(api, member, declaration);
        setStage({
          kind: 'invalid',
          // The refusal itself says why, should the list of failures be missing (UC-28 E1.1).
          cause: refused,
          failures: read.kind === 'ready' ? read.value : undefined,
          name: importedName(declaration),
        });
        return;
      }
      case ImportRefusal.NoRoom:
        setStage({ kind: 'no-room', label, room: await readWeightsRoom(api, member, to) });
        return;
      case ImportRefusal.Download:
        setStage({
          kind: 'download',
          // Frame 881:114704 names the model without its size, as the registered model does.
          label: `${to.model_name} ${to.model_version}`,
          outcome: await readDownloadOutcome(api, member, to),
          declaration,
          context,
        });
        return;
      case undefined:
        showFailure(importFailureText(result));
    }
  };

  // Sends the declaration once she has confirmed every warning of its licence and its model. The
  // core asks for no confirmation itself, so the dialog asks before the call (UC-28 E3 and E4, P4
  // and P5 of import_external_model).
  const send = async (
    declaration: ModelImportDeclaration,
    context: ImportedContext,
  ): Promise<void> => {
    const key = warningsKey(declaration.licence, declaration.model_to_import);
    const confirmed = asked?.key === key ? asked.warnings : undefined;
    if (confirmed === undefined) {
      const read = await readWarnings(api, member, declaration);
      if (read.kind === 'failed') {
        showFailure(read.message);
        return;
      }
      if (read.value !== undefined) {
        setAsked({ key, warnings: read.value });
        setStage((before) => (before.kind === 'form' ? before : { kind: 'form', returned: false }));
        return;
      }
    }
    const result = await api.call('/models/import_external_model', {
      ml_practitioner: member,
      ...confirmedImport(declaration, confirmed),
    });
    if (result.outcome !== CallOutcome.Done) {
      await refuse(result, declaration, context);
      return;
    }
    const to = declaration.model_to_import;
    onRegistered();
    setStage({
      kind: 'registered',
      model: { name: to.model_name, version: to.model_version, size: to.model_size },
      context,
    });
  };

  // Keeps the dialog open and its buttons still while a call runs.
  const whileBusy = (work: Promise<void>): void => {
    setBusy(true);
    void work.finally(() => {
      setBusy(false);
    });
  };

  // A model that gives no category is checked by the core, which says why (UC-28 E1.1). A model
  // that the core finds fit still cannot go, since it has nothing to map. A check that fails has
  // judged nothing, so the form says why it failed.
  const checkNoCategory = async (declaration: ModelImportDeclaration): Promise<void> => {
    const read = await readValidationFailures(api, member, declaration);
    if (read.kind === 'failed') {
      showFailure(read.message);
      return;
    }
    if (read.value.length === 0) {
      showFailure(IMPORT_FAILURES.noCategories);
      return;
    }
    setStage({
      kind: 'invalid',
      cause: ImportRefusal.NotRunnable,
      failures: read.value,
      name: importedName(declaration),
    });
  };

  const caseCard = CASE_CARDS.has(stage.kind);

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
            data-card={caseCard ? 'case' : undefined}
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
                draft={draft}
                onChange={change}
                busy={busy}
                warnings={warnings}
                failure={failure}
                returned={stage.returned}
                onSend={() => {
                  setFailure(undefined);
                }}
                onSubmit={(declaration, context) => {
                  whileBusy(send(declaration, context));
                }}
                onUnmatched={(unmatched) => {
                  setStage({ kind: 'unmatched', unmatched });
                }}
                onNoCategory={(declaration) => {
                  whileBusy(checkNoCategory(declaration));
                }}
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
            {stage.kind === 'invalid' ? (
              <InvalidModel
                cause={stage.cause}
                failures={stage.failures}
                name={stage.name}
                onBack={back}
              />
            ) : null}
            {stage.kind === 'unmatched' ? (
              <UnmatchedCategories {...stage.unmatched} onBack={back} />
            ) : null}
            {stage.kind === 'no-room' ? (
              <NoRoom label={stage.label} room={stage.room} onDone={onClose} />
            ) : null}
            {stage.kind === 'download' ? (
              <DownloadStopped
                label={stage.label}
                outcome={stage.outcome}
                busy={busy}
                onAgain={() => {
                  setFailure(undefined);
                  whileBusy(send(stage.declaration, stage.context));
                }}
                onCancel={onClose}
              />
            ) : null}
            {caseCard ? null : (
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
