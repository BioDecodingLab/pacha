/**
 * Measures the contrast between two colours as WCAG 2.2 defines it.
 *
 * The window must reach 4.5:1 for text and 3:1 for icons and control borders in both modes
 * (CODING_RULES section 3, D-1106). The tests use this measure on the token pairs that the shell
 * draws, so a change of a token that breaks a pair fails before any screen uses it.
 */

/** The contrast that text needs against its background under WCAG 2.2, level AA. */
export const TEXT_CONTRAST = 4.5;

/** The contrast that icons, focus rings and control borders need under WCAG 2.2, level AA. */
export const GRAPHIC_CONTRAST = 3;

const HEX_RGB = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/iu;

function channelLuminance(channel: number): number {
  const value = channel / 255;
  // WCAG's formula linearises each sRGB channel, with a straight segment near black.
  return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
}

/**
 * Gives the relative luminance of an opaque colour.
 *
 * @param hex - A colour written `#RRGGBB`.
 * @returns A number from 0, for black, to 1, for white.
 * @throws Error when the colour is not written `#RRGGBB`.
 */
export function relativeLuminance(hex: string): number {
  const match = HEX_RGB.exec(hex);
  if (match === null) {
    throw new Error(`«${hex}» is not an opaque colour written #RRGGBB.`);
  }
  const [red, green, blue] = match
    .slice(1)
    .map((pair) => channelLuminance(Number.parseInt(pair, 16)));
  return 0.2126 * (red ?? 0) + 0.7152 * (green ?? 0) + 0.0722 * (blue ?? 0);
}

/**
 * Gives the contrast ratio between two opaque colours.
 *
 * @param first - A colour written `#RRGGBB`.
 * @param second - Another colour written `#RRGGBB`.
 * @returns A ratio from 1, for two equal colours, to 21, for black on white.
 */
export function contrastRatio(first: string, second: string): number {
  const [lighter, darker] = [relativeLuminance(first), relativeLuminance(second)].sort(
    (a, b) => b - a,
  );
  return ((lighter ?? 0) + 0.05) / ((darker ?? 0) + 0.05);
}

/**
 * Gives the opaque colour that a translucent colour makes over an opaque background.
 *
 * The sidebar marks the open screen with white at 12% over the forest green, so the contrast of
 * that entry's text depends on the mix of the two.
 *
 * @param over - A colour written `#RRGGBBAA`.
 * @param under - An opaque colour written `#RRGGBB`.
 * @returns The mix, written `#RRGGBB` in lower case.
 * @throws Error when either colour is written in another form.
 */
export function composite(over: string, under: string): string {
  const top = /^#([0-9a-f]{6})([0-9a-f]{2})$/iu.exec(over);
  const bottom = HEX_RGB.exec(under);
  if (top?.[1] === undefined || top[2] === undefined || bottom === null) {
    throw new Error(`Cannot mix «${over}» over «${under}».`);
  }
  const alpha = Number.parseInt(top[2], 16) / 255;
  const channels = [0, 2, 4].map((start, index) => {
    const upper = Number.parseInt(top[1]?.slice(start, start + 2) ?? '00', 16);
    const lower = Number.parseInt(bottom[index + 1] ?? '00', 16);
    return Math.round(upper * alpha + lower * (1 - alpha));
  });
  return `#${channels.map((value) => value.toString(16).padStart(2, '0')).join('')}`;
}
