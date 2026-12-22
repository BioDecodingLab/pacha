/**
 * The dialog «Antes de escribir el paquete» of frame 959:174266: what goes in the package and what
 * stays out, so that she confirms both before PACHA writes anything (UC-11 main steps 2 and 3).
 *
 * It is a Radix Primitives dialog, so the focus stays inside while it is open and Escape closes it.
 * The focus then returns to the control that opened it, unless the screen moved it (D-1106).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useRef } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { ExportRequest } from './export-form.ts';
import { leftOutLines, marksText, type ExportPreview } from './result-view.ts';
import { BEFORE_TEXTS, DESIGN_LABELS, holdsLine, LeftOutPlace } from './texts.ts';

import '../../components/dialog.css';
import './export-package.css';

/** What the dialog shows and does. */
export interface BeforeDialogProps {
  /** The scope in words, such as «Monitoreo 2025», for the line under the title. */
  readonly scope: string;
  /** The request that the core checked, which she is asked to confirm. */
  readonly request: ExportRequest;
  /** What the core says the package would hold. */
  readonly preview: ExportPreview;
  /** Whether the writing starts: the button then shows its spinner and the dialog ignores Escape. */
  readonly busy: boolean;
  /** Called when she closes the dialog without confirming: Cancelar, the cross or Escape. */
  readonly onCancel: () => void;
  /** Called when she confirms what goes in and what stays out. */
  readonly onConfirm: () => void;
}

/**
 * Draws the dialog.
 *
 * @param props - The scope, the request, the preview, the busy flag and the two handlers.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function BeforeDialog({
  scope,
  request,
  preview,
  busy,
  onCancel,
  onConfirm,
}: BeforeDialogProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  const out = leftOutLines(preview, request.media_content, LeftOutPlace.Dialog);
  const marks = marksText(preview);
  const several = preview.packages.length > 1;
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        // The package is being written, so a close now would hide a step that cannot be undone.
        if (!open && !busy) {
          onCancel();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className="dialog export-dialog"
            // Radix gives the focus back only to its own trigger, and the form opens this dialog
            // from a button of its own, so the dialog notes the control that held the focus and
            // returns it there when it closes (WCAG 2.2, criterion 2.4.3).
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              // Radix asks only after the dialog left the page. A form that came back with
              // errors has by then put the focus on the first of them, so the opener takes the
              // focus back only while no control holds it.
              if (document.activeElement === document.body) {
                opener.current?.focus();
              }
            }}
          >
            <div className="dialog__form">
              <div className="dialog__head">
                <span className="dialog__icon" aria-hidden="true">
                  <Glyph name="info" />
                </span>
                <div className="dialog__texts">
                  <Dialog.Title className="dialog__title">{BEFORE_TEXTS.title}</Dialog.Title>
                  <Dialog.Description className="dialog__description">
                    {BEFORE_TEXTS.subtitle(scope, request.destination)}
                  </Dialog.Description>
                </div>
              </div>
              <h3 className="export-dialog__heading">{BEFORE_TEXTS.goesIn}</h3>
              <ul className="export-dialog__list">
                {preview.packages.map((entry) => (
                  <li key={entry.design}>
                    {several ? `${BEFORE_TEXTS.packageHeading(DESIGN_LABELS[entry.design])}: ` : ''}
                    {holdsLine(entry, request.media_content)}
                  </li>
                ))}
              </ul>
              <h3 className="export-dialog__heading">{BEFORE_TEXTS.leftOut}</h3>
              {out.length === 0 ? (
                <p className="export-dialog__list">{BEFORE_TEXTS.nothingLeftOut}</p>
              ) : (
                <ul className="export-dialog__list">
                  {out.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              )}
              {marks === undefined ? null : (
                <p className="export-dialog__note">{BEFORE_TEXTS.lock(marks)}</p>
              )}
              <ActionBar placement={ActionBarPlacement.Screen}>
                <Button
                  variant={ButtonVariant.Soft}
                  icon={<Glyph name="close" />}
                  disabled={busy}
                  onClick={onCancel}
                >
                  {BEFORE_TEXTS.cancel}
                </Button>
                <Button
                  variant={ButtonVariant.Primary}
                  icon={<Glyph name="upload" />}
                  busy={busy}
                  onClick={onConfirm}
                >
                  {BEFORE_TEXTS.produce}
                </Button>
              </ActionBar>
            </div>
            <Dialog.Close className="dialog__close" aria-label={BEFORE_TEXTS.close} disabled={busy}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
