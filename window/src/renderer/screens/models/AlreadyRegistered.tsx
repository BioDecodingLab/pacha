/**
 * The notice of Figma frame 237:60482: the model, version and size are registered already, so the
 * import fails and nothing changes (UC-28 E2).
 *
 * The notice names the model, the day it was registered and its state, which `get_model_summary`
 * gives. Another size of the same model is no duplicate, and the notice says so (D-818). The frame
 * draws the notice as the prototype's case card, so it has no close cross: the button and the
 * Escape key close it (D-1117).
 */

import type { ReactNode } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { type ImportedModel, modelLabel } from './import-model.ts';
import { readModelSummary, useRead } from './import-reads.ts';
import { CaseNotice } from './ImportNotices.tsx';
import { ALREADY_TEXTS, alreadyText, REGISTERED_TEXTS } from './import-texts.ts';
import { STATE_LABELS } from './texts.ts';

/** What the notice needs. */
export interface AlreadyRegisteredProps {
  /** The ML practitioner. */
  readonly member: PersonId;
  /** The model that she tried to import. */
  readonly model: ImportedModel;
  /** Closes the dialog. */
  readonly onDone: () => void;
}

/**
 * Draws the head, the sentence and the button that closes.
 *
 * @param props - The person, the model and the act that closes.
 * @returns The content of the dialog.
 */
export function AlreadyRegistered({ member, model, onDone }: AlreadyRegisteredProps): ReactNode {
  const api = useLocalApi();
  const summary = useRead(`${member}/${model.name}/${model.version}/${model.size}`, () =>
    readModelSummary(api, member, model),
  );
  const label = modelLabel(model.name, model.version, model.size);
  // The sentence waits for the read, so it never changes under her eyes; a read that fails
  // leaves out the day and the state, which the core did not give.
  const since =
    summary.kind === 'ready'
      ? { day: summary.value.registered_on, state: STATE_LABELS[summary.value.state] }
      : undefined;
  return (
    <CaseNotice
      title={ALREADY_TEXTS.title}
      text={
        summary.kind === 'loading' || summary.kind === 'idle'
          ? REGISTERED_TEXTS.loading
          : alreadyText(label, since)
      }
      action={ALREADY_TEXTS.understood}
      actionGlyph="check"
      onAction={onDone}
    />
  );
}
