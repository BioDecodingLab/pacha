import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, userEvent, within } from 'storybook/test';

import { Stage, StageRow } from '../../../.storybook/stage.tsx';
import { ActionBar, ActionBarPlacement } from './ActionBar.tsx';
import { Badge, BadgeTone } from './Badge.tsx';
import {
  Button,
  ButtonSize,
  ButtonVariant,
  ChipButton,
  ChipIconSide,
  ChipTone,
} from './Button.tsx';
import { CardHeader } from './CardHeader.tsx';
import { Glyph } from './icons.tsx';
import { TileTone } from './IconTile.tsx';
import { PageHeader } from './PageHeader.tsx';

// The header of the Figma's «1128 · 3 botones» frame: the three buttons need 623 px.
function BatchesHeader(): ReactNode {
  return (
    <PageHeader
      title="Lotes"
      description="Monitoreo 2025 · 7 lotes · avance por campo, lo que falta y quién lo tiene."
      actions={
        <>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="list-checks" />}>
            Informe de asignaciones
          </Button>
          <Button variant={ButtonVariant.Secondary} icon={<Glyph name="shuffle" />}>
            Repartir lotes
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            size={ButtonSize.Large}
            icon={<Glyph name="plus" />}
          >
            Partir en lotes
          </Button>
        </>
      }
    />
  );
}

// The header of the Figma's «640 · 2 botones» frame: the two buttons need 348 px.
function ImportHeader(): ReactNode {
  return (
    <PageHeader
      title="Importar el registro de campo"
      description="Empareja cada columna del Excel con un dato de PACHA. Solo se hace una vez: PACHA recuerda el emparejamiento para los próximos archivos."
      actions={
        <>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />}>
            Volver
          </Button>
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="upload" />}>
            Importar 18 estaciones
          </Button>
        </>
      }
    />
  );
}

function PageHeaderGallery(): ReactNode {
  return (
    <Stage>
      <div className="stage__stack">
        <PageHeader
          title="Buenos días, Marta"
          description="Hoy te esperan 106 secuencias de la estación EST03. Ayer anotaste 41: vas muy bien."
          actions={
            <>
              <Button variant={ButtonVariant.Soft} icon={<Glyph name="hand" />}>
                Tomar otro lote
              </Button>
              <Button
                variant={ButtonVariant.Primary}
                size={ButtonSize.Large}
                icon={<Glyph name="arrow-right" />}
                shortcut="A"
              >
                Seguir anotando
              </Button>
            </>
          }
        />
        <PageHeader
          title="Elige tu próximo lote"
          description="Solo ves lotes con secuencias que aún no respondiste. Puedes tener uno a la vez."
          actions={
            <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-right" />}>
              Seguir con mi lote
            </Button>
          }
        />
        <BatchesHeader />
        <PageHeader
          title="Partir en lotes"
          description="Arma la frase y PACHA propone los lotes. Nada se crea hasta que aceptes."
        />
      </div>
    </Stage>
  );
}

function CardHeaderGallery(): ReactNode {
  const open = (
    <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-right" />}>
      Abrir la secuencia
    </Button>
  );
  return (
    <Stage>
      <div className="stage__stack" style={{ maxWidth: 760 }}>
        <CardHeader
          title="Pistas de esta secuencia"
          subtitle="Una pista es un mismo animal a lo largo de las fotos y el video"
          icon={<Glyph name="film" />}
          iconTone={TileTone.Warning}
        />
        <CardHeader title="Lo que pide el lote" />
        <CardHeader
          title="Secuencia 15 · campo especie"
          subtitle="Empezó con la duda de Marta · la ven Marta, Elisa y Laura"
          icon={<Glyph name="flag" />}
          iconTone={TileTone.Warning}
          action={open}
        />
        <CardHeader
          title="Cámara y lugar"
          icon={<Glyph name="camera" />}
          iconTone={TileTone.Success}
        />
        <CardHeader
          title="Secuencia 15 · campo especie"
          subtitle="Empezó con la duda de Marta · la ven Marta, Elisa y Laura"
          note="Solo lectura: tu campo Especie ya es firme, así que ves las respuestas a tu duda. No puedes escribir aquí."
          icon={<Glyph name="flag" />}
          iconTone={TileTone.Warning}
          action={open}
        />
      </div>
    </Stage>
  );
}

