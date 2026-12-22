/**
 * The form of Figma frame 61:6711, «Importar un modelo»: the source, the model, its provenance and
 * licence, the mapping of its categories and what it learned from the organisation's photos
 * (UC-28 main step 1, V2 and V3).
 *
 * The form reads the core for what she may choose from, and hands a complete declaration to the
 * dialog, which keeps what she typed and chose. It shows the warnings of the licence and the
 * hardware above its buttons, and the button then names what she confirms (UC-28 E3 and E4). It
 * hands to the dialog, for a notice, the categories that the organisation has no value for and a
 * model that gives no category (UC-28 E5 and E1).
 */

import { Dialog } from 'radix-ui';
import {
  type MouseEvent,
  type ReactNode,
  type SyntheticEvent,
  useEffect,
  useRef,
  useState,
} from 'react';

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
  categoriesLeftUnmapped,
  currentValues,
  declarationOf,
  detectorsOf,
  draftDeclaration,
  type ImportDraft,
  type ImportWarnings,
  ImportSource,
  mappingLines,
  type MappingLine,
  Missing,
  missingItems,
  type ModelCategories,
  modelLabel,
  modelToImport,
  modelToRead,
  NO_CATEGORIES,
  proposalsKey,
  provenanceOf,
  publicKey,
  valueLabel,
  type ImportedContext,
  type ModelImportDeclaration,
} from './import-model.ts';
import {
  readCategories,
  readDatasetVersions,
  readJobValues,
  readPublicModels,
  listOf,
  readTargetFields,
  useRead,
} from './import-reads.ts';
import { IMPORT_TEXTS, missingText, RANK_LABELS, restrictionText } from './import-texts.ts';
import { ImportWarningsBlock } from './ImportWarnings.tsx';
import { LearnedFrom } from './LearnedFrom.tsx';
import { modelId, type ModelRow } from './model-view.ts';
import { ReadFailure } from './ReadFailure.tsx';

/** The categories that keep the dialog from sending, with what the notice of UC-28 E5 names. */
export interface Unmatched {
  /** The categories that the organisation has no value for and that she has not mapped. */
  readonly categories: readonly string[];
  /** The name of the field that the model fills. */
  readonly field: string;
  /** Whether the field's values are species. */
  readonly species: boolean;
}

/** What the form needs. */
export interface ImportFormProps {
  /** The ML practitioner who imports. */
  readonly member: PersonId;
  /** The organisation's models, from which a classifier picks its detector. */
  readonly models: readonly ModelRow[];
  /** What she has typed and chosen. */
  readonly draft: ImportDraft;
  /** Changes a part of the draft. */
  readonly onChange: (patch: Partial<ImportDraft>) => void;
  /** Whether a call runs; the form then ignores a second send and cannot be cancelled. */
  readonly busy: boolean;
  /** The warnings that she has seen and not confirmed yet, or none. */
  readonly warnings: ImportWarnings | undefined;
  /** The words of the failure of the last send, or none. */
  readonly failure: string | undefined;
  /** Whether a notice brought her back, which moves the focus to the start of the form. */
  readonly returned: boolean;
  /** Called on every send, so the words of the last failure go. */
  readonly onSend: () => void;
  /** Sends a complete declaration. */
  readonly onSubmit: (declaration: ModelImportDeclaration, context: ImportedContext) => void;
  /** Called when categories that the organisation lacks keep the dialog from sending. */
  readonly onUnmatched: (unmatched: Unmatched) => void;
  /** Called when the model gives no category, with the declaration to check. */
  readonly onNoCategory: (declaration: ModelImportDeclaration) => void;
  /** Closes the dialog without importing. */
  readonly onCancel: () => void;
}

const NO_CATEGORIES_READ: Loaded<ModelCategories> = { kind: 'ready', value: NO_CATEGORIES };

/**
 * Draws the form and its two actions.
 *
 * @param props - The person, the models, what she typed, the state of the send and the acts.
 * @returns The form, with the head of the dialog above it.
 */
