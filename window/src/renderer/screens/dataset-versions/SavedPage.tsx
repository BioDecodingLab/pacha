/**
 * The version that PACHA just saved (UC-08 main 5, V5; frame 58:4906): its figures, its details,
 * its categories and its export.
 */

import { type ReactNode, useMemo } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { StatCard } from '../../components/StatCard.tsx';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { failureText, type Reader, useNames } from './calls.ts';
import { ExportAction } from './ExportAction.tsx';
import { counted, EVIDENCE_TEXTS, figure, listed, TEXTS } from './texts.ts';
import { UnreadNames } from './UnreadNames.tsx';
import {
  fieldName,
  type Names,
  partsOf,
  type Row,
  type Saved,
  stationName,
  sumOf,
  valueDetail,
  valueName,
} from './version-view.ts';

/**
 * Builds the details of the saved version.
 *
 * @param saved - The version.
 * @param names - The names of its fields and stations.
 * @returns The rows of the card «Detalles».
 */
export function savedRows(saved: Saved, names: Names): readonly Row[] {
  const parts = partsOf(saved.split, names);
  const excluded = saved.media_excluded;
  const near = excluded.filter((found) => found.reason === 'near-identical copy').length;
  const people = excluded.length - near;
  const localities = new Set(saved.split.station_places.map((place) => place.locality));
  localities.delete('');
  return [
    {
      term: TEXTS.learns,
      lines: [listed(saved.target_fields.map((field) => fieldName(field, names)))],
    },
    {
      term: TEXTS.comesFrom,
      lines: [
        saved.parent_version === null
          ? `ninguna, primera de la línea ${saved.line}; el número es definitivo al llegar a la nube`
          : `la versión anterior de la línea ${saved.line}`,
      ],
    },
    {
      term: TEXTS.splitRow,
      lines: saved.no_test_at_new_place
        ? ['ningún lugar apartado: la versión no tiene prueba en un lugar nuevo']
        : [
            // A saved version keeps no count of its draws, so the row names none.
            `prueba en ${listed(parts.test)}`,
            'el grupo 2 valida · entrenan los grupos 3 a 5',
          ],
    },
    ...(localities.size === 0
      ? []
      : [{ term: TEXTS.localities, lines: [listed([...localities])] }]),
    {
      term: TEXTS.groups,
      lines:
        saved.split.groups.length === 0
          ? ['sin grupos: la versión no tiene reparto justo']
          : saved.split.groups.map(
              (group) =>
                `grupo ${String(group.group)}: ` +
                listed(group.stations.map((station) => stationName(station, saved.split, names))),
            ),
    },
    {
      term: TEXTS.randomOrder,
      lines: [
        saved.split.random_order.length === 0
          ? 'sin sorteo'
          : saved.split.random_order
              .map((station) => stationName(station, saved.split, names))
              .join(', '),
      ],
    },
    {
      term: TEXTS.excluded,
      lines: [
        excluded.length === 0
          ? 'ninguna'
          : [
              people === 0 ? '' : `${counted(people, 'foto', 'fotos')} con personas`,
              near === 0 ? '' : counted(near, 'copia casi igual', 'copias casi iguales'),
            ]
              .filter((part) => part !== '')
              .join(' · '),
      ],
    },
    {
      term: TEXTS.sampling,
      lines: [
        `${String(saved.frames_per_second).replace('.', ',')} ` +
          `${saved.frames_per_second === 1 ? 'cuadro' : 'cuadros'} por segundo de video · ` +
          `hasta ${figure(saved.crops_per_track)} recortes por pista · ajustes de la organización`,
      ],
    },
    {
      term: TEXTS.detector,
      lines: saved.detectors.map((found) => {
        const drew =
          `dibujó ${counted(found.sequences_drawn, 'secuencia', 'secuencias')} con umbral ` +
          String(found.threshold).replace('.', ',');
        const name = names.detectors.get(found.detector);
        return name === undefined ? drew : `${name}: ${drew}`;
      }),
    },
    { term: TEXTS.evidenceRow, lines: [EVIDENCE_TEXTS[saved.evidence_level]] },
  ];
}