// The bars of the Figma component «Acciones/Barra de acciones» [395:695], in the order of its
// frame. The eighth variant, which adds the designers' tag «Variantes y excepciones · UC-19»
// to a «Cancelar» and an «Escalar», repeats the second bar and is no component.
function ActionBarGallery(): ReactNode {
  return (
    <Stage>
      <div className="stage__stack" style={{ maxWidth: 520 }}>
        <ActionBar placement={ActionBarPlacement.Screen}>
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="arrow-right" />}>
            Siguiente secuencia
          </Button>
        </ActionBar>
        <ActionBar placement={ActionBarPlacement.Screen}>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
            Cancelar
          </Button>
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="arrow-right" />}>
            Enviar a los expertos
          </Button>
        </ActionBar>
        <ActionBar placement={ActionBarPlacement.Dialog}>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
            Cerrar
          </Button>
        </ActionBar>
        <ActionBar placement={ActionBarPlacement.Dialog}>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />}>
            Volver a la lista
          </Button>
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="check" />}>
            Entendido
          </Button>
        </ActionBar>
        <ActionBar placement={ActionBarPlacement.Dialog}>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />}>
            Volver a la lista
          </Button>
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="check" />}>
            Entendido
          </Button>
          <ChipButton
            tone={ChipTone.Success}
            icon={<Glyph name="arrow-right" />}
            iconSide={ChipIconSide.Start}
          >
            Ver en la pantalla
          </ChipButton>
        </ActionBar>
        <ActionBar placement={ActionBarPlacement.Bare}>
          <Button variant={ButtonVariant.Soft}>Cerrar</Button>
        </ActionBar>
        <ActionBar
          placement={ActionBarPlacement.Screen}
          leading={
            <Button variant={ButtonVariant.Primary} icon={<Glyph name="arrow-right" />}>
              Guardar el comentario
            </Button>
          }
        >
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
            Quitar
          </Button>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="pencil" />}>
            Corregir
          </Button>
        </ActionBar>
      </div>
    </Stage>
  );
}

const meta = {
  title: 'Components/Headers and action bar',
  component: PageHeader,
  args: { title: 'Lotes' },
} satisfies Meta<typeof PageHeader>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The page headers of the Figma: two buttons, one, three, and none. */
export const PageHeaders: Story = {
  render: () => <PageHeaderGallery />,
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const canvas = within(canvasElement);
    // Every title is a level-1 heading; a screen holds only one, so the gallery is the only
    // place where four stand together.
    await expect(canvas.getAllByRole('heading', { level: 1 })).toHaveLength(4);
    const buttons = canvas.getAllByRole('button');
    await expect(buttons).toHaveLength(6);
  },
};

/** The page headers in the dark mode. */
export const PageHeadersDark: Story = {
  render: () => <PageHeaderGallery />,
  globals: { mode: 'oscuro' },
};

// The three headers of the Figma that are 640 px wide. Each sits in a column of exactly 640 px, so
// the story shows the frame's own layout at any window width.
function PageHeaderColumns(): ReactNode {
  return (
    <Stage>
      <div className="stage__stack" style={{ width: 640 }}>
        <PageHeader
          title="Avisos"
          description="Lo que te escalaron, las respuestas a tus dudas, el estado de tus importaciones y cualquier acceso que no debería existir."
          actions={
            <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-right" />}>
              Marcar todo como leído
            </Button>
          }
        />
        <ImportHeader />
        <PageHeader
          title="Lotes"
          description="Aquí verás cada lote, su avance por campo y quién lo tiene."
        />
      </div>
    </Stage>
  );
}

/**
 * The three page headers of the Figma that are 640 px wide: one button, two and none. Each header
 * stays on one line: its text block fills the space and shrinks, and its buttons keep their
 * width beside it, with their bottoms level with the text's.
 */
