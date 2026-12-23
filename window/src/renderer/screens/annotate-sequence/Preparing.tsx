/**
 * What the screen shows while this computer still prepares a sequence: the ring above the stage,
 * the card of the stages in the panel and the band at the foot of the stage (UC-02 E7; Figma
 * frame 143:14526).
 */

import type { ReactNode } from 'react';

import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { durationSeconds } from './preview-rules.ts';
import { PREPARING_TEXTS } from './proposal-texts.ts';
import type { PreparationProgress } from './use-shown-sequence.ts';

import './proposals.css';

/**
 * Names the stage that runs and how far the preparation has got.
 *
 * @param progress - The stages of the preparation.
 * @returns Text such as «2 de 6: pistas».
 */
export function stepOf(progress: PreparationProgress): string {
  const running = progress.stages.find((stage) => !stage.done);
  const done = progress.stages.filter((stage) => stage.done).length;
  return running === undefined
    ? ''
    : PREPARING_TEXTS.step(done + 1, progress.stages.length, running.stage);
}

/** Draws the ring above the stage. */
export function PreparingRing({ progress }: { readonly progress: PreparationProgress }): ReactNode {
  return (
    <p className="preparing-ring" role="status">
      <Glyph name="spinner" />
      {PREPARING_TEXTS.ring(stepOf(progress))}
    </p>
  );
}

/** Draws the band at the foot of the stage. */
export function PreparingBand(): ReactNode {
  return (
    <p className="preparing-band">
      <Glyph name="download" />
      {PREPARING_TEXTS.band}
    </p>
  );
}

/**
 * Turns the usual time of the stage that runs into words.
 *
 * @param duration - An ISO 8601 duration, such as «PT15S».
 * @returns Text such as «unos 15 s», or an empty text for a duration that is not of seconds or
 *   minutes.
 */
export function usualText(duration: string): string {
  const seconds = Math.round(durationSeconds(duration));
  if (seconds === 0) {
    return '';
  }
  return seconds < 90
    ? `unos ${String(seconds)}\u00a0s`
    : `unos ${String(Math.round(seconds / 60))}\u00a0min`;
}

/** Draws the card that lists the stages, each with what it does and where it stands. */
export function PreparingCard({ progress }: { readonly progress: PreparationProgress }): ReactNode {
  const running = progress.stages.find((stage) => !stage.done);
  return (
    <section
      className="answer-card answer-card--lifted"
      aria-label={PREPARING_TEXTS.cardTitle}
      data-guide="proposals"
    >
      <CardHeader
        title={PREPARING_TEXTS.cardTitle}
        subtitle={PREPARING_TEXTS.cardSubtitle(stepOf(progress))}
        icon={<Glyph name="sparkle" />}
        iconTone={TileTone.Violet}
      />
      <ol className="preparing__stages">
        {progress.stages.map((stage, at) => {
          const { name, line } = PREPARING_TEXTS.stage(stage.stage);
          const state = stage.done
            ? PREPARING_TEXTS.done
            : stage === running
              ? PREPARING_TEXTS.running
              : PREPARING_TEXTS.waiting;
          const glyph = stage.done
            ? 'check-circle'
            : stage === running
              ? 'arrows-clockwise'
              : 'circle-dashed';
          return (
            <li
              key={stage.stage}
              className={
                stage.done || stage === running
                  ? 'preparing__stage preparing__stage--reached'
                  : 'preparing__stage'
              }
            >
              <Glyph name={glyph} />
              <span>
                <strong>
                  {at + 1}. {name}
                </strong>{' '}
                · {line}
                <span className="visually-hidden">: {state}</span>
              </span>
            </li>
          );
        })}
      </ol>
      <p className="preparing__note">
        <Glyph name="info" />
        {PREPARING_TEXTS.note(running === undefined ? '' : usualText(running.usual_duration))}
      </p>
    </section>
  );
}
