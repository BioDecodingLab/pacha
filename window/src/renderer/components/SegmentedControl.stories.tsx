import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, userEvent, waitFor, within } from 'storybook/test';

import { Stage, StageRow } from '../../../.storybook/stage.tsx';
import {
  SegmentedControl,
  SegmentLayout,
  type SegmentOption,
  SegmentSize,
} from './SegmentedControl.tsx';

const PANEL: readonly SegmentOption<string>[] = [
  { value: 'etiquetar', label: 'Etiquetar' },
  { value: 'pistas', label: 'Pistas y cajas' },
  { value: 'conversacion', label: 'Conversación' },
];

interface OptionSet {
  readonly label: string;
  readonly options: readonly SegmentOption<string>[];
  readonly chosen: string;
  /** How the options share the track; hugging unless the frame fixes a wider track. */
  readonly layout?: SegmentLayout;
  /** The size of the control; regular unless the frame is the compact annotation panel. */
  readonly size?: SegmentSize;
  /** The width of the track's column, in px, for the sets that the Figma fixes wider. */
  readonly width?: number;
}

// The ten option sets of the Figma component «Contenido/Segmentado» [395:700], in the order of
// its frame, each with the option that the frame shows as chosen. The six sets that the Figma
// fixes wider than their options sit in columns as wide as its tracks: three keep their options
// at the label's width and three share the track equally.
const SETS: readonly OptionSet[] = [
  {
    label: 'Vista de la secuencia',
    options: PANEL,
    chosen: 'etiquetar',
    layout: SegmentLayout.Fill,
    width: 340,
  },
  {
    label: 'Preguntas',
    options: [
      { value: 'abiertas', label: 'Abiertas · 3' },
      { value: 'resueltas', label: 'Resueltas · 12' },
    ],
    chosen: 'abiertas',
    layout: SegmentLayout.Fill,
    width: 326,
  },
  {
    label: 'Configuración',
    options: [
      { value: 'campos', label: 'Campos de observación' },
      { value: 'individuos', label: 'Individuos' },
      { value: 'campanas', label: 'Campañas' },
    ],
    chosen: 'campos',
  },
  {
    label: 'Fuente (versión corta)',
    options: [
      { value: 'firme', label: 'Firme' },
      { value: 'expertas', label: 'Expertas' },
      { value: 'humano', label: 'Humano' },
      { value: 'modelo', label: 'Modelo' },
    ],
    chosen: 'firme',
    layout: SegmentLayout.Equal,
    width: 258,
  },
  {
    label: 'Gráfico o tabla',
    options: [
      { value: 'grafico', label: 'Gráfico' },
      { value: 'tabla', label: 'Tabla' },
    ],
    chosen: 'grafico',
  },
  {
    label: 'Nivel taxonómico',
    options: [
      { value: 'especie', label: 'Especie' },
      { value: 'genero', label: 'Género' },
      { value: 'familia', label: 'Familia' },
    ],
    chosen: 'especie',
  },
  {
    label: 'Fuente',
    options: [
      { value: 'firme', label: 'Firme' },
      { value: 'expertas', label: '+ expertas' },
      { value: 'humano', label: 'Humano' },
      { value: 'modelo', label: 'Modelo' },
    ],
    chosen: 'expertas',
  },
  {
    label: 'Tipo de secuencia',
    options: [
      { value: 'animal', label: 'Animal' },
      { value: 'persona', label: 'Persona' },
      { value: 'vehiculo', label: 'Vehículo' },
      { value: 'vacia', label: 'Vacía' },
      { value: 'no-se', label: 'No sé' },
    ],
    chosen: 'persona',
    layout: SegmentLayout.Equal,
    width: 310,
  },
  {
    label: 'Dónde buscar',
    options: [
      { value: 'esta', label: 'Esta computadora' },
      { value: 'compartida', label: 'Carpeta compartida' },
    ],
    chosen: 'esta',
    layout: SegmentLayout.Equal,
    width: 378,
  },
  {
    label: 'Panel de anotación, compacto',
    options: PANEL,
    chosen: 'etiquetar',
    layout: SegmentLayout.Fill,
    size: SegmentSize.Compact,
    width: 300,
  },
];

function Controlled({
  label,
  options,
  initial,
  layout,
  size,
}: {
  readonly label: string;
  readonly options: readonly SegmentOption<string>[];
  readonly initial: string;
  readonly layout?: SegmentLayout | undefined;
  readonly size?: SegmentSize | undefined;
}): ReactNode {
  const [value, setValue] = useState(initial);
  return (
    <SegmentedControl
      label={label}
      options={options}
      value={value}
      onValueChange={setValue}
      layout={layout}
      size={size}
    />
  );
}