export const PageHeaderNarrow: Story = {
  render: () => <PageHeaderColumns />,
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const canvas = within(canvasElement);
    const headers = [...canvasElement.querySelectorAll('.page-header')];
    await expect(headers).toHaveLength(3);
    // The Figma's text blocks measure 392 px beside one button, 279 px beside two and 640 px
    // beside none. Chromium sets a label up to a pixel wider than the Figma does, and the text
    // block takes what the buttons leave, so the widths may differ by one pixel.
    const widths = headers.map(
      (header) => header.querySelector('.page-header__text')?.getBoundingClientRect().width ?? 0,
    );
    for (const [index, expected] of [392, 279, 640].entries()) {
      await expect(Math.abs((widths[index] ?? 0) - expected)).toBeLessThanOrEqual(1);
    }
    // Each button stays beside its text, level with the text's bottom edge, and not under it.
    for (const [name, header] of [
      ['Marcar todo como leído', headers[0]],
      ['Importar 18 estaciones', headers[1]],
    ] as const) {
      const text = header?.querySelector('.page-header__text')?.getBoundingClientRect();
      const button = canvas.getByRole('button', { name }).getBoundingClientRect();
      await expect(button.left).toBeGreaterThanOrEqual(text?.right ?? Infinity);
      await expect(Math.round(button.bottom)).toBe(Math.round(text?.bottom ?? 0));
    }
    // The title of the two-button header takes two lines in the Figma.
    const title = canvas.getByRole('heading', { name: 'Importar el registro de campo' });
    await expect(Math.round(title.getBoundingClientRect().height)).toBe(68);
  },
};

/** The three 640 px page headers in the dark mode. */
export const PageHeaderNarrowDark: Story = {
  render: () => <PageHeaderColumns />,
  globals: { mode: 'oscuro' },
};

/**
 * A header with three buttons in a 640 px column: the buttons cannot fit beside the text, so they
 * wrap under it, and every one stays inside the column.
 */
export const PageHeaderThreeButtonsNarrow: Story = {
  render: () => (
    <Stage>
      <div style={{ width: 640 }}>
        <BatchesHeader />
      </div>
    </Stage>
  ),
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const canvas = within(canvasElement);
    const text = canvas.getByRole('heading', { level: 1 }).getBoundingClientRect();
    const buttons = canvas.getAllByRole('button').map((button) => button.getBoundingClientRect());
    await expect(buttons.every((button) => button.top >= text.bottom)).toBe(true);
    await expect(Math.max(...buttons.map((button) => button.right))).toBeLessThanOrEqual(
      text.left + 640,
    );
  },
};

/**
 * The widths where a header's buttons move under its text: the text block keeps at least 17 rem,
 * 238 px at the window's 14 px text, so the two buttons of «640 · 2 botones» wrap under a header
 * narrower than 598 px and the three buttons of «1128 · 3 botones» under one narrower than
 * 873 px. The story draws each header 8 px below and 8 px above its threshold.
 */
export const PageHeaderWrapThreshold: Story = {
  render: () => (
    <Stage>
      <div className="stage__stack">
        {[590, 606].map((width) => (
          <div key={`two-${String(width)}`} style={{ width }} data-width={width}>
            <ImportHeader />
          </div>
        ))}
        {[865, 881].map((width) => (
          <div key={`three-${String(width)}`} style={{ width }} data-width={width}>
            <BatchesHeader />
          </div>
        ))}
      </div>
    </Stage>
  ),
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const sideBySide = [...canvasElement.querySelectorAll('[data-width]')].map((box) => {
      const text = box.querySelector('.page-header__text')?.getBoundingClientRect();
      const actions = box.querySelector('.page-header__actions')?.getBoundingClientRect();
      return (actions?.left ?? 0) >= (text?.right ?? Infinity);
    });
    await expect(sideBySide).toEqual([false, true, false, true]);
  },
};

/** The five card headers of the Figma. */
export const CardHeaders: Story = {
  render: () => <CardHeaderGallery />,
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    await expect(within(canvasElement).getAllByRole('heading', { level: 2 })).toHaveLength(5);
  },
};

/** The card headers in the dark mode. */
export const CardHeadersDark: Story = {
  render: () => <CardHeaderGallery />,
  globals: { mode: 'oscuro' },
};

