import type { Meta, StoryObj } from '@storybook/react-vite';
import type { ReactNode } from 'react';
import { expect, within } from 'storybook/test';

import tokensJson from '../../../design/tokens.json';
import { textSizeInCode, tokenSlug, type DesignTokens } from '../../../scripts/tokens.ts';
import { GLYPH_NAMES, Glyph } from '../components/icons.tsx';
import './design-system.css';

const tokens = tokensJson as unknown as DesignTokens;

function groupOf(name: string): string {
  return name.split('/')[0] ?? name;
}

function Colours(): ReactNode {
  const groups = Map.groupBy(Object.entries(tokens.colors), ([name]) => groupOf(name));
  return (
    <div className="ds">
      <h1 className="ds__title">Color</h1>
      <p className="ds__intro">
        Los colores de la colección «PACHA · color» de la Figma, cada uno con su valor en el modo
        Claro y en el modo Oscuro. El cuadro muestra el color del modo en vigor.
      </p>
      {[...groups].map(([group, entries]) => (
        <table key={group} className="ds__table">
          <caption>{group}</caption>
          <thead>
            <tr>
              <th scope="col">Muestra</th>
              <th scope="col">Nombre</th>
              <th scope="col">Variable</th>
              <th scope="col">Claro</th>
              <th scope="col">Oscuro</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(([name, [light, dark]]) => (
              <tr key={name}>
                <td>
                  <span
                    className="ds__swatch"
                    aria-hidden="true"
                    style={{ background: `var(--color-${tokenSlug(name)})` }}
                  />
                </td>
                <th scope="row">{name}</th>
                <td className="ds__code">--color-{tokenSlug(name)}</td>
                <td className="ds__code">{light}</td>
                <td className="ds__code">{dark}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </div>
  );
}

function TextStyles(): ReactNode {
  return (
    <div className="ds">
      <h1 className="ds__title">Tipografía</h1>
      <p className="ds__intro">
        Los estilos de texto de la Figma en Bricolage Grotesque. Ningún texto mide menos de 12 px:
        los estilos «Mínimo» de 9 a 11 px se dibujan a 12 px.
      </p>
      <table className="ds__table">
        <thead>
          <tr>
            <th scope="col">Estilo</th>
            <th scope="col">Muestra</th>
            <th scope="col">Tamaño en la Figma</th>
            <th scope="col">Tamaño en el código</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(tokens.textStyles.styles).map(([name, [, size]]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td style={{ font: `var(--text-${tokenSlug(name.replace('PACHA/', ''))})` }}>
                Hoy te esperan 106 secuencias
              </td>
              <td>{size} px</td>
              <td>{textSizeInCode(size)} px</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const SPACES = [1, 2, 3, 4, 5, 6, 8, 12] as const;
const RADII = ['key', 'chip', 'icon-button', 'field', 'button', 'card', 'dialog', 'pill'] as const;

function SpacingRadiiShadows(): ReactNode {
  return (
    <div className="ds">
      <h1 className="ds__title">Espacio, radios y sombras</h1>
      <p className="ds__intro">
        Todo se mide en pasos de 4 px. Los radios crecen con el elemento, y las sombras del relieve
        dan su profundidad a los botones.
      </p>
      <section>
        <h2 className="ds__section-title">Espacio</h2>
        <table className="ds__table">
          <thead>
            <tr>
              <th scope="col">Variable</th>
              <th scope="col">Medida</th>
            </tr>
          </thead>
          <tbody>
            {SPACES.map((step) => (
              <tr key={step}>
                <th scope="row" className="ds__code">
                  --space-{step}
                </th>
                <td>
                  <span className="ds__space" style={{ width: `var(--space-${String(step)})` }} />
                  {step * 4} px
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2 className="ds__section-title">Radios</h2>
        <div className="ds__grid">
          {RADII.map((radius) => (
            <div key={radius} className="ds__cell">
              <span className="ds__radius" style={{ borderRadius: `var(--radius-${radius})` }} />
              --radius-{radius}
            </div>
          ))}
        </div>
      </section>
      <section>
        <h2 className="ds__section-title">Sombras</h2>
        <div className="ds__grid">
          {Object.keys(tokens.effects).map((name) => {
            const variable = `--shadow-${tokenSlug(name.replace('PACHA/', ''))}`;
            return (
              <div key={name} className="ds__cell">
                <span className="ds__shadow" style={{ boxShadow: `var(${variable})` }} />
                {variable}
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function Glyphs(): ReactNode {
  return (
    <div className="ds">
      <h1 className="ds__title">Iconos</h1>
      <p className="ds__intro">
        Los glifos que dibujan los componentes. Siguen el color del texto que los acompaña. El
        conjunto Phosphor de la Figma llega con la pantalla que lo necesite.
      </p>
      <div className="ds__grid">
        {GLYPH_NAMES.map((name) => (
          <div key={name} className="ds__cell">
            <span className="ds__glyph">
              <Glyph name={name} />
            </span>
            {name}
          </div>
        ))}
      </div>
    </div>
  );
}

const meta = {
  title: 'Design system/Reference',
  parameters: { layout: 'fullscreen' },
} satisfies Meta;

export default meta;

type Story = StoryObj<typeof meta>;

/** Every colour of the Figma, with its value in both modes. */
export const Colour: Story = {
  render: () => <Colours />,
  play: async ({ canvasElement }) => {
    const rows = within(canvasElement).getAllByRole('row');
    // 101 colours and one header row for each of the groups.
    await expect(rows.length).toBe(
      Object.keys(tokens.colors).length + Map.groupBy(Object.keys(tokens.colors), groupOf).size,
    );
  },
};

/** The colours in the dark mode. */
export const ColourDark: Story = { ...Colour, globals: { mode: 'oscuro' } };

/** Every text style of the Figma, with its size there and in the code. */
export const Typography: Story = { render: () => <TextStyles /> };

/** The text styles in the dark mode. */
export const TypographyDark: Story = { render: () => <TextStyles />, globals: { mode: 'oscuro' } };

/** The spacing steps, the radii and the shadows. */
export const SpacingRadiiAndShadows: Story = { render: () => <SpacingRadiiShadows /> };

/** The spacing, radii and shadows in the dark mode. */
export const SpacingRadiiAndShadowsDark: Story = {
  render: () => <SpacingRadiiShadows />,
  globals: { mode: 'oscuro' },
};

/** The glyphs that the components draw. */
export const Icons: Story = {
  render: () => <Glyphs />,
  play: async ({ canvasElement }) => {
    await expect(canvasElement.querySelectorAll('svg')).toHaveLength(GLYPH_NAMES.length);
  },
};
