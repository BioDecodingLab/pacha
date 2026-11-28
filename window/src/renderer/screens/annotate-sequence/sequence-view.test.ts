import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { fittedRect, LENS_RADIUS, lensBackground, MAGNIFICATION } from './MediaStage.tsx';
import { base64Url, MEDIA, SEQUENCE } from './fixtures.ts';
import {
  asksForFile,
  bytesOfBase64,
  headerLine,
  levelsOfLuminance,
  nextZoom,
  PAWS,
  PawState,
  pawStates,
  PLAIN_VIEW,
  sequencePosition,
  signedLabel,
  takenAtLabel,
  viewFilter,
  ZOOM_STEPS,
} from './sequence-view.ts';

describe('the line above the media', () => {
  it('counts the photos apart from the clip', () => {
    expect(headerLine(SEQUENCE, 2)).toBe(
      'Foto 3 de 3 · 16 may 2025, 14:11:14 · KUY03 · 3 000 a 3 500 m',
    );
    expect(headerLine(SEQUENCE, 3)).toMatch(/^Video 1 de 1 · /);
  });

  it('leaves the band out for a station without a height', () => {
    const place = { ...SEQUENCE.deployment, height_band: null };

    expect(headerLine({ ...SEQUENCE, deployment: place }, 0)).toBe(
      'Foto 1 de 3 · 16 may 2025, 14:11:12 · KUY03',
    );
  });

  it('keeps the camera clock of the text, whatever its zone', () => {
    expect(takenAtLabel('2025-05-18T03:16:14+05:00')).toBe('18 may 2025, 03:16:14');
    expect(takenAtLabel('mañana')).toBe('mañana');
  });
});

describe('the paws of the batch', () => {
  it('draws sequence 15 of 120 as two paws done and the third current', () => {
    const states = pawStates(120, 106).map((paw) => paw.state);

    expect(states.slice(0, 4)).toEqual([
      PawState.Done,
      PawState.Done,
      PawState.Current,
      PawState.Waiting,
    ]);
  });

  it('always draws 20 paws with one current and every done paw before it', () => {
    fc.assert(
      fc.property(fc.integer({ min: 1, max: 5000 }), fc.nat(5000), (size, left) => {
        const states = pawStates(size, left).map((paw) => paw.state);
        const current = states.indexOf(PawState.Current);

        expect(states).toHaveLength(PAWS);
        expect(states.filter((state) => state === PawState.Current)).toHaveLength(1);
        expect(states.slice(0, current).every((state) => state === PawState.Done)).toBe(true);
        expect(states.slice(current + 1).every((state) => state === PawState.Waiting)).toBe(true);
      }),
    );
  });

  // count_sequences_left counts the sequence on the canvas until she saves it (contracts_BC1a).
  it.each([
    [120, 120, 1],
    [120, 119, 2],
    [120, 106, 15],
    [120, 1, 120],
  ])('shows the sequence of a batch of %i with %i left as number %i', (size, left, number) => {
    expect(sequencePosition(size, left)).toBe(number);
  });

  it('counts the sequences behind her as the batch less those left', () => {
    fc.assert(
      fc.property(fc.integer({ min: 1, max: 5000 }), fc.nat(4999), (size, behind) => {
        fc.pre(behind < size);

        expect(sequencePosition(size, size - behind)).toBe(behind + 1);
      }),
    );
  });

  it('draws the last paw current on the last sequence of the batch', () => {
    const states = pawStates(120, 1).map((paw) => paw.state);

    expect(states.slice(0, 19).every((state) => state === PawState.Done)).toBe(true);
    expect(states[19]).toBe(PawState.Current);
  });

  it('keeps the sequence inside its batch', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 1, max: 5000 }),
        fc.integer({ min: -10, max: 6000 }),
        (size, left) => {
          const position = sequencePosition(size, left);

          expect(position).toBeGreaterThanOrEqual(1);
          expect(position).toBeLessThanOrEqual(size);
        },
      ),
    );
    expect(sequencePosition(0, 0)).toBe(0);
    expect(pawStates(0, 0).every((paw) => paw.state === PawState.Waiting)).toBe(true);
  });
});

