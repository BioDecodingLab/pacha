/**
 * The dialog of her doubt, frame 51:2494: she chooses the fields that she doubts, or every field
 * that she has not answered, and may write her doubt in one sentence (UC-02 V4).
 */

import { type ReactNode, useId, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ChoiceChips } from '../../components/ChoiceChips.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { fieldName, type FieldToAnswer } from './answer-draft.ts';
import { DOUBT_TEXTS } from './changes-texts.ts';

import './changes.css';

/** What she chose in the dialog: the fields by name, or all that have no answer. */
export interface DoubtChoice {
  /** The chosen fields, which replace her answers on them. */
  readonly fields: readonly FieldToAnswer[];
  /** Whether she chose every field without an answer. */
  readonly all: boolean;
  /** Her words, or empty for the ready text. */
  readonly words: string;
}

// The chip «Todo», whose value no field identifier can take.
const ALL = 'all';

/**
 * Draws the dialog.
 *
 * @returns The dialog.
 */
export function DoubtDialog({
  fields,
  onSend,
  onClose,
}: {
  readonly fields: readonly FieldToAnswer[];
  readonly onSend: (choice: DoubtChoice) => void;
  readonly onClose: () => void;
}): ReactNode {
  const [chosen, setChosen] = useState<readonly string[]>([]);
  const [words, setWords] = useState('');
  const wordsId = useId();
  const all = chosen.includes(ALL);
  return (
    <FrameDialog
      title={DOUBT_TEXTS.title}
      description={DOUBT_TEXTS.description}
      icon={<Glyph name="question" />}
      onClose={onClose}
    >
      <ChoiceChips
        label={DOUBT_TEXTS.fields}
        options={[
          ...fields.map((field) => ({ value: field.field, label: fieldName(field) })),
          { value: ALL, label: DOUBT_TEXTS.all },
        ]}
        value={chosen}
        onValueChange={setChosen}
      />
      <label className="change-words change-words--strong" htmlFor={wordsId}>
        {DOUBT_TEXTS.words}
        <textarea
          id={wordsId}
          rows={3}
          value={words}
          onChange={(event) => {
            setWords(event.target.value);
          }}
        />
      </label>
      <p className="change-note">{DOUBT_TEXTS.noWords}</p>
      <p className="change-note">{DOUBT_TEXTS.locks}</p>
      <div className="change-actions change-actions--ruled">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
          {DOUBT_TEXTS.cancel}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="arrow-right" />}
          disabled={chosen.length === 0}
          onClick={() => {
            onSend({
              fields: fields.filter((field) => chosen.includes(field.field)),
              all,
              words: words.trim(),
            });
          }}
        >
          {DOUBT_TEXTS.send}
        </Button>
      </div>
    </FrameDialog>
  );
}
