import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, fn, within } from 'storybook/test';

import { FakeLocalApi } from '../api/fake-local-api.ts';
import { AvatarTone } from '../components/Avatar.tsx';
import { Glyph } from '../components/icons.tsx';
import { ApplicationFrame } from './ApplicationFrame.tsx';
import { NAVIGATION_RULES } from './navigation-rules.ts';
import { RouteTable } from './routes.tsx';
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

const meta = {
  title: 'Shell/ApplicationFrame',
  component: ApplicationFrame,
  args: {
    routes: coordinatorRoutes,
    api: new FakeLocalApi(),
    person: { name: 'Nora Salcedo', roles: 'Coordinadora · experta', tone: AvatarTone.Amber },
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
    await expect(document.title).toBe('Lotes · PACHA');
    await expect(
      within(canvasElement).getByRole('heading', { level: 1, name: 'Lotes' }),
    ).toBeVisible();
  },
};

/** The coordinator's frame in the dark mode. */
export const CoordinatorDark: Story = { globals: { mode: 'oscuro' } };

/** The home screen of the person's own work, whose breadcrumbs name it alone. */
export const Home: Story = {
  beforeEach: atAddress(''),
  play: async () => {
    await expect(document.title).toBe('Inicio · PACHA');
  },
};

/** The frame as the window ships it before any screen task: no entry, no top bar. */
export const NoScreenYet: Story = {
  render: ({ api }) => <ApplicationFrame routes={new RouteTable([])} api={api} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('main')).toBeEmptyDOMElement();
    await expect(document.title).toBe('PACHA');
  },
};
