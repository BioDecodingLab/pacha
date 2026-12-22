/**
 * The question «¿Aprendió de las fotos de la organización?» of Figma frame 61:6711, with the
 * dataset version that she names when the answer is «Sí» (UC-28 V3).
 *
 * «no se sabe» is an answer of its own: the core then shows every station apart in each
 * evaluation of the model (D-922). A «Sí» names no station either, so the dialog says that the
 * declaration covers the whole version; the part of the version waits for the identifiers of its
 * stations (`docs/screens/models.md`, open points).
 */

import type { ReactNode } from 'react';

import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import type { DatasetVersion, ImportDraft } from './import-model.ts';
import type { Read } from './import-reads.ts';
import { IMPORT_TEXTS } from './import-texts.ts';
import { ReadFailure } from './ReadFailure.tsx';

/** What the question shows and does. */
export interface LearnedFromProps {
  /** What she has chosen so far. */
  readonly draft: ImportDraft;
  /** The read of the dataset versions, which starts when she answers «Sí». */
  readonly versions: Read<readonly DatasetVersion[]>;
  /** Changes what she has chosen. */
  readonly onChange: (patch: Partial<ImportDraft>) => void;
  /** Reads again after a failure. */
  readonly onRetry: () => void;
}

/**
 * Draws the question, its three answers and, for «Sí», the version and what the declaration covers.
 *
 * @param props - The draft, the read of the versions and the two acts of the question.
 * @returns The question's group.
 */
export function LearnedFrom({ draft, versions, onChange, onRetry }: LearnedFromProps): ReactNode {
  return (
    <div className="import-model__group">
      <h3 className="import-model__group-title">{IMPORT_TEXTS.learned}</h3>
      <SegmentedControl
        label={IMPORT_TEXTS.learned}
        options={[
          { value: 'LearnedFromOrganisationPhotos', label: IMPORT_TEXTS.learnedYes },
          { value: 'DidNotLearn', label: IMPORT_TEXTS.learnedNo },
          { value: 'NobodyKnows', label: IMPORT_TEXTS.learnedUnknown },
        ]}
        value={draft.training}
        onValueChange={(training) => {
          onChange({ training });
        }}
      />
      <p className="import-model__note">{IMPORT_TEXTS.learnedNote}</p>
      {versions.kind === 'loading' ? (
        <p className="import-model__note">{IMPORT_TEXTS.versionsLoading}</p>
      ) : null}
      {versions.kind === 'failed' ? (
        <ReadFailure message={versions.message} onRetry={onRetry} />
      ) : null}
      {versions.kind === 'ready' && versions.value.length === 0 ? (
        <p className="import-model__note">{IMPORT_TEXTS.noVersions}</p>
      ) : null}
      {versions.kind === 'ready' && versions.value.length > 0 ? (
        <>
          <SelectField
            label={IMPORT_TEXTS.datasetVersion}
            placeholder={IMPORT_TEXTS.datasetVersionPlaceholder}
            options={versions.value.map((version) => ({
              value: version.version,
              label: version.name,
            }))}
            value={draft.datasetVersion}
            onValueChange={(datasetVersion) => {
              onChange({ datasetVersion });
            }}
          />
          <p className="import-model__note">{IMPORT_TEXTS.versionScope}</p>
        </>
      ) : null}
    </div>
  );
}
