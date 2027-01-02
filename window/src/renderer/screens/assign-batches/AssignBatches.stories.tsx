/** The states of the dialogs that give batches to people, on the page «Lotes» (UC-07). */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, waitFor, within } from 'storybook/test';

import { AvatarTone } from '../../components/Avatar.tsx';
import { ApplicationFrame } from '../../shell/ApplicationFrame.tsx';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import { Batches } from '../batches/Batches.tsx';
import { assignmentOf, batchOf, figuresOf, FOLLOWED } from '../batches/follow-fixtures.ts';
import { COORDINATOR, done, refused, SPECIES, STILL, uuid } from '../batches/fixtures.ts';
import {
  ASSIGNABLE,
  AssignCore,
  assignmentSummary,
  BATCH,
  HELD,
  IRIS,
  NINA,
  PILAR,
  SARA,
  SUMMARY,
  TEO,
} from './fixtures.ts';

const BATCHES_ID = screenId('lotes');

function AssignInFrame({ api }: { readonly api: AssignCore }): ReactNode {
  const [routes] = useState(
    () =>
      new RouteTable(
        storyRows(BATCHES_ID).map((route) =>
          route.id === BATCHES_ID
            ? {
                ...route,
                Screen: () => <Batches coordinator={COORDINATOR} timing={STILL} />,
              }
            : route,
        ),
      ),
  );
  return (
    <ApplicationFrame
      routes={routes}
      api={api}
      person={{ name: 'Nora Salcedo', roles: 'Coordinador', tone: AvatarTone.Amber }}
    />
  );
}

