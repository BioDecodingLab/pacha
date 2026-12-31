import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useState } from 'react';
import { expect, fn, userEvent, waitFor, within } from 'storybook/test';

import { Stage } from '../../../.storybook/stage.tsx';
import { ChoiceChips } from './ChoiceChips.tsx';
import { Glyph } from './icons.tsx';
import { SegmentedControl } from './SegmentedControl.tsx';
import { SelectField } from './SelectField.tsx';
import { Slider } from './Slider.tsx';
import { Switch } from './Switch.tsx';
import { TextField } from './TextField.tsx';
import '../../../.storybook/galleries.css';

const CAMPAIGNS = [
  { value: 'monitoreo-2025', label: 'Monitoreo 2025' },
  { value: 'monitoreo-2024', label: 'Monitoreo 2024' },
  { value: 'piloto-2023', label: 'Piloto 2023' },
] as const;

type Campaign = (typeof CAMPAIGNS)[number]['value'];

const BEHAVIOURS = [
  { value: 'camina', label: 'Camina' },
  { value: 'come', label: 'Come' },
  { value: 'mira', label: 'Mira la cámara' },
  { value: 'no-se-ve', label: 'No se ve' },
] as const;

const ROLES = [
  { value: 'anotadora', label: 'Anotadora' },
  { value: 'experta', label: 'Experta' },
  { value: 'especialista', label: 'Especialista' },
] as const;

const decimal = new Intl.NumberFormat('es', { minimumFractionDigits: 2 });

// The eight fields of the Figma frame «Formularios» [72:510]. The Figma's organisation and
// person give way to invented ones (D-1082).
function Fields(): ReactNode {
  return (
    <div className="forms-gallery__fields">
      <TextField label="Normal" placeholder="Por ejemplo: RIV15" />
      <TextField label="Con foco" defaultValue="Reserva Los Robles" data-visual-state="focus" />
      <TextField
        label="Con error"
        defaultValue="78.1945"
        check={{ kind: 'error', message: 'Queda a 9 000 km de los otros: ¿falta el signo menos?' }}
      />
      <TextField
        label="Correcto"
        defaultValue="Mi unidad / PACHA"
        icon={<Glyph name="folder-open" />}
        check={{ kind: 'valid', message: 'La carpeta existe y PACHA puede escribir en ella.' }}
      />
      <SelectField<Campaign>
        label="Lista desplegable"
        options={CAMPAIGNS}
        value="monitoreo-2025"
        onValueChange={fn()}
      />
      <TextField label="Desactivado" defaultValue="equipo@reserva.example" disabled />
      <TextField
        label="Con icono"
        defaultValue="25 jun 2025, 10:00"
        icon={<Glyph name="calendar" />}
      />
      <TextField label="Opcional" defaultValue="45 cm" optional />
    </div>
  );
}

// The switches, segments, chips and slider of the same frame, each under its heading.
function Controls(): ReactNode {
  return (
    <div className="forms-gallery__controls">
      <div className="forms-gallery__group">
        <p className="forms-gallery__heading">Interruptores</p>
        <Switch label="Activado" checked onCheckedChange={fn()} />
        <Switch label="Desactivado" checked={false} onCheckedChange={fn()} />
      </div>
      <div className="forms-gallery__group">
        <p className="forms-gallery__heading">Segmentos</p>
        <SegmentedControl
          label="Regla de consenso"
          options={[
            { value: 'firme', label: 'Firme' },
            { value: 'expertas', label: '+ expertas' },
            { value: 'humano', label: 'Humano' },
            { value: 'modelo', label: 'Modelo' },
          ]}
          value="firme"
          onValueChange={fn()}
        />
        <SegmentedControl
          label="Vista"
          options={[
            { value: 'etiquetar', label: 'Etiquetar' },
            { value: 'pistas', label: 'Pistas y cajas' },
            { value: 'conversacion', label: 'Conversación' },
          ]}
          value="pistas"
          onValueChange={fn()}
        />
      </div>
      <div className="forms-gallery__group forms-gallery__group--chips">
        <p className="forms-gallery__heading">Opciones</p>
        <ChoiceChips
          label="Comportamiento"
          options={BEHAVIOURS}
          value={['camina']}
          onValueChange={fn()}
        />
        <ChoiceChips
          label="Roles"
          options={ROLES}
          value={['anotadora', 'experta']}
          onValueChange={fn()}
        />
      </div>
      <div className="forms-gallery__group forms-gallery__group--slider">
        <p className="forms-gallery__heading">Deslizador</p>
        <Slider
          label="Confianza objetivo"
          value={0.95}
          onValueChange={fn()}
          min={0}
          max={1}
          step={0.01}
          formatValue={(value) => decimal.format(value)}
        />
      </div>
    </div>
  );
}

