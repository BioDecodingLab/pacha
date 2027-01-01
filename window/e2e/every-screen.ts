/**
 * Opens every screen of the sidebar and presses its controls once, so that a part that a
 * later version brings and that the window forgot to hide fails a test (D-1114).
 *
 * The main journey runs it on the window of each person once its own steps ended, so that no
 * press disturbs a step.
 */

import type { Locator, Page } from '@playwright/test';

import { type FailedAnswer, unknownFailures } from './running-core.ts';

/** What the helper asks about the window that it presses. */
export interface WindowWatch {
  /** The answers of 500 or more that the window got, oldest first. */
  failures(): Promise<readonly FailedAnswer[]>;
  /** Resolves once no call of the window waits for its answer and the page drew the answers. */
  settled(): Promise<void>;
}

/** A control, or a screen on opening, that led to a part that the window should hide. */
export interface Finding {
  /** The sidebar entry under which the control stands. */
  readonly screen: string;
  /** The control's text or label, or the sidebar entry of a screen that failed on opening. */
  readonly control: string;
  /** What the press or the opening showed. */
  readonly problem: string;
}

/** The controls that the helper leaves alone, each with the reason. */
export const SKIPPED: readonly { readonly name: string; readonly reason: string }[] = [
  {
    name: 'Imprimir el código',
    reason: 'It opens the print dialog of the system, which waits for a person to answer it.',
  },
];

// The text that a screen shows for a call that the core answered as not built.
const NOT_BUILT = 'todavía no está construida';
const SIDEBAR = 'Navegación principal';
const PRESSABLE = 'button, a[href], [role="button"], [role="tab"], [role="link"]';
// More presses than any screen has controls, so a control that renames itself on each press
// cannot keep the helper at one screen.
const PRESSES_PER_SCREEN = 80;
// The statuses of a part that the window forgot to hide. A 503 says that a store or a service
// is out of reach, which the screen tells the person.
const NOT_BUILT_STATUSES: ReadonlySet<number> = new Set([500, 501]);

// A control of the page: its place among the pressable elements and its text.
interface Control {
  readonly index: number;
  readonly name: string;
  /**
   * What tells the control from the others across visits: the tab whose panel holds it, its
   * name and its place among the controls of that name. A tab takes its place among the tabs in
   * place of its name, which may carry a count that changes.
   */
  readonly place: string;
  /** Whether a press of it shows a panel, whose controls the helper presses too. */
  readonly isTab: boolean;
  /** Whether it stands in the screen, as against the top bar, which every screen shows. */
  readonly inScreen: boolean;
}

async function controlsOf(page: Page): Promise<readonly Control[]> {
  return page.locator(PRESSABLE).evaluateAll((elements, sidebar) => {
    const tabs = [...document.querySelectorAll('[role="tab"]')];
    const alike = new Map<string, number>();
    return elements.flatMap((element, index) => {
      const disabled =
        element.matches(':disabled') || element.getAttribute('aria-disabled') === 'true';
      if (
        disabled ||
        !element.checkVisibility() ||
        element.closest(`[aria-label="${sidebar}"]`) !== null
      ) {
        return [];
      }
      // A switch holds no text, so its label names it.
      const label = element instanceof HTMLButtonElement ? element.labels[0]?.textContent : '';
      const name = (element.getAttribute('aria-label') ?? element.textContent).trim();
      const panel = element.closest('[role="tabpanel"]')?.getAttribute('aria-labelledby');
      const tabOfPanel = tabs.findIndex((tab) => tab.id === panel);
      const isTab = element.getAttribute('role') === 'tab';
      const called = name === '' ? (label ?? '').trim() : name;
      const kind = `${String(tabOfPanel)}|${isTab ? 'tab' : `named ${called}`}`;
      const nth = alike.get(kind) ?? 0;
      alike.set(kind, nth + 1);
      const inScreen = element.closest('main') !== null;
      return [{ index, name: called, place: `${kind}|${String(nth)}`, isTab, inScreen }];
    });
  }, SIDEBAR);
}

// The entries of the sidebar, by their names. The helper presses each by its place, since its
// text holds hidden initials that the accessible name leaves out.
async function entriesOf(page: Page): Promise<readonly string[]> {
  return page
    .getByRole('navigation', { name: SIDEBAR })
    .getByRole('button')
    .evaluateAll((buttons) =>
      buttons.map((button) => (button.getAttribute('aria-label') ?? button.textContent).trim()),
    );
}

