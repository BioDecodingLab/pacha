/**
 * The way a screen hands the top bar what the route alone cannot say: the levels below the
 * screen, a detail line, a short status after the crumbs and the controls that belong to it.
 *
 * Frame 395:689, variant «Tipo=Anotación», draws «Anotar › Lote … › Secuencia 14 de 120» with
 * the batch's paws and «106 por responder» after the crumbs, and the narrow frame 157:15150 a
 * detail line under the screen's name. Only the screen knows its batch and its sequence, so the
 * screen hands them up, and the frame keeps drawing the bar (D-1117).
 */

import { createContext, type ReactNode, useContext, useLayoutEffect } from 'react';

import type { Crumb } from '../components/Breadcrumbs.tsx';

/** What a screen adds to the top bar. */
export interface ScreenBar {
  /** The levels below the screen's own crumb, from the widest to the one on view. */
  readonly crumbs: readonly Crumb[];
  /** The line under the screen's name below 1024 px, such as «106 por responder». */
  readonly detail?: string | undefined;
  /** What follows the crumbs from 1024 px, such as a batch's progress. */
  readonly status?: ReactNode;
  /** The screen's own controls at the bar's end, after those of the frame, such as «Atajos». */
  readonly tools?: ReactNode;
}

type HandBar = (bar: ScreenBar | undefined) => void;

// Outside a frame, such as in a screen's own component test, nothing draws a bar, so a handed
// bar goes nowhere.
const ScreenBarContext = createContext<HandBar>(() => undefined);

/**
 * Gives the screens inside it the way to hand their bar to the frame.
 *
 * @param props - The frame's setter of the bar on view, and the screen.
 * @returns The screen.
 */
export function ScreenBarHost({
  onBar,
  children,
}: {
  readonly onBar: HandBar;
  readonly children: ReactNode;
}): ReactNode {
  return <ScreenBarContext value={onBar}>{children}</ScreenBarContext>;
}

/**
 * Hands the top bar the screen's levels, detail, status and controls while the screen shows.
 *
 * The bar leaves the top bar when the screen goes away. Build the bar with `useMemo`, because
 * each new bar makes the frame draw the top bar again.
 *
 * @param bar - What the screen adds, or undefined to add nothing.
 */
export function useScreenBar(bar: ScreenBar | undefined): void {
  const hand = useContext(ScreenBarContext);
  // A layout effect hands the bar before the window paints, so the top bar never shows the
  // route's crumbs alone for one frame. Its cleanup also runs before the next screen hands its
  // own bar, so a screen that leaves never erases the bar of the screen that replaces it.
  useLayoutEffect(() => {
    hand(bar);
    return () => {
      hand(undefined);
    };
  }, [hand, bar]);
}