function Gallery(): ReactNode {
  return (
    <Stage>
      {SETS.map(({ label, options, chosen, layout, size, width }) => (
        <StageRow key={label}>
          <div style={width === undefined ? undefined : { width }}>
            <Controlled
              label={label}
              options={options}
              initial={chosen}
              layout={layout}
              size={size}
            />
          </div>
        </StageRow>
      ))}
    </Stage>
  );
}

const meta = {
  title: 'Components/Segmented control',
  component: SegmentedControl<string>,
  args: {
    label: 'Vista de la secuencia',
    options: PANEL,
    value: 'etiquetar',
    onValueChange: () => undefined,
  },
} satisfies Meta<typeof SegmentedControl<string>>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The ten option sets of the Figma, each with its chosen option. */
export const Sets: Story = {
  render: () => <Gallery />,
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const canvas = within(canvasElement);
    await expect(canvas.getAllByRole('radiogroup')).toHaveLength(10);
    const chosen = canvas.getAllByRole('radio', { checked: true });
    await expect(chosen).toHaveLength(10);
    // The Figma's options are 30 px high inside a track of 38 px, and 28 px inside 36 px in the
    // compact set.
    await expect(chosen[0]?.getBoundingClientRect().height).toBe(30);
    const compact = canvas.getByRole('radiogroup', { name: 'Panel de anotación, compacto' });
    await expect(compact.getBoundingClientRect().height).toBe(36);
    await expect(
      within(compact).getByRole('radio', { name: 'Etiquetar' }).getBoundingClientRect().height,
    ).toBe(28);
    await expect(
      getComputedStyle(within(compact).getByRole('radio', { name: 'Etiquetar' })).fontSize,
    ).toBe('12px');
    // The fill sets span the tracks of the Figma, and their options start at the track's 4 px of
    // padding and keep the width of their label plus the option's padding, 12 px at each side
    // and 8 px in the compact set, so the free space of the track stays after the last option.
    for (const [name, track, padding] of [
      ['Vista de la secuencia', 340, 12],
      ['Preguntas', 326, 12],
      ['Panel de anotación, compacto', 300, 8],
    ] as const) {
      const group = canvas.getByRole('radiogroup', { name });
      const trackBox = group.getBoundingClientRect();
      await expect(trackBox.width).toBe(track);
      const radios = within(group).getAllByRole('radio');
      await expect(radios[0]?.getBoundingClientRect().left).toBe(trackBox.left + 4);
      for (const radio of radios) {
        const label = document.createRange();
        label.selectNodeContents(radio);
        await expect(radio.getBoundingClientRect().width).toBeCloseTo(
          label.getBoundingClientRect().width + 2 * padding,
          0,
        );
      }
      await expect(radios.at(-1)?.getBoundingClientRect().right).toBeLessThan(
        trackBox.right - 4 - 8,
      );
    }
    // The equal sets fill the tracks of the Figma, and their options share the width equally:
    // four of 59.5 px, five of 57.2 px and two of 183 px.
    for (const [name, track, optionWidth] of [
      ['Fuente (versión corta)', 258, 59.5],
      ['Tipo de secuencia', 310, 57.2],
      ['Dónde buscar', 378, 183],
    ] as const) {
      const group = canvas.getByRole('radiogroup', { name });
      await expect(group.getBoundingClientRect().width).toBe(track);
      for (const radio of within(group).getAllByRole('radio')) {
        await expect(radio.getBoundingClientRect().width).toBeCloseTo(optionWidth, 0);
      }
    }
  },
};

/** The ten option sets in the dark mode. */
export const SetsDark: Story = { render: () => <Gallery />, globals: { mode: 'oscuro' } };

/** One Tab enters the group, the arrow keys move the choice, and one more Tab leaves it. */
export const KeyboardPath: Story = {
  render: () => (
    <Stage>
      <Controlled label="Vista de la secuencia" options={PANEL} initial="etiquetar" />
      <button type="button">Después</button>
    </Stage>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.tab();
    await expect(canvas.getByRole('radio', { name: 'Etiquetar' })).toHaveFocus();
    await userEvent.keyboard('{ArrowRight>}');
    await waitFor(() =>
      expect(canvas.getByRole('radio', { name: 'Pistas y cajas' })).toBeChecked(),
    );
    await userEvent.keyboard('{/ArrowRight}');
    await userEvent.tab();
    await expect(canvas.getByRole('button', { name: 'Después' })).toHaveFocus();
  },
};

/** The keyboard focus ring on the chosen option. */
export const Focused: Story = {
  render: () => <Gallery />,
  play: async ({ canvasElement }) => {
    await userEvent.tab();
    const radio = within(canvasElement).getAllByRole('radio', { checked: true })[0];
    await expect(radio).toHaveFocus();
    await expect(getComputedStyle(radio ?? canvasElement).outlineStyle).toBe('solid');
  },
};
