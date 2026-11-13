import { readFileSync } from 'node:fs';

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { composite, contrastRatio, GRAPHIC_CONTRAST, TEXT_CONTRAST } from './contrast.ts';
import {
  type DesignTokens,
  MINIMUM_TEXT_SIZE,
  textSizeInCode,
  tokenSlug,
  tokensStyleSheet,
} from './tokens.ts';

const tokens = JSON.parse(
  readFileSync(new URL('../design/tokens.json', import.meta.url), 'utf8'),
) as DesignTokens;
const styleSheet = readFileSync(
  new URL('../src/renderer/styles/tokens.css', import.meta.url),
  'utf8',
);

function declaredValue(variable: string): string | undefined {
  const line = styleSheet.split('\n').find((text) => text.trimStart().startsWith(`${variable}:`));
  return line
    ?.slice(line.indexOf(':') + 1)
    .trim()
    .replace(/;$/u, '');
}

function colour(name: string, mode: 0 | 1): string {
  const value = tokens.colors[name]?.[mode];
  if (value === undefined) {
    throw new Error(`design/tokens.json lacks the colour «${name}».`);
  }
  return value;
}

describe('tokens.css', () => {
  it('equals a fresh sheet from design/tokens.json, so nobody edited it by hand', () => {
    expect(styleSheet).toBe(tokensStyleSheet(tokens));
  });

  it('holds each colour of the Figma with its value in both modes', () => {
    for (const [name, [light, dark]] of Object.entries(tokens.colors)) {
      const expected = light === dark ? light : `light-dark(${light}, ${dark})`;

      expect(declaredValue(`--color-${tokenSlug(name)}`), name).toBe(expected);
    }
  });

  it('draws the «Mínimo» styles of 9 to 11 px at 12 px', () => {
    expect(declaredValue('--text-minimo-9-regular')).toBe(
      '400 12px/normal var(--font-family-base)',
    );
    expect(declaredValue('--text-cuerpo-15-regular')).toBe(
      '400 15px/normal var(--font-family-base)',
    );
  });

  it('writes each shadow of an effect style in the order of the CSS box-shadow', () => {
    expect(declaredValue('--shadow-sombra-tarjeta')).toBe(
      '0px 1px 2px 0px #14211A0D, 0px 8px 24px -4px #14211A0F',
    );
  });
});

describe('tokenSlug', () => {
  it('drops the accents and joins the words with hyphens', () => {
    expect(tokenSlug('Marca/ámbar profundo')).toBe('marca-ambar-profundo');
    expect(tokenSlug('Lienzo de anotación/caja de persona')).toBe(
      'lienzo-de-anotacion-caja-de-persona',
    );
  });

  it('gives lower-case groups joined by single hyphens, and gives them again unchanged', () => {
    fc.assert(
      fc.property(fc.string(), (name) => {
        const slug = tokenSlug(name);

        expect(slug).toMatch(/^(?:[a-z0-9]+(?:-[a-z0-9]+)*)?$/u);
        expect(tokenSlug(slug)).toBe(slug);
      }),
    );
  });
});

describe('textSizeInCode', () => {
  it.each([
    [9, 12],
    [11, 12],
    [12, 12],
    [13, 13],
  ])('draws a style of %d px at %d px', (figmaSize, codeSize) => {
    expect(textSizeInCode(figmaSize)).toBe(codeSize);
  });

  it('never goes below the minimum and never shrinks a larger size', () => {
    fc.assert(
      fc.property(fc.integer({ min: 1, max: 200 }), (size) => {
        expect(textSizeInCode(size)).toBe(Math.max(size, MINIMUM_TEXT_SIZE));
      }),
    );
  });
});

describe('tokensStyleSheet', () => {
  const base: DesignTokens = {
    source: 'test',
    modes: ['Claro', 'Oscuro'],
    colors: {},
    textStyles: { family: 'Test Sans', styles: {} },
    effects: {},
  };

  it('refuses two names that would become one variable', () => {
    const tokensWithClash: DesignTokens = {
      ...base,
      colors: { 'Marca/ámbar': ['#E3A21A', '#E3A21A'], 'Marca/ambar': ['#000000', '#000000'] },
    };

    expect(() => tokensStyleSheet(tokensWithClash)).toThrow('--color-marca-ambar');
  });

  it('refuses a colour that is not an upper-case hex colour', () => {
    const tokensWithName: DesignTokens = { ...base, colors: { 'Marca/rojo': ['red', 'red'] } };

    expect(() => tokensStyleSheet(tokensWithName)).toThrow('«Marca/rojo»');
  });
});

