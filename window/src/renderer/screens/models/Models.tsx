/**
 * The models screen of UC-27 and UC-28: the organisation's models, ready to select one (frames
 * 60:4739, 249:42604 and 136:13650, D-1117).
 *
 * The screen reads the core through the local API and keeps no model of its own. The import of a
 * model opens from two buttons and reads the list again once the core registers the model
 * (UC-28 main steps 1 and 2). Each row changes the mapping of its model or deletes it (UC-28 V4
 * and V1). The card of the current model and the removal of weights are tasks of their own, and
 * each starts from the model that this list selects.
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { DELETION_TEXTS } from './act-texts.ts';
import { failureText, type Loaded, useLoaded } from './calls.ts';
import { DeletionFlow } from './DeletionFlow.tsx';
import { ImportFlow } from './ImportFlow.tsx';
import { IMPORT_TEXTS } from './import-texts.ts';
import { MappingDialog } from './MappingDialog.tsx';
import { ModelList } from './ModelList.tsx';
import { type ModelId, modelId, type ModelRow } from './model-view.ts';
import { TEXTS } from './texts.ts';
import './models.css';

/** What the screen shows at its start, which the stories set. */
export interface ModelsProps {
  /** The person who uses PACHA, or none before she enters. */
  readonly member: PersonId | undefined;
  /** The identifier of the model that is selected at the start; none by default. */
  readonly selected?: ModelId | undefined;
  /** Whether the import of a model is open at the start; closed by default. */
  readonly importing?: boolean | undefined;
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * The core's one enforcement point refuses the list to a person who is neither an expert nor an
 * ML practitioner, and the screen words that refusal (D-190).
 *
 * @returns The screen.
 */
export function ModelsScreen(): ReactNode {
  const member = useCurrentPerson();
  return <Models member={member} />;
}

/**
 * Draws the models screen.
 *
 * @param props - The person, the model selected at the start and whether the import starts open.
 * @returns The screen.
 */
export function Models({
  member,
  selected: firstSelected,
  importing: firstImporting = false,
}: ModelsProps): ReactNode {
  const api = useLocalApi();
  const [selected, setSelected] = useState(firstSelected);
  // A retry and a registered import both read the list again.
  const [reads, setReads] = useState(0);
  const [importing, setImporting] = useState(firstImporting);
  const [mapping, setMapping] = useState<ModelRow>();
  // Each deletion keeps its own flow, so one that waits for the cloud store is never forgotten.
  const [deletions, setDeletions] = useState<readonly ModelRow[]>([]);
  const [deletionFailure, setDeletionFailure] = useState<string>();
  const closeDeletion = (model: ModelId): void => {
    setDeletions((open) => open.filter((row) => row.model !== model));
  };
  const models: Loaded<readonly ModelRow[]> = useLoaded(
    async () => {
      if (member === undefined) {
        return { kind: 'ready', value: [] };
      }
      const result = await api.call('/models/list_registered_models', { member });
      if (result.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(result) };
      }
      return { kind: 'ready', value: result.answer };
    },
    `${member ?? ''}/${String(reads)}`,
  );

  let body: ReactNode;
  if (member === undefined) {
    body = (
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {TEXTS.noMember}
      </Banner>
    );
  } else if (models.kind === 'loading') {
    body = <p className="models__loading">{TEXTS.loading}</p>;
  } else if (models.kind === 'failed') {
    body = (
      <div className="models__failure">
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {models.message}
        </Banner>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="arrows-clockwise" />}
          onClick={() => {
            setReads(reads + 1);
          }}
        >
          {TEXTS.retry}
        </Button>
      </div>
    );
  } else if (models.value.length === 0) {
    body = (
      <NoModels
        onImport={() => {
          setImporting(true);
        }}
      />
    );
  } else {
    body = (
      <ModelList
        models={models.value}
        selected={selected}
        onSelect={setSelected}
        onChangeMapping={setMapping}
        onDelete={(model) => {
          setDeletionFailure(undefined);
          // A model whose deletion still waits keeps its one flow.
          setDeletions((open) =>
            open.some((row) => row.model === model.model) ? open : [...open, model],
          );
        }}
      />
    );
  }
  const description = descriptionOf(member, models);
  // Frame 60:4739 draws the button in the header, and frame 136:13650 draws another in the empty
  // card instead, so the header offers the import only while models exist.
  const showsImport = member !== undefined && models.kind === 'ready' && models.value.length > 0;
  return (
    <div className="models">
      <PageHeader
        title={TEXTS.screenTitle}
        {...(description === undefined ? {} : { description })}
        {...(showsImport
          ? {
              actions: (
                <Button
                  variant={ButtonVariant.Primary}
                  icon={<Glyph name="plus" />}
                  data-import-opener=""
                  onClick={() => {
                    setImporting(true);
                  }}
                >
                  {IMPORT_TEXTS.openHeader}
                </Button>
              ),
            }
          : {})}
      />
      {member === undefined
        ? null
        : deletions.map((model) => (
            <DeletionFlow
              key={model.model}
              member={member}
              model={model}
              models={models.kind === 'ready' ? models.value : []}
              onListStale={() => {
                setReads((count) => count + 1);
              }}
              onFailed={(reason) => {
                setDeletionFailure(DELETION_TEXTS.failed(reason));
                closeDeletion(modelId(model.model));
              }}
              onClose={() => {
                closeDeletion(modelId(model.model));
              }}
            />
          ))}
      {deletionFailure === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {deletionFailure}
        </Banner>
      )}
      {body}
      {mapping === undefined || member === undefined ? null : (
        <MappingDialog
          member={member}
          model={mapping}
          onClose={() => {
            setMapping(undefined);
          }}
        />
      )}
      {importing && member !== undefined ? (
        <ImportFlow
          member={member}
          models={models.kind === 'ready' ? models.value : []}
          onRegistered={() => {
            setReads(reads + 1);
          }}
          onClose={() => {
            setImporting(false);
          }}
        />
      ) : null}
    </div>
  );
}

// The line under the title: frame 60:4739 writes one while models exist and frame 136:13650
// another while none exists. Nothing shows before the read ends or while nobody has entered.
function descriptionOf(
  member: PersonId | undefined,
  models: Loaded<readonly ModelRow[]>,
): string | undefined {
  if (member === undefined || models.kind !== 'ready') {
    return undefined;
  }
  return models.value.length === 0 ? TEXTS.emptyDescription : TEXTS.screenDescription;
}

/**
 * Draws the card of frame 136:13650, which the organisation sees before it has any model.
 *
 * The frame's button «Importar un modelo» opens the import. Its two chips, «Qué modelo usar» and
 * «Requisitos de la computadora», have no act behind them yet, so the card leaves them out.
 */
function NoModels({ onImport }: { readonly onImport: () => void }): ReactNode {
  return (
    <section className="models__empty" aria-label={TEXTS.emptyTitle}>
      <EmptyState
        illustration={
          <span className="models__tiles">
            <span className="models__tile models__tile--violet">
              <Glyph name="cpu" />
            </span>
            <span className="models__tile models__tile--info">
              <Glyph name="bounding-box" />
            </span>
            <span className="models__tile models__tile--success">
              <Glyph name="paw" />
            </span>
          </span>
        }
        title={TEXTS.emptyTitle}
        headingLevel={2}
        action={
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="download" />}
            data-import-opener=""
            onClick={onImport}
          >
            {IMPORT_TEXTS.openEmpty}
          </Button>
        }
      >
        {TEXTS.emptyText}
      </EmptyState>
    </section>
  );
}
