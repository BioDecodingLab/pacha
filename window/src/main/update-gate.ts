/**
 * The rule that makes an install wait (D-592).
 *
 * PACHA installs a version at the next start, so nothing runs when it installs. The person may
 * also ask to restart at once, and PACHA then installs only when no exchange and no other work
 * runs and no page holds work that is not saved. A restart in the middle of an exchange would cut
 * it short, and a restart with an open form would lose what the person typed.
 */

import { UpdateWait } from '../shared/bridge.ts';

/** What the main process knows about the work that a restart would cut. */
export interface WorkState {
  /** The tasks that run in the core now, an exchange among them (`get_update_offer`). */
  readonly backgroundWorkRunning: number;
  /** Whether a page of the window holds work that is not saved. */
  readonly unsavedWork: boolean;
}

/** The rule's answer. */
export type InstallDecision =
  { readonly install: true } | { readonly install: false; readonly waitingFor: UpdateWait };

/**
 * Decides whether PACHA may install now.
 *
 * @param state - The work that runs and the work that is not saved.
 * @returns That the install may go on, or the first reason to wait. Running work comes first,
 *   since it ends by itself and the person's own work does not.
 */
export function decideInstall(state: WorkState): InstallDecision {
  if (state.backgroundWorkRunning > 0) {
    return { install: false, waitingFor: UpdateWait.WorkRunning };
  }
  if (state.unsavedWork) {
    return { install: false, waitingFor: UpdateWait.UnsavedWork };
  }
  return { install: true };
}
