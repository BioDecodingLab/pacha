import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import type { Role, SignedInPerson } from '../api/sign-in.tsx';
import { personId } from '../api/current-person.tsx';
import { AvatarTone } from '../components/Avatar.tsx';
import { NAVIGATION_RULES } from './navigation-rules.ts';
import { RouteTable } from './routes.tsx';
import { navigationOfRoles, personCardOf, rolesLine } from './sidebar-roles.ts';

// The sixteen entries of frame 73:450 as the sidebar holds them.
const NAVIGATION = new RouteTable(
  NAVIGATION_RULES.map((rule) => ({ ...rule, icon: null, Screen: () => null })),
).navigation;

// The groups of each role, read off the variants of «Navegación/Barra lateral» [395:687] and the
// rule of frame 73:450. The expert's variant draws no «Coordinar», and the ML practitioner's
// «Informes» holds the dataset versions, which the window puts in «Analizar».
const GROUPS: Readonly<Record<Role, readonly string[]>> = {
  annotator: ['Mi trabajo'],
  expert: ['Mi trabajo', 'Analizar', 'Modelos', 'Organización'],
  specialist: ['Mi trabajo'],
  coordinator: ['Mi trabajo', 'Coordinar', 'Analizar', 'Modelos', 'Organización'],
  'ML practitioner': ['Mi trabajo', 'Analizar', 'Modelos'],
};

const ROLES = Object.keys(GROUPS) as Role[];

describe('navigationOfRoles', () => {
  it('shows exactly the union of the groups of the roles, whole, for every set of roles', () => {
    fc.assert(
      fc.property(fc.subarray(ROLES, { minLength: 1 }), (roles) => {
        const union = new Set(roles.flatMap((role) => GROUPS[role]));

        const shown = navigationOfRoles(NAVIGATION, roles);

        expect(shown).toEqual(NAVIGATION.filter((group) => union.has(group.label)));
      }),
    );
  });

  it('shows «Inicio» alone to a person without a role (UC-44 E2)', () => {
    const shown = navigationOfRoles(NAVIGATION, []);

    expect(shown.map((group) => [group.label, group.entries.map((entry) => entry.label)])).toEqual([
      ['Mi trabajo', ['Inicio']],
    ]);
  });
});

describe('rolesLine', () => {
  it('writes the frame’s «Coordinadora · experta», whatever order the core gives the roles', () => {
    expect(rolesLine(['expert', 'coordinator'])).toBe('Coordinadora · experta');
  });

  it('gives each role the glossary’s Spanish word', () => {
    expect(ROLES.map((role) => rolesLine([role]))).toEqual([
      'Anotadora',
      'Experta',
      'Especialista',
      'Coordinadora',
      'Especialista en aprendizaje automático',
    ]);
  });

  it('names every role of a person once, for every set of roles in any order', () => {
    fc.assert(
      fc.property(fc.shuffledSubarray(ROLES), fc.shuffledSubarray(ROLES), (one, other) => {
        const same =
          new Set(one).size === new Set(other).size && one.every((r) => other.includes(r));

        expect(rolesLine(one) === rolesLine(other)).toBe(same);
        expect(rolesLine(one).split(' · ')).toHaveLength(Math.max(one.length, 1));
      }),
    );
  });
});

describe('personCardOf', () => {
  it('gives the card her display name, her roles and the frame’s amber avatar', () => {
    const person: SignedInPerson = {
      person: personId('0b7f2a54-3c1e-4d8a-9f6b-2e5d8c1a7b90'),
      organisation: '7d2e41c8-5b3a-4f19-a6c0-91e8d4b25f37',
      organisationName: 'Grupo Bosque Nublado',
      displayName: 'Nora Salcedo',
      roles: [],
      thisComputer: 'b3c1f0a7d94e2685',
    };

    expect(personCardOf(person)).toEqual({
      name: 'Nora Salcedo',
      roles: 'Espera un rol',
      tone: AvatarTone.Amber,
    });
  });
});
