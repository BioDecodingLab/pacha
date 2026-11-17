import { render, screen } from '@testing-library/react';
import { userEvent } from '@testing-library/user-event';
import fc from 'fast-check';
import { describe, expect, it, vi } from 'vitest';

import {
  Button,
  ButtonSize,
  ButtonVariant,
  ChipButton,
  ChipIconSide,
  ChipTone,
} from './Button.tsx';
import { Glyph } from './icons.tsx';

describe('Button', () => {
  it('names the button by its label alone, though it shows an icon and a shortcut', () => {
    render(
      <Button variant={ButtonVariant.Primary} icon={<Glyph name="arrow-right" />} shortcut="A">
        Seguir anotando
      </Button>,
    );

    const button = screen.getByRole('button', { name: 'Seguir anotando' });

    expect(button).toHaveAttribute('aria-keyshortcuts', 'A');
    expect(button.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
    expect(button.querySelector('kbd')).toHaveAttribute('aria-hidden', 'true');
  });

  it('is a plain button, so it never submits the form around it by accident', async () => {
    const onSubmit = vi.fn((event: { preventDefault: () => void }) => {
      event.preventDefault();
    });
    render(
      <form onSubmit={onSubmit}>
        <Button variant={ButtonVariant.Soft}>Cancelar</Button>
      </form>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }));

    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('submits the form when the screen asks for a submit button', async () => {
    const onSubmit = vi.fn((event: { preventDefault: () => void }) => {
      event.preventDefault();
    });
    render(
      <form onSubmit={onSubmit}>
        <Button variant={ButtonVariant.Primary} type="submit">
          Enviar a los expertos
        </Button>
      </form>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Enviar a los expertos' }));

    expect(onSubmit).toHaveBeenCalledOnce();
  });

  it('runs its action on a click and on the Enter and Space keys', async () => {
    const onClick = vi.fn();
    render(
      <Button variant={ButtonVariant.Primary} onClick={onClick}>
        Tomar este lote
      </Button>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Tomar este lote' }));
    await userEvent.keyboard('{Enter}');
    await userEvent.keyboard(' ');

    expect(onClick).toHaveBeenCalledTimes(3);
  });

  it('draws the medium size unless the screen asks for the large one', () => {
    render(
      <>
        <Button variant={ButtonVariant.Soft}>Medio</Button>
        <Button variant={ButtonVariant.Soft} size={ButtonSize.Large}>
          Grande
        </Button>
      </>,
    );

    expect(screen.getByRole('button', { name: 'Medio' })).toHaveClass('button--medium');
    expect(screen.getByRole('button', { name: 'Grande' })).toHaveClass('button--large');
  });

  it('keeps its place in the keyboard order while busy, and shows a spinner instead of its icon', async () => {
    render(
      <Button variant={ButtonVariant.Primary} busy icon={<Glyph name="check-circle" />}>
        Guardando…
      </Button>,
    );

    await userEvent.tab();

    const button = screen.getByRole('button', { name: 'Guardando…' });
    expect(button).toHaveFocus();
    expect(button).toHaveAttribute('aria-busy', 'true');
    expect(button.querySelector('.button__icon--spin')).not.toBeNull();
  });

  it('ignores a click while busy, even as a submit button', async () => {
    const onClick = vi.fn();
    const onSubmit = vi.fn((event: { preventDefault: () => void }) => {
      event.preventDefault();
    });
    render(
      <form onSubmit={onSubmit}>
        <Button variant={ButtonVariant.Primary} type="submit" busy onClick={onClick}>
          Guardando…
        </Button>
      </form>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Guardando…' }));
    await userEvent.keyboard('{Enter}');

    expect(onClick).not.toHaveBeenCalled();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('leaves the keyboard order and ignores clicks while disabled', async () => {
    const onClick = vi.fn();
    render(
      <Button variant={ButtonVariant.Primary} disabled onClick={onClick}>
        Listo, siguiente
      </Button>,
    );

    await userEvent.tab();
    await userEvent.click(screen.getByRole('button', { name: 'Listo, siguiente' }));

    expect(screen.getByRole('button', { name: 'Listo, siguiente' })).toBeDisabled();
    expect(onClick).not.toHaveBeenCalled();
  });

  it('never runs its action while busy, for any type and size', async () => {
    const variants = Object.values(ButtonVariant);
    const sizes = Object.values(ButtonSize);
    await fc.assert(
      fc.asyncProperty(
        fc.constantFrom(...variants),
        fc.constantFrom(...sizes),
        async (variant, size) => {
          const onClick = vi.fn();
          const { unmount } = render(
            <Button variant={variant} size={size} busy onClick={onClick}>
              Guardando…
            </Button>,
          );

          await userEvent.click(screen.getByRole('button', { name: 'Guardando…' }));
          unmount();

          expect(onClick).not.toHaveBeenCalled();
        },
      ),
      { numRuns: 15 },
    );
  });
});

describe('ChipButton', () => {
  it('runs its action and names itself by its label', async () => {
    const onClick = vi.fn();
    render(
      <ChipButton tone={ChipTone.Success} icon={<Glyph name="arrow-right" />} onClick={onClick}>
        Ver en la pantalla
      </ChipButton>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Ver en la pantalla' }));

    expect(onClick).toHaveBeenCalledOnce();
  });

  it('draws its glyph after the label unless the screen puts it before', () => {
    const { rerender } = render(
      <ChipButton tone={ChipTone.Warning} icon={<Glyph name="chevron-right" />}>
        Ver las 2
      </ChipButton>,
    );

    const chip = screen.getByRole('button', { name: 'Ver las 2' });
    expect(chip.firstElementChild).toHaveClass('chip-button__label');
    expect(chip.lastElementChild).toHaveClass('chip-button__icon');

    rerender(
      <ChipButton
        tone={ChipTone.Success}
        icon={<Glyph name="arrow-right" />}
        iconSide={ChipIconSide.Start}
      >
        Ver las 2
      </ChipButton>,
    );

    expect(chip.firstElementChild).toHaveClass('chip-button__icon');
    expect(chip.lastElementChild).toHaveClass('chip-button__label');
  });

  it('draws no glyph block without an icon, whichever side it asks for', () => {
    render(
      <ChipButton tone={ChipTone.Success} iconSide={ChipIconSide.Start}>
        Ver en la pantalla
      </ChipButton>,
    );

    expect(screen.getByRole('button').children).toHaveLength(1);
  });

  it('never submits the form that holds it', async () => {
    const onSubmit = vi.fn((event: SubmitEvent) => {
      event.preventDefault();
    });
    const { container } = render(
      <form>
        <ChipButton tone={ChipTone.Success}>Ver en la pantalla</ChipButton>
      </form>,
    );
    container.querySelector('form')?.addEventListener('submit', onSubmit);

    await userEvent.click(screen.getByRole('button', { name: 'Ver en la pantalla' }));

    expect(onSubmit).not.toHaveBeenCalled();
  });
});
