/**
 * Every state of «Seguimiento del trabajo» in the window frame (frames 52:3857, 934:152601 and
 * 398:88267), with invented people and batch codes (D-1082).
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { userEvent, within } from 'storybook/test';

import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { ANSWERS, ASSIGNABLE, SUMMARY } from '../assign-batches/fixtures.ts';
import { done, refused } from '../batches/fixtures.ts';
import { REPORT_SCREEN } from './address.ts';
import { AssignmentsReport } from './AssignmentsReport.tsx';
import { BATCH_B, PERSON, ReportCore, TODAY } from './fixtures.ts';

function ReportInFrame({
  api,
  signedIn = true,
}: {
  readonly api: ReportCore;
  readonly signedIn?: boolean;
}): ReactNode {
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(REPORT_SCREEN).map((route) =>
          route.id === REPORT_SCREEN
            ? {
                ...route,
                Screen: () => (
                  <AssignmentsReport person={signedIn ? PERSON : undefined} today={TODAY} />
                ),
              }
            : route,
        ),
      ),
  );
  return (
    <ApplicationFrame
      routes={routes}
      api={api}
      person={{ name: 'Celia Mora', roles: 'Coordinadora', tone: AvatarTone.Amber }}
    />
  );
}

const meta = {
  title: 'Screens/Assignments report',
  component: ReportInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: new ReportCore() },
  beforeEach: () => {
    window.location.hash = `#/${REPORT_SCREEN}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof ReportInFrame>;

export default meta;
type Story = StoryObj<typeof meta>;
type Play = NonNullable<Story['play']>;

const body = () => within(document.body);

// The reads of the dialog that replaces a person (UC-07 V1).
const actingCore = (): ReportCore => {
  const core = new ReportCore();
  core
    .answer('/annotation/get_batch_change_result', done({ batches: [BATCH_B], freed_sequences: 0 }))
    .answer('/annotation/get_answer_summary', done(SUMMARY))
    .answer('/annotation/list_person_answers', done(ANSWERS))
    .answer(
      '/annotation/get_last_answer',
      done({ answered_at: '2025-10-06T12:00:00Z', within_notice_days: false }),
    )
    .answer('/annotation/list_assignable_people', done(ASSIGNABLE))
    .answer('/annotation/list_observation_fields', done([]));
  return core;
};

export const Report: Story = { args: { api: actingCore() } };

const offlineCore = (): ReportCore => {
  const core = new ReportCore();
  const at = new Date(2025, 9, 28, 7, 40).toISOString();
  core
    .answer(
      '/synchronisation/get_last_synchronisation',
      done({ last_synchronised_at: at, figures_may_be_out_of_date: true }),
    )
    .answer('/synchronisation/get_last_synchronisation_time', done(at));
  return core;
};

/** UC-42 E2. */
export const Offline: Story = { args: { api: offlineCore() } };

const openMenu: Play = async ({ canvasElement }) => {
  await userEvent.click(
    await within(canvasElement).findByRole('button', {
      name: `Acciones de Hugo Paz en ${BATCH_B.code}`,
    }),
  );
  await body().findByRole('menu');
};

/** UC-42 V2. */
export const RowMenu: Story = { play: openMenu };

/** UC-42 V2: the replacement that the menu starts. */
export const Replace: Story = {
  args: { api: actingCore() },
  play: async (context) => {
    await openMenu(context);
    await userEvent.click(await body().findByRole('menuitem', { name: 'Reemplazar a Hugo Paz…' }));
    await body().findByRole('textbox', { name: 'Motivo' });
  },
};

// The exact name, because the sidebar holds «Personas».
const choose =
  (filter: string, option: string): Play =>
  async ({ canvasElement }) => {
    await userEvent.click(await within(canvasElement).findByRole('button', { name: filter }));
    await userEvent.click(await body().findByRole('menuitemradio', { name: option }));
  };

/** UC-42 E1. */
export const EmptyList: Story = {
  play: async (context) => {
    await choose('Persona', 'Iker Luna (anotador)')(context);
    await choose('Estado', 'Emitida')(context);
  },
};

export const ByPerson: Story = {
  play: async ({ canvasElement }) => {
    await userEvent.click(await within(canvasElement).findByRole('radio', { name: 'Por persona' }));
  },
};

const failedCore = (): ReportCore => {
  const core = new ReportCore();
  core.call = () => Promise.resolve(refused(403));
  return core;
};

export const Failed: Story = { args: { api: failedCore() } };

export const SignedOut: Story = { args: { signedIn: false } };
