/**
 * The states of the screen «Lotes» inside the application frame, with a fake core that answers
 * as UC-06's scenarios do. The journeys of `e2e/batches.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';

import { AvatarTone } from '../../components/Avatar.tsx';
import type { FakeLocalApi } from '../../api/fake-local-api.ts';
import type { components } from '../../../shared/api/schema.ts';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { Batches, type BatchesProps } from './Batches.tsx';
import {
  COORDINATOR,
  DRAFT,
  HELD,
  HoldingApi,
  partitionApi,
  PROPOSAL,
  refused,
  STATION_4,
  STATION_5,
  STILL,
  SURVEY,
  TakenLevelApi,
  uuid,
} from './fixtures.ts';
import { NO_FILTERS } from './partition-view.ts';
import { CallOutcome } from '../../api/local-api.ts';

type Scope = components['schemas']['PartitionScope'];

interface StoryProps extends Omit<BatchesProps, 'coordinator'> {
  /** The fake core of the story. */
  readonly api: FakeLocalApi;
  /** Whether the person has entered with her account. */
  readonly entered?: boolean;
}

const BATCHES_ID = screenId('lotes');
const SET = uuid(11, 1);

function BatchesInFrame({ api, entered = true, ...props }: StoryProps): ReactNode {
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(BATCHES_ID).map((route) =>
          route.id === BATCHES_ID
            ? {
                ...route,
                Screen: () => (
                  <Batches
                    {...props}
                    coordinator={entered ? COORDINATOR : undefined}
                    timing={props.timing ?? STILL}
                  />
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
      person={{ name: 'Nora Salcedo', roles: 'Coordinadora', tone: AvatarTone.Amber }}
    />
  );
}

const meta = {
  title: 'Screens/Batches',
  component: BatchesInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: partitionApi() },
  beforeEach: () => {
    window.location.hash = `#/${BATCHES_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof BatchesInFrame>;

export default meta;
type Story = StoryObj<typeof meta>;

const LOCKED_SCOPE: Scope = {
  kind: 'Annotation',
  level: 'Stations',
  survey: SURVEY,
  stations: [STATION_4],
  deployments: [],
  prioritised_set: null,
  batches: [],
};

const openBatches = (): FakeLocalApi =>
  partitionApi().answer('/annotation/list_batches_to_distribute', {
    outcome: CallOutcome.Done,
    answer: [{}, {}] as never,
  });

export const Loading: Story = {
  args: { api: new HoldingApi(['/annotation/list_batches_to_distribute']) },
};

export const Empty: Story = {};

export const OpenBatches: Story = { args: { api: openBatches() } };

export const CoreUnavailable: Story = {
  args: {
    api: partitionApi().answer('/annotation/list_batches_to_distribute', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
};

export const NoMember: Story = { args: { entered: false } };

export const Sentence: Story = { args: { page: 'partition' } };

const DRAWN_LOCK: Scope = { ...LOCKED_SCOPE, stations: [STATION_5] };

// Frame 52:3183: a period, two applied filters, another's lock and a marked batch.
export const Proposal: Story = {
  args: {
    page: 'partition',
    draft: {
      ...DRAFT,
      from: '2025-05-01',
      to: '2025-06-30',
      filters: { ...NO_FILTERS, observation_type: 'animal', confidence_band: 'VeryUnsure' },
    },
    api: partitionApi().answer('/annotation/list_scope_locks', {
      outcome: CallOutcome.Done,
      answer: [
        {
          holder: '00000000-0001-4000-8000-000000000002',
          since: '2026-11-02T15:00:00Z',
          asked_fields: [],
          asked_for: DRAWN_LOCK,
          shared_levels: [DRAWN_LOCK],
        },
      ],
    }),
  },
  play: async ({ canvas, userEvent }) => {
    await userEvent.click(await canvas.findByRole('checkbox', { name: 'Marcar Lote 2' }));
  },
};

export const Held: Story = {
  args: {
    page: 'partition',
    draft: DRAFT,
    api: partitionApi().answer('/annotation/get_held_sequences', {
      outcome: CallOutcome.Done,
      answer: HELD,
    }),
  },
};

export const LockedOut: Story = {
  args: {
    page: 'partition',
    draft: DRAFT,
    api: partitionApi()
      .answer('/annotation/lock_partition', refused(409, 'LevelLockedByAnotherCoordinator'))
      .answer('/annotation/get_lock_conflict', {
        outcome: CallOutcome.Done,
        answer: {
          holder: '00000000-0001-4000-8000-000000000002',
          since: '2026-11-02T15:00:00Z',
          asked_fields: [],
          asked_for: { ...LOCKED_SCOPE, stations: [STATION_4] },
          shared_levels: [{ ...LOCKED_SCOPE, stations: [STATION_4] }],
        },
      }),
  },
};

export const NothingEnters: Story = {
  args: {
    page: 'partition',
    draft: { ...DRAFT, filters: { ...NO_FILTERS, day_or_night: 'Day' } },
    api: partitionApi()
      .answer('/annotation/get_partition_proposal', {
        outcome: CallOutcome.Done,
        answer: {
          ...PROPOSAL,
          batches: [],
          sequences_entering: 0,
          left_out: [{ reason: 'FiltersLeaveOut', count: 214 }],
        },
      })
      .answer('/media/list_unverified_sequences', { outcome: CallOutcome.Done, answer: [] }),
  },
};

const accept: Story['play'] = async ({ canvas, userEvent }) => {
  await userEvent.click(await canvas.findByRole('button', { name: 'Aceptar la partición' }));
};

export const Lapsed: Story = {
  args: {
    page: 'partition',
    draft: DRAFT,
    api: partitionApi().answer('/annotation/accept_partition', refused(409, 'PartitionLockLapsed')),
  },
  play: accept,
};

// The time that has passed since the mark of her lock, which the story of the taken level sets.
let slept = 0;
const SLEEPING = { heartbeatMs: STILL.heartbeatMs, clock: () => STILL.clock() + slept };

export const LapsedTaken: Story = {
  args: { page: 'partition', draft: DRAFT, api: new TakenLevelApi(), timing: SLEEPING },
  beforeEach: () => {
    slept = 0;
  },
  play: async (context) => {
    // The button shows before the proposal, so the reservation says when her lock is held.
    await context.canvas.findByText(/reservadas para ti/);
    // Twelve minutes on: her lock lapsed after ten, and the other coordinator took the level
    // after eleven.
    slept = 12 * 60_000;
    await accept(context);
  },
};

export const SizeOutOfRange: Story = {
  args: {
    page: 'partition',
    draft: { ...DRAFT, size: '300' },
    api: partitionApi().answer('/annotation/list_left_out_groups', {
      outcome: CallOutcome.Done,
      answer: [{ reason: 'FiltersLeaveOut', count: 62 }],
    }),
  },
};

export const PrioritisedSet: Story = {
  args: {
    page: 'partition',
    draft: { ...DRAFT, choice: 'PrioritisedSet', set: SET, size: '100' },
    api: partitionApi()
      .answer('/annotation/get_latest_prioritised_set', {
        outcome: CallOutcome.Done,
        answer: {
          set: SET,
          count: 152,
          released_by: 'Iris Vega',
          released_on: '2026-10-01',
        } as never,
      })
      .answer('/annotation/get_partition_proposal', {
        outcome: CallOutcome.Done,
        answer: {
          ...PROPOSAL,
          batches: PROPOSAL.batches.map((batch, index) => ({
            ...batch,
            priority: index * 40 + 1,
          })),
        },
      }),
  },
};

export const Created: Story = { args: { page: 'partition', draft: DRAFT }, play: accept };

export const Waiting: Story = {
  args: { page: 'partition', draft: DRAFT },
  play: async (context) => {
    await accept(context);
    await context.userEvent.click(
      await context.canvas.findByRole('button', { name: 'Ver lo que falta de MON25-1002-7f30' }),
    );
  },
};

export const NotCounted: Story = {
  args: {
    page: 'partition',
    draft: DRAFT,
    api: partitionApi().answer('/annotation/get_partition_result', {
      outcome: CallOutcome.Done,
      answer: {
        batches: [],
        counted: false,
        earlier_act: 'un lote de otra coordinadora',
        answers_discarded: 0,
        assignments_closed: [],
        fields_reopened: 0,
        sequences_freed: 0,
      },
    }),
  },
  play: accept,
};
