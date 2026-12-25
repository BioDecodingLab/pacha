/**
 * The dialog «Avisos para coordinadoras», which the Figma's frames of the bell draw for UC-10 V6,
 * E12, E15, E18 and E27 (959:168482, 754:103866, 959:169292, 959:170507, 959:173342): one amber
 * card for each notice, with «Entendido», and «Cerrar» under them.
 */

import { type ReactNode, useId } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { WorkGlyph } from './glyphs.tsx';
import { COORDINATOR, dialogLine, NOTICES } from './texts.ts';
import './background-work.css';

/** One card of the dialog. */
export interface CoordinatorCard {
  /** Names the card among the others. */
  readonly id: string;
  readonly title: string;
  readonly detail: string;
  /** Marks the card read, which takes it out of the dialog. */
  readonly onUnderstood: () => void;
}

/** What the dialog shows. */
export interface CoordinatorDialogProps {
  /** The coordinator's name. */
  readonly name: string;
  readonly cards: readonly CoordinatorCard[];
  /** Whether the last mark of reading failed. */
  readonly markFailed: boolean;
  readonly onClose: () => void;
}

/**
 * Draws the open dialog of the coordinators' notices.
 *
 * @param props - The coordinator, the cards, the failure and the closing.
 * @returns The dialog.
 */
export function CoordinatorDialog({
  name,
  cards,
  markFailed,
  onClose,
}: CoordinatorDialogProps): ReactNode {
  return (
    <FrameDialog
      title={COORDINATOR.dialogTitle}
      description={dialogLine(name)}
      icon={<WorkGlyph name="bell" />}
      onClose={onClose}
    >
      {markFailed ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {NOTICES.markFailed}
        </Banner>
      ) : null}
      <ul className="coordinator-cards">
        {cards.map((card) => (
          <CardItem key={card.id} card={card} />
        ))}
      </ul>
      <div className="coordinator-cards__actions">
        <Button variant={ButtonVariant.Primary} icon={<Glyph name="close" />} onClick={onClose}>
          {COORDINATOR.close}
        </Button>
      </div>
    </FrameDialog>
  );
}

// The sentence describes the button, so two cards of one title still tell apart by ear.
function CardItem({ card }: { readonly card: CoordinatorCard }): ReactNode {
  const text = useId();
  return (
    <li className="coordinator-card">
      <p className="coordinator-card__text" id={text}>
        <strong>{card.title}.</strong> {card.detail}
      </p>
      <Button
        variant={ButtonVariant.Soft}
        aria-label={`${COORDINATOR.understood}: ${card.title}`}
        aria-describedby={text}
        onClick={card.onUnderstood}
      >
        {COORDINATOR.understood}
      </Button>
    </li>
  );
}
