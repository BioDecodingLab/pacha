import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, fn, userEvent, waitFor, within } from 'storybook/test';

import { Stage, StageRow } from '../../../.storybook/stage.tsx';
import {
  Button,
  type ButtonProps,
  ButtonSize,
  ButtonVariant,
  ChipButton,
  ChipIconSide,
  ChipTone,
} from './Button.tsx';
import { Glyph, type GlyphName } from './icons.tsx';

// The labels and icons that the Figma frame «Botones» [72:330] gives each type.
const SAMPLES: readonly {
  readonly variant: ButtonVariant;
  readonly label: string;
  readonly icon: GlyphName;
  readonly shortcut?: string;
}[] = [
  { variant: ButtonVariant.Primary, label: 'Seguir anotando', icon: 'arrow-right', shortcut: 'A' },
  { variant: ButtonVariant.Secondary, label: 'Repartir lotes', icon: 'shuffle' },
  { variant: ButtonVariant.Soft, label: 'Tomar otro lote', icon: 'hand' },
  { variant: ButtonVariant.Text, label: 'Ver todos', icon: 'arrow-right' },
  { variant: ButtonVariant.Danger, label: 'Borrar', icon: 'trash' },
];

function Gallery(): ReactNode {
  return (
    <Stage>
      {[ButtonSize.Large, ButtonSize.Medium].map((size) => (
        <StageRow key={size} label={size === ButtonSize.Large ? 'Grande' : 'Mediano'}>
          {SAMPLES.map(({ variant, label, icon, shortcut }) => (
            <Button
              key={variant}
              variant={variant}
              size={size}
              icon={<Glyph name={icon} />}
              shortcut={shortcut}
            >
              {label}
            </Button>
          ))}
        </StageRow>
      ))}
    </Stage>
  );
}

