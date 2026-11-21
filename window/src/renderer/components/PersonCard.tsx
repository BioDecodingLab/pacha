/**
 * The person's card at the foot of the sidebar, which follows the Figma component
 * «Navegación/Persona».
 */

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

/**
 * Draws the avatar, the name and the roles of the person who uses PACHA.
 *
 * @param props - Who the card shows.
 * @returns The card.
 */
export function PersonCard({ name, roles, tone }: PersonCardProps): ReactNode {
  return (
    <div className="person-card">
      {/* The name follows in text, so the avatar's initials would only repeat it. */}
      <Avatar name={name} tone={tone} decorative />
      <p className="person-card__text">
        <span className="person-card__name">{name}</span>
        <span className="person-card__role">{roles}</span>
      </p>
    </div>
  );
}
