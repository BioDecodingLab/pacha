import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { Stage, StageRow } from '../../../.storybook/stage.tsx';
import { Button, ButtonVariant } from './Button.tsx';
import { Glyph } from './icons.tsx';
import { TileTone } from './IconTile.tsx';
import { Notice, NoticeKind, NotificationRow, OfflineReminder, Toast } from './Notice.tsx';

// The texts and icons of the Figma component «Contenido/Aviso» [395:703].
function Gallery(): ReactNode {
  return (
    <Stage>
      <div className="stage__stack">
        <Toast icon={<Glyph name="star" />} action={{ label: 'Deshacer', onAction: fn() }}>
          Moviste la caja de Animal 1 en la foto 1: ahora es tuya. Lo demás no cambia.
        </Toast>
        <Toast icon={<Glyph name="scissors" />} action={{ label: 'Deshacer', onAction: fn() }}>
          Dividiste la pista en 0:05: desde aquí es otro animal. Elige su especie.
        </Toast>
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
          No se puede deshacer, pero no se pierde ninguna respuesta: no hay ninguna.
        </Notice>
        <NotificationRow
          icon={<Glyph name="arrow-right" />}
          tone={TileTone.Warning}
          title="Laura te escaló una secuencia"
          description="¿Oncilla nublada o zorro andino? EST04_R3, 30 sep 2025, 21:14. Tiempo límite: 3 días."
          unread
          action={<Button variant={ButtonVariant.Soft}>Revisar</Button>}
        />
        <Notice kind={NoticeKind.Working} icon={<Glyph name="spinner" />}>
          Trayendo 09300022.JPG desde la nube… La secuencia volverá a tu lote cuando el archivo esté
          reparado.
        </Notice>
        <Toast icon={<Glyph name="square" />}>
          Arrastra desde una esquina hasta la opuesta. Mayús mantiene la proporción; Esc cancela.
        </Toast>
        <Notice
          kind={NoticeKind.Working}
          icon={<Glyph name="warning" />}
          action={
            <Button variant={ButtonVariant.Soft} icon={<Glyph name="clock" />}>
              Corregir la hora
            </Button>
          }
        >
          Las fechas no caben en el despliegue EST04 (13 may – 4 oct 2025). Corrige la hora con la
          foto de control antes de anotar (UC-14).
        </Notice>
        <Notice kind={NoticeKind.Quiet} icon={<Glyph name="download" />}>
          Suele tardar unos segundos; la primera vez del día puede tardar hasta medio minuto.
        </Notice>
        <OfflineReminder onDismiss={fn()} action={{ label: 'Ver las 2', onAction: fn() }}>
          1 hora sin conexión. Tus 2 respuestas cuentan cuando lleguen; si antes cambia tu lote,
          pueden no contar.
        </OfflineReminder>
      </div>
    </Stage>
  );
}