/**
 * The seven action bars of the Figma that carry buttons. The amber button comes last on the
 * right, except in «Guardar · corregir · quitar», where it leads on the left.
 */
export const ActionBars: Story = {
  render: () => <ActionBarGallery />,
  play: async ({ canvasElement }) => {
    await document.fonts.ready;
    const canvas = within(canvasElement);
    const bars = [...canvasElement.querySelectorAll('.action-bar')];
    await expect(bars).toHaveLength(7);
    // The Figma's bar holds a 40 px button under 14 px or 18 px of padding and a 1 px line, and
    // «Solo cerrar» holds the button alone.
    await expect(bars.map((bar) => Math.round(bar.getBoundingClientRect().height))).toEqual([
      59, 59, 55, 55, 55, 40, 59,
    ]);
    // «Solo cerrar» is 80 px wide in the Figma: the label and 16 px at each side, with no icon.
    // Chromium sets the label up to a pixel wider.
    const close = canvas.getAllByRole('button', { name: 'Cerrar' })[1]?.getBoundingClientRect();
    await expect(Math.abs((close?.width ?? 0) - 80)).toBeLessThanOrEqual(1);
    // «Guardar · corregir · quitar» spreads its groups across the line: «Guardar el comentario»
    // starts the line, «Corregir» ends it, and «Quitar» and «Corregir» sit 10 px apart.
    const split = bars[6]?.getBoundingClientRect();
    const save = canvas
      .getByRole('button', { name: 'Guardar el comentario' })
      .getBoundingClientRect();
    const remove = canvas.getByRole('button', { name: 'Quitar' }).getBoundingClientRect();
    const correct = canvas.getByRole('button', { name: 'Corregir' }).getBoundingClientRect();
    await expect(save.left).toBe(split?.left);
    await expect(correct.right).toBe(split?.right);
    await expect(correct.left - remove.right).toBe(10);
    await expect(remove.left).toBeGreaterThan(save.right);
    // The arrow of «ver en la pantalla» stands before its label, as in the Figma.
    await expect(
      canvas.getByRole('button', { name: 'Ver en la pantalla' }).firstElementChild,
    ).toHaveClass('chip-button__icon');
  },
};

/** The action bars in the dark mode. */
export const ActionBarsDark: Story = {
  render: () => <ActionBarGallery />,
  globals: { mode: 'oscuro' },
};

/** Tab reaches the button of a card header, and the ring shows round it. */
export const CardHeaderKeyboardPath: Story = {
  render: () => (
    <Stage>
      <CardHeader
        title="Secuencia 15 · campo especie"
        subtitle="Empezó con la duda de Marta"
        action={
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-right" />}>
            Abrir la secuencia
          </Button>
        }
      />
    </Stage>
  ),
  play: async ({ canvasElement }) => {
    await userEvent.tab();
    await expect(
      within(canvasElement).getByRole('button', { name: 'Abrir la secuencia' }),
    ).toHaveFocus();
  },
};

/** Tab reaches the buttons of an action bar from left to right. */
export const ActionBarKeyboardPath: Story = {
  render: () => (
    <Stage>
      <ActionBar placement={ActionBarPlacement.Dialog} label="Acciones del envío">
        <Button variant={ButtonVariant.Soft}>Cancelar</Button>
        <Button variant={ButtonVariant.Primary}>Enviar a los expertos</Button>
      </ActionBar>
    </Stage>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('group', { name: 'Acciones del envío' })).toBeVisible();
    await userEvent.tab();
    await expect(canvas.getByRole('button', { name: 'Cancelar' })).toHaveFocus();
    await userEvent.tab();
    await expect(canvas.getByRole('button', { name: 'Enviar a los expertos' })).toHaveFocus();
  },
};

/** A badge beside a header's title keeps its colour and its text. */
export const HeaderWithBadge: Story = {
  render: () => (
    <StageRow>
      <CardHeader title="Estación EST03" subtitle="Monitoreo 2025" />
      <Badge tone={BadgeTone.Success} dot>
        Activo
      </Badge>
    </StageRow>
  ),
};