function Categories({ saved, names }: { readonly saved: Saved; readonly names: Names }) {
  return (
    <section className="versions-card" aria-label={TEXTS.byCategory}>
      <CardHeader
        title={TEXTS.byCategory}
        icon={<Glyph name="paw" />}
        iconTone={TileTone.Success}
      />
      <table className="versions-counts">
        <thead>
          <tr>
            <th scope="col">{TEXTS.category}</th>
            <th scope="col">{TEXTS.photos}</th>
            <th scope="col">{TEXTS.tracksStat}</th>
            <th scope="col">{TEXTS.cropsStat}</th>
            <th scope="col">{TEXTS.places}</th>
          </tr>
        </thead>
        <tbody>
          {saved.categories.map((found) => (
            <tr key={found.category.value}>
              <th scope="row">
                {valueName(found.category.value, names)}
                <span className="versions-species">
                  {valueDetail(found.category.value, null, names)}
                </span>
              </th>
              <td>{figure(found.frames ?? 0)}</td>
              <td>{figure(found.tracks ?? 0)}</td>
              <td>{figure(found.crops ?? 0)}</td>
              <td>{figure(found.stations ?? 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// The agreement of the target fields, which the card names, and never of a carried field.
function AgreementStat({ saved, names }: { readonly saved: Saved; readonly names: Names }) {
  const measured = saved.agreement
    .filter((found) => saved.target_fields.includes(found.field))
    .map((found) => ({
      name: fieldName(found.field, names).toLocaleLowerCase('es'),
      alpha: found.alpha.toFixed(2).replace('.', ','),
    }))
    .sort((left, right) => left.name.localeCompare(right.name, 'es'));
  const [first, ...others] = measured;
  return (
    <StatCard
      label={first === undefined ? TEXTS.alpha : `${TEXTS.alpha} ${first.name}`}
      icon={<Glyph name="user" />}
      tone={TileTone.Success}
      value={first?.alpha ?? '—'}
      // Only a missing figure warns; the figure of another target field is a neutral fact.
      note={first === undefined ? TEXTS.noTargetAgreement : undefined}
      detail={
        others.length === 0
          ? undefined
          : listed(others.map((other) => `${other.name} ${other.alpha}`))
      }
    />
  );
}

function SavedBody({ reader, saved }: { readonly reader: Reader; readonly saved: Saved }) {
  const api = useLocalApi();
  const names = useNames(
    api,
    reader,
    saved.categories.map((found) => found.category.field),
    true,
  );
  if (names === undefined) {
    return <p className="versions-loading">{TEXTS.loading}</p>;
  }
  return (
    <>
      <UnreadNames names={names} />
      <div className="versions-stats">
        <StatCard
          label={TEXTS.photos}
          icon={<Glyph name="film" />}
          tone={TileTone.Info}
          value={figure(sumOf(saved.categories, 'frames'))}
          detail={counted(saved.categories.length, 'categoría', 'categorías')}
        />
        <StatCard
          label={TEXTS.cropsStat}
          icon={<Glyph name="bounding-box" />}
          tone={TileTone.Warning}
          value={figure(sumOf(saved.categories, 'crops'))}
        />
        <StatCard
          label={TEXTS.tracksStat}
          icon={<Glyph name="paw" />}
          tone={TileTone.Violet}
          value={figure(sumOf(saved.categories, 'tracks'))}
        />
        <AgreementStat saved={saved} names={names} />
      </div>
      <div className="versions-saved">
        <section className="versions-card" aria-label={TEXTS.details}>
          <CardHeader
            title={TEXTS.details}
            icon={<Glyph name="list-checks" />}
            iconTone={TileTone.Info}
          />
          <dl className="versions-rows">
            {savedRows(saved, names).map((row) => (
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
        </section>
        <Categories saved={saved} names={names} />
      </div>
    </>
  );
}

// The page shows the version that the person just saved, so it names her. A version of the line
// that another person saved in between carries no name, since no read gives it to every role.
function headline(saved: Saved, reader: Reader, signature: string | undefined): string {
  const author =
    saved.author === reader.member ? (signature ?? 'quien usa esta computadora') : 'otra persona';
  return `${TEXTS.savedDone} ${author} · hash ${saved.hash.slice(0, 8)}`;
}

/**
 * Draws the version that PACHA just saved, read back by the name of its line.
 *
 * @param props - The person, how to name her, the line and what returns to the list.
 * @returns The page.
 */
export function SavedPage({
  reader,
  line,
  signature,
  onBack,
}: {
  readonly reader: Reader;
  /** Her name and roles, as the version's signature writes them. */
  readonly signature: string | undefined;
  readonly line: string;
  readonly onBack: () => void;
}): ReactNode {
  const api = useLocalApi();
  const saved: Loaded<Saved> = useLoaded(async () => {
    const result = await api.call('/models/get_last_dataset_version', {
      member: reader.member,
      line_name: line,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer }
      : { kind: 'failed', message: failureText(result) };
  }, `${reader.member}/${line}`);
  const title = saved.kind === 'ready' ? `${line}-v${String(saved.value.number)}` : line;
  const bar = useMemo(() => ({ crumbs: [{ label: title }] }), [title]);
  useScreenBar(bar);
  return (
    <>
      <PageHeader
        title={title}
        description={saved.kind === 'ready' ? headline(saved.value, reader, signature) : ''}
        actions={
          <>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-left" />}
              onClick={onBack}
            >
              {TEXTS.toList}
            </Button>
            {saved.kind === 'ready' ? (
              <ExportAction reader={reader} version={saved.value.version} />
            ) : null}
          </>
        }
      />
      {saved.kind === 'loading' ? <p className="versions-loading">{TEXTS.loading}</p> : null}
      {saved.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {saved.message}
        </Banner>
      ) : null}
      {saved.kind === 'ready' ? <SavedBody reader={reader} saved={saved.value} /> : null}
    </>
  );
}
