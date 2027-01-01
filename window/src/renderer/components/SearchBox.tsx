/**
 * The search of the top bar, which follows the Figma component «Navegación/Buscar».
 *
 * The box is a button that opens PACHA's search; the screen that owns the search draws it. The
 * narrow layout keeps only the magnifying glass, as the narrow frames draw it. Both forms
 * announce the shortcut Ctrl K, which the top bar handles.
 */

import type { ReactNode } from 'react';

import { COMPONENT_TEXTS } from './component-texts.ts';
import { Glyph } from './icons.tsx';
import './search-box.css';

/** The accessible name of the search, which its box also shows. */
export const SEARCH_LABEL = COMPONENT_TEXTS.search;

/** What the search does and how it shows. */
export interface SearchBoxProps {
  /** Opens the search. */
  readonly onOpen: () => void;
  /** The box with its text, or the icon alone of the narrow layout. */
  readonly compact?: boolean;
}

/**
 * Draws the search's button.
 *
 * @param props - What the search does and how it shows.
 * @returns The button.
 */
export function SearchBox({ onOpen, compact = false }: SearchBoxProps): ReactNode {
  if (compact) {
    return (
      <button
        type="button"
        className="search-box search-box--compact"
        aria-label={SEARCH_LABEL}
        aria-keyshortcuts="Control+K"
        onClick={onOpen}
      >
        <span className="search-box__icon">
          <Glyph name="search" />
        </span>
      </button>
    );
  }
  return (
    <button type="button" className="search-box" aria-keyshortcuts="Control+K" onClick={onOpen}>
      <span className="search-box__icon">
        <Glyph name="search" />
      </span>
      <span className="search-box__label">{SEARCH_LABEL}</span>
      {/* aria-keyshortcuts already names the shortcut, so a screen reader hears it once. */}
      <kbd className="search-box__key" aria-hidden="true">
        Ctrl K
      </kbd>
    </button>
  );
}
