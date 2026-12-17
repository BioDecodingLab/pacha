/**
 * The rules of the confidentiality commitment that the founder writes from the checklist, apart
 * from React (UC-46 main.4, D-959, D-992).
 *
 * The core saves the text with `write_confidentiality_commitment`, which refuses a text of white
 * space alone (P2 of its contract). The dialog keeps its action off for such a text, so the
 * founder never sends it, and words every other way that the command can end without a record.
 */

import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import { COMMITMENT_TEXTS } from './texts.ts';

/** The key by which the core names the checklist step that this dialog completes (D-813). */
export const COMMITMENT_STEP = 'WriteConfidentialityCommitment';

type FailedCommitment = Exclude<
  OperationResult<'/synchronisation/write_confidentiality_commitment'>,
  { readonly outcome: typeof CallOutcome.Done }
>;

/**
 * Tells whether a text holds no character beyond white space, which P2 of the command refuses.
 *
 * @param text - What the founder typed.
 * @returns True when the text is empty or white space alone.
 */
export function isBlank(text: string): boolean {
  return text.trim() === '';
}

// A 503 names its reason, and the reasons that a write to the shared folder can meet each get
// their own sentence (B1 of the command). Any other reason is a core that does not run.
function unavailableText(reason: string): string {
  switch (reason) {
    case 'CloudStoreUnavailable':
      return COMMITMENT_TEXTS.failure.storeSilent;
    case 'TrustedTimeUnknown':
      return COMMITMENT_TEXTS.failure.timeUnknown;
    case 'SecureStoreUnavailable':
      return COMMITMENT_TEXTS.failure.keyUnavailable;
    default:
      return COMMITMENT_TEXTS.failure.noCore;
  }
}

/**
 * Says why the command ended without a record, in the dialog's words.
 *
 * Every sentence but the one for a fault says that PACHA saved nothing, since each refusal of
 * the contract leaves no record. A fault of the core, 500 or 501, leaves that open, so its
 * sentence makes no such promise.
 *
 * @param result - The call that did not give a 204.
 * @returns The sentence that the dialog shows above its buttons.
 */
export function commitmentFailure(result: FailedCommitment): string {
  if (result.outcome !== CallOutcome.Refused) {
    return COMMITMENT_TEXTS.failure.noCore;
  }
  const { refusal } = result;
  switch (refusal.status) {
    case 403:
      return COMMITMENT_TEXTS.failure.role;
    case 404:
      return COMMITMENT_TEXTS.failure.unknownPerson;
    case 422:
      return COMMITMENT_TEXTS.failure.blank;
    case 503:
      return unavailableText(refusal.body.exception);
    case 507:
      return COMMITMENT_TEXTS.failure.storeRefuses;
    case 500:
    case 501:
      return COMMITMENT_TEXTS.failure.fault;
  }
}
