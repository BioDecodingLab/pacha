/**
 * The preview of a version before it exists: its categories, the split that PACHA drew, what the
 * labels are worth and every warning of UC-08 (main 2 to 4, V2, V3, E1 to E5, E7; frames 58:4518
 * and 712:97902).
 *
 * Every confirmed category, merge and drop goes back into the request, and the core draws the split
 * again from the same random orders (D-560, D-906).
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { DataTable } from '../../components/DataTable.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { useScreenBar } from '../../shell/screen-bar.tsx';
import { failureText, type Reader, useNames } from './calls.ts';
import {
  categoryEntries,
  DecisionsDialog,
  LineDialog,
  type MatesOf,
  proposalEntries,
  unplacedEntries,
} from './PreviewDialogs.tsx';
import { SplitCard } from './SplitCard.tsx';
import { counted, day, EVIDENCE_TEXTS, figure, listed, percent, TEXTS } from './texts.ts';
import { UnreadNames } from './UnreadNames.tsx';
import {
  type Category,
  type Draft,
  fieldName,
  hasOwnDecision,
  ownAnswers,
  rankRules,
  type Names,
  placingProblem,
  PlacingProblem,
  type Preview,
  type Proposal,
  proposalText,
  requestOf,
  stationName,
  totalsOf,
  unfairText,
  valueDetail,
  valueName,
  warningsOf,
  withDecisions,
} from './version-view.ts';

/** What the preview needs from the screen. */
export interface PreviewPageProps {
  readonly reader: Reader;
  readonly draft: Draft;
  /** The survey names by identifier, for the header's sentence. */
  readonly surveys: ReadonlyMap<string, string>;
  /** Called with the draft that the actor's decisions changed (V2, E2, E7). */
  readonly onDraftChange: (draft: Draft) => void;
  readonly onAbandon: () => void;
  readonly onSaved: (line: string) => void;
}

// One value for every render, since each new bar draws the top bar again.
const PREVIEW_BAR = { crumbs: [{ label: TEXTS.previewCrumb }] };

const Dialogs = {
  Proposals: 'proposals',
  Placing: 'placing',
  Categories: 'categories',
  Line: 'line',
} as const;
type Dialogs = (typeof Dialogs)[keyof typeof Dialogs];

interface Read {
  readonly preview: Preview;
  readonly proposals: readonly Proposal[];
}

function isThin(found: Category): boolean {
  return found.warnings.includes('FewTrainingCrops');
}

// The held-back stations where a category was recorded, by name (UC-08 main 2, D-819).
function testedAt(found: Category, preview: Preview, names: Names): string {
  return listed(
    found.held_back_stations
      .map((station) => stationName(station, preview.split, names))
      .sort((left, right) => left.localeCompare(right, 'es')),
  );
}

