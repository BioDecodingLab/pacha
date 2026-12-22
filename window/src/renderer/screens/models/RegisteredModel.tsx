/**
 * The registered model of Figma frame 885:114890: what UC-28 step 2 lists once the core accepted
 * the import, read back from the core with `get_model_summary`.
 *
 * The dialog says what the core keeps, never what she typed, so a record that differs from her
 * form shows. The frame's «280 MB de pesos» stays out: no query gives the size of the weights.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type ImportedContext, type ImportedModel, modelLabel } from './import-model.ts';
import { readModelSummary, useRead } from './import-reads.ts';
import {
  categoriesText,
  licenceText,
  photosText,
  REGISTERED_TEXTS,
  thresholdText,
  trainingText,
} from './import-texts.ts';
import { STATE_LABELS } from './texts.ts';
import { ReadFailure } from './ReadFailure.tsx';

/** What the registered model needs. */
export interface RegisteredModelProps {
  /** The ML practitioner. */
  readonly member: PersonId;
  /** The model that the core registered. */
  readonly model: ImportedModel;
  /** The names that the form knew: values, dataset versions and the kind of model. */
  readonly context: ImportedContext;
  /** Closes the dialog. */
  readonly onDone: () => void;
}

/**
 * Draws the head, the rows that the core keeps and the button that closes.
 *
 * @param props - The person, the model, what the form knew and the act that closes.
 * @returns The content of the dialog.
 */
export function RegisteredModel({
  member,
  model,
  context,
  onDone,
}: RegisteredModelProps): ReactNode {
  const api = useLocalApi();
  const [rereads, setRereads] = useState(0);
  const summary = useRead(
    `${member}/${model.name}/${model.version}/${model.size}/${String(rereads)}`,
    () => readModelSummary(api, member, model),
  );
  const title = REGISTERED_TEXTS.title(`${model.name} ${model.version}`);
  return (
    <div className="import-model__form">
      <div className="dialog__head">
        <span className="dialog__icon" aria-hidden="true">
          <Glyph name="check-circle" />
        </span>
        <div className="dialog__texts">
          <Dialog.Title className="dialog__title">{title}</Dialog.Title>
          <Dialog.Description className="dialog__description">
            {summary.kind === 'failed' ? REGISTERED_TEXTS.failed : REGISTERED_TEXTS.subtitle}
          </Dialog.Description>
        </div>
      </div>
      {summary.kind === 'ready' ? (
        <dl className="import-model__facts">
          <Fact name={REGISTERED_TEXTS.state}>{STATE_LABELS[summary.value.state]}</Fact>
          <Fact name={REGISTERED_TEXTS.identifier}>
            {modelLabel(
              summary.value.model_name,
              summary.value.model_version,
              summary.value.model_size,
            )}
          </Fact>
          <Fact name={REGISTERED_TEXTS.size}>{summary.value.model_size}</Fact>
          <Fact name={REGISTERED_TEXTS.categories}>
            {categoriesText(summary.value.mapping, context.valueNames)}
          </Fact>
          <Fact name={REGISTERED_TEXTS.provenance}>{summary.value.provenance}</Fact>
          <Fact name={REGISTERED_TEXTS.licence}>
            {licenceText(summary.value.licence, summary.value.local_use_only)}
          </Fact>
          <Fact name={REGISTERED_TEXTS.photos}>
            {photosText(
              summary.value.declared_training,
              context.versionNames.get(summary.value.declared_training.dataset_version ?? ''),
            )}
          </Fact>
          <Fact name={REGISTERED_TEXTS.training}>
            {trainingText(summary.value.training_can_start, context.kind)}
          </Fact>
          {context.kind === 'Detector' ? (
            <Fact name={REGISTERED_TEXTS.threshold}>
              {thresholdText(summary.value.detection_threshold)}
            </Fact>
          ) : null}
        </dl>
      ) : null}
      {summary.kind === 'loading' ? (
        <p className="import-model__note">{REGISTERED_TEXTS.loading}</p>
      ) : null}
      {summary.kind === 'failed' ? (
        <ReadFailure
          message={summary.message}
          onRetry={() => {
            setRereads(rereads + 1);
          }}
        />
      ) : null}
      <ActionBar placement={ActionBarPlacement.Screen}>
        <Button variant={ButtonVariant.Primary} icon={<Glyph name="check" />} onClick={onDone}>
          {REGISTERED_TEXTS.understood}
        </Button>
      </ActionBar>
    </div>
  );
}

// One row of the dialog: the name of the fact and its value.
function Fact({
  name,
  children,
}: {
  readonly name: string;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <div className="import-model__fact">
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}
