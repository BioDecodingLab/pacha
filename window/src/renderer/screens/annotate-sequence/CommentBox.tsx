/**
 * Her comment on the sequence: a box, a second look that names who reads it, and the comment that
 * travels with her answer (UC-02 V20, frame 305:39802).
 *
 * The save button of the second look stands apart from the usual place and Enter does not save,
 * so nobody confirms without reading; the focus starts on «Corregir».
 */

import { type ReactNode, useEffect, useId, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { COMMENT_TEXTS } from './changes-texts.ts';

import './changes.css';

/** The comment as the panel holds it: what she kept, and what she is still writing. */
export interface CommentDraft {
  readonly kept: string | null;
  /** The text of the open box, or null while the box is closed. */
  readonly written: string | null;
}

export const NO_COMMENT: CommentDraft = { kept: null, written: null };

interface SecondLook {
  readonly text: string;
  readonly readers: string;
}

/**
 * Draws the comment of one sequence.
 *
 * @returns The button, the box or the kept comment.
 */
export function CommentBox({
  annotator,
  sequence,
  comment,
  onChange,
}: {
  readonly annotator: string;
  readonly sequence: string;
  readonly comment: CommentDraft;
  readonly onChange: (comment: CommentDraft) => void;
}): ReactNode {
  const api = useLocalApi();
  const boxId = useId();
  const [look, setLook] = useState<SecondLook>();
  const { kept, written } = comment;
  // Keeping or removing a comment takes away the control that held the focus, so the focus goes
  // to the button of the comment and her letter keys keep working (WCAG 2.2 criterion 2.4.3).
  const button = useRef<HTMLButtonElement>(null);
  const closed = useRef(false);
  useEffect(() => {
    if (closed.current && written === null) {
      closed.current = false;
      button.current?.focus();
    }
  }, [written]);
  const close = (next: CommentDraft): void => {
    closed.current = true;
    onChange(next);
  };
  const review = async (text: string): Promise<void> => {
    const result = await api.call('/annotation/get_comment_preview', {
      annotator,
      sequence,
      comment: text,
    });
    setLook(
      result.outcome === CallOutcome.Done
        ? { text: result.answer.text, readers: COMMENT_TEXTS.readers(result.answer.readers) }
        : { text, readers: COMMENT_TEXTS.unread },
    );
  };
  return (
    <div className="change-comment">
      {written === null ? (
        <>
          {kept === null ? null : <p className="answer-note">{COMMENT_TEXTS.kept(kept)}</p>}
          <Button
            ref={button}
            variant={ButtonVariant.Text}
            icon={<Glyph name="chat" />}
            onClick={() => {
              onChange({ kept, written: kept ?? '' });
            }}
          >
            {kept === null ? COMMENT_TEXTS.add : COMMENT_TEXTS.change}
          </Button>
        </>
      ) : (
        <>
          <label className="change-words" htmlFor={boxId}>
            {COMMENT_TEXTS.label}
            <textarea
              id={boxId}
              rows={2}
              // eslint-disable-next-line jsx-a11y-x/no-autofocus -- she opened the box by her own press, so the focus belongs in it (WCAG 2.2 criterion 2.4.3).
              autoFocus
              value={written}
              onChange={(event) => {
                onChange({ kept, written: event.target.value });
              }}
            />
          </label>
          <p className="answer-note">{COMMENT_TEXTS.pending}</p>
          <div className="change-actions">
            <Button
              variant={ButtonVariant.Text}
              // «Quitar» removes the comment, the one that she had kept too (UC-02 V20 step 3).
              onClick={() => {
                close(NO_COMMENT);
              }}
            >
              {COMMENT_TEXTS.remove}
            </Button>
            <Button
              variant={ButtonVariant.Soft}
              disabled={written.trim() === ''}
              onClick={() => {
                void review(written.trim());
              }}
            >
              {COMMENT_TEXTS.review}
            </Button>
          </div>
        </>
      )}
      {look === undefined ? null : (
        <FrameDialog
          title={COMMENT_TEXTS.title}
          description={COMMENT_TEXTS.description}
          icon={<Glyph name="question" />}
          onClose={() => {
            setLook(undefined);
          }}
        >
          <p className="change-words">
            <strong>{COMMENT_TEXTS.label}</strong>
            <span className="change-framed">{look.text}</span>
          </p>
          <p className="change-note">{look.readers}</p>
          <div className="change-actions change-actions--ruled">
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                close({ kept: look.text, written: null });
                setLook(undefined);
              }}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault();
                }
              }}
            >
              {COMMENT_TEXTS.keep}
            </Button>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="close" />}
              onClick={() => {
                close(NO_COMMENT);
                setLook(undefined);
              }}
            >
              {COMMENT_TEXTS.remove}
            </Button>
            <Button
              // eslint-disable-next-line jsx-a11y-x/no-autofocus -- the focus starts on «Corregir», so Enter never saves a comment unread (frame 305:39802).
              autoFocus
              variant={ButtonVariant.Soft}
              icon={<Glyph name="pencil" />}
              onClick={() => {
                setLook(undefined);
              }}
            >
              {COMMENT_TEXTS.correct}
            </Button>
          </div>
          <p className="change-note">{COMMENT_TEXTS.noEnter}</p>
        </FrameDialog>
      )}
    </div>
  );
}