// The pairs of foreground and background that the shell's style sheets draw, with the contrast
// that WCAG 2.2 AA asks of each: text 4.5:1, and icons, borders and focus rings 3:1.
const SHELL_PAIRS: readonly (readonly [string, string, string, number])[] = [
  ['body text', 'Neutros/tinta', 'Neutros/fondo', TEXT_CONTRAST],
  ['top bar and skip link text', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['sidebar entry', 'Sobre bosque/tinta', 'Marca/bosque', TEXT_CONTRAST],
  ['sidebar group label', 'Sobre bosque/tinta tenue', 'Marca/bosque', TEXT_CONTRAST],
  ['tooltip text', 'Neutros/tinta inversa', 'Neutros/superficie inversa', TEXT_CONTRAST],
  ['sidebar icon', 'Sobre bosque/ícono', 'Marca/bosque', GRAPHIC_CONTRAST],
  ['scrollbar thumb of the open menu', 'Sobre bosque/ícono', 'Marca/bosque', GRAPHIC_CONTRAST],
  ['focus ring on the content', 'Neutros/tinta', 'Neutros/fondo', GRAPHIC_CONTRAST],
  ['focus ring on the top bar', 'Neutros/tinta', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['focus ring in the sidebar', 'Sobre bosque/marca', 'Marca/bosque', GRAPHIC_CONTRAST],
  ['icon of the menu and close buttons', 'Neutros/tinta', 'Neutros/superficie', GRAPHIC_CONTRAST],
];

describe('the contrast of the shell in both modes', () => {
  for (const [use, foreground, background, minimum] of SHELL_PAIRS) {
    for (const mode of [0, 1] as const) {
      it(`reaches ${String(minimum)}:1 for the ${use} in ${tokens.modes[mode]}`, () => {
        expect(
          contrastRatio(colour(foreground, mode), colour(background, mode)),
        ).toBeGreaterThanOrEqual(minimum);
      });
    }
  }

  it('reaches 4.5:1 for the open entry, whose white text sits on a 12% white highlight', () => {
    for (const mode of [0, 1] as const) {
      const highlight = composite(
        colour('Sobre bosque/realce', mode),
        colour('Marca/bosque', mode),
      );

      expect(
        contrastRatio(colour('Neutros/tinta inversa', mode), highlight),
      ).toBeGreaterThanOrEqual(TEXT_CONTRAST);
      expect(contrastRatio(colour('Marca/ámbar', mode), highlight)).toBeGreaterThanOrEqual(
        GRAPHIC_CONTRAST,
      );
    }
  });

  it('reaches 3:1 for the amber mark and the white icon of the rail on its 14% highlight', () => {
    for (const mode of [0, 1] as const) {
      const forest = colour('Marca/bosque', mode);
      const highlight = composite(colour('Sobre bosque/realce fuerte', mode), forest);

      expect(contrastRatio(colour('Marca/ámbar', mode), highlight)).toBeGreaterThanOrEqual(
        GRAPHIC_CONTRAST,
      );
      expect(contrastRatio(colour('Marca/ámbar', mode), forest)).toBeGreaterThanOrEqual(
        GRAPHIC_CONTRAST,
      );
      expect(
        contrastRatio(colour('Neutros/tinta inversa', mode), highlight),
      ).toBeGreaterThanOrEqual(GRAPHIC_CONTRAST);
    }
  });

  it('reaches 3:1 for the focus ring of the close button, on the veil over the top bar', () => {
    for (const mode of [0, 1] as const) {
      const veiled = composite(colour('Neutros/velo 2', mode), colour('Neutros/superficie', mode));

      expect(contrastRatio(colour('Neutros/tinta', mode), veiled)).toBeGreaterThanOrEqual(
        GRAPHIC_CONTRAST,
      );
    }
  });
});
