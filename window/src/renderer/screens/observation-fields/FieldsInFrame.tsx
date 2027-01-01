/** The two pages of UC-43 inside the application frame, as their stories draw them. */

import { type ReactNode, useState } from 'react';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { RouteTable } from '../../shell/routes.tsx';
import { personCardOf } from '../../shell/sidebar-roles.ts';
import { storyRows } from '../../shell/story-rows.ts';
import { FIELDS_SCREEN, SPECIES_SCREEN } from './address.ts';
import { ObservationFields } from './ObservationFields.tsx';
import { SpeciesList } from './SpeciesList.tsx';

export interface FieldsStoryProps {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
  readonly member: SignedInPerson;
  readonly page: 'fields' | 'species';
}

const SCREENS = { fields: FIELDS_SCREEN, species: SPECIES_SCREEN } as const;

/**
 * Addresses the window at the story's page before it draws.
 *
 * @param page - The page of the story.
 * @returns What restores the address.
 */
export function addressPage(page: FieldsStoryProps['page']): () => void {
  window.location.hash = `#/${SCREENS[page]}`;
  return () => {
    window.location.hash = '';
  };
}

/**
 * Draws one of the two pages in the application frame.
 *
 * @param props - The story's fake core, person and page.
 * @returns The frame.
 */
export function FieldsInFrame({ api, member, page }: FieldsStoryProps): ReactNode {
  // The rows are made once, so the page keeps its state across renders.
  const [routes] = useState(() => {
    const id = SCREENS[page];
    const Page = page === 'fields' ? ObservationFields : SpeciesList;
    return new RouteTable(
      // Both pages stand under the sidebar's «Campos y especies».
      storyRows(FIELDS_SCREEN).map((route) =>
        route.id === id ? { ...route, Screen: () => <Page person={member} /> } : route,
      ),
    );
  });
  return <ApplicationFrame routes={routes} api={api} person={personCardOf(member)} />;
}
