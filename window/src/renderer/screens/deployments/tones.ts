/**
 * The colour of each state of a deployment, as the Figma draws the badges of frames 54:3303 and
 * 718:100093: Active green, Ended amber, Ingested blue and Archived grey (D-1117). The badge's
 * text carries the meaning, so colour never tells it alone (D-1106).
 */

import { BadgeTone } from '../../components/Badge.tsx';
import type { DeploymentState } from './deployment-view.ts';

/** The tone of each state's badge. */
export const STATE_TONES: Readonly<Record<DeploymentState, BadgeTone>> = {
  Active: BadgeTone.Success,
  Ended: BadgeTone.Warning,
  Ingested: BadgeTone.Info,
  Archived: BadgeTone.Neutral,
};
