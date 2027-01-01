/**
 * The states of the screen «Lotes» inside the application frame, with a fake core that answers
 * as UC-06's scenarios do. The journeys of `e2e/batches.spec.ts` open these stories.
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, userEvent, waitFor, within } from 'storybook/test';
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
  SPECIES,
  HOLDER,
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
  done,
  must,
} from './fixtures.ts';
import { assignmentSummary } from '../assign-batches/fixtures.ts';
import { FOLLOWED, FollowCore, REVIEW_PROPOSAL } from './follow-fixtures.ts';
import { EMPTY_DRAFT, NO_FILTERS } from './partition-view.ts';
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

export const Loading: Story = {
  args: { api: new HoldingApi(['/annotation/list_batches_to_distribute']) },
};

export const Empty: Story = {};

// Rows with a priority, mostly night media, a silent assignment and a field that waits for
// others, which the frame 52:2737 draws.
const listedCore = (): FollowCore => {
  const core = new FollowCore(
    FOLLOWED.map((batch, index) =>
      index === 1
        ? { ...batch, priority: 2 }
        : index === 2
          ? { ...batch, night_share: 0.91 }
          : batch,
    ),
  );
  core.figures.set(must(FOLLOWED[0]).batch, {
    silent_assignments: [
      {
        assignment: uuid(12, 1),
        batch: must(FOLLOWED[0]).batch,
        person: HOLDER,
        since: '2026-09-28',
      },
    ],
  });
  core.figures.set(must(FOLLOWED[3]).batch, { open_fields: [SPECIES] });
  // What the silent person still lacks, which the band above the list says.
  core.inner.answer(
    '/annotation/list_open_assignments',
    done([assignmentSummary(1, { assignment: uuid(12, 1), sequences_left: 2 })]),
  );
  return core;
};

export const List: Story = { args: { api: listedCore() } };

// The reminders of UC-06 V5 and V11 stand above the list (frames 237:23053 and 925:141288).
const remindedCore = (): FollowCore => {
  const core = new FollowCore();
  core.inner
    .answer('/annotation/get_review_reminder', done({ fields_waiting: 59, longest_wait: 'P4DT2H' }))
    .answer(
      '/annotation/get_reopened_fields_reminder',
      done({ cards: [], surveys: [SURVEY], cause: 'AnswersDiscarded', fields_waiting: 120 }),
    );
  return core;
};

export const Reminders: Story = { args: { api: remindedCore() } };

// Opens the menu of a batch and, when an act is named, picks it.
const opening =
  (number: number, act?: RegExp): NonNullable<Story['play']> =>
  async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole('button', { name: `Acciones de MON25-1002-000${String(number)}` }),
    );
    if (act !== undefined) {
      await userEvent.click(await within(document.body).findByRole('menuitem', { name: act }));
      await within(document.body).findByRole('dialog');
    }
  };

export const Menu: Story = { args: { api: new FollowCore() }, play: opening(2) };

export const DeleteBatch: Story = { args: { api: new FollowCore() }, play: opening(3, /^Borrar/) };

export const CancelBatch: Story = {
  args: { api: new FollowCore() },
  play: opening(1, /^Cancelar/),
};

export const DiscardAnswers: Story = {
  args: { api: new FollowCore() },
  play: opening(6, /^Descartar/),
};

export const ChangeBatch: Story = {
  args: { api: new FollowCore() },
  play: async (context) => {
    await opening(3, /^Cambiar/)(context);
    await within(document.body).findByText('Lote nuevo 1 · RIV03_R1');
  },
};

export const TakeOut: Story = {
  args: { api: new FollowCore() },
  play: async (context) => {
    await opening(3, /^Cambiar/)(context);
    const page = within(document.body);
    await userEvent.click(await page.findByRole('radio', { name: /Sacar secuencias/ }));
    await userEvent.click(page.getByRole('button', { name: 'Elegir las secuencias' }));
    // The first checkbox marks every sequence, so the second one marks the first sequence.
    await userEvent.click((await page.findAllByRole('checkbox'))[1] ?? document.body);
  },
};

// UC-06 V8: a holder answered not long ago, so the dialog warns about what arrives late.
const answeringCore = (): FollowCore => {
  const core = new FollowCore();
  core.assignments = core.assignments.map((row, index) =>
    index === 0 ? { ...row, last_answer_on: '2025-06-01' } : row,
  );
  return core;
};

export const FreeSequences: Story = {
  args: { api: answeringCore() },
  play: async (context) => {
    await opening(1, /^Cancelar/)(context);
    const page = within(document.body);
    await userEvent.click(await page.findByRole('radio', { name: /nadie ha respondido/ }));
    await page.findByRole('alert');
  },
};

export const MoveBetween: Story = {
  args: { api: new FollowCore() },
  play: async (context) => {
    await opening(3, /^Cambiar/)(context);
    const page = within(document.body);
    await userEvent.click(await page.findByRole('radio', { name: /Mover secuencias/ }));
    await userEvent.click(await page.findByRole('checkbox', { name: /RIV03_R1-001/ }));
    await page.findByRole('region', { name: 'Así quedan' });
  },
};

export const Merge: Story = {
  args: { api: new FollowCore() },
  play: async (context) => {
    await opening(3, /^Cambiar/)(context);
    const page = within(document.body);
    await userEvent.click(await page.findByRole('radio', { name: /Unirlo/ }));
    await page.findByRole('region', { name: 'Así quedan' });
  },
};

export const ActDone: Story = {
  args: { api: new FollowCore() },
  play: async (context) => {
    await opening(3, /^Borrar/)(context);
    const page = within(document.body);
    await userEvent.click(await page.findByRole('button', { name: 'Borrar el lote' }));
    await page.findByText(/borrado\. Sus 4 secuencias/);
  },
};

const reviewCore = (): FakeLocalApi =>
  partitionApi()
    .answer('/annotation/get_last_batch_size', done(30))
    .answer('/annotation/get_partition_proposal', done(REVIEW_PROPOSAL));

export const ReviewPartition: Story = {
  args: {
    api: reviewCore(),
    page: 'partition',
    draft: { ...EMPTY_DRAFT, survey: SURVEY, kind: 'Review', criterion: 'BySpeciesGroup' },
  },
};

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
  const button = await canvas.findByRole('button', { name: 'Aceptar la partición' });
  // The button shows before the proposal and stays disabled until the proposal arrives, so an
  // earlier press would do nothing and the story would never reach its state (D-1119).
  await waitFor(() => expect(button).toBeEnabled());
  await userEvent.click(button);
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
