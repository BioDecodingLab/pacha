/**
 * The panel of an earlier sequence before she answers it again: her current answer, «Responder de
 * nuevo», what a new answer does, and the way through her answered sequences (UC-02 V10; Figma
 * frame 182:17340).
 *
 * The frame draws her answer with its time, which no operation gives, so the panel names none. It
 * draws no way through her sequences, so «Anterior» and «Posterior» are added (D-1114). The frame
 * draws no sequence in repair either: a line takes the place of «Responder de nuevo» (D-1117).
 */

import { type ReactNode, type RefObject, useEffect, useRef } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl, SegmentLayout } from '../../components/SegmentedControl.tsx';
import { fieldName, speciesFieldOf } from './answer-draft.ts';
import { ANSWER_TEXTS } from './answer-texts.ts';
import { COMMENT_TEXTS } from './changes-texts.ts';
import type { EarlierSequence } from './earlier-sequence.ts';
import { REVISE_TEXTS } from './revise-texts.ts';
import { savedGroups } from './save-answer.ts';
import { useKeys } from './use-keys.ts';
import type { Place } from './use-revision.ts';

import './answer-panel.css';
import './revise.css';

/** The key of «Responder de nuevo», which its keycap shows. */
export const AGAIN_KEY = 'A';

/** What the panel needs. */
export interface CurrentAnswerProps {
  readonly earlier: EarlierSequence;
  /** Where the sequence stands among those she answered, the latest first. */
  readonly place: Place;
  /** The screen, whose keys the panel listens to. */
  readonly scope: RefObject<HTMLElement | null>;
  readonly onAgain: () => void;
  readonly onStep: (delta: 1 | -1) => void;
  readonly onBack: () => void;
}

/**
 * Draws her current answer on an earlier sequence.
 *
 * @param props - The sequence, where it stands and the acts.
 * @returns The panel, whose heading takes the focus once it shows (WCAG 2.2 criterion 2.4.3).
 */
export function CurrentAnswer({
  earlier,
  place,
  scope,
  onAgain,
  onStep,
  onBack,
}: CurrentAnswerProps): ReactNode {
  const heading = useRef<HTMLHeadingElement>(null);
  // The panel is drawn anew for each sequence, once the core has given it.
  useEffect(() => {
    heading.current?.focus();
  }, []);
  // Nobody answers from a sequence in repair, so neither the button nor its key is offered
  // (UC-02 E1, D-301).
  useKeys(scope, earlier.inRepair ? {} : { [AGAIN_KEY.toLowerCase()]: onAgain });
  return (
    <div className="answer-panel revise-panel">
      {/* The frame's tabs; «Pistas y cajas» and «Conversación» wait for her new answer. */}
      <SegmentedControl
        label={ANSWER_TEXTS.panelLabel}
        options={[{ value: 'label', label: ANSWER_TEXTS.tab }]}
        value="label"
        onValueChange={() => undefined}
        layout={SegmentLayout.Fill}
      />
      <h2 ref={heading} className="revise-panel__heading" tabIndex={-1}>
        {REVISE_TEXTS.heading}
      </h2>
      <p className="revise-panel__place">{REVISE_TEXTS.position(place.number, place.count)}</p>
      <div className="revise-panel__answer">
        <Glyph name="clock" />
        <AnswerOf earlier={earlier} />
      </div>
      {earlier.inRepair ? (
        <p className="revise-panel__explanation">{REVISE_TEXTS.inRepair}</p>
      ) : (
        <>
          <div>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="pencil" />}
              shortcut={AGAIN_KEY}
              onClick={onAgain}
            >
              {REVISE_TEXTS.answerAgain}
            </Button>
          </div>
          <p className="revise-panel__explanation">{REVISE_TEXTS.explanation}</p>
        </>
      )}
      <p className="revise-panel__limits">{REVISE_TEXTS.limits}</p>
      <div className="revise-panel__steps">
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="arrow-left" />}
          disabled={place.number === place.count}
          onClick={() => {
            onStep(1);
          }}
        >
          {REVISE_TEXTS.older}
        </Button>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="arrow-right" />}
          disabled={place.number === 1}
          onClick={() => {
            onStep(-1);
          }}
        >
          {REVISE_TEXTS.newer}
        </Button>
      </div>
      <div>
        <Button variant={ButtonVariant.Text} icon={<Glyph name="arrow-left" />} onClick={onBack}>
          {REVISE_TEXTS.back}
        </Button>
      </div>
    </div>
  );
}

// Her answer, grouped as the save confirmation groups it, with her comment. A blank names no
// animal; no answer at all is another thing (contract of get_current_answer).
function AnswerOf({ earlier }: { readonly earlier: EarlierSequence }): ReactNode {
  const { answer, fields, view, answeredElsewhere } = earlier;
  const groups = answer === null ? [] : savedGroups(answer, fields, view.tracks);
  const species = speciesFieldOf(fields);
  // The frame writes the species heavier than the rest of her answer.
  const speciesName = species === undefined ? undefined : fieldName(species);
  const comment = answer?.comment ?? null;
  return (
    <div className="revise-panel__groups">
      {answer === null ? <p>{REVISE_TEXTS.noAnswer}</p> : null}
      {answer?.blank === true ? <p>{REVISE_TEXTS.blank}</p> : null}
      {groups.map((group) => (
        <div key={group.tracks.join()}>
          <p className="revise-panel__animals">{group.tracks.join(', ')}</p>
          <ul>
            {group.lines.map((line) => (
              <li
                key={line.field}
                className={line.field === speciesName ? 'revise-panel__species' : undefined}
              >
                {line.field}: {line.values.join(', ')}
              </li>
            ))}
          </ul>
        </div>
      ))}
      {comment === null ? null : <p>{COMMENT_TEXTS.kept(comment)}</p>}
      {answeredElsewhere === 0 ? null : <p>{REVISE_TEXTS.elsewhere(answeredElsewhere)}</p>}
    </div>
  );
}
