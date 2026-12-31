/**
 * What the frame shows in place of the screen while it cannot act: the first reading of the
 * person who uses PACHA has not come yet, the checks of the opening still run, or no core
 * answers.
 *
 * The screens say «Falta saber quién eres» only for a computer with no person. While the window
 * does not know that, the frame says so itself, so a person never reads that line by mistake
 * while the core starts. The Figma draws none of the three states, so all use the design
 * system's empty state (D-1117).
 */

import type { ReactNode } from 'react';

import { type SignedInPerson, SignInKind, type SignInState } from '../api/sign-in.tsx';
import { EmptyState } from '../components/EmptyState.tsx';
import { Glyph } from '../components/icons.tsx';
import type { Opening } from './opening-checks.ts';
import { OPENING_TEXTS } from './opening-texts.ts';
import './sign-in-hold.css';

/** The texts of the sign-in's two states, in the words that the background work's pill uses. */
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
 * @returns The wait or the news that no core answers; none for a known person, or for no
 *     person, whom the application sends to the sign-up.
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

/**
 * Chooses what takes the screen's place while the checks of the opening run.
 *
 * @param person - The person whom the window knows, whose screens the checks hold.
 * @param opening - Where the checks stand.
 * @returns The wait or the news that no core answers; none for no person or checks that ended.
 */
export function holdForOpening(person: SignedInPerson | undefined, opening: Opening): ReactNode {
  if (person === undefined || opening.kind === 'done') {
    return undefined;
  }
  return opening.kind === 'no-answer' ? (
    <SignInHold icon="wifi-slash" {...HOLD.unavailable} />
  ) : (
    <SignInHold icon="spinner" {...OPENING_TEXTS.checking} />
  );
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