describe('the zoom steps', () => {
  it('stops at the fitted view and at 400 %', () => {
    expect(nextZoom(100, -1)).toBe(100);
    expect(nextZoom(400, 1)).toBe(400);
    expect(nextZoom(125, 1)).toBe(150);
  });

  it('moves one step and back to the same zoom', () => {
    fc.assert(
      fc.property(fc.constantFrom(...ZOOM_STEPS.slice(0, -1)), (zoom) => {
        expect(nextZoom(nextZoom(zoom, 1), -1)).toBe(zoom);
      }),
    );
  });
});

describe('the bytes of a medium', () => {
  it('reads back any bytes that the core writes in URL-safe base64', () => {
    fc.assert(
      fc.property(fc.uint8Array({ maxLength: 96 }), (bytes) => {
        expect([...bytesOfBase64(base64Url(bytes))]).toEqual([...bytes]);
        expect([...bytesOfBase64(base64Url(bytes).replace(/=+$/, ''))]).toEqual([...bytes]);
      }),
    );
  });

  it('reads the first bytes of a JPEG', () => {
    expect([...bytesOfBase64('_9j_')]).toEqual([0xff, 0xd8, 0xff]);
  });

  it('asks for every file except one in the recycle bin or erased', () => {
    const [photo] = MEDIA;
    if (photo === undefined) {
      throw new Error('the fixtures hold no photo');
    }

    expect(asksForFile(photo)).toBe(true);
    expect(asksForFile({ ...photo, state: null })).toBe(true);
    expect(asksForFile({ ...photo, state: 'lost' })).toBe(true);
    expect(asksForFile({ ...photo, state: 'in the recycle bin' })).toBe(false);
    expect(asksForFile({ ...photo, state: 'erased' })).toBe(false);
  });
});

describe('the view filter', () => {
  it('leaves the media as the camera took them by default', () => {
    expect(viewFilter(PLAIN_VIEW, { low: 0.1, high: 0.4 })).toBe('none');
  });

  it('writes her brightness and contrast as factors', () => {
    expect(viewFilter({ brightness: 24, contrast: -10, evenOut: false }, undefined)).toBe(
      'brightness(1.24) contrast(0.9)',
    );
  });

  it('stretches a night photo between its levels, black at low and white at high', () => {
    const levels = { low: 0.1, high: 0.4 };
    const filter = viewFilter({ ...PLAIN_VIEW, evenOut: true }, levels);
    const [lift, spread] = [...filter.matchAll(/\(([\d.]+)\)/g)].map((match) => Number(match[1]));
    const shown = (level: number): number => (level * (lift ?? 0) - 0.5) * (spread ?? 0) + 0.5;

    expect(shown(levels.low)).toBeCloseTo(0, 2);
    expect(shown(levels.high)).toBeCloseTo(1, 2);
  });

  it('finds the 2nd and the 98th percentiles of the points', () => {
    const points = Array.from({ length: 100 }, (_, index) => index / 100);

    expect(levelsOfLuminance(points)).toEqual({ low: 0.02, high: 0.98 });
    expect(levelsOfLuminance([0.5, 0.5, 0.5])).toBeUndefined();
    expect(levelsOfLuminance([0.5])).toBeUndefined();
  });

  it('writes each setting with its sign', () => {
    expect([signedLabel(24), signedLabel(0), signedLabel(-10)]).toEqual(['+24', '0', '−10']);
  });
});

describe('the magnifier', () => {
  it('fits a wide photo in a square box with bands above and below', () => {
    expect(fittedRect({ width: 640, height: 360 }, { width: 320, height: 320 })).toEqual({
      left: 0,
      top: 70,
      width: 320,
      height: 180,
    });
  });

  it('shows the point under the pointer at the centre of the lens', () => {
    const fitted = { left: 0, top: 70, width: 320, height: 180 };

    expect(lensBackground(fitted, { x: 100, y: 120 })).toEqual({
      size: `${String(320 * MAGNIFICATION)}px ${String(180 * MAGNIFICATION)}px`,
      position: `${String(LENS_RADIUS - 100 * MAGNIFICATION)}px ${String(LENS_RADIUS - 50 * MAGNIFICATION)}px`,
    });
    expect(lensBackground(fitted, { x: 100, y: 20 })).toBeUndefined();
  });
});
