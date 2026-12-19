/**
 * The screen «Campañas y despliegues» of the Figma: its header, its tabs and the part that the
 * tab names, the surveys of UC-35 or the deployments of UC-13 (frames 718:98682 and 718:100093).
 *
 * The tabs are Radix Tabs, so the arrow keys move between them and a screen reader hears the tab
 * list and its panel (D-1106). The third tab of the Figma, «Registro de campo», waits for the task
 * that builds the import of the field register.
 */

import { Tabs } from 'radix-ui';
import { type ReactNode, useState } from 'react';

import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { useSignedInPerson } from '../../api/sign-in.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { Surveys } from '../surveys/Surveys.tsx';
import { isoDay, SurveyAccess } from '../surveys/survey-view.ts';
import { TEXTS as SURVEY_TEXTS } from '../surveys/texts.ts';
import { Deployments, type DeploymentsProps } from './Deployments.tsx';
import { accessOf, type DeploymentAccess } from './deployment-view.ts';
import { TAB_TEXTS } from './texts.ts';
import './deployments.css';

/** The two parts of the screen. */
export const CampaignTab = {
  /** The surveys of UC-35. */
  Surveys: 'surveys',
  /** The deployments of UC-13. */
  Deployments: 'deployments',
} as const;

/** One of the two parts of the screen. */
export type CampaignTab = (typeof CampaignTab)[keyof typeof CampaignTab];

/** What the screen shows at its start, which the stories and the tests set. */
export interface CampaignsProps {
  /** The person who uses PACHA, or none before she enters with her account. */
  readonly member: PersonId | undefined;
  /** What her roles allow among the deployments. */
  readonly access: DeploymentAccess | undefined;
  /** Today's day, such as «2026-10-19», which places each survey's period. */
  readonly today: string;
  /** The tab on show at the start; the surveys when absent. */
  readonly tab?: CampaignTab | undefined;
  /** The state of the deployments at the start. */
  readonly deployments?: Pick<DeploymentsProps, 'selected' | 'filters' | 'form'> | undefined;
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * @returns The screen, for the person whom the window knows.
 */
export function CampaignsScreen(): ReactNode {
  const member = useCurrentPerson();
  const person = useSignedInPerson();
  return (
    <Campaigns
      member={member}
      access={person === undefined ? undefined : accessOf(person.roles)}
      today={isoDay(new Date())}
    />
  );
}

/**
 * Draws the header, the tabs and the part on show.
 *
 * @param props - The person, her access, today and the state at the start.
 * @returns The screen.
 */
export function Campaigns({
  member,
  access,
  today,
  tab: firstTab = CampaignTab.Surveys,
  deployments,
}: CampaignsProps): ReactNode {
  const [tab, setTab] = useState<CampaignTab>(firstTab);
  // The form of a new deployment has a header of its own, so the tabs give way while it shows
  // (frame 54:3587).
  const [formOpen, setFormOpen] = useState(deployments?.form !== undefined);
  const hideChrome = tab === CampaignTab.Deployments && formOpen;
  // The header and the tab list stay in the tree and are hidden, so the deployments keep their
  // form when it opens and closes.
  return (
    <div className="campaigns">
      <div hidden={hideChrome}>
        <PageHeader title={SURVEY_TEXTS.screenTitle} description={SURVEY_TEXTS.screenDescription} />
      </div>
      <Tabs.Root
        className="campaigns__tabs"
        value={tab}
        onValueChange={(next) => {
          setTab(next === CampaignTab.Deployments ? CampaignTab.Deployments : CampaignTab.Surveys);
        }}
      >
        <Tabs.List className="campaign-tabs" aria-label={TAB_TEXTS.label} hidden={hideChrome}>
          <Tabs.Trigger className="campaign-tabs__tab" value={CampaignTab.Surveys}>
            <Glyph name="flag" />
            {TAB_TEXTS.surveys}
          </Tabs.Trigger>
          <Tabs.Trigger className="campaign-tabs__tab" value={CampaignTab.Deployments}>
            <Glyph name="map-pin" />
            {TAB_TEXTS.deployments}
          </Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value={CampaignTab.Surveys}>
          {/* The surveys keep the access that their own route gave them before the tabs existed;
              deriving it from the roles belongs to the surveys' task (UC-35, D-606, D-791). */}
          <Surveys member={member} access={SurveyAccess.Coordinator} today={today} embedded />
        </Tabs.Content>
        <Tabs.Content value={CampaignTab.Deployments}>
          <Deployments
            member={member}
            access={access}
            embedded
            onFormChange={setFormOpen}
            {...deployments}
          />
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
