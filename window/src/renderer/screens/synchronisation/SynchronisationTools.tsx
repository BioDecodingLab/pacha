/**
 * The pill of the top bar, «Navegación/Sincronización» [395:691], and the dialog that it opens
 * (UC-10 main, V1 to V3, E1 to E3, E7, E11, E12, E14).
 *
 * The pill says at a glance whether the computer is synchronised, what waits in the outbox and
 * whether the cloud cannot be reached or is full, so a person who annotates offline knows that
 * her answers wait (UC-10 E1, D-594). It sits in the top bar of every screen.
 */

import { type ReactNode, useState } from 'react';

import type { Role } from '../../api/sign-in.tsx';
import { pillOf } from './dialog-content.ts';
import { SynchronisationDialog } from './SynchronisationDialog.tsx';
import { SyncGlyph } from './glyphs.tsx';
import { PILL } from './texts.ts';
import { Phase, useExchange } from './use-exchange.ts';
import './synchronisation.css';

/** What the pill needs besides the core. */
export interface SynchronisationToolsProps {
  /**
   * The roles of the person's grants in force now, which tell whether she may read the outbox,
   * her notices and her open assignments.
   */
  readonly roles: readonly Role[];
  /** The present, which decides whether a time names its day; tests and stories fix it. */
  readonly now?: Date | undefined;
}

/**
 * Draws the pill and its dialog.
 *
 * @param props - The person's roles and the present.
 * @returns The pill and the dialog, or nothing before a person has entered with her account.
 */
export function SynchronisationTools({ roles, now }: SynchronisationToolsProps): ReactNode {
  const exchange = useExchange(roles);
  const [open, setOpen] = useState(false);
  if (exchange.phase === Phase.NoPerson) {
    return null;
  }
  const pill = pillOf(exchange.facts, exchange.working);
  return (
    <>
      <button
        type="button"
        className={`sync-pill sync-pill--${pill.tone}`}
        aria-haspopup="dialog"
        onClick={() => {
          // The answers may be a few minutes old when the person opens the dialog, so it reads
          // them again as it opens. Radix calls onOpenChange only for the changes that it asks
          // for itself, such as Escape, so the pill's own click does the reading.
          exchange.refresh();
          setOpen(true);
        }}
      >
        <span
          className={pill.working ? 'sync-pill__icon sync-pill__icon--working' : 'sync-pill__icon'}
          aria-hidden="true"
        >
          <SyncGlyph name={pill.glyph} />
        </span>
        <span className="sync-pill__text">{pill.text}</span>
        <span className="visually-hidden">{`. ${PILL.opens}`}</span>
      </button>
      <SynchronisationDialog open={open} exchange={exchange} onOpenChange={setOpen} now={now} />
    </>
  );
}
