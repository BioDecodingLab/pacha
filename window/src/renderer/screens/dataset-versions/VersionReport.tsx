/**
 * The report of one dataset version (UC-38 main 2, V2; frame 921:128763).
 */

import type { ReactNode } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { Reader } from './calls.ts';
import { ExportAction } from './ExportAction.tsx';
import { type Names, type Report, reportRows, splitNoteTexts } from './version-view.ts';

/**
 * Draws the report of a version, with what its split and labels lack as warnings.
 *
 * @param props - The person, the report, its names and the survey names.
 * @returns The card of the report.
 */
export function VersionReport({
  reader,
  report,
  names,
  surveys,
}: {
  readonly reader: Reader;
  readonly report: Report;
  readonly names: Names;
  readonly surveys: ReadonlyMap<string, string>;
}): ReactNode {
  return (
    <section className="versions-card" aria-label={`Informe de ${report.name}`}>
      <h2>{report.name}</h2>
      <dl className="versions-rows">
        {reportRows(report, names, surveys).map((row) => (
          <div key={row.term}>
            <dt>{row.term}</dt>
            <dd>
              {row.lines.map((line) => (
                <p key={line}>{line}</p>
              ))}
            </dd>
          </div>
        ))}
      </dl>
      {splitNoteTexts(report, names).map((note) => (
        <Banner key={note} tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          {note}
        </Banner>
      ))}
      <ExportAction reader={reader} version={report.version} />
    </section>
  );
}
