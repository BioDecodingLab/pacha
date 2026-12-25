/**
 * The two controls that end the top bar on every screen: the pill of the background work,
 * «Navegación/Trabajo en segundo plano» [368:43782], and the bell of the notices,
 * «Navegación/Campana» [368:43793].
 *
 * The pill tells at a glance whether PACHA is working (QA-1) and opens the dialog of UC-50. The
 * bell opens the notices of UC-51 V2. Both sit in the top bar, so the list stays followed on
 * every screen, and the window keeps the computer awake while heavy work runs (S8 of D-1061).
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import { hashOf } from '../../shell/screen-route.ts';
import { screenId } from '../../shell/navigation.ts';
import { BackgroundWorkDialog } from './BackgroundWorkDialog.tsx';
import { WorkGlyph } from './glyphs.tsx';
import { heavyWorkRuns } from '../../../shared/heavy-work.ts';
import { pillOf } from './task-view.ts';
import { NOTICES, WORK } from './texts.ts';
import { ListState, useBackgroundWork } from './use-background-work.ts';
import './background-work.css';

/** The address of the notices screen, which the bell opens. */
export const NOTICES_SCREEN = screenId('avisos');

/** What the controls need besides the core. */
export interface BackgroundWorkToolsProps {
  /**
   * Hears whether heavy work runs, so that the window keeps the computer awake; the application
   * hands the bridge's function, and a test a spy.
   */
  readonly onHeavyWorkChange?: ((runs: boolean) => void) | undefined;
  /** The present, which tells how long a finished task stays listed; tests fix it. */
  readonly now?: Date | undefined;
}

/**
 * Draws the pill, its dialog and the bell.
 *
 * @param props - The listener of heavy work and the present.
 * @returns The controls, or only the bell before a person has entered with her account.
 */
export function BackgroundWorkTools({
  onHeavyWorkChange,
  now,
}: BackgroundWorkToolsProps): ReactNode {
  const work = useBackgroundWork();
  const [open, setOpen] = useState(false);
  const heavy = heavyWorkRuns(work.tasks);

  // The listener hears each change once, and the first answer of the list, so a restart of the
  // window with a run under way keeps the computer awake at once (S8 of D-1061).
  const told = useRef<boolean | undefined>(undefined);
  useEffect(() => {
    if (work.state === ListState.Ready && told.current !== heavy) {
      told.current = heavy;
      onHeavyWorkChange?.(heavy);
    }
  }, [heavy, onHeavyWorkChange, work.state]);

  const summary = pillOf(work.tasks);
  return (
    <>
      {work.state === ListState.NoPerson ? null : (
        <button
          type="button"
          className="work-pill"
          aria-haspopup="dialog"
          onClick={() => {
            setOpen(true);
          }}
        >
          <span
            className={
              summary.working ? 'work-pill__ring work-pill__ring--working' : 'work-pill__ring'
            }
            aria-hidden="true"
          />
          <span className="work-pill__text">{summary.text}</span>
          <span className="visually-hidden">{`. ${WORK.title}`}</span>
        </button>
      )}
      <a className="work-bell" href={hashOf(NOTICES_SCREEN)} aria-label={NOTICES.bell}>
        <span className="work-bell__icon" aria-hidden="true">
          <WorkGlyph name="bell" />
        </span>
      </a>
      <BackgroundWorkDialog open={open} onOpenChange={setOpen} work={work} now={now} />
    </>
  );
}