const entry = (page: Page, place: number): Locator =>
  page.getByRole('navigation', { name: SIDEBAR }).getByRole('button').nth(place);

// Leaves the screen and comes back, so that each press starts from the screen as it opens. A
// dialog that Escape leaves open covers the sidebar, so the page then starts again. Each screen
// that opens answers for what it showed.
async function openAfresh(
  page: Page,
  watch: WindowWatch,
  screens: {
    readonly place: number;
    readonly other: number;
    readonly names: readonly string[];
  },
  arrive: (screen: string) => Promise<void>,
): Promise<void> {
  await page.keyboard.press('Escape');
  await watch.settled();
  if ((await page.getByRole('dialog').count()) > 0) {
    await page.reload();
    await watch.settled();
    await arrive(screens.names[screens.place] ?? '');
  }
  for (const opened of [screens.other, screens.place]) {
    await entry(page, opened).press('Enter');
    await watch.settled();
    await arrive(screens.names[opened] ?? '');
  }
}

/**
 * Presses once the controls of every screen of the sidebar, and those of each tab's panel.
 *
 * The helper leaves out the controls of dialogs and menus, and those of a page that a button or
 * a link opens inside a screen. It stops a screen after 80 presses.
 *
 * @param page - The page of the window, on any screen.
 * @param watch - What the window answered, and when it is at rest.
 * @returns The controls after which the window met a failing answer of an unknown part or
 *   said that a part is not built, and the screens that did so on opening; empty when the
 *   window hides every later part.
 */
export async function pressEveryScreen(
  page: Page,
  watch: WindowWatch,
): Promise<readonly Finding[]> {
  // A press may open the system's file chooser, which would wait for a person.
  page.on('filechooser', () => undefined);
  // Keyed by what they say, since a screen opens many times and may fail each time.
  const findings = new Map<string, Finding>();
  const report = (finding: Finding): void => {
    findings.set(`${finding.screen}|${finding.control}|${finding.problem}`, finding);
  };
  const pressed = new Set<string>();
  // The caller checks the answers that came before, so no control is blamed for them.
  let read = (await watch.failures()).length;
  let shownNotBuilt = false;
  const look = async (screen: string, control: string): Promise<void> => {
    const failed = await watch.failures();
    const fresh = failed.slice(read);
    read = failed.length;
    for (const { path, status } of unknownFailures(fresh)) {
      if (NOT_BUILT_STATUSES.has(status)) {
        report({ screen, control, problem: `${String(status)} ${path}` });
      }
    }
    const says = (await page.getByText(NOT_BUILT).count()) > 0;
    // The text stays on the screen after the press that brought it, so only its arrival counts.
    if (says && !shownNotBuilt) {
      report({ screen, control, problem: NOT_BUILT });
    }
    shownNotBuilt = says;
  };
  // A screen that opens answers for its own text, even when the screen before it showed it too.
  const arrive = async (screen: string): Promise<void> => {
    shownNotBuilt = false;
    await look(screen, screen);
  };
  // Presses a control and gives what it brought to the screen. Enter presses buttons, links,
  // tabs and menu triggers alike, and needs no free spot for a pointer.
  const press = async (screen: string, control: Control): Promise<void> => {
    await page.locator(PRESSABLE).nth(control.index).press('Enter');
    await watch.settled();
    await look(screen, control.name);
  };

  const names = await entriesOf(page);
  for (const [place, screen] of names.entries()) {
    const other = (place + 1) % names.length;
    const keyOf = (control: Control): string =>
      `${control.inScreen ? screen : ''}|${control.place}`;
    // Each path lists the tabs to press, from the screen as it opens, before its controls show.
    // A press of a tab adds the path to its panel while the loop reads the list.
    const paths: (readonly string[])[] = [[]];
    let presses = 0;
    for (const path of paths) {
      while (presses < PRESSES_PER_SCREEN) {
        await openAfresh(page, watch, { place, other, names }, arrive);
        for (const tab of path) {
          const shown = (await controlsOf(page)).find((control) => keyOf(control) === tab);
          if (shown !== undefined) {
            await press(screen, shown);
          }
        }
        const next = (await controlsOf(page)).find(
          (control) =>
            !pressed.has(keyOf(control)) && !SKIPPED.some(({ name }) => name === control.name),
        );
        if (next === undefined) {
          break;
        }
        pressed.add(keyOf(next));
        presses += 1;
        await press(screen, next);
        if (next.isTab) {
          paths.push([...path, keyOf(next)]);
        }
      }
    }
  }
  return [...findings.values()];
}
