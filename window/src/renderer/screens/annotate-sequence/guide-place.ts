/**
 * Where the card of the guide stands beside the place that it points at (UC-02 V18).
 */

/** A rectangle of the window, in CSS pixels. */
export interface Rect {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
}

/** The size of the window, in CSS pixels. */
export interface Viewport {
  readonly width: number;
  readonly height: number;
}

/**
 * Keeps the part of a place that shows inside a box that scrolls.
 *
 * @param place - The place on the window, scrolled or not.
 * @param box - The box that scrolls it.
 * @returns The part inside the box, or undefined when nothing of the place shows.
 */
export function visiblePart(place: Rect, box: Rect): Rect | undefined {
  const left = Math.max(place.left, box.left);
  const top = Math.max(place.top, box.top);
  const width = Math.min(place.left + place.width, box.left + box.width) - left;
  const height = Math.min(place.top + place.height, box.top + box.height) - top;
  return width > 0 && height > 0 ? { left, top, width, height } : undefined;
}

/**
 * Keeps the part of a place above a band that lies over the page, such as the fixed footer.
 *
 * In one column the footer stays at the foot of the window over what scrolls under it, so the
 * frame of the guide would otherwise run over its buttons.
 *
 * @param place - The place on the window.
 * @param cover - The band.
 * @returns The place where the two do not overlap, else its part above the band, or undefined
 *   when the band hides it from its top.
 */
export function clearOf(place: Rect, cover: Rect): Rect | undefined {
  const overlaps =
    place.left < cover.left + cover.width &&
    cover.left < place.left + place.width &&
    place.top < cover.top + cover.height &&
    cover.top < place.top + place.height;
  if (!overlaps) {
    return place;
  }
  const height = cover.top - place.top;
  return height > 0 ? { ...place, height } : undefined;
}

/** The card of frame 142:14182: its width, and the height that its text takes. */
export const CARD = { width: 400, height: 264 } as const;

const GAP = 12;
const EDGE = 8;

function within(value: number, size: number, room: number): number {
  return Math.min(Math.max(value, EDGE), Math.max(EDGE, room - size - EDGE));
}

/**
 * Places the card to the left of its target, else under it, else over it, as the frames of the
 * guide draw it, and in the middle of the window when no side has room or no target shows.
 *
 * @param target - The place that the card points at, or undefined when it is not on screen.
 * @param viewport - The window's size.
 * @returns The card's left and top corner.
 */
export function cardPlace(
  target: Rect | undefined,
  viewport: Viewport,
): { readonly left: number; readonly top: number } {
  const middle = {
    left: within((viewport.width - CARD.width) / 2, CARD.width, viewport.width),
    top: within((viewport.height - CARD.height) / 2, CARD.height, viewport.height),
  };
  if (target === undefined) {
    return middle;
  }
  const across = within(target.left + (target.width - CARD.width) / 2, CARD.width, viewport.width);
  if (target.left - GAP - CARD.width >= EDGE) {
    return {
      left: target.left - GAP - CARD.width,
      top: within(target.top, CARD.height, viewport.height),
    };
  }
  const under = target.top + target.height + GAP;
  if (under + CARD.height <= viewport.height - EDGE) {
    return { left: across, top: under };
  }
  const over = target.top - GAP - CARD.height;
  return over >= EDGE ? { left: across, top: over } : middle;
}
