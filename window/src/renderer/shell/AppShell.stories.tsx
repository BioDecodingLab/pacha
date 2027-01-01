import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { TEXTS as CONVERSATION } from '../screens/conversation/texts.ts';
import { HOME_LABEL } from '../screens/home/texts.ts';
import { ROUTE_LABEL } from '../screens/take-a-batch/texts.ts';
import { AppShell } from './AppShell.tsx';
import { WindowLayout } from './layout.ts';
import { type NavigationGroup, screenId } from './navigation.ts';
import { GROUP_TEXTS, SCREEN_TEXTS, SHELL_TEXTS } from './shell-texts.ts';

// A plain shape stands in for the Phosphor icons, which arrive with the screens that use them.
function SampleIcon(): ReactNode {
  return (
    <svg width="100%" height="100%" viewBox="0 0 20 20" focusable="false">
      <rect
        x="3"
        y="3"
        width="14"
        height="14"
        rx="4"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
      />
    </svg>
  );
}

// The entries of the Figma's sidebar for an annotator, to show the shell with content.
const groups: readonly NavigationGroup[] = [
  {
    label: GROUP_TEXTS.myWork,
    entries: [
      { id: screenId('inicio'), label: HOME_LABEL, icon: <SampleIcon /> },
      { id: screenId('anotar'), label: ROUTE_LABEL, icon: <SampleIcon /> },
      { id: screenId('respuestas'), label: 'Respuestas a mis dudas', icon: <SampleIcon /> },
    ],
  },
];

// The 13 entries of the Figma's open narrow menu, frame 157:15321, in its four groups.
const figmaGroups: readonly NavigationGroup[] = [
  {
    label: GROUP_TEXTS.myWork,
    entries: [
      { id: screenId('inicio'), label: HOME_LABEL, icon: <SampleIcon /> },
      { id: screenId('conversaciones'), label: CONVERSATION.title, icon: <SampleIcon /> },
    ],
  },
  {
    label: GROUP_TEXTS.coordinate,
    entries: [
      { id: screenId('lotes'), label: SCREEN_TEXTS.batches, icon: <SampleIcon /> },
      { id: screenId('secuencias'), label: 'Secuencias', icon: <SampleIcon /> },
      { id: screenId('personas'), label: SCREEN_TEXTS.people, icon: <SampleIcon /> },
      { id: screenId('campanas'), label: SCREEN_TEXTS.surveys, icon: <SampleIcon /> },
      { id: screenId('camaras'), label: SCREEN_TEXTS.cameras, icon: <SampleIcon /> },
      { id: screenId('tarjetas'), label: SCREEN_TEXTS.cards, icon: <SampleIcon /> },
    ],
  },
  {
    label: 'Datos',
    entries: [
      { id: screenId('acuerdo'), label: 'Acuerdo entre personas', icon: <SampleIcon /> },
      { id: screenId('conjuntos'), label: SCREEN_TEXTS.datasets, icon: <SampleIcon /> },
      { id: screenId('exportar'), label: SCREEN_TEXTS.export, icon: <SampleIcon /> },
      { id: screenId('ejecutar-modelo'), label: 'Ejecutar el modelo', icon: <SampleIcon /> },
    ],
  },
  {
    label: GROUP_TEXTS.organisation,
    entries: [{ id: screenId('regla'), label: SCREEN_TEXTS.consensusRule, icon: <SampleIcon /> }],
  },
];

// A stand-in for the Figma's person card, 54 px high, which arrives with its own task.
function PersonCard(): ReactNode {
  return (
    <p
      style={{
        display: 'flex',
        alignItems: 'center',
        minHeight: 54,
        margin: 0,
        paddingInline: 10,
        color: 'var(--color-sobre-bosque-tinta)',
      }}
    >
      Tarjeta de la persona
    </p>
  );
}

// The ring of the focus draws 4 px outside a control: 2 px of offset and 2 px of line.
const FOCUS_RING_REACH = 4;

// The text spacing that WCAG 2.2 criterion 1.4.12 lets a person set, applied to every element
// as the criterion's own test does: line height 1.5, letter spacing 0.12 em, word spacing
// 0.16 em and 2 em after each paragraph.
const WCAG_TEXT_SPACING = `
  * { line-height: 1.5 !important; letter-spacing: 0.12em !important;
      word-spacing: 0.16em !important; }
  p { margin-bottom: 2em !important; }
`;

// Where the text of an element ends on the screen, which a box that lets its text overflow does
// not show.
function textRight(element: Element): number {
  const range = document.createRange();
  range.selectNodeContents(element);
  return range.getBoundingClientRect().right;
}

const meta = {
  title: 'Shell/AppShell',
  component: AppShell,
  args: {
    layout: WindowLayout.Wide,
    groups,
    activeId: screenId('inicio'),
    onNavigate: fn(),
    topBar: <p className="story-breadcrumb">Inicio</p>,
  },
} satisfies Meta<typeof AppShell>;

export default meta;

type Story = StoryObj<typeof meta>;

/** 1440 px and wider: the full sidebar of 248 px. */
export const Wide: Story = {};

/** The wide layout in the dark mode. */
export const WideDark: Story = { globals: { mode: 'oscuro' } };

/** From 1024 to 1439 px: the icon rail of 72 px, whose buttons carry their labels as names. */
export const Medium: Story = { args: { layout: WindowLayout.Medium } };

/** The medium layout in the dark mode. */
export const MediumDark: Story = {
  args: { layout: WindowLayout.Medium },
  globals: { mode: 'oscuro' },
};