function CategoryTable({
  preview,
  names,
  onAdjust,
}: {
  readonly preview: Preview;
  readonly names: Names;
  readonly onAdjust: () => void;
}): ReactNode {
  return (
    <DataTable<Category>
      title={TEXTS.categories}
      icon={<Glyph name="paw" />}
      description={TEXTS.categoriesNote}
      tools={
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="merge" />} onClick={onAdjust}>
          {TEXTS.adjust}
        </Button>
      }
      rows={preview.categories}
      rowKey={(found) => found.category.value}
      columns={[
        {
          key: 'category',
          header: TEXTS.category,
          width: 180,
          render: (found) => (
            <>
              <span className="data-cell__main">{valueName(found.category.value, names)}</span>
              <span className="data-cell__sub versions-species">
                {valueDetail(found.category.value, found.rank, names)}
              </span>
            </>
          ),
        },
        { key: 'photos', header: TEXTS.photos, width: 60, render: (c) => figure(c.frames) },
        {
          key: 'tracks',
          header: TEXTS.trainTracks,
          width: 100,
          render: (c) =>
            `${figure(c.training_tracks)} · ${figure(c.validation_tracks)} · ` +
            figure(c.test_tracks),
        },
        {
          key: 'crops',
          header: TEXTS.crops,
          width: 76,
          render: (c) => `${figure(c.crops)} · ${figure(c.test_crops)}`,
        },
        {
          key: 'sequences',
          header: TEXTS.sequences,
          width: 90,
          render: (c) => figure(c.sequences),
        },
        {
          key: 'deployments',
          header: TEXTS.deployments,
          width: 92,
          render: (c) => figure(c.deployments),
        },
        {
          key: 'places',
          header: TEXTS.testPlacesOfCategory,
          width: 92,
          render: (found) => (
            <>
              <span className="data-cell__main">{figure(found.stations)}</span>
              {found.held_back_stations.length === 0 ? null : (
                <span className="data-cell__sub">prueba: {testedAt(found, preview, names)}</span>
              )}
            </>
          ),
        },
        {
          key: 'night',
          header: TEXTS.night,
          width: 64,
          render: (found) => (
            <>
              <span className="data-cell__main">{percent(found.night_share)}</span>
              {found.night_media_left_out === 0 ? null : (
                <span className="data-cell__sub">
                  {figure(found.night_media_left_out)} sin hora
                </span>
              )}
            </>
          ),
        },
        {
          key: 'warning',
          header: TEXTS.warning,
          width: 115,
          render: (found) => {
            const warnings = warningsOf(found);
            return warnings.length === 0 ? (
              <span className="versions-tag versions-tag--fine">
                <Glyph name="check" /> {TEXTS.fine}
              </span>
            ) : (
              <span
                className={`versions-tag versions-tag--warn${isThin(found) ? ' versions-tag--thin' : ''}`}
              >
                <Glyph name="warning" /> {listed(warnings)}
              </span>
            );
          },
        },
      ]}
    />
  );
}

function Agreement({
  preview,
  names,
}: {
  readonly preview: Preview;
  readonly names: Names;
}): ReactNode {
  const quality = preview.label_quality;
  const proposals = quality.accepted_proposals.reduce((sum, found) => sum + found.label_count, 0);
  return (
    <section className="versions-card" aria-label={TEXTS.agreement}>
      <CardHeader
        title={TEXTS.agreement}
        subtitle={TEXTS.agreementNote}
        icon={<Glyph name="user" />}
        iconTone={TileTone.Violet}
      />
      {quality.agreement.length === 0 ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          {TEXTS.noAgreement}
        </Banner>
      ) : (
        quality.agreement.map((found) => (
          <p className="versions-alpha" key={found.field}>
            α {fieldName(found.field, names)} {found.alpha.toFixed(2).replace('.', ',')}
          </p>
        ))
      )}
      <p className="versions-note">
        Etiquetas: {percent(quality.final_share)} Final · {percent(quality.expert_share)} de una
        experta · {percent(quality.other_share)} de otras respuestas
        {proposals === 0
          ? '.'
          : ` · ${figure(proposals)} (${percent(quality.unchanged_acceptance_share)}) aceptan ` +
            'sin cambios la propuesta de un modelo.'}
      </p>
    </section>
  );
}

// How many crops each track gives at the organisation's settings, as a range.
function cropsPerTrack(preview: Preview): string {
  const crops = preview.box_figures.crops_per_track;
  if (crops.length === 0) {
    return '';
  }
  const [least, most] = [figure(Math.min(...crops)), figure(Math.max(...crops))];
  return ` Cada pista da ${least === most ? least : `de ${least} a ${most}`} recortes.`;
}

// Each carried field: the target ones marked as checked, the others with their values and marked
// as unchecked (UC-08 main 2; frame 58:4518).
function CarriedFields({
  preview,
  names,
  targets,
}: {
  readonly preview: Preview;
  readonly names: Names;
  readonly targets: readonly string[];
}): ReactNode {
  if (preview.carried_fields.length === 0) {
    return null;
  }
  return (
    <>
      <h3>{TEXTS.carried}</h3>
      <ul className="versions-carried" aria-label={TEXTS.carried}>
        {preview.carried_fields.map((found) => {
          const values = found.values
            .map((value) => names.values.get(value)?.name ?? TEXTS.unnamedCarried)
            .sort((left, right) => left.localeCompare(right, 'es'));
          return targets.includes(found.field) ? (
            <li key={found.field}>
              <span className="versions-tag versions-tag--fine">
                <Glyph name="check-circle" /> {fieldName(found.field, names)}
              </span>{' '}
              {TEXTS.checkedField}
            </li>
          ) : (
            <li key={found.field}>
              <span className="versions-tag">{fieldName(found.field, names)}</span>{' '}
              {values.length === 0 ? '' : `${listed(values)}: `}
              {TEXTS.uncheckedField}
            </li>
          );
        })}
      </ul>
    </>
  );
}

