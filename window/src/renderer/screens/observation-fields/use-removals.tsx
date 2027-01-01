/**
 * Retiring and deleting a field or a value, which UC-43 puts behind a warning and a confirmation
 * (main-update, main-delete, E2, E3 and E11).
 */

import { type ReactNode, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { ConfirmDialog, DialogTone } from '../../components/ConfirmDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type Asked, explain } from './calls.ts';
import { FIELDS_TEXTS as TEXTS } from './texts.ts';

// The act that waits for her confirmation; a value of null means the field itself.
type Pending =
  | {
      readonly kind: 'delete';
      readonly value: string | null;
      readonly name: string;
      readonly count: number;
    }
  | {
      readonly kind: 'retire';
      readonly count: number;
      readonly name: string;
      readonly then: () => void;
    };

/** What a page asks of the removals of one field, and the dialog that it draws. */
export interface Removals {
  /** Retires through `then`, after the warning when the model still proposes the name (E2). */
  readonly askRetire: (value: string | null, name: string, then: () => void) => void;
  readonly askDelete: (value: string | null, name: string) => void;
  readonly dialog: ReactNode;
}

/**
 * Guards the removals of a field and its values.
 *
 * @param asked - What the refusals need, with the field.
 * @param onRemoved - What to say once something is deleted, after which the page reads again.
 * @param onRefused - What to say when the core refuses.
 * @returns The two acts and the confirmation to draw.
 */
export function useRemovals(
  asked: Asked,
  onRemoved: (message: string) => void,
  onRefused: (message: string) => void,
): Removals {
  const [pending, setPending] = useState<Pending>();
  const field = asked.field ?? '';
  const input = { member: asked.member, field };

  // The count of the proposals that still name it comes before any confirmation (E2).
  const counting = (value: string | null, go: (count: number) => void): void => {
    void asked.api
      .call('/annotation/count_proposals_naming', { ...input, value })
      .then(async (result) => {
        if (result.outcome === CallOutcome.Done) {
          go(result.answer);
        } else {
          onRefused(await explain(asked, result));
        }
      });
  };

  const askRetire = (value: string | null, name: string, then: () => void): void => {
    counting(value, (count) => {
      if (count === 0) {
        then();
      } else {
        setPending({ kind: 'retire', count, name, then });
      }
    });
  };

  const remove = async (value: string | null, name: string): Promise<void> => {
    const result =
      value === null
        ? await asked.api.call('/annotation/delete_observation_field', input)
        : await asked.api.call('/annotation/delete_field_value', { ...input, value });
    if (result.outcome !== CallOutcome.Done) {
      onRefused(await explain(asked, result));
      return;
    }
    const summary = await asked.api.call('/annotation/get_removal_summary', { ...input, value });
    onRemoved(
      summary.outcome === CallOutcome.Done
        ? TEXTS.removed(
            name,
            summary.answer.sequences_judged_again,
            summary.answer.open_batches_left,
          )
        : TEXTS.removed(name, 0, []),
    );
  };

  const close = (open: boolean): void => {
    if (!open) {
      setPending(undefined);
    }
  };
  const dialog =
    pending === undefined ? null : (
      <ConfirmDialog
        open
        onOpenChange={close}
        tone={pending.kind === 'delete' ? DialogTone.Danger : DialogTone.Plain}
        icon={<Glyph name={pending.kind === 'delete' ? 'trash' : 'warning'} />}
        title={
          pending.kind === 'delete'
            ? TEXTS.deleteTitle(pending.name)
            : TEXTS.proposalsTitle(pending.name)
        }
        description={
          pending.kind === 'retire'
            ? TEXTS.proposalsText(pending.count)
            : [TEXTS.deleteText, pending.count === 0 ? '' : TEXTS.deleteProposals(pending.count)]
                .filter(Boolean)
                .join(' ')
        }
        confirmLabel={pending.kind === 'delete' ? TEXTS.deleteValue : TEXTS.retireAnyway}
        confirmIcon={<Glyph name="check" />}
        onConfirm={() => {
          setPending(undefined);
          if (pending.kind === 'delete') {
            void remove(pending.value, pending.name);
          } else {
            pending.then();
          }
        }}
      />
    );

  return {
    askRetire,
    askDelete: (value, name) => {
      counting(value, (count) => {
        setPending({ kind: 'delete', value, name, count });
      });
    },
    dialog,
  };
}
