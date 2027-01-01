/**
 * The glyphs that the design system's components draw themselves, and the stand-in set that
 * their stories use.
 *
 * The Figma draws its icons from the Phosphor set, but the package of that set had its last
 * release on 22 May 2025, and every dependency needs a release in the last twelve months
 * (D-1051). Each component therefore takes its icon as a child, as the shell's navigation does,
 * and a screen task that settles the icon set replaces these glyphs without touching a
 * component. The glyphs here are plain strokes that follow `currentColor`, so an icon takes
 * the colour of the text beside it in both modes (D-1106).
 */

import type { ReactNode } from 'react';

const GLYPH_PATHS = {
  'arrow-counter-clockwise': 'M4 12a8 8 0 1 0 2.5-5.8M6 3.5v3.7h3.7',
  'arrow-fat-up': 'M12 4l8 8h-4v8H8v-8H4z',
  'arrow-left': 'M20 12H4M10 6l-6 6 6 6',
  'arrow-right': 'M4 12h16M14 6l6 6-6 6',
  'arrow-u-up-left': 'M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3',
  'arrows-clockwise':
    'M16.5 9.75H21v-4.5M21 9.75l-2.64-2.64a9 9 0 0 0-12.72 0M7.5 14.25H3v4.5M3 14.25l2.64 2.64a9 9 0 0 0 12.72 0',
  binoculars:
    'M3 16a3.5 3.5 0 1 0 7 0 3.5 3.5 0 1 0-7 0M14 16a3.5 3.5 0 1 0 7 0 3.5 3.5 0 1 0-7 0M3 16l2-9a2 2 0 0 1 4 0l1 3M21 16l-2-9a2 2 0 0 0-4 0l-1 3M10 10h4v6h-4',
  'bounding-box':
    'M7 7h10v10H7zM3.5 3.5h3v3h-3zM17.5 3.5h3v3h-3zM3.5 17.5h3v3h-3zM17.5 17.5h3v3h-3z',
  brain:
    'M12 5v14M12 5a3 3 0 0 0-5.5-1.5A3 3 0 0 0 4 8.5a3 3 0 0 0-1 3.5 3 3 0 0 0 1.5 2.5A3 3 0 0 0 7 19a3 3 0 0 0 5 0M12 5a3 3 0 0 1 5.5-1.5A3 3 0 0 1 20 8.5a3 3 0 0 1 1 3.5 3 3 0 0 1-1.5 2.5A3 3 0 0 1 17 19a3 3 0 0 1-5 0',
  calendar: 'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5',
  camera: 'M4 8h3l2-3h6l2 3h3v11H4zM12 17a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z',
  'caret-down': 'M6 9l6 6 6-6',
  'caret-left': 'M15 6l-6 6 6 6',
  'caret-line-left': 'M6 5v14M18 5l-9 7 9 7z',
  'caret-line-right': 'M18 5v14M6 5l9 7-9 7z',
  check: 'M5 12.5l4.5 4.5L19 7.5',
  'chart-bar': 'M5 20V11M12 20V4M19 20v-6M3 20h18',
  // The speech bubble of the Figma's «Conversaciones» (frame 51:2216).
  chat: 'M12 3a9 9 0 0 0-7.7 13.6L3 21l4.4-1.3A9 9 0 1 0 12 3zM8 12v.01M12 12v.01M16 12v.01',
  'check-circle': 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8 12.5l3 3 5-6',
  'chevron-right': 'M9 5l7 7-7 7',
  'circle-dashed':
    'M10.6 3.1A9 9 0 0 1 13.4 3.1M17.3 4.7A9 9 0 0 1 19.3 6.7M20.9 10.6A9 9 0 0 1 20.9 13.4M19.3 17.3A9 9 0 0 1 17.3 19.3M13.4 20.9A9 9 0 0 1 10.6 20.9M6.7 19.3A9 9 0 0 1 4.7 17.3M3.1 13.4A9 9 0 0 1 3.1 10.6M4.7 6.7A9 9 0 0 1 6.7 4.7',
  clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3.5 2',
  close: 'M6 6l12 12M18 6L6 18',
  copy: 'M8 8h12v12H8zM16 8V4H4v12h4',
  compass: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM16 8l-2.2 5.8L8 16l2.2-5.8z',
  'corners-out': 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5',
  cursor: 'M6 3l12 9-5.5 1L16 20l-3 1-3-7-4 4z',
  cpu: 'M7 7h10v10H7zM10 10h4v4h-4zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4',
  download: 'M12 4v12M7 11l5 5 5-5M4 16v4h16v-4',
  database:
    'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  envelope: 'M3 5h18v14H3zM3 6l9 7 9-7',
  eye: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
  'eye-slash':
    'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM4 4l16 16',
  film: 'M4 5h16v14H4zM8 5v14M16 5v14M4 9h4M4 15h4M16 9h4M16 15h4',
  fingerprint:
    'M12 10a2 2 0 0 0-2 2c0 1-.1 2.5-.3 4M14 13.1c0 2.4 0 6.4-1 8.9M17.3 21c.1-.6.4-2.3.5-3M2 12a10 10 0 0 1 18-6M2 16h.01M21.8 16c.2-2 .1-5.4 0-6M5 19.5C5.5 18 6 15 6 12a6 6 0 0 1 .3-2M8.7 22c.2-.7.5-1.3.6-2M9 6.8a6 6 0 0 1 9 5.2v2',
  flag: 'M5 21V4M5 4h11l-2 4 2 4H5',
  'folder-open': 'M3 19V6h6l2 2h8v3M3 19l3-8h16l-3 8z',
  funnel: 'M4 6h16M7 12h10M10 18h4',
  gear: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1',
  'hand-grabbing':
    'M8 11V7a1.5 1.5 0 0 1 3 0v3M11 10V6a1.5 1.5 0 0 1 3 0v4M14 10V7.5a1.5 1.5 0 0 1 3 0V13c0 4-2.5 7-6.5 7S5 17 5 13.5V11.5a1.5 1.5 0 0 1 3 0',
  'hard-drives': 'M4 5h16v6H4zM4 13h16v6H4zM8 8v.01M8 16v.01',
  hand: 'M8 12V6.5a1.5 1.5 0 0 1 3 0V11M11 11V4.5a1.5 1.5 0 0 1 3 0V11M14 11V6.5a1.5 1.5 0 0 1 3 0V15c0 3.5-2.5 6-6 6s-4.5-1.5-6-4l-2-3.5a1.5 1.5 0 0 1 2.5-1.5L8 14',
  house: 'M4 11l8-7 8 7v9h-5v-6H9v6H4z',
  image: 'M4 5h16v14H4zM4 16.5l5-5 4 4 2.5-2.5 4.5 4.5M15 9.5v.01',
  info: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v5M12 8v.01',
  key: 'M8.5 20a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9zM11.7 12.3 20 4M16.5 7.5l2.5 2.5',
  keyboard: 'M3 6h18v12H3zM7 10v.01M11 10v.01M15 10v.01M18 10v.01M7 14h10',
  lightbulb:
    'M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z',
  'list-checks': 'M3 7l1.5 1.5L7 6M3 17l1.5 1.5L7 16M11 7h10M11 12h10M11 17h10',
  'magnifying-glass-plus':
    'M10.5 3a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15zM16 16l5 5M10.5 7.5v6M7.5 10.5h6',
  'map-pin':
    'M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21zM12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
  lock: 'M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
  merge: 'M6 3v4c0 4 6 5 6 9v5M18 3v4c0 4-6 5-6 9',
  moon: 'M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z',
  paw: 'M7 10a1.8 1.8 0 1 0 0-3.6A1.8 1.8 0 0 0 7 10zM17 10a1.8 1.8 0 1 0 0-3.6A1.8 1.8 0 0 0 17 10zM12 8.5a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6zM12 12c-3 0-6 3-6 5.5 0 1.5 1.5 2 3 1.5s2-.7 3-.7 1.5.7 3 .7 3-.5 3-1.5c0-2.5-3-5.5-6-5.5z',
  pencil: 'M4 20l1-4L16.5 4.5a2 2 0 0 1 3 3L8 19zM14 7l3 3',
  'player-pause': 'M8 5v14M16 5v14',
  'player-play': 'M7 4.5v15l12-7.5z',
  plus: 'M12 5v14M5 12h14',
  prohibit: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM5.6 5.6l12.8 12.8',
  question:
    'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17v.01',
  scissors:
    'M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8.5 7.5L20 18M8.5 16.5L20 6',
  'seal-check':
    'M19.9 15.3A3.7 3.7 0 0 1 15.3 19.9A3.7 3.7 0 0 1 8.7 19.9A3.7 3.7 0 0 1 4.1 15.3A3.7 3.7 0 0 1 4.1 8.7A3.7 3.7 0 0 1 8.7 4.1A3.7 3.7 0 0 1 15.3 4.1A3.7 3.7 0 0 1 19.9 8.7A3.7 3.7 0 0 1 19.9 15.3zM8.5 12.3l2.5 2.5 4.5-5',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16 16l5 5',
  'selection-plus': 'M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M12 9v6M9 12h6',
  shuffle:
    'M3 7h3.5c5 0 5 10 10 10H21M18 14l3 3-3 3M3 17h3.5c1.8 0 3-.9 4-2.2M13.5 9.2C14.5 7.9 15.7 7 17.5 7H21M18 4l3 3-3 3',
  'sort-ascending': 'M4.5 6h12.5M4.5 12h6.5M4.5 18h5M17.25 10.5v9M13.5 15.75l3.75 3.75 3.75-3.75',
  'shield-check': 'M4 5l8-2 8 2v6c0 5-3.4 8.4-8 10-4.6-1.6-8-5-8-10zM8.5 12l2.5 2.5 4.5-5',
  sliders: 'M4 7h10M18 7h2M4 17h4M12 17h8M16 4.5v5M10 14.5v5',
  sparkle:
    'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z',
  spinner: 'M20 12a8 8 0 1 1-2.5-5.8M18 3.5v3.7h-3.7',
  square: 'M5 5h14v14H5z',
  stack: 'M12 3l9 5-9 5-9-5zM3 13l9 5 9-5',
  star: 'M12 3l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 16.8 6.6 19.7l1.1-6.1L3.2 9.4l6.1-.8z',
  sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
  tag: 'M3 11V4h7l10 10-7 7zM7.5 7.5v.01',
  trash: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3',
  upload: 'M12 16V4M7 9l5-5 5 5M4 16v4h16v-4',
  'user-plus':
    'M10 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 20c1.6-3.4 4.4-5 8-5s6.4 1.6 8 5M19 8v6M16 11h6',
  'user-switch':
    'M12 13a2.8 2.8 0 1 0 0-5.6 2.8 2.8 0 0 0 0 5.6zM7.5 17c1-1.7 2.6-2.6 4.5-2.6s3.5.9 4.5 2.6M3.5 10.5A8.8 8.8 0 0 1 18.3 5.7L20.5 8M20.5 3.5V8H16M20.5 13.5A8.8 8.8 0 0 1 5.7 18.3L3.5 16M3.5 20.5V16H8',
  users:
    'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6M16 4.4a3.5 3.5 0 0 1 0 6.2M18 14.2c2 .8 3.5 2.7 3.5 5.8',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 20c1.6-3.4 4.4-5 8-5s6.4 1.6 8 5',
  warning: 'M12 4L3 20h18zM12 10v4.5M12 17v.01',
  'warning-circle': 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7.5v5.5M12 16v.01',
  'wifi-slash':
    'M3 3l18 18M8.5 16.5a5 5 0 0 1 7 0M5 13a10 10 0 0 1 5-2.6M19 13a10 10 0 0 0-2.4-1.6M2 9a15 15 0 0 1 4.3-2.7M22 9a15 15 0 0 0-10.5-4.4M12 20v.01',
  'x-circle': 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9 9l6 6M15 9l-6 6',
} as const;

/** The name of one glyph of the set. */
export type GlyphName = keyof typeof GLYPH_PATHS;

/** Every glyph name, in alphabetical order, for the stories that show the whole set. */
export const GLYPH_NAMES = Object.keys(GLYPH_PATHS).toSorted() as readonly GlyphName[];

/** What a glyph needs: the name of its shape. */
export interface GlyphProps {
  /** The glyph to draw. */
  readonly name: GlyphName;
}

/**
 * Draws one glyph at the size of the box that holds it, in the colour of the text around it.
 *
 * The glyph is decorative: the label of the control or notice that holds it names the meaning,
 * so the glyph stays out of the accessibility tree and colour never carries a meaning alone
 * (D-1106).
 *
 * @param props - The glyph's name.
 * @returns An SVG element that fills its container.
 */
export function Glyph({ name }: GlyphProps): ReactNode {
  return (
    <svg
      viewBox="0 0 24 24"
      width="100%"
      height="100%"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      focusable="false"
      aria-hidden="true"
    >
      <path d={GLYPH_PATHS[name]} />
    </svg>
  );
}