function FootNotes({
  preview,
  names,
  targets,
}: {
  readonly preview: Preview;
  readonly names: Names;
  readonly targets: readonly string[];
}) {
  const { balance } = preview;
  return (
    <section className="versions-card">
      <h2>{TEXTS.detectorOnly}</h2>
      <p>
        {percent(balance.empty_share)} de fotos vacías
        {` · ${figure(balance.people_media_count)} con personas, fuera del conjunto`}.
      </p>
      {preview.categories.length < 2 ? null : (
        <p>
          <strong>Desbalance:</strong> la categoría con más pistas tiene{' '}
          {balance.imbalance.toFixed(1).replace('.', ',')} veces las de la que tiene menos.
        </p>
      )}
      <CarriedFields preview={preview} names={names} targets={targets} />
      <p className="versions-note">
        «Pocos ejemplos»: menos de 1 000 fotos, 50 pistas o 3 lugares. «Noche» no cuenta las fotos
        sin hora recuperable. Todo son ajustes de la organización.
        {cropsPerTrack(preview)}
        {preview.detectors.map(
          (found) =>
            ` ${names.detectors.get(found.detector) ?? 'Un detector'} dibujó las cajas de ` +
            `${counted(found.sequences_drawn, 'secuencia', 'secuencias')}, ` +
            `con umbral ${String(found.threshold).replace('.', ',')}.`,
        )}
      </p>
    </section>
  );
}

function NearIdentical({ preview, names }: { readonly preview: Preview; readonly names: Names }) {
  if (preview.near_identical_groups.length === 0) {
    return null;
  }
  return (
    <section className="versions-card" aria-label={TEXTS.nearIdentical}>
      <h2>{TEXTS.nearIdentical}</h2>
      <p>{TEXTS.nearIdenticalNote}</p>
      <ul>
        {preview.near_identical_groups.map((group) => (
          // The core lists every medium of these stations, so their number counts no copies.
          <li key={group.media.join()}>
            {listed(group.stations.map((station) => stationName(station, preview.split, names)))} ·{' '}
            {counted(group.tracks, 'pista', 'pistas')} en total
          </li>
        ))}
      </ul>
    </section>
  );
}

// The texts and entries of each dialog that asks about categories.
function decisionsOf(
  dialog: Exclude<Dialogs, 'line'>,
  read: {
    readonly preview: Preview;
    readonly proposals: readonly Proposal[];
    readonly names: Names;
    readonly draft: Draft;
    readonly problem: PlacingProblem | undefined;
    readonly matesOf: MatesOf;
  },
) {
  const { preview, proposals, names, draft, problem, matesOf } = read;
  switch (dialog) {
    case Dialogs.Proposals:
      return {
        title: TEXTS.thinTitle,
        description: TEXTS.thinText,
        closing: TEXTS.applyNote,
        entries: proposalEntries(proposals, preview, names),
      };
    case Dialogs.Placing:
      return {
        title:
          problem === PlacingProblem.NoDrawPasses
            ? `Ningún reparto pasa tras ${figure(preview.split.draws_made)} sorteos`
            : TEXTS.noPlaceTitle,
        description: problem === PlacingProblem.NoDrawPasses ? TEXTS.noDrawText : TEXTS.noPlaceText,
        closing: TEXTS.unplacedNote,
        entries: unplacedEntries(preview, names, matesOf),
      };
    case Dialogs.Categories:
      return {
        title: TEXTS.adjust,
        description: TEXTS.adjustText,
        closing: TEXTS.applyNote,
        entries: categoryEntries(preview, draft.decisions, names, matesOf),
      };
  }
}

