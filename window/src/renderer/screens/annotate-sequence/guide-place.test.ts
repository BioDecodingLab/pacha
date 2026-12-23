/**
 * Where the guide's card stands (UC-02 V18), on the places that frames 142:14182 to 520:92511
 * point at, in a window of 1440 by 960 px.
 */

import { describe, expect, it } from 'vitest';

import { CARD, cardPlace, clearOf, visiblePart } from './guide-place.ts';

const WINDOW = { width: 1440, height: 960 };

describe('the place of the card', () => {
  it.each([
    ['left of the proposals card', { left: 1072, top: 104, width: 356, height: 258 }, [660, 104]],
    ['under the stage', { left: 172, top: 116, width: 856, height: 485 }, [400, 613]],
    ['over the timeline', { left: 68, top: 636, width: 996, height: 328 }, [366, 360]],
    [
      'in the middle when no side has room',
      { left: 0, top: 0, width: 1440, height: 960 },
      [520, 348],
    ],
    ['in the middle without a target', undefined, [520, 348]],
  ])('stands %s', (_name, target, [left, top]) => {
    expect(cardPlace(target, WINDOW)).toEqual({ left, top });
  });

  it('stays inside the window beside a target at its foot', () => {
    const place = cardPlace({ left: 1056, top: 900, width: 388, height: 60 }, WINDOW);

    expect(place.top).toBe(WINDOW.height - CARD.height - 8);
  });
});

describe('the part of a place that a scrolling box shows', () => {
  const box = { left: 1000, top: 60, width: 440, height: 700 };

  it('cuts the place at the foot of the box', () => {
    const card = { left: 1020, top: 100, width: 400, height: 900 };

    expect(visiblePart(card, box)).toEqual({ left: 1020, top: 100, width: 400, height: 660 });
  });

  it('gives nothing for a place under the box', () => {
    expect(visiblePart({ left: 1020, top: 800, width: 400, height: 90 }, box)).toBeUndefined();
  });
});

describe('a place under a band that lies over the page', () => {
  const footer = { left: 0, top: 500, width: 640, height: 140 };
  const place = { left: 10, top: 400, width: 300, height: 200 };

  it('keeps the part above the band', () => {
    expect(clearOf(place, footer)).toEqual({ ...place, height: 100 });
  });

  it('keeps a place that the band does not reach', () => {
    const beside = { ...place, left: 700 };

    expect(clearOf(beside, footer)).toEqual(beside);
  });

  it('gives nothing for a place that the band hides from its top', () => {
    expect(clearOf({ ...place, top: 520 }, footer)).toBeUndefined();
  });
});
