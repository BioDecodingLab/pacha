/**
 * The amber band of a refusal or of an act that saved nothing (frames 944:154696 and
 * 944:155238).
 */
import type { ReactNode } from 'react';

import { Glyph, type GlyphName } from '../../components/icons.tsx';

export interface EscalationBandProps {
  /** The icon, which only decorates: the words carry the meaning (D-1106). */
  readonly glyph: GlyphName;
  /** An alert interrupts a screen reader, and a status waits for it. */
  readonly role: 'alert' | 'status';
  readonly children: ReactNode;
}

/**
 * Draws a band.
 *
 * @param props - Its icon, how a screen reader hears it and its lines.
 * @returns The band.
 */
export function EscalationBand({ glyph, role, children }: EscalationBandProps): ReactNode {
  return (
    <div className="escalation__warning" role={role}>
      <Glyph name={glyph} />
      <div>{children}</div>
    </div>
  );
}