function Body({
  reader,
  draft,
  surveys,
  read,
  onDraftChange,
  onAbandon,
  onSaved,
}: PreviewPageProps & { readonly read: Read }): ReactNode {
  const api = useLocalApi();
  const { preview } = read;
  // A capped category stays short of crops, and the core proposes for it again; her decision
  // already answers that proposal, and «Unir, quitar o limitar» changes it (UC-08 V2). A cap that
  // only passed to a category with a merge is no answer of hers.
  const proposals = read.proposals.filter((proposal) => !hasOwnDecision(draft, proposal.category));
  const names = useNames(
    api,
    reader,
    [
      ...preview.categories.map((found) => found.category.field),
      ...preview.unplaced_categories.map((found) => found.category.field),
      ...preview.carried_fields.map((found) => found.field),
      // A merged or dropped category has left the preview, and the dialog still names it.
      ...draft.decisions.map((decision) => decision.category.field),
    ],
    true,
  );
  const [open, setOpen] = useState<Dialogs>();
  const [lineError, setLineError] = useState<string>();
  const [failure, setFailure] = useState<string>();
  const [busy, setBusy] = useState(false);
  if (names === undefined) {
    return <p className="versions-loading">{TEXTS.loading}</p>;
  }
  const totals = totalsOf(preview);
  const problem = placingProblem(preview);
  const unfair = preview.fair_split_warning;
  const nothing = preview.nothing_to_train_on !== null || preview.categories.length === 0;

  const ranks = rankRules(preview, read.proposals, names);
  const decide = (decisions: Draft['decisions'], kept: readonly Category['category'][]): void => {
    // A cap that she chooses in the dialog of the proposals answers one, so it is hers (V2.2).
    const answered = open === Dialogs.Proposals ? ownAnswers(draft, decisions) : draft;
    // The dialog of all categories shows each earlier choice, so «leave» takes it back.
    const left = open === Dialogs.Categories ? kept : [];
    setOpen(undefined);
    onDraftChange(withDecisions(answered, decisions, left, ranks));
  };
  const save = async (line: string): Promise<void> => {
    setBusy(true);
    const result = await api.call('/models/generate_dataset_version', {
      member: reader.member,
      line_name: line,
      request: requestOf(draft, unfair !== null),
    });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      onSaved(line);
    } else if (
      result.outcome === CallOutcome.Refused &&
      result.refusal.status === 409 &&
      'exception' in result.refusal.body &&
      result.refusal.body.exception === 'LineNameTaken'
    ) {
      setLineError(TEXTS.lineTaken);
    } else {
      setOpen(undefined);
      setFailure(failureText(result));
    }
  };
  const abandon = async (): Promise<void> => {
    setBusy(true);
    const result = await api.call('/models/abandon_dataset_version', {
      member: reader.member,
      parent: null,
      retraining_request: null,
    });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      onAbandon();
    } else {
      setFailure(failureText(result));
    }
  };

  const period = draft.from === '' ? '' : `${day(draft.from)} a ${day(draft.to)}`;
  const deployments =
    draft.deployments.length === 0
      ? ''
      : counted(draft.deployments.length, 'despliegue', 'despliegues');
  const sentence = [
    listed(draft.surveys.map((survey) => surveys.get(survey) ?? 'una campaña')),
    deployments,
    period,
    `aprende ${listed(draft.fields.map((field) => fieldName(field, names)))}`,
    EVIDENCE_TEXTS[draft.evidence],
    'sin fotos de personas',
  ].filter((part) => part !== '');

  return (
    <>
      <PageHeader
        title={
          `Vista previa: ${counted(totals.categories, 'categoría', 'categorías')}, ` +
          counted(totals.photos, 'foto', 'fotos')
        }
        description={sentence.join(' · ')}
        actions={
          <>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="close" />}
              disabled={busy}
              onClick={() => {
                void abandon();
              }}
            >
              {TEXTS.abandon}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="check-circle" />}
              disabled={nothing || busy}
              onClick={() => {
                setLineError(undefined);
                setOpen(Dialogs.Line);
              }}
            >
              {TEXTS.confirm}
            </Button>
          </>
        }
      />
      {failure === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {failure}
        </Banner>
      )}
      <UnreadNames names={names} />
      {preview.detectors.length < 2 ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          <strong>{TEXTS.detectorsTitle}: </strong>
          {figure(preview.detectors.length)} {TEXTS.detectorsText}
        </Banner>
      )}
      {preview.nothing_to_train_on === null ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          <strong>{TEXTS.nothingTitle}. </strong>
          {preview.nothing_to_train_on === 'OnlyModelsAnalysedScope'
            ? TEXTS.onlyModels
            : TEXTS.noneMeets}
        </Banner>
      )}
      {unfair === null ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          <strong>{TEXTS.unfairTitle}: </strong>
          {unfairText(unfair)} {TEXTS.unfairConsequence}
        </Banner>
      )}
      {proposals[0] === undefined ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          <span className="versions-banner">
            <span>
              {proposalText(proposals[0], names)}
              {proposals.length > 1 ? ` Y ${figure(proposals.length - 1)} más.` : ''}
            </span>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                setOpen(Dialogs.Proposals);
              }}
            >
              {TEXTS.review}
            </Button>
          </span>
        </Banner>
      )}
      {problem === undefined ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          <span className="versions-banner">
            <span>
              {problem === PlacingProblem.NoDrawPasses
                ? `Ningún reparto pasa tras ${figure(preview.split.draws_made)} sorteos.`
                : `${listed(
                    preview.unplaced_categories.map((c) => valueName(c.category.value, names)),
                  )}: sin lugar de prueba.`}
            </span>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                setOpen(Dialogs.Placing);
              }}
            >
              Revisar las categorías
            </Button>
          </span>
        </Banner>
      )}
      <div className="versions-preview">
        <div className="versions-column">
          <CategoryTable
            preview={preview}
            names={names}
            onAdjust={() => {
              setOpen(Dialogs.Categories);
            }}
          />
          <FootNotes preview={preview} names={names} targets={draft.fields} />
          <NearIdentical preview={preview} names={names} />
        </div>
        <div className="versions-column">
          <SplitCard preview={preview} names={names} />
          <Agreement preview={preview} names={names} />
        </div>
      </div>
      {open === undefined || open === Dialogs.Line ? null : (
        <DecisionsDialog
          {...decisionsOf(open, {
            preview,
            proposals,
            names,
            draft,
            problem,
            matesOf: ranks.matesOf,
          })}
          initialCap={draft.decisions.find((d) => d.training_crop_cap !== null)?.training_crop_cap}
          names={names}
          onApply={decide}
          onClose={() => {
            setOpen(undefined);
          }}
        />
      )}
      {open === Dialogs.Line ? (
        <LineDialog
          error={lineError}
          busy={busy}
          onSave={(line) => {
            void save(line);
          }}
          onClose={() => {
            setOpen(undefined);
          }}
        />
      ) : null}
    </>
  );
}

