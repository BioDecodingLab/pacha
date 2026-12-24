/**
 * The pure rules of what the hand-back dialog says (UC-05): what the person loses, and how an
 * assignment that already closed closed.
 */
import type { components } from '../../../shared/api/schema.ts';
import { sizeWords } from '../take-a-batch/take-flow.ts';
import {
  CLOSING_TEXTS,
  type HandBackReason,
  LOSS_TEXTS,
  REASON_TEXTS,
  STATE_TEXTS,
  TEXTS,
  TIME_RAN_OUT,
} from './texts.ts';

export type HandBackPreview = components['schemas']['HandBackPreview'];
export type ClosingView = components['schemas']['ClosingView'];

/** Whether the batch is of sequences to annotate or of fields to review (UC-05 V2). */
export type BatchKindShown = 'annotation' | 'review';

/**
 * What the screen under the dialog holds open. Only the window knows it, so the core's preview
 * cannot say which sequence or field is open (UC-05 step 1).
 */
export type OpenWork =
  | {
      readonly kind: 'sequence';
      readonly sequence: string;
      /** Its place in the batch, from 1, or undefined while the count is unread. */
      readonly number: number | undefined;
    }
  | { readonly kind: 'field'; readonly field: string }
  | { readonly kind: 'none' };

/**
 * The sentences of the box «Se pierde», and the link back to what she would lose (UC-05 V3).
 * `detail` and `finishFirst` are null when nothing is lost.
 */
export interface Loss {
  readonly summary: string;
  readonly detail: string | null;
  readonly finishFirst: string | null;
}

/**
 * Says what she loses: the work on what she has open and on what she set aside (D-483).
 *
 * The core gives identifiers and no numbers for what she set aside, so the box counts them. The
 * open sequence or field leaves that count when she also set it aside, so it counts once.
 *
 * @param kind - The kind of batch.
 * @param preview - What the core says she set aside.
 * @param open - What the screen under the dialog holds open.
 * @returns The sentences of the box.
 */
export function lossOf(kind: BatchKindShown, preview: HandBackPreview, open: OpenWork): Loss {
  const review = kind === 'review';
  const words = LOSS_TEXTS[kind];
  const openOwn =
    open.kind === 'field' ? open.field : open.kind === 'sequence' ? open.sequence : null;
  const openId = openOwn ?? (review ? preview.open_field : preview.open_sequence);
  const aside = (review ? preview.set_aside_fields : preview.set_aside).filter(
    (id) => id !== openId,
  ).length;
  const parts: string[] = [];
  if (openId !== null) {
    parts.push(words.open(open.kind === 'sequence' ? open.number : undefined));
  }
  if (aside > 0) {
    parts.push(words.aside(aside));
  }
  if (parts.length === 0) {
    return { summary: TEXTS.nothingLost, detail: null, finishFirst: null };
  }
  const total = aside + (openId === null ? 0 : 1);
  return {
    summary: TEXTS.lossList(parts),
    detail: words.detail(total),
    finishFirst: words.finishFirst(total),
  };
}

const DAY = new Intl.DateTimeFormat('es', { day: 'numeric', month: 'long' });
const CLOCK = new Intl.DateTimeFormat('es', { hour: '2-digit', minute: '2-digit' });

const isReason = (text: string): text is HandBackReason => Object.hasOwn(REASON_TEXTS, text);

/** One piece of a sentence, in bold or not. */
export interface Piece {
  readonly text: string;
  readonly bold: boolean;
}

const plain = (text: string): Piece => ({ text, bold: false });
const bold = (text: string): Piece => ({ text, bold: true });

// A reason of a hand-back is one of the fixed reasons; a coordinator's reason for a
// reassignment or a cancellation is her own words, so it shows quoted.
function whyOf(reason: string | null): string {
  if (reason === null) {
    return '';
  }
  if (reason === TIME_RAN_OUT) {
    return CLOSING_TEXTS.timeRanOut;
  }
  return isReason(reason)
    ? CLOSING_TEXTS.handBackReason(REASON_TEXTS[reason])
    : CLOSING_TEXTS.otherReason(reason);
}

/**
 * Says how her assignment closed, when, and why (UC-05 E2).
 *
 * @param code - The batch's code, or undefined when the screen does not know it.
 * @param closing - The closing that the core gave.
 * @returns The sentences of the notice, with the batch code and the state in bold.
 */
export function closingSentence(code: string | undefined, closing: ClosingView): readonly Piece[] {
  const at = new Date(closing.closed_at);
  const batch =
    code === undefined ? [plain(CLOSING_TEXTS.unnamed)] : [plain(CLOSING_TEXTS.of), bold(code)];
  const when = CLOSING_TEXTS.when(DAY.format(at), CLOCK.format(at));
  return [
    plain(CLOSING_TEXTS.lead),
    ...batch,
    plain(CLOSING_TEXTS.closedAs),
    bold(STATE_TEXTS[closing.state]),
    plain(`${when}${whyOf(closing.reason)}${CLOSING_TEXTS.end}`),
  ];
}

/**
 * Says how much room the media of the batch freed, or undefined for none to speak of.
 *
 * @param bytes - The size that left her local store.
 * @returns For example «1,8 GB».
 */
export function freedWords(bytes: number): string | undefined {
  return bytes > 0 ? sizeWords(bytes) : undefined;
}

/**
 * Tells whether the reason and note may hand the batch back (UC-05 E3).
 *
 * @param reason - The reason that she chose, or undefined for none.
 * @param note - The note as she typed it.
 * @returns True with a reason, and with a note when the reason is another reason.
 */
export function mayHandBack(reason: HandBackReason | undefined, note: string): boolean {
  if (reason === undefined) {
    return false;
  }
  return reason !== 'another reason' || note.trim() !== '';
}
