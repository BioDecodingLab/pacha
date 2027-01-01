import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, fn, waitFor, within } from 'storybook/test';

import { FakeLocalApi } from '../api/fake-local-api.ts';
import type { Role } from '../api/sign-in.tsx';
import { AvatarTone } from '../components/Avatar.tsx';
import { Glyph } from '../components/icons.tsx';
import { HOME_LABEL } from '../screens/home/texts.ts';
import { ApplicationFrame } from './ApplicationFrame.tsx';
import { NAVIGATION_RULES } from './navigation-rules.ts';
import { RouteTable } from './routes.tsx';
import { SCREEN_TEXTS } from './shell-texts.ts';
import { rolesLine } from './sidebar-roles.ts';
import '../../../.storybook/galleries.css';

// A stand-in screen that names itself, since the screens arrive with their own tasks.
function standIn(label: string): () => ReactNode {
  return function StandInScreen(): ReactNode {
    return <h1 className="frame-story__screen">{label}</h1>;
  };
}

// The square stands in for the Phosphor icons, which arrive with the screens that use them.
const coordinatorRoutes = new RouteTable(
  NAVIGATION_RULES.map((rule) => ({
    ...rule,
    icon: <Glyph name="square" />,
    Screen: standIn(rule.label),
  })),
);

// Each story opens the screen of its address, and the address returns to none after it.
function atAddress(hash: string): () => () => void {
  return () => {
    window.location.hash = hash;
    return () => {
      window.location.hash = '';
    };
  };
}

// What the window gives the frame for a person with these roles.
function personWith(name: string, roles: readonly Role[]) {
  return { person: { name, roles: rolesLine(roles), tone: AvatarTone.Amber }, roles };
}

const meta = {
  title: 'Shell/ApplicationFrame',
  component: ApplicationFrame,
  args: {
    routes: coordinatorRoutes,
    api: new FakeLocalApi(),
    ...personWith('Nora Salcedo', ['coordinator', 'expert']),
    onSearch: fn(),
  },
  beforeEach: atAddress('#/lotes'),
} satisfies Meta<typeof ApplicationFrame>;

export default meta;

type Story = StoryObj<typeof meta>;

/**
 * A coordinator on «Lotes», in the layout of the window's width: the full sidebar from 1440 px,
 * the icon rail from 1024 px and the menu button below.
 */
export const Coordinator: Story = {
  play: async ({ canvasElement }) => {
    // The frame writes the title in an effect, which may run after the play starts.
    await waitFor(() => expect(document.title).toBe(`${SCREEN_TEXTS.batches} · PACHA`));
    await expect(
      within(canvasElement).getByRole('heading', { level: 1, name: SCREEN_TEXTS.batches }),
    ).toBeVisible();
  },
};

/** The coordinator's frame in the dark mode. */
export const CoordinatorDark: Story = { globals: { mode: 'oscuro' } };

/** The home screen of the person's own work, whose breadcrumbs name it alone. */
export const Home: Story = {
  beforeEach: atAddress(''),
  play: async () => {
    await waitFor(() => expect(document.title).toBe(`${HOME_LABEL} · PACHA`));
  },
};

/** The frame as the window ships it before any screen task: no entry, no top bar. */
export const NoScreenYet: Story = {
  render: ({ api }) => <ApplicationFrame routes={new RouteTable([])} api={api} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('main')).toBeEmptyDOMElement();
    await waitFor(() => expect(document.title).toBe('PACHA'));
  },
};

// The full sidebar shows from 1440 px (D-403), so the stories of a role's groups take that width.
const WIDE_WINDOW = {
  parameters: {
    viewport: {
      options: { wide: { name: 'Ventana ancha', styles: { width: '1440px', height: '900px' } } },
    },
  },
  globals: { viewport: { value: 'wide' } },
} satisfies Story;

/**
 * An annotator, who sees «Mi trabajo» alone (frame 73:450). This story and the next ones leave
 * the checks of their entries to the tests of the roles and to the keyboard journey: the journeys
 * also open the stories at 1024 and 640 px, where a play function that looks for the full sidebar
 * would fail.
 */
export const Annotator: Story = {
  ...WIDE_WINDOW,
  args: personWith('Mario Cevallos', ['annotator']),
  beforeEach: atAddress('#/anotar'),
};

/** An expert, who sees every group but «Coordinar», as her variant of frame 395:687 does. */
export const Expert: Story = {
  ...WIDE_WINDOW,
  args: personWith('Clara Benítez', ['expert']),
  beforeEach: atAddress('#/revisar'),
};

/** A specialist, who works on the fields that experts escalate, sees «Mi trabajo» alone. */
export const Specialist: Story = {
  ...WIDE_WINDOW,
  args: personWith('Mateo Ibarra', ['specialist']),
  beforeEach: atAddress('#/conversaciones'),
};

/** An ML practitioner, whose card wraps the glossary's long name of the role. */
export const MachineLearningPractitioner: Story = {
  ...WIDE_WINDOW,
  args: personWith('Marta Paredes', ['ML practitioner']),
  beforeEach: atAddress('#/modelos'),
};

/** A member who awaits a role sees «Inicio» alone (UC-44 E2, frame 961:187317). */
export const AwaitsARole: Story = {
  ...WIDE_WINDOW,
  args: personWith('Mario Cevallos', []),
  beforeEach: atAddress(''),
};
