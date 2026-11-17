import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, within } from 'storybook/test';

import { Stage, StageRow } from '../../../.storybook/stage.tsx';
import { Badge, BadgeTone } from './Badge.tsx';
import { Glyph } from './icons.tsx';

// The four badges of the Figma component «Contenido/Insignia» [395:699], then one badge of each
// of the other tones that the design system's colours allow.
function Gallery(): ReactNode {
  return (
    <Stage>
      <StageRow label="Figma">
        <Badge tone={BadgeTone.Error}>Difícil</Badge>
        <Badge tone={BadgeTone.Warning} icon={<Glyph name="paw" />}>
          Tu lote · fácil
        </Badge>
        <Badge tone={BadgeTone.Success} icon={<Glyph name="folder-open" />}>
          La carpeta está vacía: puedes fundar aquí tu organización
        </Badge>
        <Badge tone={BadgeTone.Success} dot>
          Activo
        </Badge>
      </StageRow>
      <StageRow label="Otros tonos">
        <Badge tone={BadgeTone.Info}>Esta computadora</Badge>
        <Badge tone={BadgeTone.Violet}>Experta</Badge>
        <Badge tone={BadgeTone.Neutral}>Borrador</Badge>
      </StageRow>
    </Stage>
  );
}

const meta = {
  title: 'Components/Badge',
  component: Badge,
  args: { tone: BadgeTone.Warning, children: 'Tu lote · fácil' },
  decorators: [
    (Story) => (
      <Stage>
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof Badge>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The four badges of the Figma and one of each other tone. */
export const Tones: Story = {
  render: () => <Gallery />,
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const badge = within(canvasElement).getByText('Difícil').closest('.badge');
    // The Figma's badge is 22 px high.
    await expect(badge?.getBoundingClientRect().height).toBe(22);
  },
};

/** The same badges in the dark mode, where each ink turns light on a dark fill. */
export const TonesDark: Story = { render: () => <Gallery />, globals: { mode: 'oscuro' } };

/** A badge with a text only. */
export const TextOnly: Story = { args: { tone: BadgeTone.Error, children: 'Difícil' } };

/** A badge with an icon before its text. */
export const WithIcon: Story = {
  render: () => (
    <Badge tone={BadgeTone.Warning} icon={<Glyph name="paw" />}>
      Tu lote · fácil
    </Badge>
  ),
};

/** A badge with a dot before its text. */
export const WithDot: Story = {
  render: () => (
    <Badge tone={BadgeTone.Success} dot>
      Activo
    </Badge>
  ),
};
