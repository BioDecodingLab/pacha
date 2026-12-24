/**
 * The role matrix as the core answers it, copied from `role_use_cases.py` of Synchronisation and
 * membership, so the stories and tests draw the real matrix.
 */

import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

function permission(
  role: Schemas['Role'],
  folders: Schemas['FolderKind'][],
  whole: string,
  parts: readonly (readonly [string, string])[],
): Schemas['RolePermissions'] {
  return {
    role,
    folders,
    use_cases: [
      ...whole.split(' ').map((number) => ({ use_case: `UC-${number}`, part: null })),
      ...parts.map(([number, part]) => ({ use_case: `UC-${number}`, part })),
    ],
  };
}

/** What each role may do, in the order of the core's enumeration. */
export const PERMISSIONS: Schemas['RolePermissions'][] = [
  permission('annotator', ['SharedFolder'], '01 02 05 10 50 51', [
    ['35', 'surveys_without_deployments'],
    ['36', 'own_record'],
    ['45', 'own_flag_doubt'],
  ]),
  permission(
    'expert',
    ['SharedFolder', 'ThirdFolder'],
    '10 16 18 19 20 21 22 23 24 25 26 27 39 43 45 48 49 50 51',
    [
      ['01', 'review_batch'],
      ['05', 'review_batch'],
      ['35', 'survey_design'],
      ['36', 'own_record'],
    ],
  ),
  permission('specialist', ['SharedFolder', 'ThirdFolder'], '10 16 45 48 50 51', [
    ['05', 'named_review_batch'],
    ['35', 'surveys_with_deployments'],
    ['36', 'own_record'],
  ]),
  permission(
    'coordinator',
    ['CoordinatorsFolder', 'SharedFolder', 'ThirdFolder'],
    '06 07 08 09 10 11 12 13 14 15 33 35 36 37 38 40 41 42 43 45 47 50 51 52',
    [],
  ),
  permission('ML practitioner', ['SharedFolder'], '08 10 27 28 29 30 31 32 33 34 38 39 40 50 51', [
    ['35', 'surveys_without_deployments'],
    ['36', 'own_record'],
  ]),
];
