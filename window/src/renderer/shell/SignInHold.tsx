/**
 * What the frame shows in place of the screen while it cannot act: the first reading of the
 * person who uses PACHA has not come yet, or no core answers.
 *
 * The screens say «Falta saber quién eres» only for a computer with no person. While the window
 * does not know that, the frame says so itself, so a person never reads that line by mistake
 * while the core starts. The Figma draws neither state, so both use the design system's empty
 * state (D-1117).
 */

import type { ReactNode } from 'react';

import { SignInKind, type SignInState } from '../api/sign-in.tsx';
import { EmptyState } from '../components/EmptyState.tsx';
import { Glyph } from '../components/icons.tsx';
import './sign-in-hold.css';

/** The texts of the two states, in the words that the pill of the background work uses. */
export const HOLD = {
  loading: {
    title: 'Buscando quién usa PACHA',
    text: 'PACHA lee quién usa esta computadora.',
  },
  unavailable: {
    title: 'PACHA todavía no responde',
    text: 'Esta pantalla aparece en cuanto el núcleo de PACHA arranque. PACHA lo intenta otra vez sola.',
  },
} as const;

/**
 * Chooses what takes the screen's place.
 *
 * @param state - What the window knows of the person.
 * @returns The wait or the news that no core answers; none for a known person or no person,
 *     whom the screens handle themselves.
 */
export function holdFor(state: SignInState): ReactNode {
  switch (state.kind) {
    case SignInKind.Loading:
      return <SignInHold icon="spinner" {...HOLD.loading} />;
    case SignInKind.Unavailable:
      return <SignInHold icon="wifi-slash" {...HOLD.unavailable} />;
    case SignInKind.NoPerson:
    case SignInKind.Known:
      return undefined;
  }
}

interface SignInHoldProps {
  readonly icon: 'spinner' | 'wifi-slash';
  readonly title: string;
  readonly text: string;
}

function SignInHold({ icon, title, text }: SignInHoldProps): ReactNode {
  // The status role makes a screen reader read the change from the wait to the news that no
  // core answers.
  return (
    <div className="sign-in-hold" role="status">
      <EmptyState icon={<Glyph name={icon} />} title={title} headingLevel={1}>
        {text}
      </EmptyState>
    </div>
  );
}
