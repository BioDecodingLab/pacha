import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { type ReactNode, useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { Banner, BannerTone } from './Banner.tsx';
import {
  BRIEF_NOTICE_DURATION,
  type BriefNotice,
  BriefNoticeProvider,
  useBriefNotices,
} from './BriefNotices.tsx';
import { ConfirmDialog, type ConfirmDialogProps, DialogTone } from './ConfirmDialog.tsx';

function renderDialog(props: Partial<ConfirmDialogProps> = {}): ConfirmDialogProps {
  const all: ConfirmDialogProps = {
    open: true,
    onOpenChange: vi.fn(),
    onConfirm: vi.fn(),
    tone: DialogTone.Danger,
    icon: <span />,
    title: 'Borrar los pesos de Modelo A',
    description: 'Ya no se podrá correr.',
    confirmLabel: 'Borrar los pesos',
    confirmIcon: <span />,
    confirmName: 'Modelo A',
    ...props,
  };
  render(<ConfirmDialog {...all} />);
  return all;
}

// A screen that owns the dialog's state: Cancel closes it through onOpenChange, and the action
// closes it by setting `open` to false, as onConfirm's docstring asks of a screen.
function WeightsScreen({ onConfirm }: { readonly onConfirm: () => void }): ReactNode {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => {
          setOpen(true);
        }}
      >
        Abrir
      </button>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        onConfirm={() => {
          onConfirm();
          setOpen(false);
        }}
        tone={DialogTone.Danger}
        icon={<span />}
        title="Borrar los pesos de Modelo A"
        description="Ya no se podrá correr."
        confirmLabel="Borrar los pesos"
        confirmIcon={<span />}
        confirmName="Modelo A"
      />
    </>
  );
}

describe('ConfirmDialog', () => {
  it('names the dialog by its title and describes it by its consequence', () => {
    renderDialog();

    expect(
      screen.getByRole('dialog', { name: 'Borrar los pesos de Modelo A' }),
    ).toHaveAccessibleDescription('Ya no se podrá correr.');
  });

  it('runs a destructive action only once the person types the exact name', async () => {
    const props = renderDialog();
    const field = screen.getByLabelText('Para confirmar, escribe Modelo A');
    const remove = screen.getByRole('button', { name: 'Borrar los pesos' });

    await userEvent.type(field, 'modelo a{Enter}');
    expect(remove).toBeDisabled();
    expect(props.onConfirm).not.toHaveBeenCalled();

    await userEvent.clear(field);
    await userEvent.type(field, 'Modelo A{Enter}');
    expect(props.onConfirm).toHaveBeenCalledOnce();
  });

  it('runs an action that can be undone at once, and never twice while it is busy', async () => {
    const props = renderDialog({ tone: DialogTone.Plain, confirmName: undefined, busy: true });

    await userEvent.click(screen.getByRole('button', { name: 'Borrar los pesos' }));

    expect(props.onConfirm).not.toHaveBeenCalled();
  });

  it('asks to close from Cancel, the close button and Escape', async () => {
    const props = renderDialog();

    await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }));
    await userEvent.keyboard('{Escape}');

    expect(props.onOpenChange).toHaveBeenNthCalledWith(1, false);
    expect(props.onOpenChange).toHaveBeenNthCalledWith(2, false);
    expect(props.onOpenChange).toHaveBeenNthCalledWith(3, false);
  });

  it('opens with an empty name after the person cancels a typed name', async () => {
    render(<WeightsScreen onConfirm={vi.fn()} />);
    await userEvent.click(screen.getByRole('button', { name: 'Abrir' }));
    await userEvent.type(screen.getByLabelText('Para confirmar, escribe Modelo A'), 'Modelo A');

    await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Abrir' }));

    expect(screen.getByLabelText('Para confirmar, escribe Modelo A')).toHaveValue('');
    expect(screen.getByRole('button', { name: 'Borrar los pesos' })).toBeDisabled();
  });

  it('opens with an empty name after the screen closes it at the end of the action', async () => {
    const onConfirm = vi.fn();
    render(<WeightsScreen onConfirm={onConfirm} />);
    await userEvent.click(screen.getByRole('button', { name: 'Abrir' }));
    await userEvent.type(
      screen.getByLabelText('Para confirmar, escribe Modelo A'),
      'Modelo A{Enter}',
    );

    expect(onConfirm).toHaveBeenCalledOnce();
    expect(screen.queryByRole('dialog')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Abrir' }));
    await userEvent.keyboard('{Enter}');

    expect(screen.getByLabelText('Para confirmar, escribe Modelo A')).toHaveValue('');
    expect(screen.getByRole('button', { name: 'Borrar los pesos' })).toBeDisabled();
    expect(onConfirm).toHaveBeenCalledOnce();
  });
});

function Shows({ notice }: { readonly notice: BriefNotice }): ReactNode {
  const { show } = useBriefNotices();
  return (
    <button
      type="button"
      onClick={() => {
        show(notice);
      }}
    >
      Guardar
    </button>
  );
}

function region(): HTMLElement {
  return screen.getByRole('region', { name: /^Avisos breves/u });
}

describe('BriefNoticeProvider', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('shows a notice without an action for five seconds, then removes it', () => {
    vi.useFakeTimers();
    render(
      <BriefNoticeProvider>
        <Shows notice={{ text: 'Cambios guardados.' }} />
      </BriefNoticeProvider>,
    );

    act(() => {
      screen.getByRole('button', { name: 'Guardar' }).click();
    });
    expect(within(region()).getByText('Cambios guardados.')).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(BRIEF_NOTICE_DURATION + 500);
    });
    expect(within(region()).queryByText('Cambios guardados.')).toBeNull();
  });

  it('keeps a notice with an action until the person acts on it', () => {
    vi.useFakeTimers();
    const onAction = vi.fn();
    render(
      <BriefNoticeProvider>
        <Shows notice={{ text: 'Guardada.', action: { label: 'Deshacer', onAction } }} />
      </BriefNoticeProvider>,
    );
    act(() => {
      screen.getByRole('button', { name: 'Guardar' }).click();
    });

    act(() => {
      vi.advanceTimersByTime(BRIEF_NOTICE_DURATION * 10);
    });
    expect(within(region()).getByText('Guardada.')).toBeInTheDocument();
    act(() => {
      within(region()).getByRole('button', { name: 'Deshacer' }).click();
    });

    expect(onAction).toHaveBeenCalledOnce();
  });

  it('gives each of two notices shown at once its own place', () => {
    render(
      <BriefNoticeProvider>
        <Shows notice={{ text: 'Cambios guardados.' }} />
      </BriefNoticeProvider>,
    );
    const save = screen.getByRole('button', { name: 'Guardar' });

    act(() => {
      save.click();
      save.click();
    });

    expect(within(region()).getAllByText('Cambios guardados.')).toHaveLength(2);
  });

  it('refuses a screen that no provider holds', () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);

    expect(() => render(<Shows notice={{ text: 'x' }} />)).toThrow(/BriefNoticeProvider/u);
  });
});

describe('Banner', () => {
  it('draws its text with a decorative icon and the role that the screen asks for', () => {
    render(
      <Banner tone={BannerTone.Error} icon={<svg data-testid="icon" />} role="alert">
        Falta la licencia de las fotos.
      </Banner>,
    );

    expect(screen.getByRole('alert')).toHaveTextContent('Falta la licencia de las fotos.');
    expect(screen.getByTestId('icon').parentElement).toHaveAttribute('aria-hidden', 'true');
  });
});
