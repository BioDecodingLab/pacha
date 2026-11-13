import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { composite, contrastRatio, relativeLuminance } from './contrast.ts';

const opaqueColour = fc
  .tuple(fc.nat(255), fc.nat(255), fc.nat(255))
  .map((channels) => `#${channels.map((value) => value.toString(16).padStart(2, '0')).join('')}`);

describe('contrastRatio', () => {
  it('gives 21 for black on white, the largest ratio', () => {
    expect(contrastRatio('#000000', '#FFFFFF')).toBeCloseTo(21, 5);
  });

  it('gives 9.59:1 for the sidebar text on the forest green', () => {
    expect(contrastRatio('#CFE0D4', '#12371F')).toBeCloseTo(9.59, 2);
  });

  it('stays between 1 and 21 and ignores the order of the two colours', () => {
    fc.assert(
      fc.property(opaqueColour, opaqueColour, (first, second) => {
        const ratio = contrastRatio(first, second);
        expect(ratio).toBeGreaterThanOrEqual(1);
        expect(ratio).toBeLessThanOrEqual(21);
        expect(contrastRatio(second, first)).toBe(ratio);
      }),
    );
  });

  it('gives 1 for a colour against itself', () => {
    fc.assert(
      fc.property(opaqueColour, (colour) => {
        expect(contrastRatio(colour, colour)).toBe(1);
      }),
    );
  });
});

describe('relativeLuminance', () => {
  it('refuses a colour with an alpha channel, whose contrast depends on what lies beneath', () => {
    expect(() => relativeLuminance('#0F1A1461')).toThrow('#RRGGBB');
  });
});

describe('composite', () => {
  it('gives the background under a fully transparent colour and the colour when it is opaque', () => {
    fc.assert(
      fc.property(opaqueColour, opaqueColour, (top, bottom) => {
        expect(composite(`${top}00`, bottom)).toBe(bottom.toLowerCase());
        expect(composite(`${top}ff`, bottom)).toBe(top.toLowerCase());
      }),
    );
  });

  it('mixes 12% white over the forest green as the sidebar draws its open entry', () => {
    expect(composite('#FFFFFF1F', '#12371F')).toBe('#2f4f3a');
  });

  it('refuses a colour without an alpha channel on top', () => {
    expect(() => composite('#FFFFFF', '#12371F')).toThrow('Cannot mix');
  });
});
