/**
 * The form of Figma frame 61:6711, «Importar un modelo»: the source, the model, its provenance and
 * licence, the mapping of its categories and what it learned from the organisation's photos
 * (UC-28 main step 1, V2 and V3).
 *
 * The form holds what she types and chooses, reads the core for what she may choose from, and
 * sends one declaration. The core judges it: the refusals and warnings of UC-28 E1 and E3 to E7
 * belong to the task WS35-CHECKS (D-1117).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type SyntheticEvent, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import type { Loaded } from '../../api/loaded.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { CategoryLines } from './CategoryLines.tsx';
import {
  type CategoryMapping,
  currentValues,
  declarationOf,
  detectorsOf,
  EMPTY_DRAFT,
  type ImportDraft,
  ImportSource,
  mappingLines,
  type MappingLine,
  missingItems,
  modelLabel,
  modelToImport,
  modelToRead,
  proposalsKey,
  provenanceOf,
  publicKey,
  valueLabel,
  type ImportedContext,
  type ModelImportDeclaration,
} from './import-model.ts';
import {
  readDatasetVersions,
  readJobValues,
  readProposals,
  readPublicModels,
  listOf,
  readTargetFields,
  useRead,
} from './import-reads.ts';
import { IMPORT_TEXTS, missingText, RANK_LABELS } from './import-texts.ts';
import { LearnedFrom } from './LearnedFrom.tsx';
import { modelId, type ModelRow } from './model-view.ts';
import { ReadFailure } from './ReadFailure.tsx';

/** What the form needs. */
export interface ImportFormProps {
  /** The ML practitioner who imports. */
  readonly member: PersonId;
  /** The organisation's models, from which a classifier picks its detector. */
  readonly models: readonly ModelRow[];
  /** Whether the import runs; the form then ignores a second send and cannot be cancelled. */
  readonly busy: boolean;
  /**
   * Sends the declaration and gives the words of a failure, or none when the dialog moved on.
   */
  readonly onSubmit: (
    declaration: ModelImportDeclaration,
    context: ImportedContext,
  ) => Promise<string | undefined>;
  /** Closes the dialog without importing. */
  readonly onCancel: () => void;
}

const NO_PROPOSALS: Loaded<readonly CategoryMapping[]> = { kind: 'ready', value: [] };

/**
 * Draws the form and its two actions.
 *
 * @param props - The person, the models, the busy state and the two acts of the dialog.
 * @returns The form, with the head of the dialog above it.
 */
