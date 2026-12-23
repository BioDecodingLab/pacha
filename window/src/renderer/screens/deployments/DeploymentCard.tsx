/**
 * The page of one deployment (UC-13 Retrieve, frames 718:99632 and 718:100093): its camera,
 * place, dates, surveys with the nights each one counts, settings, group, media and visits.
 *
 * A coordinator reads the exact position and finds the acts under the history. Every other role
 * reads the station's generalised position and the band of its height, and the page offers no act
 * (QA-0, D-672, D-355).
 */

import { Fragment, type ReactNode, useId } from 'react';

import { type PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { makeAndModel } from '../cameras/texts.ts';
import { DEPLOYMENT_STATE_LABELS, formatCount } from '../surveys/texts.ts';
import {
  type CameraSummary,
  type DeploymentAccess,
  DeploymentAccess as Access,
  type DeploymentDetail,
  durationSeconds,
  formatMomentAt,
  formatPosition,
  historyRows,
  type HistoryRow,
  parseOffsetMinutes,
  offsetLabel,
  type SurveyListItem,
} from './deployment-view.ts';
import type { ActDone } from './act-dialog.tsx';
import { DeploymentActs } from './DeploymentActs.tsx';
import { failureText } from './failure.ts';
import { CAMERA_TEXTS, CARD_TEXTS, VISIT_TEXTS } from './texts.ts';
import { STATE_TONES } from './tones.ts';
import './deployments.css';

/** What the page needs to read and to word a deployment. */
export interface DeploymentCardProps {
  /** The person who reads. */
  readonly member: PersonId;
  /** What she may see. */
  readonly access: DeploymentAccess;
  /** The deployment to show. */
  readonly deployment: string;
  /** The cameras, which name the deployment's camera. */
  readonly cameras: readonly CameraSummary[];
  /** Raised by a save or an act, so the page reads the core again. */
  readonly revision: number;
  /** The surveys that the deployment can join. */
  readonly surveys: readonly SurveyListItem[];
  /** Takes what an act changed. */
  readonly onActed: (done: ActDone) => void;
  /** Reads the page again, after another person changed the deployment. */
  readonly onReload: () => void;
  /** Opens the register's import for an entry of the given day (UC-13 E15). */
  readonly onRegisterEntry: (day: string) => void;
}

/**
 * Reads the deployment and draws its page.
 *
 * @param props - The person, her access, the deployment and the lookups.
 * @returns The page, or the failure of the read.
 */
export function DeploymentCard({
  member,
  access,
  deployment,
  cameras,
  revision,
  surveys,
  onActed,
  onReload,
  onRegisterEntry,
}: DeploymentCardProps): ReactNode {
  const api = useLocalApi();
  const headingId = useId();
  const detail: Loaded<DeploymentDetail> = useLoaded(
    async () => {
      const result = await api.call('/field_register/get_deployment', { deployment, member });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${member}/${deployment}/${String(revision)}`,
  );
  if (detail.kind === 'loading') {
    return <p className="deployments__loading">{CARD_TEXTS.loading}</p>;
  }
  if (detail.kind === 'failed') {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
        {detail.message}
      </Banner>
    );
  }
  const found = detail.value;
  const coordinator = access === Access.Coordinator;
  const place = found.place;
  const heading =
    coordinator && place.location_name !== null
      ? `${place.code} · ${place.location_name}`
      : place.code;
  const offset = parseOffsetMinutes(found.utc_offset);
  const camera = cameras.find((candidate) => candidate.camera === found.camera);
  return (
    <section className="deployments__page" aria-labelledby={headingId}>
      <header className="deployments__page-head">
        <div>
          <p className="deployments__eyebrow">
            {CARD_TEXTS.eyebrow(
              found.code,
              found.survey_efforts.map((effort) => effort.survey_name),
            )}
          </p>
          <h2 id={headingId} className="deployments__page-title">
            {heading}
          </h2>
        </div>
        <Badge tone={STATE_TONES[found.state]} dot>
          {DEPLOYMENT_STATE_LABELS[found.state]}
        </Badge>
      </header>
      <dl className="deployments__facts">
        <Fact label={CARD_TEXTS.camera}>
          {camera === undefined
            ? CAMERA_TEXTS.state[found.camera_state]
            : `${camera.identifier} · ${makeAndModel(camera.camera_make, camera.camera_model)} (${CAMERA_TEXTS.state[found.camera_state]})`}
        </Fact>
        <Fact label={coordinator ? CARD_TEXTS.place : CARD_TEXTS.placeGeneralised}>
          <PlaceText detail={found} coordinator={coordinator} />
        </Fact>
        <Fact label={CARD_TEXTS.start}>{formatMomentAt(found.start, offset)}</Fact>
        <Fact label={CARD_TEXTS.end}>
          {found.end === null ? CARD_TEXTS.open : formatMomentAt(found.end, offset)}
        </Fact>
        {found.no_media_reason === null ? null : (
          <Fact label={CARD_TEXTS.noMedia}>{found.no_media_reason}</Fact>
        )}
        <Fact label={CARD_TEXTS.surveys}>
          {found.survey_efforts.length === 0 ? (
            CARD_TEXTS.noSurvey
          ) : (
            <ul className="deployments__lines">
              {found.survey_efforts.map((effort) => (
                <li key={effort.survey}>
                  {CARD_TEXTS.surveyNights(effort.survey_name, effort.trap_nights)}
                </li>
              ))}
            </ul>
          )}
          {coordinator ? <OutsideSurveys member={member} detail={found} /> : null}
        </Fact>
        {found.set_up_by === null ? null : (
          <Fact label={CARD_TEXTS.setUpBy}>{[...found.set_up_by].join(', ')}</Fact>
        )}
        <Fact label={CARD_TEXTS.settings}>
          {[
            CARD_TEXTS.delay(durationSeconds(found.camera_settings.camera_delay)),
            found.camera_settings.capture_setting,
          ]
            .filter((part) => part !== '')
            .join(' · ')}
        </Fact>
        <Fact label={CARD_TEXTS.geometry}>
          {found.detection_geometry === null
            ? CARD_TEXTS.noGeometry
            : CARD_TEXTS.geometryText(found.detection_geometry)}
        </Fact>
        {coordinator && place.habitat !== null ? (
          <Fact label={CARD_TEXTS.habitat}>{place.habitat}</Fact>
        ) : null}
        <Fact label={CARD_TEXTS.time}>{CARD_TEXTS.utc(offsetLabel(offset))}</Fact>
        <Fact label={CARD_TEXTS.group}>
          {found.group === null
            ? CARD_TEXTS.noGroup
            : CARD_TEXTS.groupText(
                found.group.deployments.map((grouped) => grouped.code ?? ''),
                found.group.recording_nights,
                found.group.nights_between_not_counted,
              )}
        </Fact>
        {found.effort_exclusions.length === 0 ? null : (
          <Fact label={CARD_TEXTS.withoutWork}>
            <ul className="deployments__lines">
              {found.effort_exclusions.map((exclusion, index) => (
                <li key={`${exclusion.kind}-${String(index)}`}>
                  {CARD_TEXTS.exclusion(exclusion)}
                </li>
              ))}
            </ul>
          </Fact>
        )}
      </dl>
      <div className="deployments__figure">
        <p className="deployments__figure-label">{CARD_TEXTS.figures}</p>
        <p className="deployments__figure-value">{formatCount(found.trap_nights)}</p>
        <p className="deployments__figure-note">
          {CARD_TEXTS.figureNote(found.trap_nights, found.end !== null)}
        </p>
      </div>
      <Counts detail={found} />
      <h3 className="deployments__history-title">{CARD_TEXTS.history}</h3>
      <ol className="deployments__history">
        {historyRows(found).map((row) => (
          <HistoryItem
            key={row.visit}
            row={row}
            offset={offset}
            camera={cameraName(cameras, row.camera)}
            brought={cameraName(cameras, row.cameraBrought)}
            // The core sends the answers to a coordinator only; the page holds the rule too, so
            // that an expert never reads them (D-650, D-672).
            answers={coordinator ? row.answers : []}
          />
        ))}
        {found.end === null ? null : (
          <li className="deployments__visit">
            <span className="deployments__visit-icon" aria-hidden="true">
              <Glyph name="flag" />
            </span>
            <span>
              <span className="deployments__visit-text">{CARD_TEXTS.end}</span>
              <span className="deployments__visit-moment">{formatMomentAt(found.end, offset)}</span>
            </span>
          </li>
        )}
      </ol>
      {coordinator ? (
        <DeploymentActs
          member={member}
          detail={found}
          cameras={cameras}
          surveys={surveys}
          revision={revision}
          onActed={onActed}
          onReload={onReload}
          onRegisterEntry={onRegisterEntry}
        />
      ) : (
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {CARD_TEXTS.readOnly}
        </Banner>
      )}
    </section>
  );
}

function Fact({
  label,
  children,
}: {
  readonly label: string;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  );
}

// The coordinator reads the exact position and the height; everyone else the generalised
// position, which the core gave to the page, and the band of its height (QA-0).
function PlaceText({
  detail,
  coordinator,
}: {
  readonly detail: DeploymentDetail;
  readonly coordinator: boolean;
}): ReactNode {
  const { place } = detail;
  if (coordinator) {
    const exact = place.exact_coordinates;
    const text =
      exact === null
        ? '—'
        : [
            formatPosition(exact),
            place.height === null ? undefined : CARD_TEXTS.height(place.height),
          ]
            .filter((part) => part !== undefined)
            .join(' · ');
    return (
      <>
        {text}
        <Badge tone={BadgeTone.Violet}>{CARD_TEXTS.coordinatorsOnly}</Badge>
      </>
    );
  }
  const position = place.generalised_position;
  const band = place.height_band;
  const parts = [
    position === null ? undefined : `${CARD_TEXTS.approximately} ${formatPosition(position)}`,
    band === null ? undefined : CARD_TEXTS.heightBand(band.from_metres, band.to_metres),
  ].filter((part) => part !== undefined);
  return parts.length === 0 ? '—' : parts.join(' · ');
}

// UC-13 Retrieve and D-609: the nights of a deployment that no survey counts. Only a coordinator
// may ask, and a failed read leaves the line out, since the surveys' own lines already stand.
function OutsideSurveys({
  member,
  detail,
}: {
  readonly member: PersonId;
  readonly detail: DeploymentDetail;
}): ReactNode {
  const api = useLocalApi();
  const surveys = detail.survey_efforts.map((effort) => effort.survey);
  const outside: Loaded<number> = useLoaded(
    async () => {
      if (surveys.length === 0) {
        return { kind: 'ready', value: 0 };
      }
      const result = await api.call('/field_register/get_survey_period_check', {
        coordinator: member,
        start: detail.start,
        end: detail.end,
        surveys,
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer.nights_outside_all_surveys }
        : { kind: 'failed', message: failureText(result) };
    },
    `${member}/${detail.deployment}/${detail.start}/${detail.end ?? ''}/${surveys.join(',')}`,
  );
  return outside.kind === 'ready' && outside.value > 0 ? (
    <p className="deployments__outside">{CARD_TEXTS.outsideSurveys(outside.value)}</p>
  ) : null;
}

function Counts({ detail }: { readonly detail: DeploymentDetail }): ReactNode {
  const count = (state: 'Complete' | 'Open' | 'Unannotated'): number =>
    detail.sequence_counts.find((entry) => entry.state === state)?.count ?? 0;
  const sequences = detail.sequence_counts.reduce((sum, entry) => sum + entry.count, 0);
  return (
    <div className="deployments__counts">
      <p>
        {CARD_TEXTS.media(detail.media_count)} · {CARD_TEXTS.sequences(sequences)}
      </p>
      <div className="deployments__chips">
        <Badge tone={BadgeTone.Success}>{CARD_TEXTS.complete(count('Complete'))}</Badge>
        <Badge tone={BadgeTone.Warning}>{CARD_TEXTS.openSequences(count('Open'))}</Badge>
        <Badge tone={BadgeTone.Neutral}>{CARD_TEXTS.unannotated(count('Unannotated'))}</Badge>
      </div>
    </div>
  );
}

const VISIT_GLYPHS: Readonly<Record<HistoryRow['action'], GlyphName>> = {
  placement: 'map-pin',
  revision: 'image',
  retrieval: 'image',
  swap: 'shuffle',
  relocation: 'map-pin',
};

function cameraName(cameras: readonly CameraSummary[], camera: string | null): string | undefined {
  return cameras.find((candidate) => candidate.camera === camera)?.identifier;
}

// The frames write the camera on the installation only, as «Instalación de la cámara RIV 201»,
// and each card's name in bold. UC-13 Retrieve asks every visit for its action, date and camera,
// so each other visit names its camera after its action and cards.
function visitLine(row: HistoryRow, camera: string | undefined): ReactNode {
  if (camera !== undefined && row.action === 'placement' && row.cards.length === 0) {
    return VISIT_TEXTS.placementOf(camera);
  }
  return (
    <>
      {VISIT_TEXTS[row.action]}
      {row.cards.map((card, index) => (
        <Fragment key={`${card}-${String(index)}`}>
          {index === 0 ? ': ' : ', '}
          {VISIT_TEXTS.card} <strong>{card}</strong>
        </Fragment>
      ))}
      {camera === undefined ? '' : ` · ${VISIT_TEXTS.camera(camera)}`}
    </>
  );
}

// UC-13 Retrieve: every role reads the standard answers of a visit. A field that the visit does
// not hold is left out, while the answer «no» is shown.
function standardFields(
  row: HistoryRow,
  offset: number,
  brought: string | undefined,
): readonly string[] {
  return [
    row.cameraOn === null ? undefined : VISIT_TEXTS.cameraOn(row.cameraOn),
    row.clockFoundWrong === null ? undefined : VISIT_TEXTS.clockFoundWrong(row.clockFoundWrong),
    row.timeBeforeCorrection === null
      ? undefined
      : VISIT_TEXTS.timeBeforeCorrection(formatMomentAt(row.timeBeforeCorrection, offset)),
    brought === undefined ? undefined : VISIT_TEXTS.cameraBrought(brought),
  ].filter((field) => field !== undefined);
}

function HistoryItem({
  row,
  offset,
  camera,
  brought,
  answers,
}: {
  readonly row: HistoryRow;
  readonly offset: number;
  readonly camera: string | undefined;
  readonly brought: string | undefined;
  readonly answers: HistoryRow['answers'];
}): ReactNode {
  const notes = [
    row.byHand ? VISIT_TEXTS.byHand : undefined,
    row.noLongerInEpicollect ? VISIT_TEXTS.noLongerInEpicollect : undefined,
  ].filter((note) => note !== undefined);
  const fields = standardFields(row, offset, brought);
  return (
    <li className="deployments__visit">
      <span className="deployments__visit-icon" aria-hidden="true">
        <Glyph name={VISIT_GLYPHS[row.action]} />
      </span>
      <div>
        <span className="deployments__visit-text">
          {visitLine(row, camera)}
          {notes.length === 0 ? '' : ` (${notes.join(', ')})`}
        </span>
        <span className="deployments__visit-moment">{formatMomentAt(row.moment, offset)}</span>
        {fields.length === 0 ? null : (
          <span className="deployments__visit-fields">{fields.join(' · ')}</span>
        )}
        {answers.length === 0 ? null : (
          <dl className="deployments__answers">
            {answers.map((entry, index) => (
              // A question may hold several answers, so its words alone are no key.
              <Fragment key={`${entry.question}-${String(index)}`}>
                <dt>{entry.question}</dt>
                <dd>{entry.answer}</dd>
              </Fragment>
            ))}
          </dl>
        )}
      </div>
    </li>
  );
}
