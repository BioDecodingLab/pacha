import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ActionBar, ActionBarPlacement } from './ActionBar.tsx';
import { Button, ButtonVariant } from './Button.tsx';
import { CardHeader } from './CardHeader.tsx';
import { Glyph } from './icons.tsx';
import { TileTone } from './IconTile.tsx';
import { PageHeader } from './PageHeader.tsx';

describe('PageHeader', () => {
  it('makes its title the level-1 heading by default', () => {
    render(<PageHeader title="Lotes" description="Aquí verás cada lote." />);

    expect(screen.getByRole('heading', { level: 1, name: 'Lotes' })).toBeVisible();
    expect(screen.getByText('Aquí verás cada lote.')).toBeVisible();
  });

  it('takes a level-2 heading inside a dialog', () => {
    render(<PageHeader title="Partir en lotes" headingLevel={2} />);

    expect(screen.getByRole('heading', { level: 2, name: 'Partir en lotes' })).toBeVisible();
  });

  it('draws the actions it receives, in order, and draws no actions block without them', () => {
    const { container, rerender } = render(
      <PageHeader
        title="Lotes"
        actions={
          <>
            <Button variant={ButtonVariant.Soft}>Informe de asignaciones</Button>
            <Button variant={ButtonVariant.Primary}>Partir en lotes</Button>
          </>
        }
      />,
    );

    expect(screen.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Informe de asignaciones',
      'Partir en lotes',
    ]);

    rerender(<PageHeader title="Lotes" />);

    expect(container.querySelector('.page-header__actions')).toBeNull();
    expect(container.querySelector('.page-header__description')).toBeNull();
  });
});

describe('CardHeader', () => {
  it('shows the title as a level-2 heading unless the card sits in a section', () => {
    const { rerender } = render(<CardHeader title="Cámara y lugar" />);

    expect(screen.getByRole('heading', { level: 2, name: 'Cámara y lugar' })).toBeVisible();

    rerender(<CardHeader title="Cámara y lugar" headingLevel={3} />);

    expect(screen.getByRole('heading', { level: 3, name: 'Cámara y lugar' })).toBeVisible();
  });

  it('draws the tile only when it receives an icon, and hides it from a screen reader', () => {
    const { container, rerender } = render(<CardHeader title="Pistas de esta secuencia" />);

    expect(container.querySelector('.icon-tile')).toBeNull();

    rerender(
      <CardHeader
        title="Pistas de esta secuencia"
        icon={<Glyph name="film" />}
        iconTone={TileTone.Warning}
      />,
    );

    expect(container.querySelector('.icon-tile--warning')).toHaveAttribute('aria-hidden', 'true');
  });

  it('shows the subtitle, the read-only note and the action in the Figma order', () => {
    const { container } = render(
      <CardHeader
        title="Secuencia 15 · campo especie"
        subtitle="Empezó con la duda de Marta"
        note="Solo lectura: tu campo Especie ya es firme."
        action={<Button variant={ButtonVariant.Soft}>Abrir la secuencia</Button>}
      />,
    );

    const text = container.querySelector('.card-header__text')?.textContent;
    expect(text).toBe(
      'Secuencia 15 · campo especieSolo lectura: tu campo Especie ya es firme.Empezó con la duda de Marta',
    );
    expect(screen.getByRole('button', { name: 'Abrir la secuencia' })).toBeVisible();
  });
});

describe('ActionBar', () => {
  it('keeps its buttons in the order it receives them', () => {
    render(
      <ActionBar placement={ActionBarPlacement.Dialog}>
        <Button variant={ButtonVariant.Soft}>Cancelar</Button>
        <Button variant={ButtonVariant.Primary}>Enviar a los expertos</Button>
      </ActionBar>,
    );

    expect(screen.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Cancelar',
      'Enviar a los expertos',
    ]);
  });

  it('becomes a named group only when it receives a name', () => {
    const { rerender } = render(
      <ActionBar placement={ActionBarPlacement.Screen}>
        <Button variant={ButtonVariant.Primary}>Siguiente secuencia</Button>
      </ActionBar>,
    );

    expect(screen.queryByRole('group')).toBeNull();

    rerender(
      <ActionBar placement={ActionBarPlacement.Screen} label="Acciones de la secuencia">
        <Button variant={ButtonVariant.Primary}>Siguiente secuencia</Button>
      </ActionBar>,
    );

    expect(screen.getByRole('group', { name: 'Acciones de la secuencia' })).toBeVisible();
  });

  it('keeps the group at the start before the buttons at the end in the keyboard order', () => {
    const { container } = render(
      <ActionBar
        placement={ActionBarPlacement.Screen}
        leading={<Button variant={ButtonVariant.Primary}>Guardar el comentario</Button>}
      >
        <Button variant={ButtonVariant.Soft}>Quitar</Button>
        <Button variant={ButtonVariant.Soft}>Corregir</Button>
      </ActionBar>,
    );

    expect(screen.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Guardar el comentario',
      'Quitar',
      'Corregir',
    ]);
    expect(container.querySelector('.action-bar__start')).toContainElement(
      screen.getByRole('button', { name: 'Guardar el comentario' }),
    );
    expect(container.querySelector('.action-bar__end')).toContainElement(
      screen.getByRole('button', { name: 'Corregir' }),
    );
  });

  it('draws no group at the start without one, and names its place in its class', () => {
    const { container } = render(
      <ActionBar placement={ActionBarPlacement.Bare}>
        <Button variant={ButtonVariant.Soft}>Cerrar</Button>
      </ActionBar>,
    );

    expect(container.querySelector('.action-bar__start')).toBeNull();
    expect(container.querySelector('.action-bar--bare')).toContainElement(
      screen.getByRole('button', { name: 'Cerrar' }),
    );
  });
});
