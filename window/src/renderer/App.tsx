/**
 * The window's application: the shell in the layout of the window's width, around the screen
 * on view.
 *
 * No screen exists yet, so the content stays empty until a screen task adds its entry to the
 * navigation table and its screen to this component.
 */

import { useState, type ReactNode } from 'react';

import { AppShell } from './shell/AppShell.tsx';
import { NAVIGATION, type ScreenId } from './shell/navigation.ts';
import { useWindowLayout } from './shell/use-window-layout.ts';

/**
 * Draws the window's frame and the screen on view.
 *
 * @returns The shell.
 */
export function App(): ReactNode {
  const layout = useWindowLayout();
  const [activeId, setActiveId] = useState<ScreenId | undefined>(undefined);
  return (
    <AppShell layout={layout} groups={NAVIGATION} activeId={activeId} onNavigate={setActiveId} />
  );
}
