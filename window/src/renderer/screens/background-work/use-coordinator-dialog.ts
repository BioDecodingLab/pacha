/**
 * The rules of the dialog «Avisos para coordinadoras»: when it opens, which cards it holds and
 * when it closes (UC-10 V6, E9.1, E10, E12, E15, E18, E23, E27).
 */

import { useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { acknowledgedRefusals, acknowledgeRefusal } from './acknowledged-refusals.ts';
import type { CoordinatorCard } from './CoordinatorDialog.tsx';
import { noticeWords, type NoticeWords, type WordsContext } from './notice-kinds.ts';
import { type RefusedFile, refusedFileWords } from './refused-acts.ts';

type Notice = components['schemas']['Notice'];

/**
 * The dialog: not yet decided while the lists load, then open with every card unread or closed,
 * or open on one notice that «Revisar el acceso» asked for.
 */
type DialogState =
  | { readonly open: 'pending' | 'closed' | 'cards' }
  | { readonly open: 'review'; readonly notice: string };

/** What the dialog's rules read and do. */
export interface CoordinatorDialogInput {
  /** The coordinator, or undefined for a member who is none, who gets no card. */
  readonly coordinator: string | undefined;
  readonly notices: readonly Notice[];
  /** Whether the core answered both lists, so the dialog can decide whether to open. */
  readonly settled: boolean;
  readonly files: readonly RefusedFile[];
  readonly context: WordsContext;
  /** Marks one notice read through the core. */
  readonly markRead: (notice: string) => void;
}

/** What the screen needs of the dialog. */
export interface CoordinatorDialogRules {
  /** The cards of the open dialog; none while it is closed. */
  readonly cards: readonly CoordinatorCard[];
  /** Opens the card of one notice. */
  readonly review: (notice: string) => void;
  readonly close: () => void;
}

/**
 * Keeps the state of the coordinators' dialog and builds its cards.
 *
 * @param input - The person, the lists, the words and the mark of reading.
 * @returns The cards and the acts that open and close the dialog.
 */
export function useCoordinatorDialog({
  coordinator,
  notices,
  settled,
  files,
  context,
  markRead,
}: CoordinatorDialogInput): CoordinatorDialogRules {
  const [acknowledged, setAcknowledged] = useState<ReadonlySet<string>>(new Set());
  const [dialog, setDialog] = useState<DialogState>({ open: 'pending' });
  const readFiles =
    coordinator === undefined
      ? acknowledged
      : new Set([...acknowledgedRefusals(coordinator), ...acknowledged]);

  const cardOf = (notice: Notice, id: string, words: NoticeWords): CoordinatorCard => ({
    id,
    title: words.title,
    detail: words.more === undefined ? words.detail : `${words.detail} ${words.more}`,
    onUnderstood: () => {
      if (!notice.read) {
        markRead(id);
      }
      if (dialog.open === 'review') {
        setDialog({ open: 'closed' });
      }
    },
  });
  const cards: CoordinatorCard[] = [];
  if (coordinator !== undefined) {
    for (const notice of notices) {
      const words = noticeWords(notice, context);
      const reviewed = dialog.open === 'review' && notice.notice === dialog.notice;
      const waits = dialog.open !== 'review' && !notice.read && words?.card === true;
      if (words !== undefined && notice.notice !== null && (reviewed || waits)) {
        cards.push(cardOf(notice, notice.notice, words));
      }
    }
    if (dialog.open !== 'review') {
      for (const file of files.filter((each) => !readFiles.has(each.id))) {
        cards.push({
          id: file.id,
          ...refusedFileWords(file, context),
          onUnderstood: () => {
            setAcknowledged(acknowledgeRefusal(coordinator, file.id));
          },
        });
      }
    }
  }
  // The dialog opens once, on the first lists that the core answers, so a notice that arrives
  // later shows as a row and never takes the screen from her. It closes with its last card,
  // whether she understood it or a list dropped it, and at once when those lists hold none.
  if (dialog.open === 'pending' && coordinator !== undefined && settled) {
    setDialog({ open: 'cards' });
  }
  if (dialog.open !== 'pending' && dialog.open !== 'closed' && cards.length === 0) {
    setDialog({ open: 'closed' });
  }
  return {
    cards: dialog.open === 'cards' || dialog.open === 'review' ? cards : [],
    review: (notice) => {
      setDialog({ open: 'review', notice });
    },
    close: () => {
      setDialog({ open: 'closed' });
    },
  };
}
