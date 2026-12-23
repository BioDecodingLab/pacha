import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import * as fc from 'fast-check';
import { describe, expect, it, vi } from 'vitest';

import { ChoiceChips } from './ChoiceChips.tsx';
import { SelectField } from './SelectField.tsx';
import { Switch } from './Switch.tsx';
import { SearchField, TextField } from './TextField.tsx';

describe('TextField', () => {
  it('names the input by its label and asks for a value unless the field is optional', () => {
    render(
      <>
        <TextField label="Código de la cámara" />
        <TextField label="Distancia" optional />
      </>,
    );

    expect(screen.getByRole('textbox', { name: 'Código de la cámara' })).toBeRequired();
    expect(screen.getByRole('textbox', { name: 'Distancia' })).not.toBeRequired();
    expect(screen.getByText('opcional')).toBeInTheDocument();
  });

  it('marks an error as invalid and reads its message with the field', () => {
    render(<TextField label="Latitud" check={{ kind: 'error', message: 'Falta el signo.' }} />);

    const input = screen.getByRole('textbox', { name: 'Latitud' });
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription('Falta el signo.');
    expect(screen.getByText('Falta el signo.')).toBeVisible();
  });

  it('tells a screen reader that a value is right without drawing text under the field', () => {
    render(<TextField label="Carpeta" check={{ kind: 'valid', message: 'La carpeta existe.' }} />);

    const input = screen.getByRole('textbox', { name: 'Carpeta' });
    expect(input).not.toHaveAttribute('aria-invalid');
    expect(input).toHaveAccessibleDescription('La carpeta existe.');
    expect(screen.getByText('La carpeta existe.')).toHaveClass('visually-hidden');
  });

  it('reads the hint after the label as a description of the field', () => {
    render(<TextField label="Destino" hint="carpeta o unidad" />);

    expect(screen.getByText('carpeta o unidad')).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'Destino' })).toHaveAccessibleDescription(
      'carpeta o unidad',
    );
  });

  it('reads the hint and the message of an error together', () => {
    render(
      <TextField
        label="Destino"
        hint="carpeta o unidad"
        check={{ kind: 'error', message: 'Escribe la carpeta.' }}
      />,
    );

    expect(screen.getByRole('textbox', { name: 'Destino' })).toHaveAccessibleDescription(
      'carpeta o unidad Escribe la carpeta.',
    );
  });

  it('describes nothing and marks nothing while no check has run', () => {
    render(<TextField label="Nombre" />);

    const input = screen.getByRole('textbox', { name: 'Nombre' });
    expect(input).not.toHaveAttribute('aria-describedby');
    expect(input).not.toHaveAttribute('aria-invalid');
  });

  it('passes the input’s own attributes through and keeps a disabled field out of reach', async () => {
    const onChange = vi.fn();
    render(
      <TextField
        label="Correo"
        disabled
        defaultValue="equipo@reserva.example"
        onChange={onChange}
      />,
    );
    const input = screen.getByRole('textbox', { name: 'Correo' });

    await userEvent.type(input, 'x');

    expect(input).toBeDisabled();
    expect(input).toHaveValue('equipo@reserva.example');
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe('SelectField', () => {
  const OPTIONS = [{ value: 'a', label: 'animal' }];
  const LICENCES = [
    { value: 'a', label: 'CC0' },
    { value: 'b', label: 'CC BY 4.0' },
  ];

  it('shows its label above the field and names the field by it', () => {
    render(
      <SelectField label="Valor de PACHA" options={OPTIONS} value="a" onValueChange={vi.fn()} />,
    );

    const label = screen.getByText('Valor de PACHA');
    expect(label.closest('.visually-hidden')).toBeNull();
    expect(screen.getByRole('combobox', { name: 'Valor de PACHA' })).toBeVisible();
  });

  it('keeps a hidden label for assistive tools, so a column header can stand over the fields', () => {
    render(
      <SelectField
        label="Valor de PACHA para animal"
        labelHidden
        options={OPTIONS}
        value="a"
        onValueChange={vi.fn()}
      />,
    );

    expect(
      screen.getByText('Valor de PACHA para animal').closest('.visually-hidden'),
    ).not.toBeNull();
    expect(screen.getByRole('combobox', { name: 'Valor de PACHA para animal' })).toBeVisible();
  });

  it('marks an error as invalid, draws its icon and reads its message with the field', () => {
    render(
      <SelectField
        label="Licencia de las fotos"
        options={LICENCES}
        value={undefined}
        onValueChange={vi.fn()}
        placeholder="Elige una licencia"
        check={{ kind: 'error', message: 'Falta la licencia de las fotos.' }}
      />,
    );

    const select = screen.getByRole('combobox', { name: 'Licencia de las fotos' });
    expect(select).toHaveAttribute('aria-invalid', 'true');
    expect(select).toHaveAccessibleDescription('Falta la licencia de las fotos.');
    expect(select).toHaveClass('field__box--error');
    expect(screen.getByText('Falta la licencia de las fotos.')).toBeVisible();
  });

  // The icon tells the states apart without colour (D-1106), so a warning never draws the tick.
  it('draws the icon of a warning as a text field does, and keeps the choice valid', () => {
    const check = { kind: 'warning', message: 'Aviso.' } as const;
    render(
      <>
        <TextField label="Licencia escrita" check={check} />
        <TextField label="Carpeta" check={{ kind: 'valid', message: 'Existe.' }} />
        <SelectField
          label="Licencia elegida"
          options={LICENCES}
          value="a"
          onValueChange={vi.fn()}
          check={check}
        />
      </>,
    );

    const [typed, right, chosen] = document.querySelectorAll('.field__state svg');
    expect(chosen?.innerHTML).toBe(typed?.innerHTML);
    expect(chosen?.innerHTML).not.toBe(right?.innerHTML);
    expect(screen.getByRole('combobox', { name: 'Licencia elegida' })).not.toHaveAttribute(
      'aria-invalid',
    );
  });

  it('reads the hint as a description of the field and marks nothing before a check ran', () => {
    render(
      <SelectField
        label="Licencia de los datos"
        hint="una por defecto"
        options={LICENCES}
        value="b"
        onValueChange={vi.fn()}
      />,
    );

    const select = screen.getByRole('combobox', { name: 'Licencia de los datos' });
    expect(select).toHaveAccessibleDescription('una por defecto');
    expect(select).not.toHaveAttribute('aria-invalid');
    expect(select).not.toHaveClass('field__box--error');
  });
});

describe('SearchField', () => {
  it('is a search box named by the words of its example text', async () => {
    const onChange = vi.fn();
    render(<SearchField label="Buscar lote" onChange={onChange} />);
    const box = screen.getByRole('searchbox', { name: 'Buscar lote' });

    await userEvent.type(box, 'RIV');

    expect(box).toHaveAttribute('placeholder', 'Buscar lote');
    expect(onChange).toHaveBeenCalledTimes(3);
  });
});

describe('Switch', () => {
  it('reports the new state when the person clicks the switch or its label', async () => {
    const onCheckedChange = vi.fn();
    render(<Switch label="Mostrar las cajas" checked={false} onCheckedChange={onCheckedChange} />);

    await userEvent.click(screen.getByText('Mostrar las cajas'));

    expect(screen.getByRole('switch', { name: 'Mostrar las cajas' })).not.toBeChecked();
    expect(onCheckedChange).toHaveBeenCalledWith(true);
  });

  it('ignores a disabled switch', async () => {
    const onCheckedChange = vi.fn();
    render(<Switch label="Modo oscuro" checked onCheckedChange={onCheckedChange} disabled />);

    await userEvent.click(screen.getByRole('switch', { name: 'Modo oscuro' }));

    expect(onCheckedChange).not.toHaveBeenCalled();
  });
});

const OPTIONS = [
  { value: 'camina', label: 'Camina' },
  { value: 'come', label: 'Come' },
  { value: 'mira', label: 'Mira la cámara' },
  { value: 'no-se-ve', label: 'No se ve' },
] as const;

describe('ChoiceChips', () => {
  it('shows the chosen chips as pressed buttons in a named toolbar', () => {
    render(
      <ChoiceChips
        label="Comportamiento"
        options={OPTIONS}
        value={['come']}
        onValueChange={vi.fn()}
      />,
    );

    expect(screen.getByRole('toolbar', { name: 'Comportamiento' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Come' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Camina' })).toHaveAttribute('aria-pressed', 'false');
  });

  it('draws a tick on each chosen chip of a row that asks for one, and on no other', () => {
    render(
      <ChoiceChips
        label="Comportamiento"
        options={OPTIONS}
        value={['come']}
        onValueChange={vi.fn()}
        tick
      />,
    );

    const tick = '.choice-chip__tick';
    expect(screen.getByRole('button', { name: 'Come' }).querySelector(tick)).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Camina' }).querySelector(tick)).toBeNull();
  });

  // Each of the 25 runs renders the toolbar and clicks one chip through user-event. The property
  // takes about 1.4 s when its file runs alone, and under the node's parallel checks it has
  // exceeded vitest's default limit of 5 s. A limit of 30 s keeps all 25 runs (D-1119).
  const heavyProperty = { timeout: 30_000 };

  it(
    'reports the chosen values in the order of the options, whatever order they were chosen in',
    heavyProperty,
    async () => {
      await fc.assert(
        fc.asyncProperty(
          fc.subarray(OPTIONS.map((option) => option.value)),
          fc.constantFrom(...OPTIONS.map((option) => option.value)),
          async (chosen, clicked) => {
            const onValueChange = vi.fn();
            const { unmount } = render(
              <ChoiceChips
                label="Comportamiento"
                options={OPTIONS}
                value={[...chosen].reverse()}
                onValueChange={onValueChange}
              />,
            );
            const label = OPTIONS.find((option) => option.value === clicked)?.label ?? '';

            await userEvent.click(screen.getByRole('button', { name: label }));

            const expected = OPTIONS.map((option) => option.value).filter((value) =>
              value === clicked ? !chosen.includes(value) : chosen.includes(value),
            );
            expect(onValueChange).toHaveBeenCalledWith(expected);
            unmount();
          },
        ),
        { numRuns: 25 },
      );
    },
  );
});
