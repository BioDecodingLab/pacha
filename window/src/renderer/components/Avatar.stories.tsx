import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, within } from 'storybook/test';

import { Stage, StageRow } from '../../../.storybook/stage.tsx';
import { AVATAR_SIZES, Avatar, AvatarTone } from './Avatar.tsx';

const PEOPLE: readonly (readonly [name: string, tone: AvatarTone])[] = [
  ['Marta Paredes', AvatarTone.Amber],
  ['Nora', AvatarTone.Leaf],
  ['Laura Arias', AvatarTone.Violet],
  ['Elisa Vega', AvatarTone.Blue],
  ['Olga', AvatarTone.Red],
];

function Gallery(): ReactNode {
  return (
    <Stage>
      {AVATAR_SIZES.map((size) => (
        <StageRow key={size} label={`${String(size)} px`}>
          {PEOPLE.map(([name, tone]) => (
            <Avatar key={name} name={name} tone={tone} size={size} />
          ))}
        </StageRow>
      ))}
    </Stage>
  );
}

const meta = {
  title: 'Components/Avatar',
  component: Avatar,
  args: { name: 'Marta Paredes', tone: AvatarTone.Amber },
  decorators: [
    (Story) => (
      <Stage>
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof Avatar>;

export default meta;

type Story = StoryObj<typeof meta>;

/** Every size of the Figma in each of the five fills. */
export const SizesAndTones: Story = {
  render: () => <Gallery />,
  play: async ({ canvasElement }) => {
    const avatars = within(canvasElement).getAllByRole('img');
    await expect(avatars).toHaveLength(AVATAR_SIZES.length * PEOPLE.length);
    await expect(avatars.map((avatar) => avatar.getBoundingClientRect().width)).toEqual(
      AVATAR_SIZES.flatMap((size) => PEOPLE.map(() => size)),
    );
  },
};

/** The same avatars in the dark mode: the fills stay, because they are brand colours. */
export const SizesAndTonesDark: Story = { render: () => <Gallery />, globals: { mode: 'oscuro' } };

/** An avatar beside the person's written name leaves the accessibility tree. */
export const BesideTheName: Story = {
  render: () => (
    <StageRow>
      <Avatar name="Laura Arias" tone={AvatarTone.Violet} decorative />
      <span>Laura Arias</span>
    </StageRow>
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).queryByRole('img')).toBeNull();
  },
};
