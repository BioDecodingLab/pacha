/**
 * Every state of the home and of the search, each on the whole window with a fake core
 * (UC-51). The people and codes are invented (D-1082).
 */

import type { Meta, StoryObj } from '@storybook/react-vite';
import { expect, fn, userEvent, within } from 'storybook/test';

import { App } from '../../App.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { screenId } from '../../shell/navigation.ts';
import { RouteTable } from '../../shell/routes.tsx';
import { storyRows } from '../../shell/story-rows.ts';
import {
  ANNOTATOR_WORK,
  COORDINATOR_WORK,
  SPECIALIST,
  EXPERT_WORK,
  homeCore,
  EXPERT,
  heldAssignment,
  item,
  MARIO,
  nextThing,
  NORA,
  NOW,
  pendingWork,
  PRACTITIONER_WORK,
  SPECIALIST_WORK,
  PRACTITIONER,
  WAITING,
} from './fixtures.ts';

const meta = {
  title: 'Screens/Home',
  component: App,
  // A fixed set of sidebar rows, so the row of a new screen changes no baseline of the home.
  args: { onHeavyWorkChange: fn(), routes: new RouteTable(storyRows(screenId('inicio'))) },
  // Each story opens the window at its start, where the home is.
  beforeEach: () => {
    window.location.hash = '';
    return () => {
      window.location.hash = '';
    };
  },
} satisfies Meta<typeof App>;

export default meta;

type Story = StoryObj<typeof meta>;

// Waits for the text that shows the state has arrived.
function shows(text: string | RegExp): NonNullable<Story['play']> {
  return async ({ canvasElement }) => {
    await expect((await within(canvasElement).findAllByText(text))[0]).toBeVisible();
  };
}

// A camera to find, which the keyboard journey opens with Ctrl K.
function coordinatorCore(): ReturnType<typeof homeCore> {
  return homeCore(NORA, COORDINATOR_WORK).answer('/desktop_shell/list_matches', {
    outcome: CallOutcome.Done,
    answer: [{ kind: 'Camera', name: 'EST04', item: 'c1' }],
  });
}

export const Coordinator: Story = {
  args: { api: coordinatorCore() },
  play: shows('Lo siguiente, por rol'),
};

// An organisation founded today: every step of UC-46 step 4 is left.
const STEPS_LEFT = pendingWork([
  {
    role: 'coordinator',
    next_thing: nextThing('FoundingStepsLeft', 'WriteConfidentialityCommitment'),
    items: [
      'WriteConfidentialityCommitment',
      'InvitePeople',
      'GiveSpeciesTable',
      'ImportCameraRegister',
      'ConnectEpicollect',
      'ImportCardArchive',
      'ReviewConsensusRule',
    ].map((step) => item('FoundingStepsLeft', { subject: step })),
  },
]);

export const FoundingSteps: Story = {
  args: { api: homeCore(NORA, STEPS_LEFT) },
  play: shows('Dar la tabla de especies'),
};

export const Commitment: Story = {
  args: { api: homeCore(NORA, STEPS_LEFT) },
  play: async ({ canvasElement }) => {
    const steps = await within(canvasElement).findByRole('region', {
      name: 'Prepara tu organización',
    });
    await userEvent.click(
      within(steps).getByRole('button', { name: 'Escribir el compromiso de confidencialidad' }),
    );
    // The dialog stands in a portal at the end of the page, outside the canvas.
    await expect(await within(document.body).findByRole('dialog')).toBeVisible();
  },
};

export const Annotator: Story = {
  args: {
    api: homeCore(MARIO, ANNOTATOR_WORK).answer(
      '/annotation/get_open_assignment',
      heldAssignment('a0000000-0000-4000-8000-000000000001'),
    ),
  },
  play: shows('Devolver el lote'),
};

export const Expert: Story = {
  args: { api: homeCore(EXPERT, EXPERT_WORK) },
  play: shows('Para ti hoy'),
};

export const Specialist: Story = {
  args: { api: homeCore(SPECIALIST, SPECIALIST_WORK) },
  play: shows(/Especialista invitado hasta el/u),
};

export const Practitioner: Story = {
  args: { api: homeCore(PRACTITIONER, PRACTITIONER_WORK) },
  play: shows('Seguir la ejecución'),
};

export const AwaitingRole: Story = {
  args: { api: homeCore(WAITING) },
  play: shows('Eres un miembro que espera un rol'),
};

