/**
 * The frame of the founding screens: the forest brand panel with the stages, and the card on the
 * mist background, as the Figma frames «Fundar la organización» draw them (D-1117).
 *
 * The brand panel stays plain «Marca/bosque»: the tapir photo appears only once the organisation
 * grants it in writing (D-1082, D-1113).
 */

import { type ReactNode, useId } from 'react';

import lockupUrl from '../../assets/pacha-lockup.png';
import { Glyph } from '../../components/icons.tsx';
import { FOUNDING_TEXTS } from './texts.ts';
import './founding.css';

/** What the frame shows. */
export interface FoundingLayoutProps {
  /**
   * The current stage of the brand panel's list, counted from 0. A card without stages, such as
   * the one that replaces the client, gives none and the panel shows no list.
   */
  readonly stage?: number | undefined;
  /**
   * The names of the stages and their list's accessible name; the founding's by default. The
   * sign-up screens give their own three stages (frame 49:1861).
   */
  readonly stages?: { readonly label: string; readonly names: readonly string[] } | undefined;
  /** The card of the current step. */
  readonly children: ReactNode;
}

/**
 * Draws the brand panel and the card's place.
 *
 * @param props - The current stage, if the card belongs to the founding, and the card.
 * @returns The two halves of the window.
 */
export function FoundingLayout({
  stage,
  stages = { label: FOUNDING_TEXTS.stagesLabel, names: FOUNDING_TEXTS.stages },
  children,
}: FoundingLayoutProps): ReactNode {
  const stagesId = useId();
  return (
    <div className="founding">
      <header className="founding__brand">
        <img className="founding__lockup" src={lockupUrl} alt="PACHA" width={270} height={90} />
        <p className="founding__tagline">{FOUNDING_TEXTS.tagline}</p>
        {stage === undefined ? null : (
          <>
            <p id={stagesId} className="visually-hidden">
              {stages.label}
            </p>
            <ol className="founding__stages" aria-labelledby={stagesId}>
              {stages.names.map((label, index) => (
                <Stage key={label} label={label} number={index + 1} position={index - stage} />
              ))}
            </ol>
          </>
        )}
      </header>
      <main className="founding__main">{children}</main>
    </div>
  );
}

interface StageProps {
  readonly label: string;
  readonly number: number;
  /** Below 0 for a stage done, 0 for the current one, above 0 for one still ahead. */
  readonly position: number;
}

function Stage({ label, number, position }: StageProps): ReactNode {
  const done = position < 0;
  const current = position === 0;
  const state = done ? 'done' : current ? 'current' : 'ahead';
  return (
    <li
      className={`founding__stage founding__stage--${state}`}
      aria-current={current ? 'step' : undefined}
    >
      <span className="founding__stage-badge" aria-hidden="true">
        {done ? <Glyph name="check" /> : number}
      </span>
      <span className="founding__stage-label">{label}</span>
      {/* The tick and the colours show the stage's state; the words tell a screen reader the
          same, since colour never carries a meaning alone (D-1106). */}
      {done ? <span className="visually-hidden">, {FOUNDING_TEXTS.stageDone}</span> : null}
    </li>
  );
}
