/**
 * The frame of every screen: the sidebar, the top bar and the content, in the layout of the
 * window's width (D-402, D-403).
 *
 * The shell builds no screen. A screen renders inside it as its children and adds its entry to
 * the navigation table, so the frame stays the same on every screen.
 */

import { useState, type ReactNode } from 'react';

import { WindowLayout } from './layout.ts';
import { NarrowMenu } from './NarrowMenu.tsx';
import type { NavigationGroup, ScreenId } from './navigation.ts';
import { SHELL_TEXTS } from './shell-texts.ts';
import { Sidebar, SidebarForm } from './Sidebar.tsx';

/** The identifier of the content region, which the skip link targets. */
export const CONTENT_ID = 'contenido';

/**
 * What a sidebar shows at its foot. It takes the navigation of the sidebar's entries, so a
 * control at the foot opens a screen and closes the narrow menu as an entry does.
 */
export type SidebarFooter = (onNavigate: (id: ScreenId) => void) => ReactNode;

/** What the shell frames and how it lays it out. */
export interface AppShellProps {
  /** The layout of the window's width. */
  readonly layout: WindowLayout;
  /** The groups of sidebar entries. */
  readonly groups: readonly NavigationGroup[];
  /** The screen on view, or none while no screen is open. */
  readonly activeId?: ScreenId | undefined;
  /** Opens the screen of the entry that the person picked. */
  readonly onNavigate: (id: ScreenId) => void;
  /** The screen's top bar, such as its breadcrumbs and the state of synchronisation. */
  readonly topBar?: ReactNode;
  /** What the full sidebar and the narrow menu show at their foot. */
  readonly sidebarFooter?: SidebarFooter | undefined;
  /** What the icon rail shows at its foot. */
  readonly railFooter?: SidebarFooter | undefined;
  /** The screen. */
  readonly children?: ReactNode;
}

/** What the narrow layout's menu shows. */
interface NarrowNavigationProps {
  readonly groups: readonly NavigationGroup[];
  readonly activeId?: ScreenId | undefined;
  readonly onNavigate: (id: ScreenId) => void;
  readonly footer?: SidebarFooter | undefined;
}

/**
 * Draws the narrow layout's menu button and, once opened, the full sidebar.
 *
 * The menu keeps its open state here, in a part that only the narrow layout mounts. A resize to
 * a wider layout unmounts it and drops that state, so narrowing the window again never reopens
 * a menu that the person did not ask for (D-403).
 *
 * @param props - The sidebar's groups, the open screen, the navigation and the footer.
 * @returns The menu button and its dialog.
 */
function NarrowNavigation({
  groups,
  activeId,
  onNavigate,
  footer,
}: NarrowNavigationProps): ReactNode {
  const [open, setOpen] = useState(false);

  // A pick in the narrow menu opens the screen and closes the menu, so the screen shows at once.
  const navigateAndClose = (id: ScreenId): void => {
    setOpen(false);
    onNavigate(id);
  };

  return (
    <NarrowMenu open={open} onOpenChange={setOpen}>
      <Sidebar
        form={SidebarForm.Full}
        groups={groups}
        activeId={activeId}
        onNavigate={navigateAndClose}
        footer={footer?.(navigateAndClose)}
      />
    </NarrowMenu>
  );
}

/**
 * Draws the frame of the window around a screen.
 *
 * @param props - What the shell frames and how.
 * @returns The skip link, the navigation, the top bar and the content region.
 */
export function AppShell({
  layout,
  groups,
  activeId,
  onNavigate,
  topBar,
  sidebarFooter,
  railFooter,
  children,
}: AppShellProps): ReactNode {
  const narrow = layout === WindowLayout.Narrow;

  return (
    <div className={`shell shell--${layout}`}>
      <a
        className="skip-link"
        href={`#${CONTENT_ID}`}
        onClick={(event) => {
          // The address names the open screen, such as «#/tarjetas», so following the fragment
          // would replace it and open the start screen; the link moves the focus itself.
          event.preventDefault();
          document.getElementById(CONTENT_ID)?.focus();
        }}
      >
        {SHELL_TEXTS.skipToContent}
      </a>
      {narrow ? null : (
        <Sidebar
          form={layout === WindowLayout.Wide ? SidebarForm.Full : SidebarForm.Rail}
          groups={groups}
          activeId={activeId}
          onNavigate={onNavigate}
          footer={(layout === WindowLayout.Wide ? sidebarFooter : railFooter)?.(onNavigate)}
        />
      )}
      <div className="shell__body">
        {narrow || topBar !== undefined ? (
          <header className="shell__top-bar">
            {/* The narrow frames draw the screen's title right after the menu button, with no
                mark between them (D-1117); the logo shows in the menu's sidebar. */}
            {narrow ? (
              <NarrowNavigation
                groups={groups}
                activeId={activeId}
                onNavigate={onNavigate}
                footer={sidebarFooter}
              />
            ) : null}
            {topBar}
          </header>
        ) : null}
        <main id={CONTENT_ID} className="shell__content" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}