const meta = {
  title: 'Components/Forms',
  component: TextField,
  args: { label: 'Código de la cámara', placeholder: 'Por ejemplo: RIV15' },
  decorators: [
    (Story) => (
      <Stage surface="page">
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof TextField>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The fields and controls of the Figma frame, in the light mode. */
export const All: Story = {
  render: () => (
    <div className="stage__stack">
      <Fields />
      <Controls />
    </div>
  ),
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const boxes = [...canvasElement.querySelectorAll('.field__box')].map((box) =>
      Math.round(box.getBoundingClientRect().height),
    );
    // The Figma's boxes are 43 px high, and 44 px with the focus's 2 px line.
    await expect(boxes).toEqual([43, 44, 43, 43, 43, 43, 43, 43]);
    const thumb = canvasElement.querySelector('.slider__thumb');
    const range = canvasElement.querySelector('.slider__range');
    // The thumb's centre stands at the end of the range, on the value, as in the Figma.
    await expect(thumb?.getBoundingClientRect().left).toBeCloseTo(
      range?.getBoundingClientRect().right ?? 0,
      0,
    );
  },
};

/** The same fields and controls in the dark mode. */
export const AllDark: Story = {
  render: () => (
    <div className="stage__stack">
      <Fields />
      <Controls />
    </div>
  ),
  globals: { mode: 'oscuro' },
};

/** A row of chips whose chosen ones are blue with a tick, as a list of characteristics draws. */
export const TickedChips: Story = {
  render: () => (
    <ChoiceChips label="Roles" options={ROLES} value={['experta']} onValueChange={fn()} tick />
  ),
  play: async ({ canvasElement }) => {
    const pressed = canvasElement.querySelectorAll('[aria-pressed="true"]');
    const ticked = canvasElement.querySelectorAll('.choice-chip:has(.choice-chip__tick)');
    // The tick keeps the chosen state from resting on colour alone (D-1106).
    await expect([...ticked]).toEqual([...pressed]);
    await expect(pressed).toHaveLength(1);
  },
};

/** A field at rest, with its example. */
export const Normal: Story = {};

/** An error ties its message to the field, so a screen reader reads both. */
export const WithError: Story = {
  args: {
    label: 'Latitud',
    defaultValue: '78.1945',
    check: { kind: 'error', message: 'Queda a 9 000 km de los otros: ¿falta el signo menos?' },
  },
  play: async ({ canvasElement }) => {
    const input = within(canvasElement).getByLabelText('Latitud');
    await expect(input).toHaveAttribute('aria-invalid', 'true');
    await expect(input).toHaveAccessibleDescription(
      'Queda a 9 000 km de los otros: ¿falta el signo menos?',
    );
  },
};

/** A warning keeps the value valid and ties its message to the field. */
export const WithWarning: Story = {
  args: {
    label: 'Licencia',
    defaultValue: 'CC BY-NC 4.0',
    check: { kind: 'warning', message: 'La licencia prohíbe el uso comercial.' },
  },
  play: async ({ canvasElement }) => {
    const input = within(canvasElement).getByLabelText('Licencia');
    await expect(input).not.toHaveAttribute('aria-invalid');
    await expect(input).toHaveAccessibleDescription('La licencia prohíbe el uso comercial.');
  },
};

/** A disabled field takes no input. */
export const Disabled: Story = {
  args: { label: 'Correo', defaultValue: 'equipo@reserva.example', disabled: true },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByLabelText('Correo')).toBeDisabled();
  },
};

/** A hint after the label says what the field takes, and joins the field's description. */
export const WithHint: Story = {
  args: { label: 'Autores', hint: 'con su rol y sin correo' },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByLabelText('Autores')).toHaveAccessibleDescription(
      'con su rol y sin correo',
    );
  },
};

/** An icon before the value is decorative, so the label alone names the select. */
export const SelectWithIcon: Story = {
  render: () => (
    <SelectField<Campaign>
      label="Campaña"
      icon={<Glyph name="map-pin" />}
      options={CAMPAIGNS}
      value="monitoreo-2025"
      onValueChange={fn()}
    />
  ),
};

