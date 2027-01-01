/**
 * The two dialogs of the end of a batch: the question «¿Quieres terminar el lote?» of Figma frame
 * 183:17881 and «Lote terminado» of frame 512:91681 (UC-02 V12).
 *
 * Both are Radix Primitives dialogs, so the focus stays inside while they are open (D-1106). The
 * question puts the focus on «Revisar mis respuestas», the amber button, so Enter never ends the
 * batch, as the frame says. «Lote terminado» is a dialog of its own, so a screen reader reads its
 * title and text when it opens, and it has no way out but its buttons, since nothing is left to
 * do on this batch.
 */

import { Dialog } from 'radix-ui';
import type { ReactNode } from 'react';
import { useRef } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { countTiles, type AnswerCounts, type EndedBatch, endedParagraph } from './end-batch.ts';
import { END_TEXTS } from './end-texts.ts';
import { useEndAct, type EndFacts } from './use-end-batch.ts';

import '../../components/dialog.css';
import './end-batch.css';

// The control that takes the focus when a dialog opens; the shell finds it by this mark.
const FIRST_FOCUS = { 'data-first-focus': '' } as const;

/** What the frame of an end dialog needs. */
export interface ShellProps {
  readonly icon: GlyphName;
  readonly title: string;
  /** Called when the dialog asks to close: Escape or the cross. */
  readonly onOpenChange: (open: boolean) => void;
  /** Called when the dialog has closed, to give the focus back. */
  readonly onClosed?: (() => void) | undefined;
  readonly children: ReactNode;
}

/**
 * Draws the frame of an end dialog: the veil, the card, the bare icon and the title. The review
 * screen draws its own end of a batch in the same frame (UC-16 V6).
 *
 * @param props - The icon, the title and what the dialog does when it asks to close.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function Shell({ icon, title, onOpenChange, onClosed, children }: ShellProps): ReactNode {
  const content = useRef<HTMLDivElement>(null);
  return (
    <Dialog.Root open onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            ref={content}
            className="end-dialog"
            // The focus starts on the amber button of the dialog, or on the dialog itself when
            // it has no button, so Enter never runs the first control by accident.
            onOpenAutoFocus={(event) => {
              event.preventDefault();
              const first = content.current?.querySelector<HTMLElement>('[data-first-focus]');
              (first ?? content.current)?.focus();
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              onClosed?.();
            }}
            // A click on the veil is no way to leave: it could pass over the question.
            onInteractOutside={(event) => {
              event.preventDefault();
            }}
          >
            <span className="end-dialog__icon" aria-hidden="true">
              <Glyph name={icon} />
            </span>
            <Dialog.Title className="end-dialog__title">{title}</Dialog.Title>
            {children}
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/**
 * Draws her counts as the tiles of the end of a batch, which the notice of a completed assignment
 * shows too (frames 183:17881 and 305:39768).
 *
 * @returns The row of tiles.
 */
export function CountTiles({ counts }: { readonly counts: AnswerCounts }): ReactNode {
  return (
    <ul className="end-counts" aria-label={END_TEXTS.countsLabel}>
      {countTiles(counts).map((tile) => (
        <li key={tile.key} className="end-count">
          <span className="end-count__number">{tile.number}</span>
          <span className="end-count__label">{tile.label}</span>
        </li>
      ))}
    </ul>
  );
}

/** What the question needs: what it read, what it calls and what it tells the screen. */
export interface QuestionDialogProps {
  /** The person who annotates. */
  readonly annotator: string;
  /** Her assignment on the batch. */
  readonly assignment: string;
  /** What the core gave for the question, or the failure of that read. */
  readonly read:
    | { readonly kind: 'ready'; readonly facts: EndFacts }
    | { readonly kind: 'failed'; readonly message: string };
  /** Leaves the question by «Revisar mis respuestas», without ending. */
  readonly onReview: () => void;
  /** Closes the question by Escape or the cross, without ending. */
  readonly onDismiss: () => void;
  /** Reads her counts again, after a read that failed. */
  readonly onRetry: () => void;
  /** Receives what «Lote terminado» shows, once the core ended the batch; keep it stable. */
  readonly onEnded: (ended: EndedBatch) => void;
  /** Gives the focus back to the control of the canvas that asks the question again. */
  readonly onClosed: () => void;
}

