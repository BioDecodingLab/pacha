/**
 * The table «Categorías» of Figma frame 61:6711: each category of the model, an arrow, and the
 * value of PACHA that stands for it (UC-28 main step 1).
 *
 * PACHA proposes each line by the name, and she keeps or corrects it. A category that matches no
 * value has an empty line, which she fills with a value that the organisation has (UC-28 E5). A
 * species shows as text with its common name, its scientific name and its rank (CODING_RULES §3).
 */

import type { ReactNode } from 'react';

import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import {
  ImportSource,
  type JobValue,
  type MappingLine,
  type ModelCategories,
  valueLabel,
} from './import-model.ts';
import type { Read } from './import-reads.ts';
import { IMPORT_TEXTS, RANK_LABELS } from './import-texts.ts';
import { ReadFailure } from './ReadFailure.tsx';

/** What the table shows and does. */
export interface CategoryLinesProps {
  /** The source, which words what the table waits for when no model is chosen. */
  readonly source: ImportSource;
  /** Whether a model, public or read from a file, gives categories. */
  readonly hasModel: boolean;
  /** The identifier of the field that the model fills, or none. */
  readonly job: string | undefined;
  /** The values that the field offers now, which the selects list. */
  readonly values: readonly JobValue[];
  /** The read of the field's values. */
  readonly valuesRead: Read<readonly JobValue[]>;
  /** The read of the model's categories. */
  readonly categoriesRead: Read<ModelCategories>;
  /** The lines, each with the value that stands for it now. */
  readonly lines: readonly MappingLine[];
  /** Called when she chooses a value for a category. */
  readonly onChoose: (category: string, value: string) => void;
  /** Reads again after a failure. */
  readonly onRetry: () => void;
}

// What the table says while it has no lines: what it waits for, or why it has none.
function waitingText(props: CategoryLinesProps): string | undefined {
  if (!props.hasModel) {
    return props.source === ImportSource.Public ? IMPORT_TEXTS.needModel : IMPORT_TEXTS.needFile;
  }
  if (props.job === undefined) {
    return IMPORT_TEXTS.needJob;
  }
  if (props.valuesRead.kind === 'loading' || props.categoriesRead.kind === 'loading') {
    return IMPORT_TEXTS.reading;
  }
  return props.lines.length === 0 ? IMPORT_TEXTS.noLines : undefined;
}

/**
 * Draws the title, the lines and the note of the mapping.
 *
 * @param props - The state of the reads, the lines and the two acts of the table.
 * @returns The table's group.
 */
export function CategoryLines(props: CategoryLinesProps): ReactNode {
  const { valuesRead, categoriesRead, lines, values, onChoose, onRetry } = props;
  const failure =
    valuesRead.kind === 'failed'
      ? valuesRead
      : categoriesRead.kind === 'failed'
        ? categoriesRead
        : undefined;
  const waiting = failure === undefined ? waitingText(props) : undefined;
  return (
    <div className="import-model__group">
      <h3 className="import-model__group-title">{IMPORT_TEXTS.categories}</h3>
      {failure === undefined ? null : <ReadFailure message={failure.message} onRetry={onRetry} />}
      {waiting === undefined ? null : <p className="import-model__note">{waiting}</p>}
      {failure !== undefined || waiting !== undefined ? null : (
        <>
          <p className="import-model__header" aria-hidden="true">
            <span>{IMPORT_TEXTS.categoryColumn}</span>
            <span>{IMPORT_TEXTS.valueColumn}</span>
          </p>
          <ul className="import-model__lines">
            {lines.map((line) => (
              <li key={line.category} className="import-model__line">
                <span className="import-model__category">{line.category}</span>
                <span className="import-model__arrow" aria-hidden="true">
                  <Glyph name="arrow-right" />
                </span>
                <SelectField
                  label={IMPORT_TEXTS.mappingLabel(line.category)}
                  labelHidden
                  placeholder={IMPORT_TEXTS.valuePlaceholder}
                  options={values.map((value) => ({
                    value: value.value,
                    label: valueLabel(value, RANK_LABELS),
                  }))}
                  value={line.value}
                  onValueChange={(value) => {
                    onChoose(line.category, value);
                  }}
                />
              </li>
            ))}
          </ul>
          <p className="import-model__note">{IMPORT_TEXTS.categoriesNote}</p>
        </>
      )}
    </div>
  );
}
