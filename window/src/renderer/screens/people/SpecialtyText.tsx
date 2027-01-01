/** Her specialty as words, on her page and in «Tu registro» (UC-36 Retrieve, D-768). */

import type { ReactNode } from 'react';

import type { Loaded } from '../../api/loaded.ts';
import { pageLocale } from '../../language.ts';
import { TEXTS } from './texts.ts';
import type { TaxonomicGroup } from './use-taxonomic-groups.ts';

/** The groups of the species list and the ones she holds. */
export interface SpecialtyTextProps {
  readonly groups: Loaded<readonly TaxonomicGroup[]>;
  readonly held: readonly string[];
}

/**
 * Names her groups in the order of the list, and counts the ones that the list does not name.
 *
 * @param props - The list and her groups.
 * @returns The sentence, or nothing while the list that names them is not read.
 */
export function SpecialtyText({ groups, held }: SpecialtyTextProps): ReactNode {
  if (held.length === 0) {
    return <p className="people__role-name">{TEXTS.noSpecialty}</p>;
  }
  if (groups.kind !== 'ready') {
    return null;
  }
  const names = groups.value.filter((one) => held.includes(one.group)).map((one) => one.name);
  // Another computer's group of the same name, or one not yet received, has no name in the list.
  const unnamed = held.length - names.length;
  const all = unnamed > 0 ? [...names, TEXTS.unnamedGroups(unnamed)] : names;
  return (
    <p className="people__role-name">
      {TEXTS.specialtyHeld(new Intl.ListFormat(pageLocale('es')).format(all))}
    </p>
  );
}
