/**
 * The screen «Tarjetas y medios»: a tab each for the import of one card, the import of an archive
 * of many cards, the imports done with the media of each card, and the sweep of blanks (UC-14 V3,
 * V9 and V12, UC-16 V7).
 *
 * The tabs are Radix Tabs, so the arrow keys move between them and a screen reader hears the tab
 * in view (D-1106). The import of one card keeps its own header, so the tabs go into that view.
 * The archive stays mounted while she looks at another tab, so its result is still there when she
 * comes back.
 */

import './card-media.css';

import { Tabs } from 'radix-ui';
import { type ReactNode, useEffect, useRef, useState } from 'react';

import { useCurrentPerson } from '../../api/current-person.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { ImportCardScreen } from '../import-card/ImportCardScreen.tsx';
import { PAGE } from '../import-card/texts.ts';
import { ArchiveImport } from './ArchiveImport.tsx';
import { BlankSweep } from './BlankSweep.tsx';
import { useDeployments } from './calls.ts';
import { CardMedia, type ShownCard } from './CardMedia.tsx';
import { ImportedCards } from './ImportedCards.tsx';
import { TAB_TEXTS } from './texts.ts';

const CardsTab = {
  Card: 'card',
  Archive: 'archive',
  Done: 'done',
  Blanks: 'blanks',
} as const;
type CardsTab = (typeof CardsTab)[keyof typeof CardsTab];

/**
 * Draws the screen.
 *
 * @returns The screen, or the import's own words when nobody has signed in.
 */
export function CardsScreen(): ReactNode {
  const person = useCurrentPerson();
  return person === undefined ? <ImportCardScreen /> : <Cards person={person} />;
}

function Cards({ person }: { readonly person: string }): ReactNode {
  const [tab, setTab] = useState<CardsTab>(CardsTab.Card);
  const [open, setOpen] = useState<ShownCard>();
  const [archiveSeen, setArchiveSeen] = useState(false);
  const chosen = useRef(false);
  const screen = useRef<HTMLDivElement>(null);

  // A new panel, and the list that replaces a card's view, draw the tabs again, so the tab in view
  // takes the focus (WCAG 2.4.3, D-1106). Radix draws the panel one commit after the change, so
  // the focus waits until React has finished.
  useEffect(() => {
    if (chosen.current) {
      chosen.current = false;
      queueMicrotask(() => {
        screen.current
          ?.querySelector<HTMLElement>(
            '[role="tabpanel"]:not([hidden]) [role="tab"][data-state="active"]',
          )
          ?.focus();
      });
    }
  }, [tab, open]);

  function showCard(card: ShownCard | undefined): void {
    chosen.current = card === undefined;
    setOpen(card);
  }

  function choose(next: string): void {
    chosen.current = true;
    setTab(next as CardsTab);
    setOpen(undefined);
    if (next === CardsTab.Archive) {
      setArchiveSeen(true);
    }
  }

  // A waiting card of an archive opens in the list of imports, where its media move (D-684).
  function openWaiting(card: ShownCard): void {
    setTab(CardsTab.Done);
    setOpen(card);
  }

  const list = (
    <Tabs.List className="cards-tabs" aria-label={TAB_TEXTS.group}>
      {Object.values(CardsTab).map((each) => (
        <Tabs.Trigger key={each} className="cards-tabs__tab" value={each}>
          {TAB_TEXTS[each]}
        </Tabs.Trigger>
      ))}
    </Tabs.List>
  );
  const frame = (children: ReactNode): ReactNode => (
    <div className="import-screen">
      <PageHeader title={PAGE.title} description={PAGE.description} />
      {list}
      {children}
    </div>
  );
  return (
    <Tabs.Root value={tab} onValueChange={choose} ref={screen}>
      <Tabs.Content value={CardsTab.Card} tabIndex={-1}>
        <ImportCardScreen tabs={list} />
      </Tabs.Content>
      {archiveSeen ? (
        // Radix never hides a panel that it force-mounts, so the screen hides it itself.
        <Tabs.Content
          value={CardsTab.Archive}
          tabIndex={-1}
          forceMount
          hidden={tab !== CardsTab.Archive}
        >
          {frame(
            <ArchiveImport
              person={person}
              shown={tab === CardsTab.Archive}
              onOpenCard={openWaiting}
            />,
          )}
        </Tabs.Content>
      ) : null}
      <Tabs.Content value={CardsTab.Done} tabIndex={-1}>
        <Done person={person} open={open} onOpen={showCard} frame={frame} />
      </Tabs.Content>
      <Tabs.Content value={CardsTab.Blanks} tabIndex={-1}>
        {frame(<BlankSweep person={person} />)}
      </Tabs.Content>
    </Tabs.Root>
  );
}

interface DoneProps {
  readonly person: string;
  readonly open: ShownCard | undefined;
  readonly onOpen: (card: ShownCard | undefined) => void;
  readonly frame: (children: ReactNode) => ReactNode;
}

// The list of imports and, over it, the media of the card that she opened (frame 137:13475, which
// draws no tabs).
function Done({ person, open, onOpen, frame }: DoneProps): ReactNode {
  const deployments = useDeployments(person, open?.card ?? '');
  const named = deployments.kind === 'ready' ? deployments.value : undefined;
  if (open !== undefined && named !== undefined) {
    return (
      <div className="import-screen">
        <CardMedia
          person={person}
          card={open}
          deployments={named}
          onBack={() => {
            onOpen(undefined);
          }}
        />
      </div>
    );
  }
  return frame(
    deployments.kind === 'failed' ? (
      <p role="alert">{deployments.message}</p>
    ) : (
      <ImportedCards person={person} deployments={named ?? new Map()} onOpen={onOpen} />
    ),
  );
}
