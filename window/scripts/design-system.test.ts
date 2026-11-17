/**
 * Checks that the design system's components keep to the Figma and to the accessibility rules.
 *
 * Each component's style sheet may use colours only through the design tokens, so these tests
 * read the sheets as text. Three tables carry the facts: the colours that the Figma frames fill
 * each part with, the pairs of ink and fill that each component draws, and the refinements,
 * where the code departs from the Figma because the Figma's own pair fails WCAG 2.2 (D-1106,
 * D-1117).
 */

import { readdirSync, readFileSync } from 'node:fs';

import { describe, expect, it } from 'vitest';

import { composite, contrastRatio, GRAPHIC_CONTRAST, TEXT_CONTRAST } from './contrast.ts';
import { type DesignTokens, MINIMUM_TEXT_SIZE, tokenSlug } from './tokens.ts';

const tokens = JSON.parse(
  readFileSync(new URL('../design/tokens.json', import.meta.url), 'utf8'),
) as DesignTokens;
const tokensSheet = readFileSync(
  new URL('../src/renderer/styles/tokens.css', import.meta.url),
  'utf8',
);
const baseSheet = readFileSync(new URL('../src/renderer/styles/base.css', import.meta.url), 'utf8');

const COMPONENTS = new URL('../src/renderer/components/', import.meta.url);
const SHEETS = new Map(
  readdirSync(COMPONENTS)
    .filter((name) => name.endsWith('.css'))
    .map((name) => [name, readFileSync(new URL(name, COMPONENTS), 'utf8')] as const),
);

type Mode = 0 | 1;
const MODES: readonly Mode[] = [0, 1];
const MODE_NAMES = ['light', 'dark'] as const;

function colour(name: string, mode: Mode): string {
  const value = tokens.colors[name]?.[mode];
  if (value === undefined) {
    throw new Error(`design/tokens.json lacks the colour «${name}».`);
  }
  return value;
}

// Opaque colours stay as they are; a translucent colour mixes over the fill beneath it.
function opaque(name: string, mode: Mode, under?: string): string {
  const value = colour(name, mode);
  if (value.length === 7) {
    return value;
  }
  if (under === undefined) {
    throw new Error(`«${name}» is translucent and needs the colour beneath it.`);
  }
  return composite(value, under);
}

// CSS's color-mix(in srgb, first, second percent%): each channel is first * (1 - p) + second * p.
function mix(first: string, second: string, percent: number): string {
  const channels = [1, 3, 5].map((start) => {
    const one = Number.parseInt(first.slice(start, start + 2), 16);
    const other = Number.parseInt(second.slice(start, start + 2), 16);
    return Math.round(one * (1 - percent / 100) + other * (percent / 100));
  });
  return `#${channels.map((value) => value.toString(16).padStart(2, '0')).join('')}`;
}

function allSheets(): string {
  return [...SHEETS.values()].join('\n');
}

