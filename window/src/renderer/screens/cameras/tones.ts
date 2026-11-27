/**
 * The badge tone of each camera state, as frame 54:4113 colours it, and the glyph of each event,
 * as frames 688:93313 and 691:94529 draw it.
 *
 * The badge always writes the state's name, and the event's row its name, so neither the tone
 * nor the glyph carries the meaning alone (D-1106).
 */

import { BadgeTone } from '../../components/Badge.tsx';
import type { GlyphName } from '../../components/icons.tsx';
import type { CameraEventKind, CameraState } from './camera-view.ts';

/** The tone of each state's badge. */
export const STATE_TONES: Readonly<Record<CameraState, BadgeTone>> = {
  Deployed: BadgeTone.Success,
  Registered: BadgeTone.Neutral,
  Faulty: BadgeTone.Error,
  Lost: BadgeTone.Error,
  Retired: BadgeTone.Neutral,
};

/**
 * The glyph of each event in the history. The frames draw a retrieval that works with a ticked
 * circle, one that fails with a warning, a loss with a warning circle and a write-off with a
 * prohibition sign; the other events take the glyph of the result they share with one of these.
 */
export const EVENT_GLYPHS: Readonly<Record<CameraEventKind, GlyphName>> = {
  registered: 'plus',
  'retrieved and working': 'check-circle',
  'retrieved and failed': 'warning',
  'not found at a visit': 'warning-circle',
  lost: 'warning-circle',
  stolen: 'warning-circle',
  'fails a check before going out': 'warning',
  repaired: 'check-circle',
  'written off': 'prohibit',
  'withdrawn from use': 'prohibit',
  recovered: 'check-circle',
  'recovered damaged': 'warning',
  correction: 'arrow-u-up-left',
};
