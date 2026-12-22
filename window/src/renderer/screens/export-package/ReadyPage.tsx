/**
 * The page «Paquete listo» of frame 58:5621: what the package holds, how PACHA made it and what it
 * left out (UC-11 main step 4).
 *
 * Every figure comes from the preview that she confirmed, which the core computes from the same
 * rows that it wrote, and the names and the lock come from the destination (UC-11 main steps 2
 * and 4). The page says how PACHA made the package: the evidence level, the species rank, the
 * scan and the signed record (CODING_RULES §3, methods and figures).
 */

import { type ReactNode, useMemo } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { StatCard } from '../../components/StatCard.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import type { ExportRequest } from './export-form.ts';
import {
  type ExportedPackage,
  type ExportPreview,
  leftOutLines,
  marksText,
  speciesOf,
} from './result-view.ts';
import { countText, DESIGN_LABELS, LeftOutPlace, READY_TEXTS } from './texts.ts';

import './export-package.css';

/** What the page shows and does. */
export interface ReadyPageProps {
  /** The request that was written. */
  readonly request: ExportRequest;
  /** The preview that she confirmed. */
  readonly preview: ExportPreview;
  /** The packages of this export that the destination holds, or none when the read failed. */
  readonly packages: readonly ExportedPackage[] | undefined;
  /** Called when she asks for another export. */
  readonly onAnother: () => void;
}

// The line under the title: the names of the packages, the version of Camtrap DP that validated
// them and the lock, as frame 58:5621 writes «camtrap-dp-…zip · 2,1 GB · válido según…». The
// core gives no size, so the line leaves it out.
function describe(packages: readonly ExportedPackage[]): string | undefined {
  const [first] = packages;
  if (first === undefined) {
    return undefined;
  }
  const parts = [
    packages.map(({ name }) => name).join(', '),
    READY_TEXTS.validated(first.validated_against),
  ];
  if (packages.some(({ locked }) => locked)) {
    parts.push(READY_TEXTS.locked);
  }
  return parts.join(' · ');
}

function Row({
  label,
  children,
}: {
  readonly label: string;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <>
      <dt className="export__know-label">{label}</dt>
      <dd className="export__know-value">{children}</dd>
    </>
  );
}

/**
 * Draws the page.
 *
 * @param props - The request, the preview, the packages found and the handler of «Exportar otro».
 * @returns The page's header, its figures and the card of what to know.
 */
export function ReadyPage({ request, preview, packages, onAnother }: ReadyPageProps): ReactNode {
  const written = packages ?? [];
  // A read that failed and a folder that holds no new package leave the page without names.
  const unread = written.length === 0;
  const out = leftOutLines(preview, request.media_content, LeftOutPlace.Result);
  const marks = marksText(preview);
  const several = preview.packages.length > 1;
  const description = describe(written);
  const title = READY_TEXTS.title(unread ? preview.packages.length : written.length);
  // Frame 58:5621 draws «Analizar › Exportar › Paquete listo», and only this page knows that
  // the export ended, so it hands the top bar its own level.
  const bar = useMemo((): ScreenBar => ({ crumbs: [{ label: title }] }), [title]);
  useScreenBar(bar);
  return (
    <>
      <PageHeader
        title={title}
        {...(description === undefined ? {} : { description })}
        actions={
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="upload" />}
            onClick={onAnother}
          >
            {READY_TEXTS.another}
          </Button>
        }
      />
      {unread ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="status">
          {READY_TEXTS.unread(preview.packages.length)}
        </Banner>
      ) : null}
      {preview.packages.map((entry) => (
        <section
          key={entry.design}
          className="export__figures"
          aria-label={several ? DESIGN_LABELS[entry.design] : READY_TEXTS.figuresLabel}
        >
          {several ? (
            <h2 className="export__figures-title">{DESIGN_LABELS[entry.design]}</h2>
          ) : null}
          <div className="export__stats">
            <StatCard
              label={READY_TEXTS.stats.deployments}
              icon={<Glyph name="map-pin" />}
              tone={TileTone.Success}
              value={countText(entry.deployments)}
            />
            <StatCard
              label={
                request.media_content === 'ReferencesOnly'
                  ? READY_TEXTS.stats.mediaReferences
                  : READY_TEXTS.stats.media
              }
              icon={<Glyph name="film" />}
              tone={TileTone.Info}
              value={countText(entry.media)}
            />
            <StatCard
              label={READY_TEXTS.stats.observations}
              icon={<Glyph name="paw" />}
              tone={TileTone.Warning}
              value={countText(entry.observations)}
            />
            <StatCard
              label={READY_TEXTS.stats.individuals}
              icon={<Glyph name="eye" />}
              tone={TileTone.Violet}
              value={countText(entry.individuals)}
            />
          </div>
        </section>
      ))}
      <section className="export__card" aria-label={READY_TEXTS.knowTitle}>
        <CardHeader
          title={READY_TEXTS.knowTitle}
          icon={<Glyph name="info" />}
          iconTone={TileTone.Neutral}
          headingLevel={2}
        />
        <dl className="export__know">
          <Row label={READY_TEXTS.evidence}>
            {READY_TEXTS.evidenceValue(preview.evidence_level)}
          </Row>
          <Row label={READY_TEXTS.species}>
            {READY_TEXTS.speciesValue(preview.evidence_level, speciesOf(preview))}
          </Row>
          {out.length === 0 ? null : (
            <Row label={READY_TEXTS.leftOut}>
              <ul className="export__know-list">
                {out.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </Row>
          )}
          {preview.observation_tags.length === 0 ? null : (
            <Row label={READY_TEXTS.tags}>
              {READY_TEXTS.tagsValue(preview.observation_tags.length)}
            </Row>
          )}
          {marks === undefined ? null : (
            <Row label={READY_TEXTS.lock}>{READY_TEXTS.lockValue(marks)}</Row>
          )}
          <Row label={READY_TEXTS.review}>
            {request.exact_places ? READY_TEXTS.reviewExact : READY_TEXTS.reviewScanned}
          </Row>
          <Row label={READY_TEXTS.record}>{READY_TEXTS.recordValue}</Row>
        </dl>
      </section>
    </>
  );
}
