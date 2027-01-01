/**
 * The control that raises the count of a species above its tracks, for a group too large to box
 * one by one (UC-02 step 3, E5; Figma frame 305:39864).
 *
 * PACHA counts the tracks and she never types that count. «Es un grupo más grande» starts a count
 * one above the tracks, and the stepper then moves it up or down, never below that. «Volver a
 * contar las pistas» takes the raise away. Both are links drawn as the frame draws «Es un grupo
 * más grande»: underlined text of 13 px and weight 700 in green, flush with the box's text.
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import { ANSWER_TEXTS } from './answer-texts.ts';

/** What the control needs. */
export interface RaiseCountProps {
  /** The name of the count field, such as «Cuántos». */
  readonly field: string;
  /** The species' name, which tells two controls apart. */
  readonly species: string;
  /** How many animals she answered with the species. */
  readonly tracks: number;
  /** The count that the answer holds now: the tracks, or what she raised above them. */
  readonly count: number;
  /**
   * Called with the count she gives; a count that does not pass the tracks takes the raise away.
   * The keys of one typed number share a gesture, so undo takes the whole number back (D-296).
   */
  readonly onCountChange: (count: number, gesture?: symbol) => void;
}

/**
 * Draws the link that raises the count, or the stepper while the count is raised.
 *
 * The focus follows the change: the stepper's box takes it when the raise starts, and the link
 * takes it back when the raise ends, since the control she used has left the page.
 *
 * @param props - The names, the tracks, the count and the handler.
 * @returns The link or the stepper.
 */
export function RaiseCount({
  field,
  species,
  tracks,
  count,
  onCountChange,
}: RaiseCountProps): ReactNode {
  const raised = count > tracks;
  const root = useRef<HTMLDivElement | null>(null);
  const changed = useRef(false);
  // What she typed in the box, until she leaves it: a half-typed number never moves the count.
  const [typed, setTyped] = useState<string | undefined>(undefined);
  const typing = useRef<symbol | undefined>(undefined);
  useEffect(() => {
    if (changed.current) {
      changed.current = false;
      root.current
        ?.querySelector<HTMLElement>(raised ? '[data-raised-control]' : '[data-raise-link]')
        ?.focus();
    }
  }, [raised]);
  const toggle = (): void => {
    changed.current = true;
    setTyped(undefined);
    onCountChange(raised ? tracks : tracks + 1);
  };
  const step = (by: -1 | 1): void => {
    setTyped(undefined);
    if (by === 1 || count > tracks + 1) {
      onCountChange(count + by);
    }
  };
  return (
    <div ref={root} className="answer-count">
      {raised ? (
        <div
          className="answer-count__stepper"
          role="group"
          aria-label={ANSWER_TEXTS.raisedCountLabel(field, species)}
        >
          <button
            type="button"
            className="answer-count__step"
            aria-label={ANSWER_TEXTS.lowerCount}
            aria-disabled={count <= tracks + 1}
            onClick={() => {
              step(-1);
            }}
          >
            −
          </button>
          <input
            type="number"
            inputMode="numeric"
            className="answer-count__input"
            aria-label={field}
            data-raised-control
            min={tracks + 1}
            step={1}
            value={typed ?? String(count)}
            onChange={(event) => {
              const text = event.target.value;
              setTyped(text);
              const number = Number(text);
              if (text !== '' && Number.isInteger(number) && number > tracks) {
                typing.current ??= Symbol('typed count');
                onCountChange(number, typing.current);
              }
            }}
            onBlur={() => {
              typing.current = undefined;
              setTyped(undefined);
            }}
          />
          <button
            type="button"
            className="answer-count__step"
            aria-label={ANSWER_TEXTS.raiseCount}
            onClick={() => {
              step(1);
            }}
          >
            +
          </button>
        </div>
      ) : null}
      <button type="button" className="answer-count__link" data-raise-link onClick={toggle}>
        {raised ? ANSWER_TEXTS.backToTracks : ANSWER_TEXTS.biggerGroup}
      </button>
    </div>
  );
}
