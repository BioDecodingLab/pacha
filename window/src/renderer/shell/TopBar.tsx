/**
 * The content of the top bar, which follows the Figma component «Navegación/Barra superior».
 *
 * From 1024 px the bar shows the breadcrumbs and the screen's status after them, such as a
 * batch's progress, then the search and the screen's tools at its end. Below 1024 px it shows
 * the screen's name and an optional detail after the menu button, as the narrow frames draw
 * them, and the search keeps only its magnifying glass (D-403). A screen that hands up its own
 * controls has no search box, and Ctrl K still opens the search there.
 */

import { type ReactNode, useEffect, useEffectEvent } from 'react';

import { Breadcrumbs, type Crumb } from '../components/Breadcrumbs.tsx';
import { SearchBox } from '../components/SearchBox.tsx';
import { WindowLayout } from './layout.ts';

/** What the top bar shows. */
export interface TopBarProps {
  /** The layout of the window's width. */
  readonly layout: WindowLayout;
  /** The breadcrumbs, from the widest level to the screen on view; at least one. */
  readonly trail: readonly Crumb[];
  /** A short line under the screen's name in the narrow layout, such as «7 lotes». */
  readonly detail?: string | undefined;
  /** What follows the breadcrumbs from 1024 px, such as a batch's progress (frame 395:689). */
  readonly status?: ReactNode;
  /** Opens PACHA's search; without it the bar shows no search box and Ctrl K does nothing. */
  readonly onSearch?: (() => void) | undefined;
  /** The window's own controls at the bar's end, such as the state of synchronisation. */
  readonly tools?: ReactNode;
  /** The controls of the screen on view, after the window's, such as the keys of the screen. */
  readonly screenTools?: ReactNode;
}

// Ctrl K opens the search on every system, and Command K also opens it on macOS, whose
// shortcuts use the Command key.
function isSearchShortcut(event: KeyboardEvent): boolean {
  return (event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k';
}

/**
 * Listens to Ctrl K while the search exists.
 *
 * @param onSearch - Opens the search, or none while the bar has no search.
 */
function useSearchShortcut(onSearch: (() => void) | undefined): void {
  const open = useEffectEvent(() => {
    onSearch?.();
  });
  const hasSearch = onSearch !== undefined;
  useEffect(() => {
    if (!hasSearch) {
      return undefined;
    }
    const onKeyDown = (event: KeyboardEvent): void => {
      if (isSearchShortcut(event)) {
        // On macOS, Ctrl K in a text field deletes the text from the cursor to the end of the
        // line. Cancelling the default action keeps Ctrl K from erasing what was typed.
        event.preventDefault();
        open();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [hasSearch]);
}

/**
 * Draws the top bar's content for the layout of the window.
 *
 * @param props - What the top bar shows.
 * @returns The breadcrumbs or the screen's name, the search box, the tools and the screen's tools.
 */
export function TopBar({
  layout,
  trail,
  detail,
  status,
  onSearch,
  tools,
  screenTools,
}: TopBarProps): ReactNode {
  useSearchShortcut(onSearch);
  const narrow = layout === WindowLayout.Narrow;
  return (
    <>
      {narrow ? (
        <p className="top-bar__title">
          <span className="top-bar__name">{trail.at(-1)?.label}</span>
          {detail === undefined ? null : <span className="top-bar__detail">{detail}</span>}
        </p>
      ) : status === undefined ? (
        <Breadcrumbs crumbs={trail} />
      ) : (
        <div className="top-bar__trail">
          <Breadcrumbs crumbs={trail} />
          <div className="top-bar__status">{status}</div>
        </div>
      )}
      {/* Frames 46:841 and 50:1784 draw no search box on a screen with controls of its own, and
          the box would cover the crumbs and the count there (D-1117). */}
      {onSearch === undefined || screenTools !== undefined ? null : (
        <SearchBox onOpen={onSearch} compact={narrow} />
      )}
      {tools}
      {screenTools}
    </>
  );
}
