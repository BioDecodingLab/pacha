/**
 * The screen «Campañas y despliegues» of the Figma: its header, its tabs and the part that the
 * tab names, the surveys of UC-35, the deployments of UC-13 or the field register of UC-13
 * (frames 718:98682, 718:100093 and 789:106371).
 *
 * The tabs are Radix Tabs, so the arrow keys move between them and a screen reader hears the tab
 * list and its panel (D-1106). The tab «Registro de campo» shows only to a coordinator, since the
 * register holds coordinates and team names (QA-5, D-672).
 */

import { Tabs } from 'radix-ui';
import { type ReactNode, useMemo, useState } from 'react';

import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { useSignedInPerson } from '../../api/sign-in.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { FieldRegister } from '../field-register/FieldRegister.tsx';
import { TEXTS as REGISTER_TEXTS } from '../field-register/texts.ts';
import { Surveys } from '../surveys/Surveys.tsx';
import { isoDay, SurveyAccess, surveyAccessOf } from '../surveys/survey-view.ts';
import { TEXTS as SURVEY_TEXTS } from '../surveys/texts.ts';
import { Deployments, type DeploymentsProps } from './Deployments.tsx';
import { accessOf, DeploymentAccess } from './deployment-view.ts';
import { TAB_TEXTS } from './texts.ts';
import './deployments.css';

/** The parts of the screen. */
export const CampaignTab = {
  /** The surveys of UC-35. */
  Surveys: 'surveys',
  /** The deployments of UC-13. */
  Deployments: 'deployments',
  /** The field register of UC-13, which only a coordinator sees (QA-5). */
  Register: 'register',
} as const;

/** One of the parts of the screen. */
export type CampaignTab = (typeof CampaignTab)[keyof typeof CampaignTab];

/** What the screen shows at its start, which the stories and the tests set. */
export interface CampaignsProps {
  /** The person who uses PACHA, or none before she enters with her account. */
  readonly member: PersonId | undefined;
  /** What her roles allow among the deployments. */
  readonly access: DeploymentAccess | undefined;
  /**
   * What her roles allow among the surveys (D-606). When absent, a coordinator of the
   * deployments changes the surveys too, and everybody else consults them.
   */
  readonly surveyAccess?: SurveyAccess | undefined;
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
      surveyAccess={person === undefined ? undefined : surveyAccessOf(person.roles)}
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
  surveyAccess = access === DeploymentAccess.Coordinator
    ? SurveyAccess.Coordinator
    : SurveyAccess.Reader,
  today,
  tab: firstTab = CampaignTab.Surveys,
  deployments,
}: CampaignsProps): ReactNode {
  const [tab, setTab] = useState<CampaignTab>(firstTab);
  // The form of a new deployment has a header of its own, so the tabs give way while it shows
  // (frame 54:3587).
  const [formOpen, setFormOpen] = useState(deployments?.form !== undefined);
  // The import's matching step is a page of its own too (frame 128:12929).
  const [importPage, setImportPage] = useState(false);
  // The day of the entry that a hand-recorded placement offers to register (UC-13 E15).
  const [entryDay, setEntryDay] = useState<string>();
  const hideChrome =
    (tab === CampaignTab.Deployments && formOpen) || (tab === CampaignTab.Register && importPage);
  const coordinates = access === DeploymentAccess.Coordinator && member !== undefined;
  const bar = useMemo(
    () => (importPage ? { crumbs: [{ label: REGISTER_TEXTS.flow.crumb }] } : undefined),
    [importPage],
  );
  useScreenBar(bar);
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
          // The offered entry is for this one visit to the tab, so the search opens once.
          setEntryDay(undefined);
          setTab(Object.values(CampaignTab).find((part) => part === next) ?? CampaignTab.Surveys);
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
          {coordinates ? (
            <Tabs.Trigger className="campaign-tabs__tab" value={CampaignTab.Register}>
              <Glyph name="list-checks" />
              {REGISTER_TEXTS.tab}
            </Tabs.Trigger>
          ) : null}
        </Tabs.List>
        <Tabs.Content value={CampaignTab.Surveys}>
          <Surveys member={member} access={surveyAccess} today={today} embedded />
        </Tabs.Content>
        <Tabs.Content value={CampaignTab.Deployments}>
          <Deployments
            member={member}
            access={access}
            embedded
            onFormChange={setFormOpen}
            onRegisterEntry={(day) => {
              setEntryDay(day);
              setTab(CampaignTab.Register);
            }}
            {...deployments}
          />
        </Tabs.Content>
        {coordinates ? (
          <Tabs.Content value={CampaignTab.Register}>
            <FieldRegister member={member} entryDay={entryDay} onPage={setImportPage} />
          </Tabs.Content>
        ) : null}
      </Tabs.Root>
    </div>
  );
}