export function ImportForm({
  member,
  models,
  draft,
  onChange: change,
  busy,
  warnings,
  failure,
  returned,
  onSend,
  onSubmit,
  onUnmatched,
  onNoCategory,
  onCancel,
}: ImportFormProps): ReactNode {
  const api = useLocalApi();
  const [submitted, setSubmitted] = useState(false);
  const [rereads, setRereads] = useState(0);
  const form = useRef<HTMLFormElement>(null);
  // Read once: the focus moves when a notice brings her back and never while she types.
  const [focusStart] = useState(returned);
  useEffect(() => {
    if (focusStart) {
      form.current?.querySelector<HTMLElement>('[role="radio"][aria-checked="true"]')?.focus();
    }
  }, [focusStart]);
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
  const categoriesKey = proposalsKey(draft, job);
  const categories = useRead(
    categoriesKey === undefined ? undefined : `${base}/${categoriesKey}`,
    () =>
      toRead === undefined || job === undefined
        ? Promise.resolve(NO_CATEGORIES_READ)
        : readCategories(api, member, toRead, job),
  );
  const learned = draft.training === 'LearnedFromOrganisationPhotos';
  const versions = useRead(learned ? base : undefined, () => readDatasetVersions(api, member));

  const jobValues = listOf(values);
  const versionList = listOf(versions);
  const read = categories.kind === 'ready' ? categories.value : NO_CATEGORIES;
  const lines: readonly MappingLine[] = mappingLines(read, draft.choices, jobValues);
  const missing = missingItems(draft, job, lines, versionList);
  const detectors = detectorsOf(models);
  const isPublic = draft.source === ImportSource.Public;
  const chosen = modelToImport(draft);

  // The one thing left to do may have a notice of its own: categories that the organisation lacks
  // (UC-28 E5) or a model that gives no category (UC-28 E1). Anything else is named in the form.
  const holdBack = (): void => {
    const only = missing.length === 1 ? missing[0] : undefined;
    const unmatched = categoriesLeftUnmapped(lines, read.unmatched);
    if (only === Missing.Mapping && unmatched.length > 0) {
      onUnmatched({
        categories: unmatched,
        field: offered.find((field) => field.field === job)?.name ?? '',
        species: jobValues.some((value) => value.scientific_name !== null),
      });
      return;
    }
    const draftOnly = draftDeclaration(draft, job, lines);
    if (only === Missing.Categories && categories.kind === 'ready' && draftOnly !== undefined) {
      onNoCategory(draftOnly);
      return;
    }
    setSubmitted(true);
  };

  // A busy button ignores its click, and the click is what an Enter key in a field sends, so no
  // second send leaves while the first one runs.
  const handleSubmit = (event: SyntheticEvent<HTMLFormElement, SubmitEvent>): void => {
    event.preventDefault();
    const declaration = declarationOf(draft, job, lines, versionList);
    onSend();
    setSubmitted(false);
    if (declaration === undefined) {
      holdBack();
      return;
    }
    onSubmit(declaration, {
      kind: draft.kind,
      valueNames: new Map(jobValues.map((value) => [value.value, valueLabel(value, RANK_LABELS)])),
      versionNames: new Map(versionList.map((version) => [version.version, version.name])),
    });
  };

  // The second click of a double click would confirm a warning that appeared between the two.
  const ignoreRepeatedClick = (event: MouseEvent<HTMLButtonElement>): void => {
    if (event.detail > 1) {
      event.preventDefault();
    }
  };

  const submitLabel =
    warnings === undefined
      ? IMPORT_TEXTS.submit
      : warnings.restrictions.length > 0
        ? IMPORT_TEXTS.submitLocal
        : IMPORT_TEXTS.submitConfirmed;

  return (
    <form ref={form} className="import-model__form" onSubmit={handleSubmit} noValidate>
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
          check={
            warnings === undefined || warnings.restrictions.length === 0
              ? undefined
              : { kind: 'warning', message: restrictionText(warnings.restrictions) }
          }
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
          categoriesRead={categories}
          lines={lines}
          onChoose={(category, value) => {
            change({ choices: { ...draft.choices, [category]: value } });
          }}
          onRetry={retry}
        />
        <LearnedFrom draft={draft} versions={versions} onChange={change} onRetry={retry} />
        {warnings === undefined ? null : (
          <ImportWarningsBlock
            warnings={warnings}
            label={
              chosen === undefined
                ? ''
                : modelLabel(chosen.model_name, chosen.model_version, chosen.model_size)
            }
          />
        )}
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
          onClick={ignoreRepeatedClick}
        >
          {submitLabel}
        </Button>
      </ActionBar>
    </form>
  );
}
