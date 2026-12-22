/**
 * The band that lists what stopped the export, with each problem in the words of the core (UC-11
 * E3). Frame 58:5368 draws no such state, so the band is the design system's error banner over
 * the form (D-1117).
 */

import type { ReactNode } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type ExportProblem, whereOf } from './problems.ts';
import { PROBLEM_TEXTS } from './texts.ts';

import './export-package.css';

/** What the band shows. */
export interface ProblemsBandProps {
  /** The problems that no field of the form holds. */
  readonly problems: readonly ExportProblem[];
}

/**
 * Draws the problems as an alert with one row for each.
 *
 * The core words each cause in English, as the validator of Camtrap DP does, so the band names
 * the kind in Spanish and gives the core's message, the file and the field after it.
 *
 * @param props - The problems to list.
 * @returns The banner, which the screen can focus, or nothing when no problem is left for the band.
 */
export function ProblemsBand({ problems }: ProblemsBandProps): ReactNode {
  if (problems.length === 0) {
    return null;
  }
  return (
    <div className="export__band" tabIndex={-1}>
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
        <div className="export__problems">
          <p className="export__problems-title">{PROBLEM_TEXTS.title}</p>
          <p>{PROBLEM_TEXTS.description}</p>
          <ul className="export__problems-list">
            {problems.map((problem, index) => (
              <li
                key={`${problem.kind}/${problem.file ?? ''}/${problem.field ?? ''}/${String(index)}`}
              >
                <strong>{PROBLEM_TEXTS.kinds[problem.kind]}.</strong> {problem.message}
                {whereOf(problem) === '' ? '' : ` (${whereOf(problem)})`}
              </li>
            ))}
          </ul>
        </div>
      </Banner>
    </div>
  );
}
