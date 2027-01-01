/**
 * What the roles of the person who uses PACHA change in the sidebar: the groups that it shows
 * and the card that ends it.
 *
 * Frame «Sistema de diseño · Navegación» [73:450] gives each role its own groups only, and the
 * variants of «Navegación/Barra lateral» [395:687] show which groups each role has. Hiding a
 * group protects nothing, since the core's one enforcement point refuses an act outside a role
 * (D-190), so the screens of a hidden group still open at their addresses.
 */

import type { Role, SignedInPerson } from '../api/sign-in.tsx';
import { AvatarTone } from '../components/Avatar.tsx';
import type { PersonCardProps } from '../components/PersonCard.tsx';
import { pageLocale } from '../language.ts';
import { type NavigationGroup, screenId } from './navigation.ts';
import { AWAITS_A_ROLE, ROLE_WORDS } from './role-texts.ts';
import { ScreenGroup } from './routes.tsx';

const { MyWork, Coordinate, Analyse, Models, Organisation } = ScreenGroup;

// A Record over every role, so a new role of the core does not compile until it has its groups.
const GROUPS_OF_ROLE: Readonly<Record<Role, readonly ScreenGroup[]>> = {
  annotator: [MyWork],
  expert: [MyWork, Analyse, Models, Organisation],
  specialist: [MyWork],
  coordinator: [MyWork, Coordinate, Analyse, Models, Organisation],
  'ML practitioner': [MyWork, Analyse, Models],
};

// A member who awaits a role sees none of the organisation's work, so only the home stays
// (UC-44 E2, frame 961:187317).
const HOME = screenId('inicio');

/**
 * Keeps the part of the sidebar that a person's roles open.
 *
 * @param navigation - Every group of the sidebar, each with its entries.
 * @param roles - The roles of the person's grants.
 * @returns The groups of any of her roles, each whole and in the given order; for no role, the
 *     home alone.
 */
export function navigationOfRoles(
  navigation: readonly NavigationGroup[],
  roles: readonly Role[],
): readonly NavigationGroup[] {
  if (roles.length === 0) {
    return navigation
      .map((group) => ({ ...group, entries: group.entries.filter((entry) => entry.id === HOME) }))
      .filter((group) => group.entries.length > 0);
  }
  const open = new Set<string>(roles.flatMap((role) => GROUPS_OF_ROLE[role]));
  return navigation.filter((group) => open.has(group.label));
}

/**
 * Writes a person's roles as her card does.
 *
 * @param roles - The roles of the person's grants, in any order.
 * @returns The words of her roles, such as «Coordinadora · experta», or «Espera un rol».
 */
export function rolesLine(roles: readonly Role[]): string {
  const held = new Set<string>(roles);
  const [first, ...rest] = Object.entries(ROLE_WORDS)
    .filter(([role]) => held.has(role))
    .map(([, word]) => word);
  if (first === undefined) {
    return AWAITS_A_ROLE;
  }
  return [first.charAt(0).toLocaleUpperCase(pageLocale('es')) + first.slice(1), ...rest].join(
    ' · ',
  );
}

/**
 * Makes the card of the person who uses PACHA.
 *
 * @param person - What the core said of the person.
 * @returns Her display name, the words of her roles and the amber avatar, which every variant
 *     of frame 395:687 draws.
 */
export function personCardOf(person: SignedInPerson): PersonCardProps {
  return { name: person.displayName, roles: rolesLine(person.roles), tone: AvatarTone.Amber };
}
