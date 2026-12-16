/**
 * The rule that makes an install wait (D-592).
 *
 * PACHA installs a version at the next start, so nothing runs when it installs. The person may
 * also ask to restart at once, and PACHA then installs only when no exchange runs and no page
 * holds work that is not saved. A restart in the middle of an exchange would cut it short, and a
 * restart with an open form would lose what the person typed. Other work that still runs, such as
 * an import or a training run, does not stop a restart: the offer warns the person first, and the
 * person decides (UC-10 V5.2).
 */

import { UpdateWait } from '../shared/bridge.ts';

/** What the main process knows about the work that a restart would cut. */
export interface WorkState {
  /** Whether the core runs an exchange of records now (`list_background_tasks`). */
  readonly exchangeRunning: boolean;
  /** Whether a page of the window holds work that is not saved. */
  readonly unsavedWork: boolean;
}

/** The rule's answer. */
export type InstallDecision =
  { readonly install: true } | { readonly install: false; readonly waitingFor: UpdateWait };

/**
 * Decides whether PACHA may install now.
 *
 * @param state - The exchange that runs and the work that is not saved.
 * @returns That the install may go on, or the first reason to wait. A running exchange comes
 *   first, since it ends by itself and the person's own work does not.
 */
export function decideInstall(state: WorkState): InstallDecision {
  if (state.exchangeRunning) {
    return { install: false, waitingFor: UpdateWait.ExchangeRunning };
  }
  if (state.unsavedWork) {
    return { install: false, waitingFor: UpdateWait.UnsavedWork };
  }
  return { install: true };
}
