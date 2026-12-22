/**
 * The notices that end an import or send her back to step 1: the case card of frames 237:60348
 * (UC-28 E1), 237:60616 (E5) and 237:60750 (E6), and the dialog of frame 881:114704 (E7).
 *
 * Each is the content of the import's one dialog, which keeps what she typed. A notice takes the
 * focus to its main button, because the form that held the focus is gone (WCAG 2.2, 2.4.3).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, type RefObject, useEffect, useRef } from 'react';

import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import {
  type DownloadOutcome,
  type InvalidCause,
  type ValidationFailure,
  type WeightsRoom,
} from './import-model.ts';
import { downloadText, invalidText, noRoomText, REFUSAL_TEXTS } from './import-texts.ts';

// The main button is the last one of the action bar, as every dialog of the design system draws it.
function useFocusedMainButton(): RefObject<HTMLDivElement | null> {
  const actions = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const buttons = actions.current?.querySelectorAll('button');
    buttons?.[buttons.length - 1]?.focus();
  }, []);
  return actions;
}

/** What a case card shows. */
export interface CaseNoticeProps {
  /** What happened, as the card's title. */
  readonly title: string;
  /** What it means for her. */
  readonly text: string;
  /** The categories of the model that the notice lists, if any. */
  readonly categories?: readonly string[];
  /** A last sentence under the list. */
  readonly note?: string | undefined;
  /** The label of the one button. */
  readonly action: string;
  /** The glyph of the button. */
  readonly actionGlyph: 'check' | 'arrow-counter-clockwise';
  /** What the button does. */
  readonly onAction: () => void;
}

/**
 * Draws a case card: a tile and a title, a text, the categories it lists and one button.
 *
 * @param props - The words and the act of the card.
 * @returns The content of the dialog.
 */
export function CaseNotice({
  title,
  text,
  categories = [],
  note,
  action,
  actionGlyph,
  onAction,
}: CaseNoticeProps): ReactNode {
  const actions = useFocusedMainButton();
  return (
    <>
      <div className="import-model__case-head">
        <span className="import-model__case-tile" aria-hidden="true">
          <Glyph name="warning" />
        </span>
        <Dialog.Title className="import-model__case-title">{title}</Dialog.Title>
      </div>
      <Dialog.Description asChild>
        <div className="import-model__case-text">
          <p>{text}</p>
          {categories.length === 0 ? null : (
            <ul className="import-model__case-list">
              {categories.map((category) => (
                <li key={category}>{category}</li>
              ))}
            </ul>
          )}
          {note === undefined ? null : <p>{note}</p>}
        </div>
      </Dialog.Description>
      <div ref={actions}>
        <ActionBar placement={ActionBarPlacement.Bare}>
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name={actionGlyph} />}
            onClick={onAction}
          >
            {action}
          </Button>
        </ActionBar>
      </div>
    </>
  );
}

/** What the notice of UC-28 E1 needs. */
export interface InvalidModelProps {
  /** Why the core refused, for a notice without a list of failures. */
  readonly cause: InvalidCause;
  /** The checks that failed, or none when the core could not say. */
  readonly failures: readonly ValidationFailure[] | undefined;
  /** The file or the model that she imports. */
  readonly name: string;
  /** Returns to the form. */
  readonly onBack: () => void;
}

/**
 * Says what failed: a file that PACHA cannot run, or categories without a value (UC-28 E1).
 *
 * @param props - The cause, the failures, the name and the act that returns.
 * @returns The content of the dialog.
 */
export function InvalidModel({ cause, failures, name, onBack }: InvalidModelProps): ReactNode {
  const { title, text, categories } = invalidText(failures, name, cause);
  return (
    <CaseNotice
      title={title}
      text={text}
      categories={categories}
      action={REFUSAL_TEXTS.back}
      actionGlyph="arrow-counter-clockwise"
      onAction={onBack}
    />
  );
}

/** What the notice of UC-28 E5 needs. */
export interface UnmatchedCategoriesProps {
  /** The categories that the organisation has no value for and that she has not mapped. */
  readonly categories: readonly string[];
  /** The name of the field that the model fills. */
  readonly field: string;
  /** Whether the field's values are species. */
  readonly species: boolean;
  /** Returns to the form. */
  readonly onBack: () => void;
}

/**
 * Lists the categories that need a value of the field (UC-28 E5).
 *
 * @param props - The categories, the field and the act that returns.
 * @returns The content of the dialog.
 */
export function UnmatchedCategories({
  categories,
  field,
  species,
  onBack,
}: UnmatchedCategoriesProps): ReactNode {
  return (
    <CaseNotice
      title={species ? REFUSAL_TEXTS.missingSpecies : REFUSAL_TEXTS.missingValue}
      text={REFUSAL_TEXTS.unmatchedText(field)}
      categories={categories}
      note={REFUSAL_TEXTS.addValue}
      action={REFUSAL_TEXTS.back}
      actionGlyph="arrow-counter-clockwise"
      onAction={onBack}
    />
  );
}

/** What the notice of UC-28 E6 needs. */
export interface NoRoomProps {
  /** The model's name, version and size. */
  readonly label: string;
  /** The size of the weights and the free room, or none when the core could not say. */
  readonly room: WeightsRoom | undefined;
  /** Ends the import. */
  readonly onDone: () => void;
}

/**
 * Says that the weights do not fit, with both sizes; the import ends (UC-28 E6).
 *
 * @param props - The model, the sizes and the act that ends.
 * @returns The content of the dialog.
 */
export function NoRoom({ label, room, onDone }: NoRoomProps): ReactNode {
  return (
    <CaseNotice
      title={REFUSAL_TEXTS.noRoom}
      text={noRoomText(label, room)}
      action={REFUSAL_TEXTS.understood}
      actionGlyph="check"
      onAction={onDone}
    />
  );
}

/** What the dialog of UC-28 E7 needs. */
export interface DownloadStoppedProps {
  /** The model's name and version. */
  readonly label: string;
  /** How the download ended, or none when the core could not say. */
  readonly outcome: DownloadOutcome | undefined;
  /** Whether the import runs again. */
  readonly busy: boolean;
  /** Sends the same declaration again. */
  readonly onAgain: () => void;
  /** Ends the import. */
  readonly onCancel: () => void;
}

/**
 * Says that the download failed or arrived damaged, how much arrived and that nothing was
 * registered; she may import it again (UC-28 E7).
 *
 * @param props - The model, the outcome, the busy state and the two acts.
 * @returns The content of the dialog.
 */
export function DownloadStopped({
  label,
  outcome,
  busy,
  onAgain,
  onCancel,
}: DownloadStoppedProps): ReactNode {
  const actions = useFocusedMainButton();
  return (
    <>
      <div className="dialog__head">
        <span className="dialog__icon" aria-hidden="true">
          <Glyph name="warning" />
        </span>
        <div className="dialog__texts">
          <Dialog.Title className="dialog__title">
            {REFUSAL_TEXTS.downloadTitle(label)}
          </Dialog.Title>
          <Dialog.Description className="dialog__description">
            {downloadText(outcome)}
          </Dialog.Description>
        </div>
      </div>
      <div ref={actions}>
        <ActionBar placement={ActionBarPlacement.Screen}>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="close" />}
            disabled={busy}
            onClick={onCancel}
          >
            {REFUSAL_TEXTS.cancel}
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrow-counter-clockwise" />}
            busy={busy}
            onClick={onAgain}
          >
            {REFUSAL_TEXTS.again}
          </Button>
        </ActionBar>
      </div>
    </>
  );
}
