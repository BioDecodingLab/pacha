/**
 * The card «Lo que pide el lote»: one section for each field of the batch other than the
 * species, each with the values she chooses, «No se ve» and, for a field Done, the mark that
 * PACHA asks nothing of it (UC-02 step 3; Figma frame 46:841).
 */

import { type ReactNode, useId, useRef } from 'react';

import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { countLabel } from '../import-card/format.ts';
import {
  chooseValue,
  type ChoiceView,
  choiceDefinition,
  choiceName,
  type FieldEditing,
  fieldName,
  type FieldToAnswer,
  enterNumber,
  isCountField,
  isDone,
  markOfNotVisible,
  markOfValue,
  numberOfSelection,
  SPECIES_KIND,
  toggleNotVisible,
} from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { ChoiceGroup, type ChoiceItem } from './ChoiceGroup.tsx';
import { DoneNote } from './SpeciesCard.tsx';

import '../../components/field.css';

/** The value of the item that stands for «No se ve» in a group. */
const NOT_VISIBLE = 'not visible';

/**
 * Draws the card with a section for each field that she answers by hand.
 *
 * «Cuántos» has no section, since PACHA counts it from the tracks, and the species has its own
 * card. A field of the kind individual shows that its screen is not built yet, so the card never
 * offers a choice that it could not save.
 *
 * @param props - The fields of the batch and what the panel knows of her marks.
 * @returns The card, or nothing when no field is left for it.
 */
export function FieldsCard({
  fields,
  editing,
}: {
  readonly fields: readonly FieldToAnswer[];
  readonly editing: FieldEditing;
}): ReactNode {
  const noteId = useId();
  const sections = fields.filter(
    (field) => field.kind !== SPECIES_KIND && !isCountField(field, fields),
  );
  if (sections.length === 0) {
    return null;
  }
  return (
    <section className="answer-card answer-card--field" aria-label={ANSWER_TEXTS.fieldsTitle}>
      <CardHeader
        title={ANSWER_TEXTS.fieldsTitle}
        icon={<Glyph name="list-checks" />}
        iconTone={TileTone.Success}
      />
      {sections.map((field) => (
        <FieldSection key={field.field} field={field} editing={editing} notVisibleNoteId={noteId} />
      ))}
      <p id={noteId} className="answer-note">
        {ANSWER_TEXTS.notVisibleNote}
      </p>
    </section>
  );
}

function FieldSection({
  field,
  editing,
  notVisibleNoteId,
}: {
  readonly field: FieldToAnswer;
  readonly editing: FieldEditing;
  readonly notVisibleNoteId: string;
}): ReactNode {
  const labelId = useId();
  const noteId = useId();
  const name = fieldName(field);
  const { draft, selected, statuses, onDraftChange } = editing;
  const label = (
    <p id={labelId} className="answer-field__label">
      {name}
    </p>
  );
  if (isDone(statuses, field)) {
    return (
      <div className="answer-field" data-field={field.field}>
        {label}
        <DoneNote />
      </div>
    );
  }
  if (field.kind === 'individual') {
    return (
      <div className="answer-field" data-field={field.field}>
        {label}
        <p className="answer-note">{ANSWER_TEXTS.notBuilt}</p>
      </div>
    );
  }
  if (field.kind === 'number') {
    return (
      <NumberSection
        field={field}
        editing={editing}
        label={label}
        labelId={labelId}
        notVisibleNoteId={notVisibleNoteId}
      />
    );
  }
  const several = field.several_values;
  const hasDefinitions = field.choices.some((choice) => choiceDefinition(choice) !== undefined);
  const items: ChoiceItem[] = [
    ...field.choices.map((choice: ChoiceView): ChoiceItem => ({
      value: choice.value,
      name: choiceName(choice),
      definition: choiceDefinition(choice),
    })),
    { value: NOT_VISIBLE, name: ANSWER_TEXTS.notVisible },
  ];
  const markOf = (value: string) =>
    value === NOT_VISIBLE
      ? markOfNotVisible(draft, selected, field.field)
      : markOfValue(draft, selected, field.field, value);
  const mixed = items.some((item) => markOf(item.value) === 'mixed');
  return (
    <div className="answer-field" data-field={field.field}>
      {label}
      <ChoiceGroup
        labelledBy={labelId}
        describedBy={several || mixed ? `${noteId} ${notVisibleNoteId}` : notVisibleNoteId}
        items={items}
        layout={hasDefinitions ? 'rows' : 'chips'}
        several={several}
        markOf={markOf}
        disabled={selected.length === 0}
        onChoose={(value) => {
          onDraftChange(
            value === NOT_VISIBLE
              ? toggleNotVisible(draft, selected, field)
              : chooseValue(draft, selected, field, value),
          );
        }}
      />
      {several || mixed ? (
        <p id={noteId} className="answer-note">
          {several ? ANSWER_TEXTS.severalNote : ''}
          {several && mixed ? ' ' : ''}
          {mixed ? ANSWER_TEXTS.mixed : ''}
        </p>
      ) : null}
    </div>
  );
}

