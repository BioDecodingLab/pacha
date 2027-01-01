/**
 * The forest sidebar of the window, in its full form or as the icon rail.
 *
 * The full sidebar of 248 px follows the Figma component «Navegación/Barra lateral», and the
 * rail of 72 px follows «Navegación/Barra lateral plegada». A rail button shows only its icon, so
 * the entry's label becomes the button's accessible name and its tooltip (D-1106).
 */

import { useId, type ReactNode } from 'react';
import { Tooltip } from 'radix-ui';

import lockupUrl from '../assets/pacha-lockup.png';
import markUrl from '../assets/pacha-mark.png';
import type { NavigationEntry, NavigationGroup, ScreenId } from './navigation.ts';
import { SHELL_TEXTS } from './shell-texts.ts';

/** The two forms of the sidebar. */
export const SidebarForm = {
  /** The full sidebar: the logo, the group labels and each entry's icon and label. */
  Full: 'full',
  /** The icon rail: the mark and one icon button per entry. */
  Rail: 'rail',
} as const;

/** One of the two forms of the sidebar. */
export type SidebarForm = (typeof SidebarForm)[keyof typeof SidebarForm];

/** What the sidebar shows and what it does when the person picks an entry. */
export interface SidebarProps {
  /** The full sidebar or the icon rail. */
  readonly form: SidebarForm;
  /** The groups of entries, in order. */
  readonly groups: readonly NavigationGroup[];
  /** The screen on view, whose entry the sidebar marks, or none while no screen is open. */
  readonly activeId?: ScreenId | undefined;
  /** Opens the screen of the entry that the person picked. */
  readonly onNavigate: (id: ScreenId) => void;
  /** What the sidebar shows at its foot, such as the person's card. */
  readonly footer?: ReactNode;
}

interface EntryProps {
  readonly entry: NavigationEntry;
  readonly active: boolean;
  readonly onNavigate: (id: ScreenId) => void;
}

function FullEntry({ entry, active, onNavigate }: EntryProps): ReactNode {
  return (
    <li>
      <button
        type="button"
        className="sidebar__entry"
        aria-current={active ? 'page' : undefined}
        onClick={() => {
          onNavigate(entry.id);
        }}
      >
        <span className="sidebar__icon" aria-hidden="true">
          {entry.icon}
        </span>
        <span className="sidebar__label">{entry.label}</span>
      </button>
    </li>
  );
}

function RailEntry({ entry, active, onNavigate }: EntryProps): ReactNode {
  return (
    <li>
      <Tooltip.Root>
        <Tooltip.Trigger asChild>
          <button
            type="button"
            className="sidebar__entry sidebar__entry--rail"
            aria-label={entry.label}
            aria-current={active ? 'page' : undefined}
            onClick={() => {
              onNavigate(entry.id);
            }}
          >
            <span className="sidebar__icon" aria-hidden="true">
              {entry.icon}
            </span>
          </button>
        </Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content className="tooltip" side="right" sideOffset={8}>
            {entry.label}
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    </li>
  );
}

interface GroupProps {
  readonly form: SidebarForm;
  readonly group: NavigationGroup;
  readonly activeId: ScreenId | undefined;
  readonly onNavigate: (id: ScreenId) => void;
}

function Group({ form, group, activeId, onNavigate }: GroupProps): ReactNode {
  const labelId = useId();
  const Entry = form === SidebarForm.Full ? FullEntry : RailEntry;
  return (
    <div className="sidebar__group">
      {/* The rail's Figma component shows no group labels, so in the rail the label stays for
          screen readers only. */}
      <p
        id={labelId}
        className={form === SidebarForm.Full ? 'sidebar__group-label' : 'visually-hidden'}
      >
        {group.label}
      </p>
      <ul className="sidebar__entries" aria-labelledby={labelId}>
        {group.entries.map((entry) => (
          <Entry
            key={entry.id}
            entry={entry}
            active={entry.id === activeId}
            onNavigate={onNavigate}
          />
        ))}
      </ul>
    </div>
  );
}

/**
 * Draws the sidebar with its logo and one button per entry.
 *
 * @param props - What the sidebar shows and does.
 * @returns The navigation landmark of the window.
 */
export function Sidebar({ form, groups, activeId, onNavigate, footer }: SidebarProps): ReactNode {
  const full = form === SidebarForm.Full;
  return (
    <nav aria-label={SHELL_TEXTS.mainNavigation} className={`sidebar sidebar--${form}`}>
      {full ? (
        <img className="sidebar__lockup" src={lockupUrl} alt="PACHA" width={168} height={56} />
      ) : (
        <img className="sidebar__mark" src={markUrl} alt="PACHA" width={44} height={44} />
      )}
      <Tooltip.Provider delayDuration={300}>
        {groups.map((group) => (
          <Group
            key={group.label}
            form={form}
            group={group}
            activeId={activeId}
            onNavigate={onNavigate}
          />
        ))}
        {/* Inside the provider, so a button of the rail's foot has its tooltip too. */}
        {footer === undefined ? null : <div className="sidebar__footer">{footer}</div>}
      </Tooltip.Provider>
    </nav>
  );
}