const meta = {
  title: 'Components/Notice',
  component: Notice,
  args: { kind: NoticeKind.Warning, icon: <Glyph name="info" />, children: 'Un aviso.' },
  decorators: [
    (Story) => (
      <Stage>
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof Notice>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The nine notices of the Figma, from the brief toasts to the offline reminder. */
export const All: Story = {
  render: () => <Gallery />,
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const canvas = within(canvasElement);
    const statuses = canvas.getAllByRole('status');
    // Three toasts and the offline reminder are live regions; the inline notices stay quiet.
    await expect(statuses).toHaveLength(4);
    const reminder = canvas.getByRole('button', { name: 'Cerrar el aviso' });
    // The Figma draws the close button at 22 px; the code draws 24 px for WCAG 2.2.
    await expect(reminder.getBoundingClientRect().width).toBe(24);
    // The Figma sets the text of the brief toasts in a column 520 px wide, so «Deshacer» stands
    // at the same place in each. The first two texts take one line and the hint fills its column
    // and takes two.
    const columns = [...canvasElement.querySelectorAll('.toast__text')].map((text) =>
      text.getBoundingClientRect(),
    );
    await expect(columns.map((column) => Math.round(column.width))).toEqual([520, 520, 520]);
    await expect(columns.map((column) => Math.round(column.height))).toEqual([17, 17, 34]);
  },
};

/** The nine notices in the dark mode. */
export const AllDark: Story = { render: () => <Gallery />, globals: { mode: 'oscuro' } };

/** A warning. */
export const Warning: Story = {};

/** A progress line, with an amber line round it. */
export const Working: Story = {
  args: {
    kind: NoticeKind.Working,
    icon: <Glyph name="spinner" />,
    children: 'Trayendo 09300022.JPG desde la nube…',
  },
};

/** A quiet remark. */
export const Quiet: Story = {
  args: {
    kind: NoticeKind.Quiet,
    icon: <Glyph name="download" />,
    children: 'Suele tardar unos segundos.',
  },
};

/** A notice with an action grows to hold the button, and the keyboard reaches the button. */
export const WithAction: Story = {
  args: {
    kind: NoticeKind.Working,
    icon: <Glyph name="warning" />,
    action: <Button variant={ButtonVariant.Soft}>Corregir la hora</Button>,
    children: 'Las fechas no caben en el despliegue EST04.',
  },
  play: async ({ canvasElement }) => {
    await userEvent.tab();
    await expect(
      within(canvasElement).getByRole('button', { name: 'Corregir la hora' }),
    ).toHaveFocus();
  },
};

/** A toast whose action undoes the change; Tab reaches it and Enter runs it. */
export const ToastWithAction: Story = {
  render: () => {
    const onAction = fn();
    return (
      <Toast icon={<Glyph name="scissors" />} action={{ label: 'Deshacer', onAction }}>
        Dividiste la pista en 0:05: desde aquí es otro animal.
      </Toast>
    );
  },
  play: async ({ canvasElement }) => {
    await userEvent.tab();
    const action = within(canvasElement).getByRole('button', { name: 'Deshacer' });
    await expect(action).toHaveFocus();
    // The action reads as the toast's own white ring on the dark pill.
    await expect(getComputedStyle(action).outlineColor).toBe('rgb(255, 255, 255)');
  },
};

/** The same toast in the dark mode, where the action turns to the pale amber. */
export const ToastWithActionDark: Story = { ...ToastWithAction, globals: { mode: 'oscuro' } };

/** A hint on the canvas: a toast with no action. */
export const Hint: Story = {
  render: () => (
    <Toast icon={<Glyph name="square" />}>
      Arrastra desde una esquina hasta la opuesta. Mayús mantiene la proporción; Esc cancela.
    </Toast>
  ),
};

/** An unread notification and one that was read. */
export const Notifications: Story = {
  render: () => (
    <div className="stage__stack">
      <NotificationRow
        icon={<Glyph name="arrow-right" />}
        tone={TileTone.Warning}
        title="Laura te escaló una secuencia"
        description="¿Oncilla nublada o zorro andino? Tiempo límite: 3 días."
        unread
        action={<Button variant={ButtonVariant.Soft}>Revisar</Button>}
      />
      <NotificationRow
        icon={<Glyph name="check-circle" />}
        tone={TileTone.Success}
        title="Tu importación terminó"
        description="Se agregaron 412 archivos a la tarjeta EST04_R3."
        unread={false}
      />
    </div>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText('Laura te escaló una secuencia')).toHaveTextContent('(No leído)');
    await expect(canvas.getByText('Tu importación terminó')).not.toHaveTextContent('No leído');
  },
};

/** The offline reminder; the keyboard reaches its chip and its close button in order. */
export const Offline: Story = {
  render: () => (
    <StageRow>
      <OfflineReminder onDismiss={fn()} action={{ label: 'Ver las 2', onAction: fn() }}>
        1 hora sin conexión. Tus 2 respuestas cuentan cuando lleguen.
      </OfflineReminder>
    </StageRow>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.tab();
    await expect(canvas.getByRole('button', { name: 'Ver las 2' })).toHaveFocus();
    await userEvent.tab();
    await expect(canvas.getByRole('button', { name: 'Cerrar el aviso' })).toHaveFocus();
  },
};
