import { render, screen, within } from '@testing-library/react';
import { userEvent } from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { Button, ButtonVariant } from './Button.tsx';
import { Glyph } from './icons.tsx';
import { TileTone } from './IconTile.tsx';
import { NotificationRow, Notice, NoticeKind, OfflineReminder, Toast } from './Notice.tsx';

describe('Notice', () => {
  it('shows its text and hides its icon from a screen reader', () => {
    const { container } = render(
      <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
        No se puede deshacer, pero no se pierde ninguna respuesta: no hay ninguna.
      </Notice>,
    );

    expect(container).toHaveTextContent('No se puede deshacer');
    expect(container.querySelector('.notice__icon')).toHaveAttribute('aria-hidden', 'true');
  });

  it('announces itself only when the screen gives it a role', () => {
    const { rerender } = render(
      <Notice kind={NoticeKind.Quiet} icon={<Glyph name="download" />}>
        Suele tardar unos segundos.
      </Notice>,
    );

    expect(screen.queryByRole('status')).toBeNull();

    rerender(
      <Notice kind={NoticeKind.Quiet} icon={<Glyph name="download" />} role="status">
        Suele tardar unos segundos.
      </Notice>,
    );

    expect(screen.getByRole('status')).toHaveTextContent('Suele tardar unos segundos.');
  });

  it('grows to hold an action button', () => {
    render(
      <Notice
        kind={NoticeKind.Working}
        icon={<Glyph name="warning" />}
        action={<Button variant={ButtonVariant.Soft}>Corregir la hora</Button>}
      >
        Las fechas no caben en el despliegue.
      </Notice>,
    );

    expect(screen.getByRole('button', { name: 'Corregir la hora' }).closest('.notice')).toHaveClass(
      'notice--with-action',
    );
  });
});

describe('Toast', () => {
  it('is a polite live region with its text', () => {
    render(<Toast icon={<Glyph name="star" />}>Moviste la caja de Animal 1.</Toast>);

    expect(screen.getByRole('status')).toHaveTextContent('Moviste la caja de Animal 1.');
  });

  it('runs its action from a real button', async () => {
    const onAction = vi.fn();
    render(
      <Toast icon={<Glyph name="scissors" />} action={{ label: 'Deshacer', onAction }}>
        Dividiste la pista en 0:05.
      </Toast>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Deshacer' }));

    expect(onAction).toHaveBeenCalledOnce();
  });

  it('draws no button when it has no action', () => {
    render(<Toast icon={<Glyph name="square" />}>Arrastra desde una esquina.</Toast>);

    expect(screen.queryByRole('button')).toBeNull();
  });
});

describe('NotificationRow', () => {
  function row(unread: boolean): void {
    render(
      <NotificationRow
        icon={<Glyph name="arrow-right" />}
        tone={TileTone.Warning}
        title="Laura te escaló una secuencia"
        description="¿Oncilla nublada o zorro andino? Tiempo límite: 3 días."
        unread={unread}
        action={<Button variant={ButtonVariant.Soft}>Revisar</Button>}
      />,
    );
  }

  it('tells a screen reader that an unread row is unread, beside the dot', () => {
    row(true);

    expect(screen.getByText('Laura te escaló una secuencia')).toHaveTextContent('(No leído)');
    expect(document.querySelector('.notification__dot')).toHaveAttribute('aria-hidden', 'true');
  });

  it('shows neither dot nor hidden text for a row that was read', () => {
    row(false);

    expect(screen.getByText('Laura te escaló una secuencia')).not.toHaveTextContent('No leído');
    expect(document.querySelector('.notification__dot')).toBeNull();
  });

  it('keeps the action reachable by name', () => {
    row(true);

    expect(screen.getByRole('button', { name: 'Revisar' })).toBeVisible();
  });
});

describe('OfflineReminder', () => {
  it('names its close button and calls the handler', async () => {
    const onDismiss = vi.fn();
    render(<OfflineReminder onDismiss={onDismiss}>1 hora sin conexión.</OfflineReminder>);

    await userEvent.click(screen.getByRole('button', { name: 'Cerrar el aviso' }));

    expect(onDismiss).toHaveBeenCalledOnce();
  });

  it('runs the chip action that the screen gives', async () => {
    const onAction = vi.fn();
    render(
      <OfflineReminder onDismiss={vi.fn()} action={{ label: 'Ver las 2', onAction }}>
        1 hora sin conexión. Tus 2 respuestas cuentan cuando lleguen.
      </OfflineReminder>,
    );

    const reminder = screen.getByRole('status');
    await userEvent.click(within(reminder).getByRole('button', { name: 'Ver las 2' }));

    expect(onAction).toHaveBeenCalledOnce();
  });

  it('draws no chip when the screen gives no action', () => {
    render(<OfflineReminder onDismiss={vi.fn()}>1 hora sin conexión.</OfflineReminder>);

    expect(screen.getAllByRole('button')).toHaveLength(1);
  });
});
