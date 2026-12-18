/**
 * The badge tone of each model state, as frame 60:4739 colours it: «Actual» green, «Aceptado»
 * blue, «Reemplazado» grey and «Rechazado» red.
 *
 * The badge always writes the state's name, so the tone never carries the meaning alone (D-1106).
 */

import { BadgeTone } from '../../components/Badge.tsx';
import type { ModelState } from './model-view.ts';

/**
 * The tone of each state's badge. The frame draws no «Registrado» row, so that state takes the
 * amber of something that waits for an expert's judgement (D-1117).
 */
export const STATE_TONES: Readonly<Record<ModelState, BadgeTone>> = {
  Current: BadgeTone.Success,
  Accepted: BadgeTone.Info,
  Registered: BadgeTone.Warning,
  Superseded: BadgeTone.Neutral,
  Rejected: BadgeTone.Error,
};