const meta = {
  title: 'Components/Button',
  component: Button,
  args: {
    variant: ButtonVariant.Primary,
    size: ButtonSize.Large,
    icon: <Glyph name="check-circle" />,
    children: 'Listo, siguiente',
    onClick: fn(),
  },
  decorators: [
    (Story) => (
      <Stage>
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof Button>;

export default meta;

type Story = StoryObj<typeof meta>;

// The attribute data-visual-state holds the hover and pressed looks still, because a story's
// synthetic events cannot set the browser's own :hover and :active (D-1119).
function held(state: 'hover' | 'pressed'): NonNullable<Story['render']> {
  return (args: ButtonProps) => <Button {...args} data-visual-state={state} />;
}

/** The five types in the two sizes, with the labels, icons and shortcut of the Figma. */
export const Types: Story = {
  render: () => <Gallery />,
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const canvas = within(canvasElement);
    const heights = canvas
      .getAllByRole('button')
      .map((button) => button.getBoundingClientRect().height);

    // The Figma's large button is 54 px high and its medium button 40 px.
    await expect(heights).toEqual([54, 54, 54, 54, 54, 40, 40, 40, 40, 40]);
    // «Seguir anotando» with its shortcut measures 249 px in the Figma's large size and 217 px in
    // the medium size.
    const large = canvas.getAllByRole('button', { name: 'Seguir anotando' })[0];
    const medium = canvas.getAllByRole('button', { name: 'Seguir anotando' })[1];
    await expect(large?.getBoundingClientRect().width).toBeCloseTo(249, -1);
    await expect(medium?.getBoundingClientRect().width).toBeCloseTo(217, -1);
  },
};

/** The five types in the dark mode, where the dark button stays dark and the text turns light. */
export const TypesDark: Story = { render: () => <Gallery />, globals: { mode: 'oscuro' } };

/** The primary button at rest. */
export const Normal: Story = {};

/** The primary button with the pointer over it: the amber darkens. */
export const Hover: Story = { render: held('hover') };

/** The primary button pressed: it sinks onto the place of its relief. */
export const Pressed: Story = { render: held('pressed') };

/** The primary button reached by the keyboard: a 2 px ring, 3 px away from the button. */
export const KeyboardFocus: Story = {
  play: async ({ canvasElement }) => {
    await userEvent.tab();
    const button = within(canvasElement).getByRole('button', { name: 'Listo, siguiente' });
    await expect(button).toHaveFocus();
    const style = getComputedStyle(button);
    await expect([style.outlineStyle, style.outlineWidth, style.outlineOffset]).toEqual([
      'solid',
      '2px',
      '3px',
    ]);
  },
};

/** The same ring in the dark mode, where the ink turns light. */
export const KeyboardFocusDark: Story = { ...KeyboardFocus, globals: { mode: 'oscuro' } };

/** The primary button while its action runs: a spinner, no clicks, and the focus stays. */
export const Busy: Story = {
  args: { busy: true, children: 'Guardando…' },
  play: async ({ canvasElement, args }) => {
    await userEvent.tab();
    const button = within(canvasElement).getByRole('button', { name: 'Guardando…' });
    await expect(button).toHaveFocus();
    await expect(button).toHaveAttribute('aria-busy', 'true');
    await userEvent.click(button);
    await expect(args.onClick).not.toHaveBeenCalled();
  },
};

/** The primary button disabled: 40% opacity, out of the keyboard order. */
export const Disabled: Story = {
  args: { disabled: true },
  play: async ({ canvasElement, args }) => {
    const button = within(canvasElement).getByRole('button', { name: 'Listo, siguiente' });
    await userEvent.tab();
    await expect(button).toBeDisabled();
    await expect(button).not.toHaveFocus();
    await userEvent.click(button);
    await expect(args.onClick).not.toHaveBeenCalled();
  },
};

/** The disabled button in the dark mode. */
export const DisabledDark: Story = { ...Disabled, globals: { mode: 'oscuro' } };

/** The shortcut sits inside the button and reaches assistive tools as a key shortcut. */
export const WithShortcut: Story = {
  args: { size: ButtonSize.Medium, shortcut: 'A', children: 'Seguir anotando' },
  play: async ({ canvasElement }) => {
    const button = within(canvasElement).getByRole('button', { name: 'Seguir anotando' });
    await expect(button).toHaveAttribute('aria-keyshortcuts', 'A');
    await expect(button.querySelector('kbd')).toHaveTextContent('A');
  },
};

/** A button without an icon, as the Figma's «Cerrar» in the action bars. */
export const WithoutIcon: Story = {
  args: {
    variant: ButtonVariant.Soft,
    size: ButtonSize.Medium,
    icon: undefined,
    children: 'Cerrar',
  },
};

/** Tab reaches each button once, and Enter and Space run the focused action. */
export const KeyboardPath: Story = {
  render: (args) => (
    <>
      <Button {...args} variant={ButtonVariant.Soft} size={ButtonSize.Medium} icon={undefined}>
        Cancelar
      </Button>
      <Button {...args} variant={ButtonVariant.Primary} size={ButtonSize.Medium} icon={undefined}>
        Enviar a los expertos
      </Button>
    </>
  ),
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await userEvent.tab();
    await expect(canvas.getByRole('button', { name: 'Cancelar' })).toHaveFocus();
    await userEvent.tab();
    await expect(canvas.getByRole('button', { name: 'Enviar a los expertos' })).toHaveFocus();
    await userEvent.keyboard('{Enter}');
    await userEvent.keyboard(' ');
    await waitFor(() => expect(args.onClick).toHaveBeenCalledTimes(2));
  },
};

/** The chip buttons of the Figma frames «ver en la pantalla» and «Ver las 2 por enviar». */
export const Chips: Story = {
  render: () => (
    <StageRow>
      <ChipButton
        tone={ChipTone.Success}
        icon={<Glyph name="arrow-right" />}
        iconSide={ChipIconSide.Start}
      >
        Ver en la pantalla
      </ChipButton>
      <ChipButton tone={ChipTone.Warning} icon={<Glyph name="chevron-right" />}>
        Ver las 2
      </ChipButton>
    </StageRow>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const buttons = canvas.getAllByRole('button');
    await expect(buttons.every((button) => button.getBoundingClientRect().height >= 24)).toBe(true);
    // The Figma draws the arrow of «ver en la pantalla» before its label and the chevron of
    // «Ver las 2» after it.
    const [screenChip, remindersChip] = buttons;
    await expect(screenChip?.firstElementChild).toHaveClass('chip-button__icon');
    await expect(remindersChip?.lastElementChild).toHaveClass('chip-button__icon');
  },
};

/** The chip buttons in the dark mode. */
export const ChipsDark: Story = { ...Chips, globals: { mode: 'oscuro' } };