/**
 * Draws the preview of the version that the draft asks for.
 *
 * @param props - The person, the draft and what runs after abandoning or saving.
 * @returns The page.
 */
export function PreviewPage(props: PreviewPageProps): ReactNode {
  const api = useLocalApi();
  const { reader, draft } = props;
  const [retries, setRetries] = useState(0);
  useScreenBar(PREVIEW_BAR);
  const read: Loaded<Read> = useLoaded(
    async () => {
      const request = requestOf(draft);
      const preview = await api.call('/models/get_dataset_preview', {
        member: reader.member,
        request,
      });
      if (preview.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(preview) };
      }
      // Only a category short of training crops gets a proposal (UC-08 V2.1, D-526).
      if (!preview.answer.categories.some(isThin)) {
        return { kind: 'ready', value: { preview: preview.answer, proposals: [] } };
      }
      const proposals = await api.call('/models/list_category_proposals', {
        member: reader.member,
        request,
      });
      return proposals.outcome === CallOutcome.Done
        ? { kind: 'ready', value: { preview: preview.answer, proposals: proposals.answer } }
        : { kind: 'failed', message: failureText(proposals) };
    },
    `${JSON.stringify(draft)}/${String(retries)}`,
  );
  if (read.kind === 'loading') {
    return <p className="versions-loading">{TEXTS.loading}</p>;
  }
  if (read.kind === 'failed') {
    return (
      <div className="versions-failure">
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {read.message}
        </Banner>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="arrows-clockwise" />}
          onClick={() => {
            setRetries(retries + 1);
          }}
        >
          {TEXTS.retry}
        </Button>
      </div>
    );
  }
  return <Body {...props} read={read.value} />;
}
