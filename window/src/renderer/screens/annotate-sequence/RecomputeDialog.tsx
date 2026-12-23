/**
 * The dialog that asks the detector and the tracker to look at one sequence again, with a lower
 * threshold, a brighter copy or both (UC-02 V16; Figma frame 51:2565).
 *
 * It is a Radix Primitives dialog, which keeps the focus inside it. «Recalcular» works once she
 * has lowered the threshold or turned on the brighter copy, since otherwise the run would make
 * the usual result again. A refused request stays in the dialog with its reason.
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type SyntheticEvent, useRef, useState } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Slider } from '../../components/Slider.tsx';
import { Switch } from '../../components/Switch.tsx';
import { RECOMPUTE_TEXTS } from './proposal-texts.ts';
import {
  LOWEST_THRESHOLD,
  type RecomputeSettings,
  settingsOf,
  THRESHOLD_STEP,
  thresholdLabel,
  USUAL_POSITION,
} from './recompute.ts';

import '../../components/dialog.css';
import './recompute.css';

/** What the dialog needs. */
export interface RecomputeDialogProps {
  /**
   * Asks the core to recompute; gives why it refused, or undefined once the run goes, after
   * which the dialog closes.
   */
  readonly onRecompute: (settings: RecomputeSettings) => Promise<string | undefined>;
  /** Closes the dialog. */
  readonly onClose: () => void;
  /** Where the focus goes once the dialog closes. */
  readonly returnTo: () => HTMLElement | null;
}

/**
 * Draws the dialog.
 *
 * @param props - The request, the closing and where the focus returns.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function RecomputeDialog({
  onRecompute,
  onClose,
  returnTo,
}: RecomputeDialogProps): ReactNode {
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
        <Dialog.Overlay className="dialog-veil">
          {/* The dialog has no Radix trigger, so the focus is sent back by hand, or it would
              fall to the page, where no key of the screen works (WCAG 2.2, 2.4.3; D-1106). */}
          <Dialog.Content
            className="dialog dialog--plain recompute"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              returnTo()?.focus();
            }}
          >
            <RecomputeForm onRecompute={onRecompute} onClose={onClose} />
            <Dialog.Close className="dialog__close" aria-label="Cerrar">
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

// The form starts again at each opening, so no setting of an earlier sequence stays.
function RecomputeForm({
  onRecompute,
  onClose,
}: Pick<RecomputeDialogProps, 'onRecompute' | 'onClose'>): ReactNode {
  const [position, setPosition] = useState(USUAL_POSITION);
  const [brighter, setBrighter] = useState(false);
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string>();
  // A second Enter would ask for a second run before the first answer arrives.
  const asked = useRef(false);
  const settings = settingsOf(position, brighter);
  const handleSubmit = (event: SyntheticEvent<HTMLFormElement, SubmitEvent>): void => {
    event.preventDefault();
    if (settings === undefined || asked.current) {
      return;
    }
    asked.current = true;
    setSending(true);
    setProblem(undefined);
    void onRecompute(settings).then((refusal) => {
      asked.current = false;
      setSending(false);
      if (refusal === undefined) {
        onClose();
      } else {
        setProblem(refusal);
      }
    });
  };
  return (
    <form className="dialog__form" onSubmit={handleSubmit}>
      <div className="dialog__head">
        <span className="dialog__icon" aria-hidden="true">
          <Glyph name="arrows-clockwise" />
        </span>
        <div className="dialog__texts">
          <Dialog.Title className="dialog__title">{RECOMPUTE_TEXTS.title}</Dialog.Title>
          <Dialog.Description className="dialog__description">
            {RECOMPUTE_TEXTS.description}
          </Dialog.Description>
        </div>
      </div>
      <Slider
        label={RECOMPUTE_TEXTS.threshold}
        value={position}
        min={LOWEST_THRESHOLD}
        max={USUAL_POSITION}
        step={THRESHOLD_STEP}
        formatValue={thresholdLabel}
        onValueChange={setPosition}
      />
      <Switch label={RECOMPUTE_TEXTS.brighter} checked={brighter} onCheckedChange={setBrighter} />
      <p className="recompute__help">{RECOMPUTE_TEXTS.help}</p>
      {settings === undefined ? (
        <p className="recompute__help" id="recompute-unchanged">
          {RECOMPUTE_TEXTS.unchanged}
        </p>
      ) : null}
      {problem === undefined ? null : (
        <p className="recompute__problem" role="alert">
          {problem}
        </p>
      )}
      <ActionBar placement={ActionBarPlacement.Screen}>
        <Dialog.Close asChild>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
            {RECOMPUTE_TEXTS.cancel}
          </Button>
        </Dialog.Close>
        <Button
          type="submit"
          variant={ButtonVariant.Primary}
          icon={<Glyph name="arrows-clockwise" />}
          busy={sending}
          disabled={settings === undefined}
          aria-describedby={settings === undefined ? 'recompute-unchanged' : undefined}
        >
          {RECOMPUTE_TEXTS.confirm}
        </Button>
      </ActionBar>
    </form>
  );
}
