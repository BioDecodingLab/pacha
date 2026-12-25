/**
 * The names of the people that the coordinators' notices name by identifier, read once each with
 * `get_person`, which only a coordinator may call (D-190).
 */

import { useEffect, useRef, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { isAnonymised } from '../people/people-view.ts';
import { COORDINATOR } from './texts.ts';

/**
 * Reads the names of people.
 *
 * @param coordinator - The coordinator who reads, or undefined, when the window asks nothing.
 * @param people - The identifiers to name.
 * @returns Gives a person's name, or undefined while the core has not given it.
 */
export function usePeopleNames(
  coordinator: string | undefined,
  people: readonly string[],
): (person: string) => string | undefined {
  const api = useLocalApi();
  const [names, setNames] = useState<ReadonlyMap<string, string>>(new Map());
  const asked = useRef(new Set<string>());
  // The list is new at every render, so its text is what tells the effect that it changed.
  const wanted = [...people].sort().join(' ');

  useEffect(() => {
    if (coordinator === undefined) {
      return;
    }
    for (const person of wanted.split(' ')) {
      if (person === '' || asked.current.has(person)) {
        continue;
      }
      asked.current.add(person);
      void api.call('/synchronisation/get_person', { coordinator, person }).then((result) => {
        if (result.outcome !== CallOutcome.Done) {
          // A failed read may succeed later, so the next change of the list asks again.
          asked.current.delete(person);
          return;
        }
        // A person comes with neither name once anonymised, and also while this computer lacks
        // her full name, so the screen «Personas» and this one tell the two apart alike.
        const given = result.answer.display_name ?? result.answer.full_name;
        const standIn = isAnonymised(result.answer) ? COORDINATOR.anonymised : COORDINATOR.aPerson;
        const name = given === '' ? standIn : given;
        setNames((known) => new Map(known).set(person, name));
      });
    }
  }, [api, coordinator, wanted]);

  return (person) => names.get(person);
}
