/**
 * The person's card at the foot of the sidebar, which follows the Figma component
 * «Navegación/Persona», and the avatar that the icon rail draws in its place. Both are buttons
 * that open the person's own record.
 */

import { Tooltip } from 'radix-ui';
import type { ReactNode } from 'react';

import { Avatar, type AvatarTone } from './Avatar.tsx';
import './person-card.css';

/** Who the card shows. */
export interface PersonCardProps {
  /** The person's display name, such as «Nora Salcedo». */
  readonly name: string;
  /** The person's roles in plain words, such as «Coordinadora · experta». */
  readonly roles: string;
  /** The fill of the person's avatar. */
  readonly tone: AvatarTone;
}

/** Who the card shows and what a press on it opens. */
export interface PersonCardButtonProps extends PersonCardProps {
  /** The name of the page that the card opens, such as «Tu registro». */
  readonly pageName: string;
  /** Opens that page. */
  readonly onOpen: () => void;
}

/**
 * Draws the avatar, the name and the roles of the person who uses PACHA, as one button.
 *
 * The button's name ends with the page that it opens, hidden from the eye, so a screen reader
 * hears what a press does and still hears the words that the card shows (WCAG 2.2 criterion
 * 2.5.3, D-1106).
 *
 * @param props - Who the card shows and what it opens.
 * @returns The card.
 */
export function PersonCard({
  name,
  roles,
  tone,
  pageName,
  onOpen,
}: PersonCardButtonProps): ReactNode {
  return (
    <button type="button" className="person-card" onClick={onOpen}>
      {/* The name follows in text, so the avatar's initials would only repeat it. */}
      <Avatar name={name} tone={tone} decorative />
      <span className="person-card__text">
        {/* The spaces separate the words of the button's name; the column drops them. */}
        <span className="person-card__name">{name}</span>{' '}
        <span className="person-card__role">{roles}</span>{' '}
        <span className="visually-hidden">{pageName}</span>
      </span>
    </button>
  );
}

/**
 * Draws the person's avatar as a button of the icon rail, which has no room for the card.
 *
 * Its name and its tooltip say what it opens, as those of a rail entry do (D-1106).
 *
 * @param props - Who the avatar shows and what it opens.
 * @returns The button with its tooltip, which needs a tooltip provider around it.
 */
export function PersonRailButton({
  name,
  tone,
  pageName,
  onOpen,
}: PersonCardButtonProps): ReactNode {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>
        <button type="button" className="person-card person-card--rail" onClick={onOpen}>
          <Avatar name={name} tone={tone} decorative />
          {/* A name in the content, since axe refuses an aria-label that leaves out the initials
              on screen (WCAG 2.2 criterion 2.5.3). */}
          <span className="visually-hidden">{`${pageName}: ${name}`}</span>
        </button>
      </Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content className="tooltip" side="right" sideOffset={8}>
          {pageName}
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}
