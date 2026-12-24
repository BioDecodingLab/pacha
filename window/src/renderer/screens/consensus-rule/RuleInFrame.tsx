/**
 * The consensus rule page inside the application frame, as the stories of the rule and of the
 * calibration draw it.
 */

import { type ReactNode, useState } from 'react';

import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { AvatarTone } from '../../components/Avatar.tsx';
import type { PersonCardProps } from '../../components/PersonCard.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { ConsensusRule } from './ConsensusRule.tsx';

/** What a story of the page gives it. */
export interface RuleStoryProps {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
  readonly member: SignedInPerson;
}

// The address of the rule page in the sidebar's group «Organización».
const RULE_ID = screenId('regla');

// The sidebar's person card shows the invented coordinator of the fixtures (D-1082).
const COORDINATOR: PersonCardProps = {
  name: 'Greta Rivas',
  roles: 'Coordinadora',
  tone: AvatarTone.Amber,
};

/**
 * Addresses the rule page, since the frame opens the screen that the address names.
 *
 * @returns What gives the address back when the story ends.
 */
export function addressRulePage(): () => void {
  window.location.hash = `#/${RULE_ID}`;
  return () => {
    window.location.hash = '';
  };
}

/**
 * Draws the application frame with the rule page of one person.
 *
 * @param props - The fake core and the person.
 * @returns The frame.
 */
export function RuleInFrame({ api, member }: RuleStoryProps): ReactNode {
  // The rule row draws the page with the story's person, made once so the page keeps its state
  // across renders; the other rows keep their own screens.
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(RULE_ID).map((route) =>
          route.id === RULE_ID
            ? { ...route, Screen: () => <ConsensusRule person={member} /> }
            : route,
        ),
      ),
  );
  return <ApplicationFrame routes={routes} api={api} person={COORDINATOR} />;
}
