/** The menu of the sentence that sets the batch size (UC-06 main.1, V5, E4). */

import { type ReactNode, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { type PartitionDraft, sizeProblem } from './partition-view.ts';
import { PhraseMenu } from './PhraseMenu.tsx';
import { REVIEW } from './review-texts.ts';
import { PHRASE } from './texts.ts';

/**
 * Draws the size of the sentence, which counts sequences or doubtful fields by the kind of batch.
 *
 * @param props - The sentence, its change and whether the size is out of range.
 * @returns The word of the sentence with its menu.
 */
export function SizeMenu({
  draft,
  onDraft,
  invalid,
}: {
  readonly draft: PartitionDraft;
  readonly onDraft: (draft: PartitionDraft) => void;
  readonly invalid: boolean;
}): ReactNode {
  const [typed, setTyped] = useState(draft.size);
  // A size above what the level holds enters the sentence, which then says the range (E4).
  const problem = sizeProblem(typed, undefined, draft.kind);
  const review = draft.kind === 'Review';
  return (
    <PhraseMenu
      label={PHRASE.sizeLabel}
      answer={review ? REVIEW.size(draft.size) : PHRASE.sizeText(draft.size)}
      invalid={invalid}
    >
      <form
        className="phrase-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (problem === undefined) {
            onDraft({ ...draft, size: typed.trim() });
          }
        }}
      >
        <label>
          {review ? REVIEW.sizeInput : PHRASE.sizeInput}
          <input
            inputMode="numeric"
            value={typed}
            aria-invalid={problem !== undefined}
            onChange={(event) => {
              setTyped(event.target.value);
            }}
          />
        </label>
        {problem === undefined ? null : <p role="alert">{problem}</p>}
        <Button variant={ButtonVariant.Soft} type="submit">
          {PHRASE.useSize}
        </Button>
      </form>
    </PhraseMenu>
  );
}