/**
 * Draws the question, or the failure of the read that it needs.
 *
 * While the core ends the batch, the dialog ignores Escape and «Revisar mis respuestas» is off,
 * so the screen never shows a canvas that waits for an answer while the end is under way.
 *
 * @param props - What the question read and what it calls.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function QuestionDialog({
  annotator,
  assignment,
  read,
  onReview,
  onDismiss,
  onRetry,
  onEnded,
  onClosed,
}: QuestionDialogProps): ReactNode {
  const { state, end } = useEndAct(
    annotator,
    assignment,
    read.kind === 'ready' ? read.facts : undefined,
    onEnded,
  );
  const ending = state.kind === 'ending';
  return (
    <Shell
      icon="list-checks"
      title={END_TEXTS.question}
      onOpenChange={(open) => {
        if (!open && !ending) {
          onDismiss();
        }
      }}
      onClosed={onClosed}
    >
      {read.kind === 'ready' ? (
        <>
          <Dialog.Description className="end-dialog__text">{END_TEXTS.hint}</Dialog.Description>
          <CountTiles counts={read.facts.counts} />
          <p className="end-dialog__text">
            {END_TEXTS.summary(read.facts.size, read.facts.code)} {END_TEXTS.consequence}
          </p>
        </>
      ) : (
        <Dialog.Description className="end-dialog__text">{read.message}</Dialog.Description>
      )}
      {state.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {state.message}
        </Banner>
      ) : null}
      <ActionBar placement={ActionBarPlacement.Bare}>
        {read.kind === 'ready' ? (
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="check-circle" />}
            busy={ending}
            onClick={end}
          >
            {END_TEXTS.end}
          </Button>
        ) : (
          <Button variant={ButtonVariant.Soft} onClick={onRetry}>
            {END_TEXTS.retry}
          </Button>
        )}
        <Button
          {...FIRST_FOCUS}
          variant={ButtonVariant.Primary}
          icon={<Glyph name="arrow-counter-clockwise" />}
          disabled={ending}
          onClick={onReview}
        >
          {END_TEXTS.review}
        </Button>
      </ActionBar>
    </Shell>
  );
}

/** What «Lote terminado» needs. */
export interface EndedDialogProps {
  /** What the screen knows of the ended batch. */
  readonly ended: EndedBatch;
  /** Takes her to the choice of her next batch; the button shows only when this is given. */
  readonly onTakeAnother?: (() => void) | undefined;
  /** Takes her to the home; the button shows only when this is given. */
  readonly onHome?: (() => void) | undefined;
}

/**
 * Draws «Lote terminado»: her counts, the assignment Complete and the space freed.
 *
 * @param props - What the screen knows of the ended batch and the two ways forward.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function EndedDialog({ ended, onTakeAnother, onHome }: EndedDialogProps): ReactNode {
  return (
    <Shell
      icon="seal-check"
      title={END_TEXTS.ended}
      onOpenChange={() => {
        // The batch is ended and the canvas has nothing left to show, so Escape closes nothing.
      }}
    >
      <CountTiles counts={ended.counts} />
      <Dialog.Description className="end-dialog__text">{endedParagraph(ended)}</Dialog.Description>
      {onHome === undefined && onTakeAnother === undefined ? null : (
        <ActionBar placement={ActionBarPlacement.Bare}>
          {onHome === undefined ? null : (
            <Button
              {...(onTakeAnother === undefined ? FIRST_FOCUS : {})}
              variant={ButtonVariant.Soft}
              onClick={onHome}
            >
              {END_TEXTS.home}
            </Button>
          )}
          {onTakeAnother === undefined ? null : (
            <Button
              {...FIRST_FOCUS}
              variant={ButtonVariant.Primary}
              icon={<Glyph name="stack" />}
              onClick={onTakeAnother}
            >
              {END_TEXTS.takeAnother}
            </Button>
          )}
        </ActionBar>
      )}
    </Shell>
  );
}