describe('the components’ style sheets', () => {
  it('give each component its own sheet, so the checks below read every one', () => {
    expect([...SHEETS.keys()].toSorted()).toEqual([
      'action-bar.css',
      'avatar.css',
      'badge.css',
      'button.css',
      'card-header.css',
      'icon-tile.css',
      'notice.css',
      'page-header.css',
      'segmented-control.css',
    ]);
  });

  it('write no colour by hand: every colour is a design token, `black` or `transparent`', () => {
    for (const [name, sheet] of SHEETS) {
      const withoutComments = sheet.replace(/\/\*[\s\S]*?\*\//gu, '');

      expect(withoutComments, name).not.toMatch(/#[0-9a-fA-F]{3,8}\b/u);
      expect(withoutComments, name).not.toMatch(/\b(?:rgb|rgba|hsl|hsla|oklch|lab)\(/u);
    }
  });

  it('use only variables that the tokens, the base or the sheet itself declares', () => {
    const declared = new Set(
      [tokensSheet, baseSheet, allSheets()].flatMap((text) =>
        [...text.matchAll(/^\s*(--[\w-]+)\s*:/gmu)].map((match) => match[1] ?? ''),
      ),
    );
    for (const [name, sheet] of SHEETS) {
      const used = [...sheet.matchAll(/var\((--[\w-]+)/gu)].map((match) => match[1] ?? '');

      expect(
        used.filter((variable) => !declared.has(variable)),
        name,
      ).toEqual([]);
    }
  });

  it('draw no text below 12 px, and never in «Neutros/tinta 3»', () => {
    const sheet = allSheets();
    const fontSizes = [...sheet.matchAll(/font(?:-size)?:\s*([^;]+);/gu)].map(
      (match) => match[1] ?? '',
    );
    for (const value of fontSizes) {
      const literal = /(\d+(?:\.\d+)?)px/u.exec(value);

      expect(literal === null || Number(literal[1]) >= MINIMUM_TEXT_SIZE, value).toBe(true);
      // A style variable names a token whose size the token test already floors at 12 px.
      expect(value.startsWith('var(--text-') || literal !== null, value).toBe(true);
    }
    const inkDeclarations = [...sheet.matchAll(/(?:^|[\s;{])color:\s*([^;]+);/gmu)].map(
      (match) => match[1] ?? '',
    );

    expect(inkDeclarations.filter((value) => value.includes('tinta-3'))).toEqual([]);
  });
});

// What each Figma frame fills a part with in the Claro mode, read from the frames' nodes, and
// the token that the code uses for it. The sheet must name the token, and the token's Claro
// value must equal the Figma's fill (D-1117).
const FIGMA_FILLS: readonly (readonly [sheet: string, part: string, token: string, hex: string])[] =
  [
    ['button.css', 'primary fill, frame 36:63', 'Marca/ámbar', '#E3A21A'],
    ['button.css', 'primary ink, frame 36:63', 'Marca/tinta sobre ámbar', '#2B1D00'],
    ['button.css', 'primary key cap, frame 36:68', 'Botón/tecla sobre primario', '#2B1D0024'],
    ['button.css', 'dark fill, frame 36:77', 'Neutros/superficie inversa', '#142019'],
    ['button.css', 'dark ink, frame 36:77', 'Neutros/tinta inversa', '#FFFFFF'],
    ['button.css', 'dark key cap, frame 36:82', 'Botón/tecla sobre oscuro', '#FFFFFF24'],
    ['button.css', 'soft fill, frame 36:91', 'Neutros/botón secundario', '#E8EEE7'],
    ['button.css', 'soft ink, frame 36:91', 'Neutros/tinta', '#142019'],
    ['button.css', 'soft key cap, frame 36:96', 'Botón/tecla sobre suave', '#14201924'],
    ['button.css', 'soft relief', 'Botón/relieve secundario', '#CBD8CE'],
    ['button.css', 'text ink, frame 36:105', 'Estados/éxito tinta', '#1F6A3F'],
    ['button.css', 'text key cap, frame 36:110', 'Botón/tecla sobre texto', '#2F8A5724'],
    ['button.css', 'red fill, frame 36:119', 'Estados/error', '#E8634A'],
    ['badge.css', 'error fill, frame 366:40096', 'Estados/error suave', '#FFE6E0'],
    ['badge.css', 'error ink, frame 366:40096', 'Estados/error tinta', '#9A2F1A'],
    ['badge.css', 'warning fill, frame 368:43818', 'Estados/aviso', '#FFF3D6'],
    ['badge.css', 'warning ink, frame 368:43818', 'Estados/aviso tinta', '#7A5200'],
    ['badge.css', 'success fill, frame 368:43860', 'Estados/éxito', '#DDF1E3'],
    ['badge.css', 'success ink, frame 368:43860', 'Estados/éxito tinta', '#1F6A3F'],
    ['notice.css', 'toast fill, frame 368:43742', 'Neutros/superficie inversa', '#142019'],
    ['notice.css', 'toast ink, frame 368:43742', 'Neutros/tinta inversa', '#FFFFFF'],
    ['notice.css', 'toast icon, frame 368:43742', 'Lienzo de anotación/caja de persona', '#9BD3AE'],
    ['notice.css', 'toast action, frame 368:43742', 'Marca/ámbar', '#E3A21A'],
    ['notice.css', 'warning fill, frame 368:44069', 'Estados/aviso', '#FFF3D6'],
    ['notice.css', 'warning ink, frame 368:44069', 'Estados/aviso tinta', '#7A5200'],
    ['notice.css', 'working fill, frame 368:44159', 'Estados/aviso 2', '#FFF6E0'],
    ['notice.css', 'working line, frame 368:44159', 'Estados/aviso línea', '#F0C66B'],
    ['notice.css', 'working ink, frame 368:44159', 'Estados/aviso tinta 2', '#6B4A00'],
    ['notice.css', 'working icon, frame 368:44159', 'Marca/ámbar texto', '#9A6A00'],
    ['notice.css', 'quiet fill, frame 462:719', 'Neutros/superficie', '#FFFFFF'],
    ['notice.css', 'quiet line, frame 462:719', 'Neutros/línea', '#E2E8E0'],
    ['notice.css', 'quiet ink, frame 462:719', 'Neutros/tinta 2', '#4A5A50'],
    ['notice.css', 'quiet icon, frame 462:719', 'Marca/hoja texto', '#2F8A57'],
    ['notice.css', 'notification title, frame 368:44137', 'Neutros/tinta', '#142019'],
    ['notice.css', 'notification detail, frame 368:44137', 'Neutros/tinta 2', '#4A5A50'],
    ['notice.css', 'offline fill, frame 518:92284', 'Estados/aviso', '#FFF3D6'],
    ['notice.css', 'offline ink, frame 518:92284', 'Estados/aviso tinta', '#7A5200'],
    ['icon-tile.css', 'warning tile, frame 366:40087', 'Estados/aviso', '#FFF3D6'],
    ['icon-tile.css', 'success tile, frame 368:44029', 'Estados/éxito', '#DDF1E3'],
    ['icon-tile.css', 'success tile icon, frame 368:44029', 'Estados/éxito tinta', '#1F6A3F'],
    ['card-header.css', 'note fill, frame 462:829', 'Estados/información suave 2', '#EEF4FB'],
    ['card-header.css', 'note ink, frame 462:829', 'Estados/información tinta 2', '#1E3A5F'],
    ['card-header.css', 'title ink, frame 366:40087', 'Neutros/tinta', '#142019'],
    ['page-header.css', 'title ink, frame 368:43812', 'Neutros/tinta', '#142019'],
    ['page-header.css', 'description ink, frame 368:43812', 'Neutros/tinta 2', '#4A5A50'],
    ['segmented-control.css', 'track, frame 368:43706', 'Neutros/segmentado', '#EBEFE9'],
    ['segmented-control.css', 'chosen fill, frame 368:43700', 'Neutros/superficie', '#FFFFFF'],
    ['segmented-control.css', 'chosen ink, frame 368:43700', 'Neutros/tinta', '#142019'],
    ['segmented-control.css', 'other ink, frame 368:43702', 'Neutros/tinta 2', '#4A5A50'],
    ['avatar.css', 'amber fill, frame 368:43585', 'Marca/ámbar', '#E3A21A'],
    ['avatar.css', 'violet fill, frame 368:43824', 'Estados/violeta', '#6B4FD8'],
    ['avatar.css', 'blue fill, frame 368:43964', 'Estados/información', '#2E6FB5'],
    ['avatar.css', 'red fill, frame 462:995', 'Estados/error', '#E8634A'],
    ['avatar.css', 'white initials', 'Neutros/tinta inversa', '#FFFFFF'],
  ];

describe('the colours of the Figma frames', () => {
  it.each(FIGMA_FILLS)('%s: %s is «%s», %s in the Claro mode', (sheet, _part, token, hex) => {
    expect(colour(token, 0)).toBe(hex);
    expect(SHEETS.get(sheet)).toContain(`var(--color-${tokenSlug(token)})`);
  });
});

type Pair = readonly [
  what: string,
  ink: string,
  fill: string,
  needs: number,
  /** The token of a colour laid over the fill first, as a key cap is over its button. */
  over?: string,
];

// Every pair of ink and fill that a component draws, in both modes. Text needs 4.5:1 and icons
// 3:1 (D-1106). A hover or pressed fill is the mix that button.css writes with color-mix().
const PAIR_ROWS: readonly Pair[] = [
  ['primary button', 'Marca/tinta sobre ámbar', 'Marca/ámbar', TEXT_CONTRAST],
  ['dark button', 'Neutros/tinta inversa', 'Neutros/superficie inversa', TEXT_CONTRAST],
  ['soft button', 'Neutros/tinta', 'Neutros/botón secundario', TEXT_CONTRAST],
  ['text button on the page', 'Estados/éxito tinta', 'Neutros/fondo', TEXT_CONTRAST],
  ['text button on a card', 'Estados/éxito tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['danger button', 'Marca/tinta sobre ámbar', 'Estados/error', TEXT_CONTRAST],
  [
    'primary key cap',
    'Marca/tinta sobre ámbar',
    'Marca/ámbar',
    TEXT_CONTRAST,
    'Botón/tecla sobre primario',
  ],
  [
    'dark key cap',
    'Neutros/tinta inversa',
    'Neutros/superficie inversa',
    TEXT_CONTRAST,
    'Botón/tecla sobre oscuro',
  ],
  [
    'soft key cap',
    'Neutros/tinta',
    'Neutros/botón secundario',
    TEXT_CONTRAST,
    'Botón/tecla sobre suave',
  ],
  [
    'text key cap',
    'Estados/éxito tinta',
    'Neutros/superficie',
    TEXT_CONTRAST,
    'Botón/tecla sobre texto',
  ],
  ['chip, success', 'Estados/éxito tinta', 'Estados/éxito tenue', TEXT_CONTRAST],
  ['chip, warning', 'Estados/aviso tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['error badge', 'Estados/error tinta', 'Estados/error suave', TEXT_CONTRAST],
  ['warning badge', 'Estados/aviso tinta', 'Estados/aviso', TEXT_CONTRAST],
  ['success badge', 'Estados/éxito tinta', 'Estados/éxito', TEXT_CONTRAST],
  ['info badge', 'Estados/información tinta', 'Estados/información suave', TEXT_CONTRAST],
  ['violet badge', 'Estados/violeta tinta', 'Estados/violeta suave', TEXT_CONTRAST],
  ['neutral badge', 'Neutros/tinta 2', 'Neutros/insignia', TEXT_CONTRAST],
  ['warning notice', 'Estados/aviso tinta', 'Estados/aviso', TEXT_CONTRAST],
  ['working notice', 'Estados/aviso tinta 2', 'Estados/aviso 2', TEXT_CONTRAST],
  ['working notice icon', 'Marca/ámbar texto', 'Estados/aviso 2', GRAPHIC_CONTRAST],
  ['quiet notice', 'Neutros/tinta 2', 'Neutros/superficie', TEXT_CONTRAST],
  ['quiet notice icon', 'Marca/hoja texto', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['toast', 'Neutros/tinta inversa', 'Neutros/superficie inversa', TEXT_CONTRAST],
  [
    'toast icon',
    'Lienzo de anotación/caja de persona',
    'Neutros/superficie inversa',
    GRAPHIC_CONTRAST,
  ],
  ['notification title', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['notification detail', 'Neutros/tinta 2', 'Neutros/superficie', TEXT_CONTRAST],
  ['notification dot', 'Marca/ámbar ícono', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['offline reminder', 'Estados/aviso tinta', 'Estados/aviso', TEXT_CONTRAST],
  ['offline reminder icon', 'Neutros/tinta', 'Estados/aviso línea', GRAPHIC_CONTRAST],
  ['warning tile', 'Estados/aviso tinta', 'Estados/aviso', GRAPHIC_CONTRAST],
  ['success tile', 'Estados/éxito tinta', 'Estados/éxito', GRAPHIC_CONTRAST],
  ['info tile', 'Estados/información tinta', 'Estados/información suave', GRAPHIC_CONTRAST],
  ['neutral tile', 'Neutros/tinta 2', 'Neutros/insignia', GRAPHIC_CONTRAST],
  ['card title', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['card subtitle', 'Neutros/tinta 2', 'Neutros/superficie', TEXT_CONTRAST],
  ['card note', 'Estados/información tinta 2', 'Estados/información suave 2', TEXT_CONTRAST],
  ['page title on the page', 'Neutros/tinta', 'Neutros/fondo', TEXT_CONTRAST],
  ['page description on the page', 'Neutros/tinta 2', 'Neutros/fondo', TEXT_CONTRAST],
  ['page description on a card', 'Neutros/tinta 2', 'Neutros/superficie', TEXT_CONTRAST],
  ['segmented, other option', 'Neutros/tinta 2', 'Neutros/segmentado', TEXT_CONTRAST],
  ['segmented, chosen option', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['segmented, chosen ring', 'Neutros/tinta 2', 'Neutros/segmentado', GRAPHIC_CONTRAST],
  ['segmented, chosen ring on its fill', 'Neutros/tinta 2', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['amber avatar', 'Marca/tinta sobre ámbar', 'Marca/ámbar', TEXT_CONTRAST],
  ['green avatar', 'Neutros/tinta inversa', 'Estados/avance', TEXT_CONTRAST],
  ['violet avatar', 'Neutros/tinta inversa', 'Estados/violeta', TEXT_CONTRAST],
  ['blue avatar', 'Neutros/tinta inversa', 'Estados/información', TEXT_CONTRAST],
  ['red avatar', 'Marca/tinta sobre ámbar', 'Estados/error', TEXT_CONTRAST],
];

interface PairSpec {
  readonly what: string;
  readonly ink: string;
  readonly fill: string;
  readonly needs: number;
  readonly over: string | undefined;
}

const PAIRS: readonly PairSpec[] = PAIR_ROWS.map(([what, ink, fill, needs, over]) => ({
  what,
  ink,
  fill,
  needs,
  over,
}));

describe('the contrast of every pair of ink and fill', () => {
  for (const mode of MODES) {
    it.each(PAIRS)(
      `$what reaches its ratio in the ${MODE_NAMES[mode]} mode`,
      ({ what, ink, fill, needs, over }) => {
        const base = opaque(fill, mode);
        const background = over === undefined ? base : opaque(over, mode, base);
        const ratio = contrastRatio(opaque(ink, mode), background);

        expect(ratio, what).toBeGreaterThanOrEqual(needs);
      },
    );
  }

  it.each([
    ['primary', 'Marca/ámbar', 'Marca/ámbar profundo', 33, 'Marca/tinta sobre ámbar'],
    ['dark', 'Neutros/superficie inversa', 'Neutros/tinta inversa', 14, 'Neutros/tinta inversa'],
    ['soft', 'Neutros/botón secundario', 'Neutros/tinta', 8, 'Neutros/tinta'],
    ['danger', 'Estados/error', 'Neutros/tinta inversa', 12, 'Marca/tinta sobre ámbar'],
  ] as const)(
    'the %s button keeps its ratio when the pointer is over it, in both modes',
    (_type, fill, towards, percent, ink) => {
      for (const mode of MODES) {
        const hovered = mix(opaque(fill, mode), opaque(towards, mode), percent);

        expect(contrastRatio(opaque(ink, mode), hovered)).toBeGreaterThanOrEqual(TEXT_CONTRAST);
      }
    },
  );

  it('names, in each sheet, the tokens of the pairs that the sheet draws', () => {
    const sheet = allSheets();
    for (const { ink, fill, over } of PAIRS) {
      for (const name of [ink, fill, over]) {
        // The page's body sets «Neutros/fondo», so no component sheet names it.
        if (name !== undefined && name !== 'Neutros/fondo') {
          expect(sheet, name).toContain(`var(--color-${tokenSlug(name)})`);
        }
      }
    }
  });
});

// Where the code departs from the Figma: the Figma's pair fails its ratio in the mode named, and
// the pair that the code draws reaches it. Each row is one refinement of docs/screens (D-1117).
const REFINEMENTS: readonly (readonly [
  what: string,
  figma: readonly [ink: string, fill: string],
  code: readonly [ink: string, fill: string],
  mode: Mode,
  needs: number,
])[] = [
  [
    'danger button',
    ['Neutros/tinta inversa', 'Estados/error'],
    ['Marca/tinta sobre ámbar', 'Estados/error'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'amber avatar',
    ['Neutros/tinta inversa', 'Marca/ámbar'],
    ['Marca/tinta sobre ámbar', 'Marca/ámbar'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'green avatar',
    ['Neutros/tinta inversa', 'Marca/hoja'],
    ['Neutros/tinta inversa', 'Estados/avance'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'red avatar',
    ['Neutros/tinta inversa', 'Estados/error'],
    ['Marca/tinta sobre ámbar', 'Estados/error'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'card subtitle',
    ['Neutros/tinta 3', 'Neutros/superficie'],
    ['Neutros/tinta 2', 'Neutros/superficie'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'success chip',
    ['Marca/hoja', 'Estados/éxito tenue'],
    ['Estados/éxito tinta', 'Estados/éxito tenue'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'unread dot',
    ['Marca/ámbar', 'Neutros/superficie'],
    ['Marca/ámbar ícono', 'Neutros/superficie'],
    0,
    GRAPHIC_CONTRAST,
  ],
  [
    'toast action in the dark mode',
    ['Marca/ámbar', 'Neutros/superficie inversa'],
    ['Marca/ámbar texto', 'Neutros/superficie inversa'],
    1,
    TEXT_CONTRAST,
  ],
  [
    'chosen segment against its track',
    ['Neutros/superficie', 'Neutros/segmentado'],
    ['Neutros/tinta 2', 'Neutros/segmentado'],
    0,
    GRAPHIC_CONTRAST,
  ],
];

describe('the refinements of the Figma', () => {
  it.each(REFINEMENTS)(
    '%s: the Figma pair fails and the code pair passes',
    (_what, figma, code, mode, needs) => {
      const figmaRatio = contrastRatio(opaque(figma[0], mode), opaque(figma[1], mode));
      const codeRatio = contrastRatio(opaque(code[0], mode), opaque(code[1], mode));

      expect(figmaRatio).toBeLessThan(needs);
      expect(codeRatio).toBeGreaterThanOrEqual(needs);
    },
  );
});

describe('the interactive targets', () => {
  it('give every control a height of at least 24 px', () => {
    const heights = [
      ['button.css', /\.button--medium\s*\{[^}]*min-height:\s*(\d+)px/u],
      ['button.css', /\.button--large\s*\{[^}]*min-height:\s*(\d+)px/u],
      ['button.css', /\.chip-button\s*\{[^}]*min-height:\s*(\d+)px/u],
      ['segmented-control.css', /\.segmented__option\s*\{[^}]*min-height:\s*(\d+)px/u],
      ['notice.css', /\.offline-reminder__close\s*\{[^}]*height:\s*(\d+)px/u],
    ] as const;
    for (const [sheet, pattern] of heights) {
      const match = pattern.exec(SHEETS.get(sheet) ?? '');

      expect(Number(match?.[1]), `${sheet} ${String(pattern)}`).toBeGreaterThanOrEqual(24);
    }
  });
});
