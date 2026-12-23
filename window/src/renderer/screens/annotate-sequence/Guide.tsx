/**
 * The guide of a first sequence: one part of the work at a time, with a card that points at its
 * place on the screen and names its keys (UC-02 V18; Figma frames 142:14182, 142:14587,
 * 142:14999, 142:15411 and 520:92511).
 *
 * The guide is a Radix Primitives dialog, which keeps the focus on the card and closes on Esc,
 * as «Saltar la guía» does (D-1106).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useCallback, useRef, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { cardPlace, clearOf, type Rect, visiblePart } from './guide-place.ts';
import { GUIDE_TEXTS, type GuidePartName } from './proposal-texts.ts';

import './guide.css';

/** The mark that each part of the screen carries, so the card finds its place. */
export const GUIDE_TARGETS: Readonly<Record<GuidePartName, string>> = {
  Media: 'media',
  Tracks: 'tracks',
  ModelProposals: 'proposals',
  Timeline: 'timeline',
  Answer: 'answer',
};

/** What the guide needs. */
export interface GuideProps {
  /** The parts that apply to the batch, in the order of the screen; at least one. */
  readonly parts: readonly GuidePartName[];
  /** Ends the guide, whether she reads it all or skips it. */
  readonly onClose: () => void;
  /** Where the focus goes once the guide closes. */
  readonly returnTo: () => HTMLElement | null;
}

// The footer of the panel where it can lie over an element: never over itself, over what it holds
// or over what holds it.
function footerOver(element: Element): Element | undefined {
  const footer = document.querySelector(`[data-guide="${GUIDE_TARGETS.Answer}"]`);
  return footer === null || element.contains(footer) || footer.contains(element)
    ? undefined
    : footer;
}

// The least scroll can leave a card at the foot of the window, under the footer that stays there
// in one column, so the frame would have nothing to point at. Its top then goes to the top.
function bringIntoView(element: Element): void {
  element.scrollIntoView({ block: 'nearest' });
  const footer = footerOver(element);
  const place = element.getBoundingClientRect();
  if (footer !== undefined && clearOf(place, footer.getBoundingClientRect()) !== place) {
    element.scrollIntoView({ block: 'start' });
  }
}

// The part of an element that shows: a card taller than its panel runs under the footer, and the
// frame of the guide would cover the footer with it.
function shownPlace(element: Element): Rect | undefined {
  const { left, top, width, height } = element.getBoundingClientRect();
  let place: Rect | undefined = width === 0 ? undefined : { left, top, width, height };
  for (
    let box = element.parentElement;
    box !== null && place !== undefined;
    box = box.parentElement
  ) {
    if (['auto', 'scroll'].includes(getComputedStyle(box).overflowY)) {
      place = visiblePart(place, box.getBoundingClientRect());
    }
  }
  const footer = footerOver(element);
  return place === undefined || footer === undefined
    ? place
    : clearOf(place, footer.getBoundingClientRect());
}

/**
 * Draws the guide.
 *
 * @param props - The parts, how to end and where the focus returns.
 * @returns The guide, on the first part.
 */
export function Guide({ parts, onClose, returnTo }: GuideProps): ReactNode {
  const [step, setStep] = useState(0);
  const [target, setTarget] = useState<Rect | undefined>(undefined);
  const part = parts[step] ?? 'Answer';
  // The amber button takes the focus as each part opens, so Enter walks the whole guide.
  const actions = useRef<HTMLDivElement>(null);
  const focusNext = (): void => {
    actions.current?.querySelector<HTMLElement>('.button--primary')?.focus();
  };
  // The page lays out before React hands the mark its element, so the target is measured here.
  const measure = useCallback(
    (node: HTMLElement | null) => {
      if (node === null) {
        return;
      }
      const found = document.querySelector(`[data-guide="${GUIDE_TARGETS[part]}"]`);
      if (found !== null) {
        bringIntoView(found);
      }
      setTarget(found === null ? undefined : shownPlace(found));
    },
    [part],
  );
  const place = cardPlace(target, { width: window.innerWidth, height: window.innerHeight });
  const last = step >= parts.length - 1;
  const texts = GUIDE_TEXTS.parts[part];
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Content
          className="guide"
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            returnTo()?.focus();
          }}
          onOpenAutoFocus={(event) => {
            event.preventDefault();
            focusNext();
          }}
          onPointerDownOutside={(event) => {
            event.preventDefault();
          }}
        >
          <span ref={measure} hidden />
          {target === undefined ? (
            <div className="guide__veil" />
          ) : (
            <div className="guide__spot" style={target} />
          )}
          <div className="guide__banner">
            <span className="guide__banner-text">
              <Glyph name="compass" />
              {GUIDE_TEXTS.banner}
            </span>
            <button type="button" className="guide__end" onClick={onClose}>
              {GUIDE_TEXTS.end}
            </button>
          </div>
          <div className="guide__card" style={place}>
            <p className="guide__badge">{GUIDE_TEXTS.step(step + 1, parts.length)}</p>
            <Dialog.Title className="guide__title">{texts.title}</Dialog.Title>
            <Dialog.Description className="guide__line">{texts.line}</Dialog.Description>
            <div className="guide__dots" aria-hidden="true">
              {parts.map((each, at) => (
                <span
                  key={each}
                  className={at === step ? 'guide__dot guide__dot--on' : 'guide__dot'}
                />
              ))}
            </div>
            <div className="guide__actions" ref={actions}>
              {/* The last frame, 520:92511, offers no skip, since the guide ends there. */}
              {last ? null : (
                <button type="button" className="guide__skip" onClick={onClose}>
                  {GUIDE_TEXTS.skip}
                </button>
              )}
              {step === 0 ? null : (
                <Button
                  variant={ButtonVariant.Soft}
                  onClick={() => {
                    setStep(step - 1);
                    focusNext();
                  }}
                >
                  {GUIDE_TEXTS.back}
                </Button>
              )}
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name={last ? 'check' : 'arrow-right'} />}
                onClick={() => {
                  if (last) {
                    onClose();
                  } else {
                    setStep(step + 1);
                  }
                }}
              >
                {last ? GUIDE_TEXTS.finish : GUIDE_TEXTS.next}
              </Button>
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