/** A select in error shows the icon and the message, and reads both after its hint. */
export const SelectWithError: Story = {
  render: () => (
    <SelectField<Campaign>
      label="Campaña"
      hint="una sola"
      options={CAMPAIGNS}
      value={undefined}
      onValueChange={fn()}
      placeholder="Elige una campaña"
      check={{ kind: 'error', message: 'Falta la campaña.' }}
    />
  ),
  play: async ({ canvasElement }) => {
    const select = within(canvasElement).getByRole('combobox', { name: 'Campaña' });
    await expect(select).toHaveAttribute('aria-invalid', 'true');
    await expect(select).toHaveAccessibleDescription('una sola Falta la campaña.');
  },
};

function CampaignSelect(): ReactNode {
  const [value, setValue] = useState<Campaign | undefined>(undefined);
  return (
    <SelectField
      label="Campaña"
      options={CAMPAIGNS}
      value={value}
      onValueChange={setValue}
      placeholder="Elige una campaña"
    />
  );
}

/** The keyboard opens the select, moves through its list and chooses an option. */
export const SelectByKeyboard: Story = {
  render: () => <CampaignSelect />,
  play: async ({ canvasElement }) => {
    const trigger = within(canvasElement).getByRole('combobox', { name: 'Campaña' });
    await expect(trigger).toHaveTextContent('Elige una campaña');
    trigger.focus();
    await userEvent.keyboard('{Enter}');
    const list = await within(document.body).findByRole('listbox');
    await expect(within(list).getAllByRole('option')).toHaveLength(3);
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await waitFor(() => expect(trigger).toHaveTextContent('Monitoreo 2024'));
    await expect(trigger).toHaveFocus();
  },
};

function BoxesSwitch(): ReactNode {
  const [checked, setChecked] = useState(false);
  return <Switch label="Mostrar las cajas" checked={checked} onCheckedChange={setChecked} />;
}

/** Space toggles the switch, and a click on its label too. */
export const SwitchToggles: Story = {
  render: () => <BoxesSwitch />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const control = canvas.getByRole('switch', { name: 'Mostrar las cajas' });
    await expect(control).not.toBeChecked();
    control.focus();
    await userEvent.keyboard(' ');
    await expect(control).toBeChecked();
    await userEvent.click(canvas.getByText('Mostrar las cajas'));
    await expect(control).not.toBeChecked();
  },
};

function BehaviourChips(): ReactNode {
  const [value, setValue] = useState<readonly string[]>(['camina']);
  return (
    <ChoiceChips
      label="Comportamiento"
      options={BEHAVIOURS}
      value={value}
      onValueChange={setValue}
    />
  );
}

/** The arrow keys move along the chips, and Space chooses or releases one. */
export const ChipsByKeyboard: Story = {
  render: () => <BehaviourChips />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const walks = canvas.getByRole('button', { name: 'Camina' });
    await expect(walks).toHaveAttribute('aria-pressed', 'true');
    walks.focus();
    await userEvent.keyboard('{ArrowRight} ');
    await expect(canvas.getByRole('button', { name: 'Come' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await userEvent.keyboard('{ArrowLeft} ');
    await expect(walks).toHaveAttribute('aria-pressed', 'false');
  },
};

function TargetSlider(): ReactNode {
  const [value, setValue] = useState(0.95);
  return (
    <Slider
      label="Confianza objetivo"
      value={value}
      onValueChange={setValue}
      min={0}
      max={1}
      step={0.01}
      formatValue={(shown) => decimal.format(shown)}
    />
  );
}

/** The arrow keys move the slider one step, and a screen reader hears the value as shown. */
export const SliderByKeyboard: Story = {
  render: () => <TargetSlider />,
  play: async ({ canvasElement }) => {
    const slider = within(canvasElement).getByRole('slider', { name: 'Confianza objetivo' });
    await expect(slider).toHaveAttribute('aria-valuetext', '0,95');
    slider.focus();
    await userEvent.keyboard('{ArrowLeft}{ArrowLeft}');
    await expect(slider).toHaveAttribute('aria-valuetext', '0,93');
    await userEvent.keyboard('{End}');
    await expect(slider).toHaveAttribute('aria-valuetext', '1,00');
  },
};
