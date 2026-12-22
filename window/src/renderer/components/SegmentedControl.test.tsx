import { render, screen, waitFor } from '@testing-library/react';
import { userEvent } from '@testing-library/user-event';
import { useState, type ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { SegmentedControl, SegmentLayout, SegmentSize } from './SegmentedControl.tsx';

type View = 'etiquetar' | 'pistas' | 'conversacion';

const OPTIONS = [
  { value: 'etiquetar', label: 'Etiquetar' },
  { value: 'pistas', label: 'Pistas y cajas' },
  { value: 'conversacion', label: 'Conversación' },
] as const;

function Harness({ onChange }: { readonly onChange: (value: View) => void }): ReactNode {
  const [value, setValue] = useState<View>('etiquetar');
  return (
    <SegmentedControl
      label="Vista"
      options={OPTIONS}
      value={value}
      onValueChange={(next) => {
        setValue(next);
        onChange(next);
      }}
    />
  );
}

describe('SegmentedControl', () => {
  it('is a named radio group with one chosen option', () => {
    render(<Harness onChange={vi.fn()} />);

    const group = screen.getByRole('radiogroup', { name: 'Vista' });

    expect(group).toBeVisible();
    expect(screen.getByRole('radio', { name: 'Etiquetar' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'Pistas y cajas' })).not.toBeChecked();
  });

  it('reports the value of the option that a click chooses', async () => {
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    await userEvent.click(screen.getByRole('radio', { name: 'Conversación' }));

    expect(onChange).toHaveBeenCalledExactlyOnceWith('conversacion');
    expect(screen.getByRole('radio', { name: 'Conversación' })).toBeChecked();
  });

  it('leaves a disabled option unchosen and reports no value when a click reaches it', async () => {
    const onChange = vi.fn();
    render(
      <SegmentedControl
        label="Vista"
        options={[
          { value: 'etiquetar', label: 'Etiquetar' },
          { value: 'conversacion', label: 'Conversación', disabled: true },
        ]}
        value="etiquetar"
        onValueChange={onChange}
      />,
    );

    await userEvent.click(screen.getByRole('radio', { name: 'Conversación' }));

    expect(screen.getByRole('radio', { name: 'Conversación' })).toBeDisabled();
    expect(onChange).not.toHaveBeenCalled();
    expect(screen.getByRole('radio', { name: 'Etiquetar' })).toBeEnabled();
  });

  it('moves the choice with the arrow keys after one Tab into the group', async () => {
    const onChange = vi.fn<(value: View) => void>();
    render(<Harness onChange={onChange} />);

    await userEvent.tab();
    // Radix moves the focus in a timer and chooses the option only if the arrow key is still
    // down when the focus arrives, so each key is held until its option is chosen, as a
    // person's finger holds it for a moment.
    for (const [key, name] of [
      ['ArrowRight', 'Pistas y cajas'],
      ['ArrowRight', 'Conversación'],
      ['ArrowLeft', 'Pistas y cajas'],
    ] as const) {
      await userEvent.keyboard(`{${key}>}`);
      await waitFor(() => {
        expect(screen.getByRole('radio', { name })).toBeChecked();
      });
      await userEvent.keyboard(`{/${key}}`);
    }

    expect(onChange.mock.calls.map(([value]) => value)).toEqual([
      'pistas',
      'conversacion',
      'pistas',
    ]);
    expect(screen.getByRole('radio', { name: 'Pistas y cajas' })).toHaveFocus();
  });

  it('keeps only the chosen option in the Tab order', async () => {
    render(
      <>
        <Harness onChange={vi.fn()} />
        <button type="button">Después</button>
      </>,
    );

    await userEvent.tab();
    await userEvent.tab();

    expect(screen.getByRole('button', { name: 'Después' })).toHaveFocus();
  });

  it('hugs its options at the regular size unless the screen asks for more', () => {
    render(<Harness onChange={vi.fn()} />);

    expect(screen.getByRole('radiogroup')).toHaveClass('segmented--hug', 'segmented--regular');
  });

  it.each([
    [SegmentLayout.Fill, 'segmented--fill'],
    [SegmentLayout.Equal, 'segmented--equal'],
  ] as const)(
    'takes the %s layout and the compact size when the screen asks for them',
    (layout, layoutClass) => {
      render(
        <SegmentedControl
          label="Vista"
          options={OPTIONS}
          value="etiquetar"
          onValueChange={vi.fn()}
          layout={layout}
          size={SegmentSize.Compact}
        />,
      );

      const group = screen.getByRole('radiogroup');

      expect(group).toHaveClass(layoutClass, 'segmented--compact');
      expect(group).not.toHaveClass('segmented--hug');
    },
  );
});