export function ImportForm({
  member,
  models,
  busy,
  onSubmit,
  onCancel,
}: ImportFormProps): ReactNode {
  const api = useLocalApi();
  const [draft, setDraft] = useState<ImportDraft>(EMPTY_DRAFT);
  const [submitted, setSubmitted] = useState(false);
  const [failure, setFailure] = useState<string>();
  const [rereads, setRereads] = useState(0);
  const change = (patch: Partial<ImportDraft>): void => {
    setDraft((before) => ({ ...before, ...patch }));
  };
  const retry = (): void => {
    setRereads(rereads + 1);
  };

  const base = `${member}/${String(rereads)}`;
  const targets = useRead(base, () => readTargetFields(api, member));
  const publicModels = useRead(base, () => readPublicModels(api, member));
  // The organisation may offer one field only, and then the form takes it, since a choice of one
  // asks nothing of her.
  const offered = listOf(targets);
  const job = draft.job ?? (offered.length === 1 ? offered[0]?.field : undefined);
  const values = useRead(job === undefined ? undefined : `${base}/${job}`, () =>
    readJobValues(api, member, job ?? ''),
  );
  const toRead = modelToRead(draft);
  const proposalKey = proposalsKey(draft, job);
  const proposals = useRead(proposalKey === undefined ? undefined : `${base}/${proposalKey}`, () =>
    toRead === undefined || job === undefined
      ? Promise.resolve(NO_PROPOSALS)
      : readProposals(api, member, toRead, job),
  );
  const learned = draft.training === 'LearnedFromOrganisationPhotos';
  const versions = useRead(learned ? base : undefined, () => readDatasetVersions(api, member));

  const jobValues = listOf(values);
  const versionList = listOf(versions);
  const lines: readonly MappingLine[] = mappingLines(listOf(proposals), draft.choices, jobValues);
  const missing = missingItems(draft, job, lines, versionList);
  const detectors = detectorsOf(models);
  const isPublic = draft.source === ImportSource.Public;
  const chosen = modelToImport(draft);

  // A busy button ignores its click, and the click is what an Enter key in a field sends, so no
  // second send leaves while the first one runs.
  const handleSubmit = (event: SyntheticEvent<HTMLFormElement, SubmitEvent>): void => {
    event.preventDefault();
    const declaration = declarationOf(draft, job, lines, versionList);
    setFailure(undefined);
    if (declaration === undefined) {
      setSubmitted(true);
      return;
    }
    setSubmitted(false);
    void onSubmit(declaration, {
      kind: draft.kind,
      valueNames: new Map(jobValues.map((value) => [value.value, valueLabel(value, RANK_LABELS)])),
      versionNames: new Map(versionList.map((version) => [version.version, version.name])),
    }).then(setFailure);
  };

  return (
    <form className="import-model__form" onSubmit={handleSubmit} noValidate>
      <div className="dialog__head">
        <span className="dialog__icon" aria-hidden="true">
          <Glyph name="plus" />
        </span>
        <div className="dialog__texts">
          <Dialog.Title className="dialog__title">{IMPORT_TEXTS.title}</Dialog.Title>
          <Dialog.Description className="dialog__description">
            {IMPORT_TEXTS.subtitle}
          </Dialog.Description>
        </div>
      </div>
      <div className="import-model__body">
        <SegmentedControl
          label={IMPORT_TEXTS.sourceLabel}
          options={[
            { value: ImportSource.Public, label: IMPORT_TEXTS.sourcePublic },
            { value: ImportSource.File, label: IMPORT_TEXTS.sourceFile },
          ]}
          value={draft.source}
          onValueChange={(source) => {
            change({ source, choices: {} });
          }}
        />
        {isPublic ? (
          <>
            {publicModels.kind === 'failed' ? (
              <ReadFailure message={publicModels.message} onRetry={retry} />
            ) : null}
            {publicModels.kind === 'ready' && publicModels.value.length === 0 ? (
              <p className="import-model__note">{IMPORT_TEXTS.publicNone}</p>
            ) : null}
            {publicModels.kind === 'loading' ? (
              <p className="import-model__note">{IMPORT_TEXTS.publicLoading}</p>
            ) : null}
            {publicModels.kind === 'ready' && publicModels.value.length > 0 ? (
              <SelectField
                label={IMPORT_TEXTS.publicSource}
                placeholder={IMPORT_TEXTS.publicPlaceholder}
                options={publicModels.value.map((row) => ({
                  value: publicKey(row),
                  label: `${row.public_source ?? ''} · ${modelLabel(
                    row.model_name,
                    row.model_version,
                    row.model_size,
                  )}`,
                }))}
                value={draft.publicChoice === undefined ? undefined : publicKey(draft.publicChoice)}
                onValueChange={(key) => {
                  const row = publicModels.value.find((candidate) => publicKey(candidate) === key);
                  change({ publicChoice: row, choices: {} });
                }}
              />
            ) : null}
            <p className="import-model__note">{IMPORT_TEXTS.publicNote}</p>
          </>
        ) : (
          <>
            <TextField
              label={IMPORT_TEXTS.file}
              icon={<Glyph name="folder-open" />}
              placeholder={IMPORT_TEXTS.filePlaceholder}
              value={draft.file}
              autoComplete="off"
              spellCheck={false}
              onChange={(event) => {
                const file = event.currentTarget.value;
                // The categories belong to the path that the core read, so an edited path drops
                // them until she reads it again.
                change({
                  file,
                  fileRead: file.trim() === draft.fileRead ? draft.fileRead : undefined,
                  choices: file.trim() === draft.fileRead ? draft.choices : {},
                });
              }}
              onKeyDown={(event) => {
                // Enter in this field reads the file; it must not send the whole form.
                if (event.key === 'Enter') {
                  event.preventDefault();
                  change({ fileRead: draft.file.trim() === '' ? undefined : draft.file.trim() });
                }
              }}
            />
            <p className="import-model__note">{IMPORT_TEXTS.fileNote}</p>
            <div>
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="arrows-clockwise" />}
                disabled={draft.file.trim() === ''}
                onClick={() => {
                  change({ fileRead: draft.file.trim() });
                }}
              >
                {IMPORT_TEXTS.readFile}
              </Button>
            </div>
          </>
        )}
        <div className="import-model__name-row">
          <TextField
            label={IMPORT_TEXTS.name}
            placeholder={IMPORT_TEXTS.namePlaceholder}
            value={isPublic ? (chosen?.model_name ?? '') : draft.name}
            readOnly={isPublic}
            autoComplete="off"
            onChange={(event) => {
              change({ name: event.currentTarget.value });
            }}
          />
          <TextField
            label={IMPORT_TEXTS.version}
            placeholder={IMPORT_TEXTS.versionPlaceholder}
            value={isPublic ? (chosen?.model_version ?? '') : draft.version}
            readOnly={isPublic}
            autoComplete="off"
            onChange={(event) => {
              change({ version: event.currentTarget.value });
            }}
          />
          <TextField
            label={IMPORT_TEXTS.size}
            placeholder={IMPORT_TEXTS.sizePlaceholder}
            value={isPublic ? (chosen?.model_size ?? '') : draft.size}
            readOnly={isPublic}
            autoComplete="off"
            onChange={(event) => {
              change({ size: event.currentTarget.value });
            }}
          />
        </div>
        <div className="import-model__group">
          <h3 className="import-model__group-title">{IMPORT_TEXTS.kind}</h3>
          <SegmentedControl
            label={IMPORT_TEXTS.kind}
            options={[
              { value: 'Detector', label: IMPORT_TEXTS.kindDetector },
              { value: 'Classifier', label: IMPORT_TEXTS.kindClassifier },
            ]}
            value={draft.kind}
            onValueChange={(kind) => {
              change({ kind, detector: undefined });
            }}
          />
        </div>
        {draft.kind === 'Classifier' ? (
          <>
            <p className="import-model__note">{IMPORT_TEXTS.classifierNote}</p>
            {detectors.length === 0 ? (
              <p className="import-model__note">{IMPORT_TEXTS.noDetector}</p>
            ) : (
              <SelectField
                label={IMPORT_TEXTS.detector}
                placeholder={IMPORT_TEXTS.detectorPlaceholder}
                options={detectors.map((row) => ({
                  value: row.model,
                  label: modelLabel(row.model_name, row.model_version, row.model_size),
                }))}
                value={draft.detector}
                onValueChange={(detector) => {
                  change({ detector: modelId(detector) });
                }}
              />
            )}
          </>
        ) : null}
        {targets.kind === 'failed' ? (
          <ReadFailure message={targets.message} onRetry={retry} />
        ) : null}
        {targets.kind === 'loading' ? (
          <p className="import-model__note">{IMPORT_TEXTS.jobsLoading}</p>
        ) : null}
        {targets.kind === 'ready' && targets.value.length === 0 ? (
          <p className="import-model__note">{IMPORT_TEXTS.noJobs}</p>
        ) : null}
        {targets.kind === 'ready' && targets.value.length > 0 ? (
          <SelectField
            label={IMPORT_TEXTS.job}
            placeholder={IMPORT_TEXTS.jobPlaceholder}
            options={targets.value.map((field) => ({ value: field.field, label: field.name }))}
            value={job}
            onValueChange={(next) => {
              change({ job: next, choices: {} });
            }}
          />
        ) : null}
        <TextField
          label={IMPORT_TEXTS.provenance}
          placeholder={IMPORT_TEXTS.provenancePlaceholder}
          value={provenanceOf(draft)}
          autoComplete="off"
          onChange={(event) => {
            change({ provenance: event.currentTarget.value });
          }}
        />
        <TextField
          label={IMPORT_TEXTS.licence}
          placeholder={IMPORT_TEXTS.licencePlaceholder}
          value={draft.licence}
          autoComplete="off"
          onChange={(event) => {
            change({ licence: event.currentTarget.value });
          }}
        />
        <CategoryLines
          source={draft.source}
          hasModel={toRead !== undefined}
          job={job}
          values={currentValues(jobValues)}
          valuesRead={values}
          proposalsRead={proposals}
          lines={lines}
          onChoose={(category, value) => {
            change({ choices: { ...draft.choices, [category]: value } });
          }}
          onRetry={retry}
        />
        <LearnedFrom draft={draft} versions={versions} onChange={change} onRetry={retry} />
        {submitted && missing.length > 0 ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
            {missingText(missing)}
          </Banner>
        ) : null}
        {failure === undefined ? null : (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
            {failure}
          </Banner>
        )}
      </div>
      <ActionBar placement={ActionBarPlacement.Screen}>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="close" />}
          disabled={busy}
          onClick={onCancel}
        >
          {IMPORT_TEXTS.cancel}
        </Button>
        <Button
          type="submit"
          variant={ButtonVariant.Primary}
          icon={<Glyph name="check-circle" />}
          busy={busy}
        >
          {IMPORT_TEXTS.submit}
        </Button>
      </ActionBar>
    </form>
  );
}
