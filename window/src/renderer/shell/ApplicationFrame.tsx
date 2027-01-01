/**
 * The application's frame: the shell, the top bar and the screen that the address names.
 *
 * The frame reads the screen on view from the page's address, draws the sidebar from the route
 * table and hands every screen the client of the local API. A screen may hand the top bar its
 * deeper crumbs, a detail line, a status and its own controls through `useScreenBar`. The frame
 * itself calls no operation; the application gives it what takes the screen's place while the
 * window cannot act, and the warnings that stand above the screen. The person's card opens
 * «Tu registro».
 */

import {
  type ComponentType,
  type ReactNode,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';

import { LocalApiProvider } from '../api/LocalApiContext.tsx';
import type { LocalApi } from '../api/local-api.ts';
import type { Role } from '../api/sign-in.tsx';
import {
  PersonCard,
  type PersonCardButtonProps,
  type PersonCardProps,
  PersonRailButton,
} from '../components/PersonCard.tsx';
import { TEXTS as PEOPLE_TEXTS } from '../screens/people/texts.ts';
import { AppShell, type SidebarFooter } from './AppShell.tsx';
import { LaterPartsContext } from './later-parts.ts';
import { OWN_RECORD_SCREEN, type RouteTable, trailOf } from './routes.tsx';
import { type ScreenBar, ScreenBarHost } from './screen-bar.tsx';
import { useScreenAddress } from './screen-route.ts';
import { navigationOfRoles } from './sidebar-roles.ts';
import { TopBar } from './TopBar.tsx';
import { useWindowLayout } from './use-window-layout.ts';

/** The window's name, which the title of each screen ends with. */
export const APPLICATION_NAME = 'PACHA';

/** What the frame holds. */
export interface ApplicationFrameProps {
  /** The screens that exist. */
  readonly routes: RouteTable;
  /** The client of the local API, or a fake of it. */
  readonly api: LocalApi;
  /**
   * The person who uses PACHA, whose card ends the sidebar and opens her own record, once the
   * window knows her.
   */
  readonly person?: PersonCardProps | undefined;
  /**
   * The roles of the person who uses PACHA, which choose the groups of the sidebar; an empty
   * list shows «Inicio» alone (UC-44 E2). Without the property the sidebar shows every group, as
   * the stories of one screen draw it.
   */
  readonly roles?: readonly Role[] | undefined;
  /** Opens PACHA's search, once the task of the search gives it. */
  readonly onSearch?: (() => void) | undefined;
  /** The controls at the end of the top bar, such as the state of synchronisation. */
  readonly tools?: ReactNode;
  /**
   * What takes the screen's place while the window cannot act yet, such as the wait for the
   * person; the sidebar and the top bar stay.
   */
  readonly holding?: ReactNode;
  /** The warnings that stand above the screen, such as an unlocked disk. */
  readonly notice?: ReactNode;
}

// A person opens «Tu registro» from her name, whatever her roles (UC-36 V6 and V8), so the card
// needs no group of the sidebar.
function footerOf(
  Card: ComponentType<PersonCardButtonProps>,
  person: PersonCardProps | undefined,
): SidebarFooter | undefined {
  if (person === undefined) {
    return undefined;
  }
  return (onNavigate) => (
    <Card
      {...person}
      pageName={PEOPLE_TEXTS.ownTitle}
      onOpen={() => {
        onNavigate(OWN_RECORD_SCREEN);
      }}
    />
  );
}

/**
 * Draws the frame around the screen that the address names.
 *
 * An address that names no screen opens the first screen of the sidebar, so a person never
 * meets an empty window while a screen exists.
 *
 * @param props - What the frame holds.
 * @returns The skip link, the sidebar, the top bar and the screen.
 */
export function ApplicationFrame({
  routes,
  api,
  person,
  roles,
  onSearch,
  tools,
  holding,
  notice,
}: ApplicationFrameProps): ReactNode {
  const layout = useWindowLayout();
  const [addressed, openScreen] = useScreenAddress();
  // A screen of a later part has no row here, so its address opens the start screen.
  const later = useContext(LaterPartsContext);
  const shown = useMemo(() => routes.without(later), [routes, later]);
  const route = shown.find(addressed) ?? shown.first;

  // The window's title names the screen, so the system's window list and a screen reader tell
  // the person where PACHA stands (WCAG 2.2 criterion 2.4.2, D-1106).
  const title = route === undefined ? APPLICATION_NAME : `${route.label} · ${APPLICATION_NAME}`;
  useEffect(() => {
    document.title = title;
  }, [title]);

  const [bar, setBar] = useState<ScreenBar | undefined>(undefined);
  const Screen = route?.Screen;
  // The screen's element stays the same while the route stays, so a bar that the screen hands
  // up redraws the top bar without drawing the screen again, which would hand a new bar.
  const content = useMemo(() => (Screen === undefined ? null : <Screen />), [Screen]);
  return (
    <LocalApiProvider api={api}>
      <AppShell
        layout={layout}
        groups={roles === undefined ? shown.navigation : navigationOfRoles(shown.navigation, roles)}
        activeId={route?.shownUnder ?? route?.id}
        onNavigate={openScreen}
        topBar={
          route === undefined ? undefined : (
            <TopBar
              layout={layout}
              trail={[...trailOf(route), ...(bar?.crumbs ?? [])]}
              detail={bar?.detail}
              status={bar?.status}
              onSearch={onSearch}
              tools={tools}
              screenTools={bar?.tools}
            />
          )
        }
        sidebarFooter={footerOf(PersonCard, person)}
        railFooter={footerOf(PersonRailButton, person)}
      >
        <ScreenBarHost onBar={setBar}>
          {notice}
          {holding ?? content}
        </ScreenBarHost>
      </AppShell>
    </LocalApiProvider>
  );
}