export const NothingAwaits: Story = {
  args: {
    api: homeCore(MARIO, pendingWork([{ role: 'annotator', next_thing: null, items: [] }])).answer(
      '/annotation/get_what_to_start',
      {
        outcome: CallOutcome.Done,
        answer: { batches_on_offer: 3, recommended: null },
      },
    ),
  },
  play: shows(/hay 3 en oferta/u),
};

export const Offline: Story = {
  args: {
    api: homeCore(EXPERT, EXPERT_WORK).answer('/synchronisation/get_last_synchronisation', {
      outcome: CallOutcome.Done,
      answer: {
        figures_may_be_out_of_date: true,
        last_synchronised_at: new Date(NOW.getTime() - 86_400_000).toISOString(),
      },
    }),
  },
  play: shows('Trabajas sin conexión.'),
};

export const NotBuilt: Story = {
  args: { api: homeCore(NORA) },
  play: shows('PACHA todavía no puede mostrar lo que te espera.'),
};

function registerCore(): ReturnType<typeof homeCore> {
  return homeCore(NORA, COORDINATOR_WORK)
    .answer('/field_register/get_register_erasure_preview', {
      outcome: CallOutcome.Done,
      answer: { visits: 120, typed_notes: 45, recordings: 14 },
    })
    .answer('/field_register/answer_register_notes_line', {
      outcome: CallOutcome.Done,
      answer: undefined,
    });
}

export const RegisterPreview: Story = {
  args: { api: registerCore() },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'No' }));
    // The dialog stands in a portal outside the canvas.
    await expect(await within(document.body).findByRole('dialog')).toBeVisible();
  },
};

export const RegisterErased: Story = {
  args: { api: registerCore() },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'No' }));
    await userEvent.click(await within(document.body).findByRole('button', { name: 'Confirmar' }));
    await expect(await canvas.findByText(/pasaron a «Papelera»/u)).toBeVisible();
  },
};

export const RegisterRefused: Story = {
  args: {
    api: registerCore().answer('/field_register/answer_register_notes_line', {
      outcome: CallOutcome.CoreUnavailable,
    }),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole('button', { name: 'Sí' }));
    await expect(await canvas.findByRole('alert')).toBeVisible();
  },
};

export const Search: Story = {
  args: {
    api: homeCore(NORA, COORDINATOR_WORK).answer('/desktop_shell/list_matches', {
      outcome: CallOutcome.Done,
      answer: [
        { kind: 'Camera', name: 'EST04', item: 'c1' },
        { kind: 'Deployment', name: 'Despliegue EST04 · mayo a octubre', item: 'd1' },
        { kind: 'Batch', name: 'Lote EST25-1002-c4d2', item: 'b1' },
      ],
    }),
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByText('Lo siguiente, por rol');
    await userEvent.keyboard('{Control>}k{/Control}');
    const page = within(document.body);
    await userEvent.type(await page.findByRole('combobox'), 'EST04');
    await expect(await page.findByRole('option', { name: /Lote EST25/u })).toBeVisible();
  },
};

// The focus stays on the input, so the list must scroll to the row that the keys reach, which
// only a browser draws.
export const SearchScrolls: Story = {
  args: {
    api: homeCore(NORA, COORDINATOR_WORK).answer('/desktop_shell/list_matches', {
      outcome: CallOutcome.Done,
      answer: Array.from({ length: 40 }, (_, index) => ({
        kind: 'Camera' as const,
        name: `EST${String(index)}`,
        item: `c${String(index)}`,
      })),
    }),
  },
  play: async ({ canvasElement }) => {
    await within(canvasElement).findByText('Lo siguiente, por rol');
    await userEvent.keyboard('{Control>}k{/Control}');
    const page = within(document.body);
    await userEvent.type(await page.findByRole('combobox'), 'EST');
    await page.findByRole('option', { name: /EST39/u });

    await userEvent.keyboard('{ArrowDown>30/}');

    const row = page.getByRole('option', { selected: true }).getBoundingClientRect();
    const list = page.getByRole('listbox').getBoundingClientRect();
    await expect(row.top).toBeGreaterThanOrEqual(list.top);
    await expect(row.bottom).toBeLessThanOrEqual(list.bottom);
  },
};

export const CoordinatorDark: Story = { ...Coordinator, globals: { mode: 'oscuro' } };
export const AnnotatorDark: Story = { ...Annotator, globals: { mode: 'oscuro' } };
export const ExpertDark: Story = { ...Expert, globals: { mode: 'oscuro' } };
export const SpecialistDark: Story = { ...Specialist, globals: { mode: 'oscuro' } };
export const PractitionerDark: Story = { ...Practitioner, globals: { mode: 'oscuro' } };
export const SearchDark: Story = { ...Search, globals: { mode: 'oscuro' } };