const meta = {
  title: 'Screens/Assign batches',
  component: AssignInFrame,
  parameters: { layout: 'fullscreen' },
  args: { api: new AssignCore() },
  beforeEach: () => {
    window.location.hash = `#/${BATCHES_ID}`;
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof AssignInFrame>;

export default meta;
type Story = StoryObj<typeof meta>;

type Play = NonNullable<Story['play']>;

const page = () => within(document.body);

const choose =
  (numbers: readonly number[], people: readonly string[] = []): Play =>
  async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    for (const number of numbers) {
      await userEvent.click(
        await canvas.findByRole('checkbox', { name: `Elegir ${batchOf(number).code}` }),
      );
    }
    await userEvent.click(canvas.getByRole('button', { name: 'Asignar personas' }));
    for (const name of people) {
      const [box] = await page().findAllByRole('checkbox', { name: new RegExp(`^${name}`) });
      if (box !== undefined) {
        await userEvent.click(box);
      }
    }
  };

const people =
  (button?: string): Play =>
  async ({ canvasElement }) => {
    await userEvent.click(
      await within(canvasElement).findByRole('button', {
        name: `Acciones de ${batchOf(1).code}`,
      }),
    );
    await userEvent.click(await page().findByRole('menuitem', { name: /Personas y respuestas/ }));
    await page().findByText('Pilar Rivas');
    if (button !== undefined) {
      await userEvent.click(page().getByRole('button', { name: button }));
      await page().findByRole('textbox', { name: 'Motivo' });
    }
  };

export const Named: Story = {
  play: choose([3], ['Pilar Rivas', 'Teo Lara']),
};

export const Refused: Story = {
  args: {
    api: (() => {
      const api = new AssignCore();
      api.inner
        .answer(
          '/annotation/list_refused_people',
          done([
            { batch: BATCH, person: TEO, reason: 'RuleNeedsNoMorePeople', restricted_field: null },
          ]),
        )
        .answer(
          '/annotation/list_room_warnings',
          done([
            {
              batch: BATCH,
              person: PILAR,
              free_room: 3_221_225_472,
              media_size: 1_932_735_283,
              room_above_floor: 1_073_741_824,
            },
          ]),
        );
      return api;
    })(),
  },
  play: choose([3], ['Pilar Rivas', 'Teo Lara']),
};

// A review batch gathers doubts from several cards, so its heading gives its species group
// (frames 739:100936 and 740:101253).
export const ReviewBatch: Story = {
  args: {
    api: new AssignCore(
      FOLLOWED.map((batch) =>
        batch.kind === 'Review'
          ? { ...batch, card_or_station: null, species_group: 'Dudas de aves' }
          : batch,
      ),
    ),
  },
  play: choose([5], ['Sara Soto']),
};

export const BadTimeLimit: Story = {
  play: async (context) => {
    await choose([5], ['Sara Soto'])(context);
    await userEvent.type(await page().findByRole('textbox', { name: /Tiempo límite/ }), '0');
  },
};

export const Issued: Story = {
  play: async (context) => {
    await choose([3], ['Teo Lara'])(context);
    const confirm = await page().findByRole('button', { name: 'Asignar' });
    // The button stays disabled until the core has checked the chosen people, so an earlier press
    // would do nothing (D-1119).
    await waitFor(() => expect(confirm).toBeEnabled());
    await userEvent.click(confirm);
    await page().findByRole('dialog', { name: 'Asignaciones emitidas' });
  },
};

/** The page before she chooses. */
export const Page: Story = {};

/** Nobody active may hold a review batch (UC-07 E1). */
export const NobodyCanTake: Story = {
  args: {
    api: (() => {
      const api = new AssignCore();
      api.inner.answer(
        '/annotation/list_assignable_people',
        done(ASSIGNABLE.filter((each) => each.roles.includes('annotator'))),
      );
      return api;
    })(),
  },
  play: choose([5]),
};

/** One batch that another coordinator is changing and one with nothing left (UC-07 E4, E5). */
export const BatchesLeftOut: Story = {
  args: {
    api: (() => {
      const api = new AssignCore();
      api.inner
        .answer(
          '/annotation/list_excluded_batches',
          done([
            {
              batch: BATCH,
              reason: 'BatchBeingChanged',
              changed_by: TEO,
              since: '2025-09-28T10:05:00Z',
            },
          ]),
        )
        .answer('/annotation/list_batch_field_needs', refused(409, 'ReviewBatchNothingLeft'));
      return api;
    })(),
  },
  play: choose([3, 5]),
};

/** The doubtful fields of a review batch need one or two agreeing answers (UC-07 V3, D-505). */
export const FieldsThatNeedMore: Story = {
  args: {
    api: (() => {
      const api = new AssignCore();
      api.inner.answer(
        '/annotation/list_batch_field_needs',
        done(
          [1, 1, 3].map((needed, index) => ({
            sequence_field: uuid(32, index),
            agreeing_answers_needed: needed,
          })),
        ),
      );
      return api;
    })(),
  },
  play: choose([5], ['Nina Vidal']),
};

// The report's row of a person who has finished the batch, whose answers she can discard.
const finishedRow = (holder: string, person: string) =>
  assignmentOf(batchOf(1), {
    assignment: uuid(30, 9),
    holder,
    person,
    state: 'Complete',
    progress: { answered: 4, total: 4 },
  });

export const AssignmentsOfABatch: Story = {
  args: {
    api: (() => {
      const api = new AssignCore();
      api.assignments = [...api.assignments, finishedRow(IRIS, 'Iris Mora')];
      api.inner
        .answer(
          '/annotation/get_batch_to_distribute',
          done(
            figuresOf(batchOf(1), {
              held_off: { person: NINA, note: 'Los vídeos no abren.' },
              silent_assignments: [
                {
                  assignment: assignmentSummary(1).assignment,
                  batch: HELD,
                  person: PILAR,
                  since: '2025-09-28',
                },
              ],
            }),
          ),
        )
        .answer(
          '/annotation/list_batches_with_open_fields',
          done([{ batch: HELD, open_fields: [SPECIES], people: [PILAR, SARA] }]),
        )
        .answer(
          '/media/list_media_shortfalls',
          done([
            {
              batch: HELD,
              person: PILAR,
              room_needed: 1_932_735_283,
              room_free_above_floor: 0,
              sequences_waiting: 2,
            },
          ]),
        );
      return api;
    })(),
  },
  play: people(),
};

export const ReplaceAPerson: Story = { play: people('Reemplazar a Pilar Rivas') };

export const CancelAnAssignment: Story = {
  play: people('Cancelar la asignación de Pilar Rivas'),
};

export const DiscardAnswers: Story = {
  args: {
    api: (() => {
      const api = new AssignCore();
      api.atWork = [assignmentSummary(1)];
      api.assignments = [
        ...api.assignments.filter((row) => row.holder !== TEO),
        finishedRow(TEO, 'Teo Lara'),
      ];
      api.inner.answer(
        '/annotation/get_answer_summary',
        done({
          ...SUMMARY,
          fields: [
            { field: uuid(4, 2), person_match: 0.58, others_match: 0.92, suggestion: 'Discard' },
            { field: SPECIES, person_match: 0.96, others_match: 0.95, suggestion: 'Keep' },
          ],
        }),
      );
      return api;
    })(),
  },
  play: people('Descartar las respuestas de Teo Lara'),
};

// A review batch that the coordinator holds, where she reads no answer of a field not yet Final.
const hiddenFields = (): AssignCore => {
  const api = new AssignCore([batchOf(1, { kind: 'Review', holders: [COORDINATOR, PILAR] })]);
  api.inner.answer('/annotation/get_answer_summary', done({ answer_count: 5, fields: [] }));
  return api;
};

export const HiddenField: Story = {
  args: { api: hiddenFields() },
  play: people('Cancelar la asignación de Pilar Rivas'),
};

export const OpenWarning: Story = {
  args: { api: hiddenFields() },
  play: async (context) => {
    await people('Cancelar la asignación de Pilar Rivas')(context);
    await userEvent.click(await page().findByRole('button', { name: 'Mostrar el campo 1' }));
  },
};

export const HiddenAnswers: Story = {
  args: {
    api: (() => {
      const api = new AssignCore([batchOf(1, { holders: [COORDINATOR, PILAR] })]);
      api.inner
        .answer('/annotation/get_answer_summary', done({ answer_count: 5, fields: [] }))
        .answer(
          '/annotation/list_waiting_sequences',
          done([{ sequence: uuid(101, 0), waiting_fields: [SPECIES] }]),
        );
      return api;
    })(),
  },
  play: people('Cancelar la asignación de Pilar Rivas'),
};

export const NoticeDays: Story = {
  play: async ({ canvasElement }) => {
    await userEvent.click(
      await within(canvasElement).findByRole('button', { name: 'Aviso sin respuesta' }),
    );
    await page().findByRole('dialog', { name: 'Aviso de asignaciones sin respuesta' });
  },
};
