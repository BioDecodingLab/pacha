/** The dialog that names the open batches that hold sequences of the request (UC-06 E2). */

import { Dialog } from 'radix-ui';
import type { ReactNode } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { HELD, listWords } from './texts.ts';

type Schemas = components['schemas'];

/**
 * Draws the held sequences: how many, which batches hold them, who has each, and how far each
 * has got (frame 61:5977).
 *
 * @param props - The held sequences, the names of the people and the dismissal.
 * @returns The open dialog.
 */
export function HeldDialog({
  held,
  people,
  onClose,
}: {
  readonly held: Schemas['HeldSequences'];
  readonly people: ReadonlyMap<string, string>;
  readonly onClose: () => void;
}): ReactNode {
  const described = held.batches.map((batch) =>
    HELD.batch(
      batch.code,
      listWords(batch.holders.map((holder) => people.get(holder) ?? '').filter(Boolean)),
      Math.round(batch.share_complete * batch.sequences),
      batch.sequences,
    ),
  );
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content className="dialog dialog--plain held-dialog">
            <div className="dialog__head">
              <span className="dialog__icon" aria-hidden="true">
                <Glyph name="stack" />
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">{HELD.title(held.count)}</Dialog.Title>
                <Dialog.Description className="dialog__description">
                  {[...described, HELD.rest].join(' ')}
                </Dialog.Description>
              </div>
              <Dialog.Close className="dialog__close" aria-label={HELD.close}>
                <Glyph name="close" />
              </Dialog.Close>
            </div>
            <div className="move-dialog__actions">
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name="check" />}
                onClick={onClose}
              >
                {HELD.understood}
              </Button>
            </div>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