// A number that the organisation added and that depends on no species: she types it, within the
// range that the rule in force sets (UC-43), or answers «No se ve» when the media do not show it
// (UC-02 step 3). The count is the one number that she never types.
function NumberSection({
  field,
  editing,
  label,
  labelId,
  notVisibleNoteId,
}: {
  readonly field: FieldToAnswer;
  readonly editing: FieldEditing;
  readonly label: ReactNode;
  readonly labelId: string;
  readonly notVisibleNoteId: string;
}): ReactNode {
  const noteId = useId();
  const { draft, selected, onDraftChange } = editing;
  const shared = numberOfSelection(draft, selected, field);
  // The keys of one typed number share a gesture, so undo takes the whole number back (D-296).
  const typing = useRef<symbol | undefined>(undefined);
  const notVisible = markOfNotVisible(draft, selected, field.field);
  const range = field.range;
  return (
    // The group names the box and its «No se ve» button after the field, so a screen reader hears
    // which field the button answers.
    <div className="answer-field" role="group" aria-labelledby={labelId} data-field={field.field}>
      {label}
      <div className="field__box answer-number">
        <input
          type="number"
          className="field__input"
          aria-labelledby={labelId}
          aria-describedby={noteId}
          disabled={selected.length === 0}
          min={range?.lowest}
          max={range?.highest}
          value={shared.kind === 'same' ? shared.value : ''}
          onChange={(event) => {
            const typed = event.target.value;
            typing.current ??= Symbol('typed number');
            onDraftChange(
              enterNumber(draft, selected, field, typed === '' ? undefined : Number(typed)),
              typing.current,
            );
          }}
          onBlur={() => {
            typing.current = undefined;
          }}
        />
        {field.unit === null || field.unit === '' ? null : (
          <span className="answer-number__unit">{field.unit}</span>
        )}
      </div>
      <button
        type="button"
        className="choice-chip answer-not-visible"
        aria-pressed={notVisible === 'mixed' ? 'mixed' : notVisible === 'on'}
        aria-describedby={notVisibleNoteId}
        disabled={selected.length === 0}
        onClick={() => {
          onDraftChange(toggleNotVisible(draft, selected, field));
        }}
        data-state={notVisible === 'on' ? 'on' : 'off'}
        data-mixed={notVisible === 'mixed' ? true : undefined}
      >
        {ANSWER_TEXTS.notVisible}
      </button>
      <p id={noteId} className="answer-note">
        {range === null
          ? ''
          : `${ANSWER_TEXTS.numberRange(countLabel(range.lowest), countLabel(range.highest))}. `}
        {shared.kind === 'mixed' ? ANSWER_TEXTS.mixed : ''}
      </p>
    </div>
  );
}
