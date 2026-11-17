/**
 * The avatar: a coloured circle with a person's initials, as the Figma component «Avatar»
 * [395:692] draws it (D-1117).
 */

import type { ReactNode } from 'react';

import './avatar.css';

/** The five fills of the Figma's avatars. */
export const AvatarTone = {
  /** Amber, the colour of most annotators. */
  Amber: 'amber',
  /** Green. */
  Leaf: 'leaf',
  /** Violet, the colour of experts. */
  Violet: 'violet',
  /** Blue. */
  Blue: 'blue',
  /** Red. */
  Red: 'red',
} as const;

/** One of the five fills of an avatar. */
export type AvatarTone = (typeof AvatarTone)[keyof typeof AvatarTone];

/** The sizes that the Figma draws, in pixels. */
export const AVATAR_SIZES = [22, 26, 28, 30, 32, 34, 36] as const;

/** One of the sizes of an avatar. */
export type AvatarSize = (typeof AVATAR_SIZES)[number];

/**
 * Gives the initials of a name: the first letter of its first two words, in capitals.
 *
 * @param name - A person's name, such as «Marta Paredes».
 * @returns One or two capital letters, or an empty text for a name without letters.
 */
export function initialsOf(name: string): string {
  return name
    .split(/\s+/u)
    .map((word) => Array.from(word).find((character) => /\p{L}/u.test(character)) ?? '')
    .filter((letter) => letter !== '')
    .slice(0, 2)
    .join('')
    .toLocaleUpperCase();
}

/** What an avatar shows. */
export interface AvatarProps {
  /** The person's name, from which the initials come and which a screen reader reads. */
  readonly name: string;
  /** The fill of the circle. */
  readonly tone: AvatarTone;
  /** The diameter in pixels; 34 unless the layout needs another of the Figma's sizes. */
  readonly size?: AvatarSize;
  /**
   * Set it when the name is written beside the avatar, so a screen reader does not read it
   * twice.
   */
  readonly decorative?: boolean;
}

/**
 * Draws an avatar.
 *
 * The Figma draws white initials on amber, green and red, which reach 2.2:1, 4.3:1 and 3.3:1.
 * Amber and red take the dark ink of the amber button, which reaches 7.4:1 and 4.9:1, and the
 * green takes «Estados/avance», a green that holds white at 5:1 (D-1106, D-1117).
 *
 * @param props - The person's name, the fill, the size and whether the avatar is decorative.
 * @returns A circle with the initials.
 */
export function Avatar({ name, tone, size = 34, decorative = false }: AvatarProps): ReactNode {
  return (
    <span
      className={`avatar avatar--${tone} avatar--${String(size)}`}
      role={decorative ? undefined : 'img'}
      aria-label={decorative ? undefined : name}
      aria-hidden={decorative || undefined}
    >
      <span aria-hidden="true">{initialsOf(name)}</span>
    </span>
  );
}
