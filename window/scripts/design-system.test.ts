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
      'banner.css',
      'breadcrumbs.css',
      'button.css',
      'card-header.css',
      'choice-chips.css',
      'data-table.css',
      'dialog.css',
      'empty-state.css',
      'field.css',
      'frame-dialog.css',
      'icon-tile.css',
      'menu.css',
      'notice.css',
      'page-header.css',
      'person-card.css',
      'progress-bar.css',
      'search-box.css',
      'segmented-control.css',
      'slider.css',
      'stat-card.css',
      'switch.css',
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

      // Radix sets its own variables, such as the width of a select's trigger, on the elements
      // it positions, so no sheet declares them.
      expect(
        used.filter((variable) => !declared.has(variable) && !variable.startsWith('--radix-')),
        name,
      ).toEqual([]);
    }
  });

  it('draw no text below 12 px, and text never in «Neutros/tinta 3»', () => {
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
    // D-1106 keeps «Neutros/tinta 3» away from text only. A rule whose element holds a glyph and
    // no text, such as an input's leading icon or a close button named by aria-label, may use it
    // where it reaches the 3:1 of an icon, which the pairs below check.
    const textRules = [...sheet.matchAll(/([^{}]+)\{([^}]*)\}/gu)].filter(
      ([, selector]) => !/__(?:icon|caret|close)\s*$/u.test(selector?.trim() ?? ''),
    );
    const inkDeclarations = textRules.flatMap(([, , body]) =>
      [...(body ?? '').matchAll(/(?:^|[\s;{])color:\s*([^;]+);/gmu)].map((match) => match[1] ?? ''),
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
    ['icon-tile.css', 'violet tile, frame 510:90522', 'Estados/violeta suave', '#ECE7FF'],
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
    ['field.css', 'field fill, frame 72:519', 'Neutros/superficie', '#FFFFFF'],
    ['field.css', 'error line, frame 72:529', 'Estados/error', '#E8634A'],
    ['field.css', 'valid line, frame 72:538', 'Marca/hoja texto', '#2F8A57'],
    ['field.css', 'warning ink, frame 881:114357', 'Estados/aviso tinta', '#7A5200'],
    ['field.css', 'value ink, frame 72:530', 'Neutros/tinta', '#142019'],
    ['field.css', 'caret, frame 72:551', 'Neutros/tinta 2', '#4A5A50'],
    ['switch.css', 'on track, frame 72:577', 'Marca/hoja', '#2F8A57'],
    ['switch.css', 'off track, frame 72:581', 'Neutros/interruptor apagado', '#CFD8CF'],
    ['choice-chips.css', 'chosen fill, frame 72:605', 'Neutros/superficie inversa', '#142019'],
    ['slider.css', 'track, frame 72:627', 'Neutros/pista del deslizador', '#DCE4DC'],
    ['slider.css', 'range, frame 72:628', 'Marca/ámbar', '#E3A21A'],
    ['progress-bar.css', 'track, frame 73:273', 'Neutros/pista de progreso', '#E2EAE3'],
    ['progress-bar.css', 'fill, frame 73:274', 'Marca/hoja', '#2F8A57'],
    ['stat-card.css', 'label ink, frame 73:270', 'Neutros/tinta 2', '#4A5A50'],
    ['data-table.css', 'header fill, frame 73:389', 'Neutros/superficie 2', '#F8FAF7'],
    ['data-table.css', 'current page, frame 73:427', 'Neutros/superficie inversa', '#142019'],
    ['empty-state.css', 'circle, frame 73:444', 'Estados/éxito', '#DDF1E3'],
    ['empty-state.css', 'icon, frame 73:445', 'Estados/éxito tinta', '#1F6A3F'],
    ['dialog.css', 'plain tile, frame 78:9977', 'Estados/información suave', '#E3EEFF'],
    ['dialog.css', 'plain icon, frame 78:9978', 'Estados/información tinta', '#1D4F91'],
    ['dialog.css', 'danger tile, frame 78:10005', 'Estados/error suave', '#FFE6E0'],
    ['dialog.css', 'danger icon, frame 78:10006', 'Estados/error tinta', '#9A2F1A'],
    ['dialog.css', 'close cross, frame 78:10038', 'Neutros/tinta 3', '#8A978E'],
    ['banner.css', 'warning band, frame 78:10059', 'Estados/aviso', '#FFF3D6'],
    ['banner.css', 'info band, frame 78:10064', 'Estados/información suave', '#E3EEFF'],
    ['banner.css', 'error band, frame 78:10069', 'Estados/error suave', '#FFE6E0'],
    ['banner.css', 'success band, frame 78:10074', 'Estados/éxito', '#DDF1E3'],
    ['notice.css', 'brief notice icon, frame 178:15232', 'Estados/éxito medio', '#9CC5A8'],
    ['breadcrumbs.css', 'current crumb, frame 395:690', 'Neutros/tinta', '#142019'],
    ['breadcrumbs.css', 'caret, frame 395:690', 'Neutros/tinta 3', '#8A978E'],
    ['search-box.css', 'box fill, frame 368:43778', 'Neutros/superficie 2', '#F8FAF7'],
    ['search-box.css', 'key cap fill, frame 368:43778', 'Neutros/tecla', '#E8EDE6'],
    ['person-card.css', 'card fill, frame 379:78676', 'Sobre bosque/realce tenue', '#FFFFFF14'],
    ['person-card.css', 'name ink, frame 379:78676', 'Neutros/tinta inversa', '#FFFFFF'],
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
  ['breadcrumb above the current level', 'Neutros/tinta 2', 'Neutros/superficie', TEXT_CONTRAST],
  ['current breadcrumb', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['breadcrumb caret', 'Neutros/tinta 3', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['search text and glass', 'Neutros/tinta 2', 'Neutros/superficie 2', TEXT_CONTRAST],
  ['search line on the top bar', 'Neutros/tinta 2', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['search key cap', 'Neutros/tinta 2', 'Neutros/tecla', TEXT_CONTRAST],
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
  ['violet tile', 'Estados/violeta tinta', 'Estados/violeta suave', GRAPHIC_CONTRAST],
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
  ['field label', 'Neutros/tinta', 'Neutros/fondo', TEXT_CONTRAST],
  ['field value', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['field example text', 'Neutros/tinta 2', 'Neutros/superficie', TEXT_CONTRAST],
  ['optional mark', 'Neutros/tinta 2', 'Neutros/fondo', TEXT_CONTRAST],
  ['field error message on the page', 'Estados/error tinta', 'Neutros/fondo', TEXT_CONTRAST],
  ['field error message on a card', 'Estados/error tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['field warning message on a card', 'Estados/aviso tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['control line on its fill', 'Neutros/tinta 2', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['control line on the page', 'Neutros/tinta 2', 'Neutros/fondo', GRAPHIC_CONTRAST],
  ['field focus line', 'Marca/ámbar ícono', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['field error line and icon', 'Estados/error', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['field valid line and icon', 'Marca/hoja texto', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['field warning line and icon', 'Estados/aviso tinta', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['switch label', 'Neutros/tinta', 'Neutros/fondo', TEXT_CONTRAST],
  ['switch on thumb', 'Neutros/tinta inversa', 'Marca/hoja', GRAPHIC_CONTRAST],
  ['other chip', 'Neutros/tinta 2', 'Neutros/superficie', TEXT_CONTRAST],
  ['slider value', 'Neutros/tinta 2', 'Neutros/fondo', TEXT_CONTRAST],
  ['slider thumb ring', 'Marca/ámbar ícono', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['green progress fill', 'Marca/hoja', 'Neutros/pista de progreso', GRAPHIC_CONTRAST],
  ['figure', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['figure note', 'Estados/error tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['table header', 'Neutros/tinta 2', 'Neutros/superficie 2', TEXT_CONTRAST],
  ['table cell', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['menu row under the keyboard', 'Neutros/tinta', 'Neutros/botón secundario', TEXT_CONTRAST],
  ['danger menu row', 'Estados/error tinta', 'Neutros/superficie', TEXT_CONTRAST],
  [
    'danger menu row under the keyboard',
    'Estados/error tinta',
    'Neutros/botón secundario',
    TEXT_CONTRAST,
  ],
  ['menu tick', 'Estados/éxito tinta', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['empty state icon', 'Estados/éxito tinta', 'Estados/éxito', GRAPHIC_CONTRAST],
  ['dialog title', 'Neutros/tinta', 'Neutros/superficie', TEXT_CONTRAST],
  ['dialog plain icon', 'Estados/información tinta', 'Estados/información suave', GRAPHIC_CONTRAST],
  ['dialog danger icon', 'Estados/error tinta', 'Estados/error suave', GRAPHIC_CONTRAST],
  ['dialog close cross', 'Neutros/tinta 3', 'Neutros/superficie', GRAPHIC_CONTRAST],
  ['warning band', 'Estados/aviso tinta', 'Estados/aviso', TEXT_CONTRAST],
  ['info band', 'Estados/información tinta', 'Estados/información suave', TEXT_CONTRAST],
  ['error band', 'Estados/error tinta', 'Estados/error suave', TEXT_CONTRAST],
  ['success band', 'Estados/éxito tinta', 'Estados/éxito', TEXT_CONTRAST],
  ['brief notice icon', 'Estados/éxito medio', 'Neutros/superficie inversa', GRAPHIC_CONTRAST],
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
    'breadcrumb above the current level',
    ['Neutros/tinta 3', 'Neutros/superficie'],
    ['Neutros/tinta 2', 'Neutros/superficie'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'search text',
    ['Neutros/tinta 3', 'Neutros/superficie 2'],
    ['Neutros/tinta 2', 'Neutros/superficie 2'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'search line',
    ['Neutros/línea', 'Neutros/superficie'],
    ['Neutros/tinta 2', 'Neutros/superficie'],
    0,
    GRAPHIC_CONTRAST,
  ],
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
  [
    'field example text',
    ['Neutros/tinta 3', 'Neutros/superficie'],
    ['Neutros/tinta 2', 'Neutros/superficie'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'field error message',
    ['Estados/error', 'Neutros/fondo'],
    ['Estados/error tinta', 'Neutros/fondo'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'field focus line',
    ['Marca/ámbar', 'Neutros/superficie'],
    ['Marca/ámbar ícono', 'Neutros/superficie'],
    0,
    GRAPHIC_CONTRAST,
  ],
  [
    'switch off thumb',
    ['Neutros/tinta inversa', 'Neutros/interruptor apagado'],
    ['Neutros/tinta 2', 'Neutros/interruptor apagado'],
    0,
    GRAPHIC_CONTRAST,
  ],
  [
    'slider thumb ring',
    ['Marca/ámbar', 'Neutros/superficie'],
    ['Marca/ámbar ícono', 'Neutros/superficie'],
    0,
    GRAPHIC_CONTRAST,
  ],
  [
    'red progress fill',
    ['Estados/error', 'Neutros/pista de progreso'],
    ['Estados/error fuerte', 'Neutros/pista de progreso'],
    0,
    GRAPHIC_CONTRAST,
  ],
  [
    'figure note',
    ['Estados/error', 'Neutros/superficie'],
    ['Estados/error tinta', 'Neutros/superficie'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'table header',
    ['Neutros/tinta 3', 'Neutros/superficie 2'],
    ['Neutros/tinta 2', 'Neutros/superficie 2'],
    0,
    TEXT_CONTRAST,
  ],
  [
    'control line on its fill',
    ['Neutros/línea', 'Neutros/superficie'],
    ['Neutros/tinta 2', 'Neutros/superficie'],
    0,
    GRAPHIC_CONTRAST,
  ],
  [
    'control line on the page',
    ['Neutros/línea', 'Neutros/fondo'],
    ['Neutros/tinta 2', 'Neutros/fondo'],
    0,
    GRAPHIC_CONTRAST,
  ],
  [
    'control line on its fill in the dark mode',
    ['Neutros/línea', 'Neutros/superficie'],
    ['Neutros/tinta 2', 'Neutros/superficie'],
    1,
    GRAPHIC_CONTRAST,
  ],
  [
    'chosen chip and current page against the others in the dark mode',
    ['Neutros/superficie inversa', 'Neutros/superficie'],
    ['Neutros/tinta', 'Neutros/superficie'],
    1,
    GRAPHIC_CONTRAST,
  ],
];

// Some parts draw a colour with light-dark(), one token per mode, so each mode has its own pair.
// The chosen chip and the current page turn pale in the dark mode, where the Figma's dark fill
// stands 1.76:1 from the other chips.
const MODE_PAIRS: readonly (readonly [
  what: string,
  mode: Mode,
  ink: string,
  fill: string,
  needs: number,
])[] = [
  ['switch off ring', 0, 'Neutros/tinta 2', 'Neutros/interruptor apagado', GRAPHIC_CONTRAST],
  [
    'switch off ring',
    1,
    'Neutros/superficie inversa',
    'Neutros/interruptor apagado',
    GRAPHIC_CONTRAST,
  ],
  ['red progress fill', 0, 'Estados/error fuerte', 'Neutros/pista de progreso', GRAPHIC_CONTRAST],
  ['red progress fill', 1, 'Estados/error', 'Neutros/pista de progreso', GRAPHIC_CONTRAST],
  [
    'chosen chip and current page, text',
    0,
    'Neutros/tinta inversa',
    'Neutros/superficie inversa',
    TEXT_CONTRAST,
  ],
  ['chosen chip and current page, text', 1, 'Neutros/superficie', 'Neutros/tinta', TEXT_CONTRAST],
  [
    'chosen chip and current page against the others',
    0,
    'Neutros/superficie inversa',
    'Neutros/superficie',
    GRAPHIC_CONTRAST,
  ],
  [
    'chosen chip and current page against the others',
    1,
    'Neutros/tinta',
    'Neutros/superficie',
    GRAPHIC_CONTRAST,
  ],
  [
    'chosen chip and current page against the page',
    0,
    'Neutros/superficie inversa',
    'Neutros/fondo',
    GRAPHIC_CONTRAST,
  ],
  [
    'chosen chip and current page against the page',
    1,
    'Neutros/tinta',
    'Neutros/fondo',
    GRAPHIC_CONTRAST,
  ],
];

describe('the parts whose ink changes with the mode', () => {
  it.each(MODE_PAIRS)('%s reaches its ratio in mode %i', (_what, mode, ink, fill, needs) => {
    expect(contrastRatio(opaque(ink, mode), opaque(fill, mode))).toBeGreaterThanOrEqual(needs);
  });

  it('name both tokens of each pair in light-dark()', () => {
    const sheet = allSheets().replace(/\s+/gu, ' ');
    expect(sheet).toContain(
      'light-dark(var(--color-neutros-tinta-2), var(--color-neutros-superficie-inversa))',
    );
    expect(sheet).toContain(
      'light-dark(var(--color-estados-error-fuerte), var(--color-estados-error))',
    );
    for (const name of ['choice-chips.css', 'data-table.css']) {
      const chosen = (SHEETS.get(name) ?? '').replace(/\s+/gu, ' ');

      expect(chosen, name).toContain(
        'light-dark(var(--color-neutros-tinta-inversa), var(--color-neutros-superficie))',
      );
      expect(chosen, name).toContain(
        'light-dark(var(--color-neutros-superficie-inversa), var(--color-neutros-tinta))',
      );
    }
  });
});

// The person's card lays its 8% white over the sidebar's forest green, which no component sheet
// draws, so its pairs compose the three colours here.
describe('the person’s card on the forest green', () => {
  it.each([
    ['name', 'Neutros/tinta inversa'],
    ['roles', 'Sobre bosque/ícono'],
  ] as const)('the %s reaches 4.5:1 on the card', (_part, ink) => {
    const card = opaque('Sobre bosque/realce tenue', 0, colour('Marca/bosque', 0));

    expect(contrastRatio(opaque(ink, 0), card)).toBeGreaterThanOrEqual(TEXT_CONTRAST);
  });

  it('refines the Figma’s roles, whose «Sobre bosque/tinta tenue» stays under 4.5:1', () => {
    const card = opaque('Sobre bosque/realce tenue', 0, colour('Marca/bosque', 0));

    expect(contrastRatio(opaque('Sobre bosque/tinta tenue', 0), card)).toBeLessThan(TEXT_CONTRAST);
    expect(SHEETS.get('person-card.css')).toContain('var(--color-sobre-bosque-icono)');
  });
});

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
      ['field.css', /\.field__box\s*\{[^}]*min-height:\s*(\d+)px/u],
      ['switch.css', /\.switch__track\s*\{[^}]*height:\s*(\d+)px/u],
      ['choice-chips.css', /\.choice-chip\s*\{[^}]*min-height:\s*(\d+)px/u],
      ['data-table.css', /\.pagination__step\s*\{[^}]*height:\s*(\d+)px/u],
      ['data-table.css', /\.filter-button\s*\{[^}]*min-height:\s*(\d+)px/u],
      ['menu.css', /\.menu__item\s*\{[^}]*min-height:\s*(\d+)px/u],
      ['dialog.css', /\.dialog__close\s*\{[^}]*height:\s*(\d+)px/u],
      ['search-box.css', /\.search-box\s*\{[^}]*height:\s*(\d+)px/u],
      ['search-box.css', /\.search-box--compact\s*\{[^}]*height:\s*(\d+)px/u],
      ['breadcrumbs.css', /\.crumbs__link\s*\{[^}]*min-height:\s*(\d+)px/u],
    ] as const;
    for (const [sheet, pattern] of heights) {
      const match = pattern.exec(SHEETS.get(sheet) ?? '');

      expect(Number(match?.[1]), `${sheet} ${String(pattern)}`).toBeGreaterThanOrEqual(24);
    }
  });
});