/** A rail button shows its tooltip and a light focus ring when the keyboard reaches it. */
export const MediumWithTooltip: Story = {
  args: { layout: WindowLayout.Medium },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.tab();
    await userEvent.tab();
    const button = canvas.getByRole('button', { name: HOME_LABEL });
    await expect(button).toHaveFocus();
    await expect(await within(document.body).findByRole('tooltip')).toHaveTextContent(HOME_LABEL);
    // «Sobre bosque/marca», #DCE9DF, which reaches 10:1 on the forest green.
    await expect(getComputedStyle(button).outlineColor).toBe('rgb(220, 233, 223)');
  },
};

/** Below 1024 px: one column, with the sidebar behind the menu button. */
export const Narrow: Story = { args: { layout: WindowLayout.Narrow } };

/** The narrow layout with its menu open over the content. */
export const NarrowMenuOpen: Story = {
  args: { layout: WindowLayout.Narrow },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: SHELL_TEXTS.openMenu }));
    const menu = await within(document.body).findByRole('dialog', { name: SHELL_TEXTS.menu });
    await expect(
      within(menu).getByRole('navigation', { name: SHELL_TEXTS.mainNavigation }),
    ).toBeVisible();
  },
};

/** The narrow menu in the dark mode. */
export const NarrowMenuOpenDark: Story = { ...NarrowMenuOpen, globals: { mode: 'oscuro' } };

// The narrow layout with the open screen, the 13 entries and the card of frame 157:15321.
const figmaMenuArgs = {
  layout: WindowLayout.Narrow,
  groups: figmaGroups,
  activeId: screenId('lotes'),
  topBar: <p className="story-breadcrumb">{SCREEN_TEXTS.batches}</p>,
  sidebarFooter: () => <PersonCard />,
};

/**
 * The smallest window, 640 by 560 px, with the Figma's 13 entries and the person's card: the
 * open menu scrolls, so the keyboard and the mouse reach its last entry and the card. Each label
 * stays on one line, as the Figma draws it.
 */
export const NarrowMenuOpenSmallest: Story = {
  args: figmaMenuArgs,
  parameters: {
    viewport: {
      options: {
        smallest: { name: 'Ventana mínima', styles: { width: '640px', height: '560px' } },
      },
    },
  },
  globals: { viewport: { value: 'smallest' } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect([window.innerWidth, window.innerHeight]).toEqual([640, 560]);
    await userEvent.click(canvas.getByRole('button', { name: SHELL_TEXTS.openMenu }));
    const menu = within(
      await within(document.body).findByRole('dialog', { name: SHELL_TEXTS.menu }),
    );
    const navigation = menu.getByRole('navigation', { name: SHELL_TEXTS.mainNavigation });
    const entries = within(navigation).getAllByRole('button');
    await expect(entries).toHaveLength(13);
    // Each label stays on one line, so each entry keeps the Figma's 34 px.
    await expect(entries.map((entry) => entry.getBoundingClientRect().height)).toEqual(
      Array.from({ length: 13 }, () => 34),
    );

    const lastEntry = menu.getByRole('button', { name: SCREEN_TEXTS.consensusRule });
    lastEntry.focus();
    await expect(lastEntry).toHaveFocus();
    await expect(lastEntry.getBoundingClientRect().bottom + FOCUS_RING_REACH).toBeLessThanOrEqual(
      window.innerHeight,
    );

    navigation.scrollTop = navigation.scrollHeight;
    const card = menu.getByText('Tarjeta de la persona');
    await expect(card.getBoundingClientRect().bottom).toBeLessThanOrEqual(window.innerHeight);
  },
};

/**
 * The frame's own window, 680 by 720 px, with the Figma's 13 entries and the person's card: the
 * open menu holds them without a scrollbar, and the card sits where frame 157:15321 draws it.
 */
export const NarrowMenuOpenFrameSize: Story = {
  args: figmaMenuArgs,
  parameters: {
    viewport: {
      options: {
        frame: { name: 'Marco de la Figma', styles: { width: '680px', height: '720px' } },
      },
    },
  },
  globals: { viewport: { value: 'frame' } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect([window.innerWidth, window.innerHeight]).toEqual([680, 720]);
    await userEvent.click(canvas.getByRole('button', { name: SHELL_TEXTS.openMenu }));
    const menu = within(
      await within(document.body).findByRole('dialog', { name: SHELL_TEXTS.menu }),
    );
    const navigation = menu.getByRole('navigation', { name: SHELL_TEXTS.mainNavigation });

    await expect(navigation.scrollHeight).toBe(navigation.clientHeight);
    const lastEntry = menu.getByRole('button', { name: SCREEN_TEXTS.consensusRule });
    await expect(lastEntry.getBoundingClientRect().bottom).toBe(650);
    const card = menu.getByText('Tarjeta de la persona').getBoundingClientRect();
    await expect([card.top, card.bottom]).toEqual([665, 719]);
  },
};

/**
 * The Figma's 13 entries under the text spacing of WCAG 2.2 criterion 1.4.12: a label that no
 * longer fits its line wraps, so every label ends inside its entry and the sidebar.
 */
export const WideWithTextSpacing: Story = {
  args: { groups: figmaGroups, activeId: screenId('acuerdo') },
  decorators: [
    (Story) => (
      <>
        <style>{WCAG_TEXT_SPACING}</style>
        <Story />
      </>
    ),
  ],
  play: async ({ canvasElement }) => {
    const navigation = within(canvasElement).getByRole('navigation', {
      name: SHELL_TEXTS.mainNavigation,
    });
    const entries = within(navigation).getAllByRole('button');
    await expect(entries).toHaveLength(13);

    const overflowing = entries
      .filter((entry) => {
        const label = entry.querySelector('.sidebar__label');
        return label === null || textRight(label) > entry.getBoundingClientRect().right;
      })
      .map((entry) => entry.textContent);
    await expect(overflowing).toEqual([]);
  },
};
