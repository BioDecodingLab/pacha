/**
 * The history panel of frame 688:93313: one camera's details, its deployments and its events,
 * with the coordinator's acts on it (UC-12 Retrieve, V5, V6, V8, E7).
 *
 * A coordinator also sees what a card's photos say of the camera's make and model, as a
 * proposal when the camera has none (V6) and as a warning when they differ (E7).
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { DEPLOYMENT_STATE_LABELS, formatMomentDay } from '../surveys/texts.ts';
import { type CameraDialog, type DialogOutcome, placeOf } from './CameraDialogs.tsx';
import {
  CameraAccess,
  type CameraProfile,
  type CameraSummary,
  currentDeployment,
  deploymentsByStart,
  type HistoryRow,
  historyRows,
  localDayOf,
  NO_UNDO,
  offersUndo,
  stateDay,
  stateEvent,
  stateShownAfter,
  type UndoOffer,
  undoOfferOf,
} from './camera-view.ts';
import { exceptionOf, failureText, type Loaded, useLoaded } from './calls.ts';
import { EVENT_GLYPHS, STATE_TONES } from './tones.ts';
import {
  EVENT_TEXTS,
  formatDay,
  makeAndModel,
  STATE_LABELS,
  TEXTS,
  whereEventWords,
} from './texts.ts';

type Schemas = components['schemas'];

/** What the panel reads: the camera, and what its photos say to a coordinator. */
interface HistoryData {
  readonly profile: CameraProfile;
  readonly proposal: Schemas['MakeModelProposal'] | null;
  readonly mismatch: Schemas['MakeModelMismatch'] | null;
  readonly offer: UndoOffer;
}

/** The person, the camera and the handlers of the panel. */
export interface CameraHistoryProps {
  /** The person who reads the camera. */
  readonly member: PersonId;
  /** What the person may do. */
  readonly access: CameraAccess;
  /** The camera's identifier. */
  readonly camera: string;
  /** Opens a dialog of the screen. */
  readonly onDialog: (dialog: CameraDialog) => void;
  /** Takes an act that the panel saved itself, such as a confirmed proposal. */
  readonly onDone: (outcome: DialogOutcome) => void;
}

/**
 * Gives the camera as the list knows it, so a dialog opened from the panel names it.
 *
 * @param camera - The camera's identifier.
 * @param profile - The camera that get_camera gave.
 * @returns The camera's summary.
 */
export function summaryOf(camera: string, profile: CameraProfile): CameraSummary {
  return {
    camera,
    identifier: profile.identifier,
    state: profile.state,
    camera_make: profile.camera_make,
    camera_model: profile.camera_model,
    owner: profile.owner,
    station: null,
    deleted: false,
  };
}

/**
 * Draws one camera's history.
 *
 * @param props - The person, the camera and the handlers.
 * @returns The panel.
 */
export function CameraHistory({
  member,
  access,
  camera,
  onDialog,
  onDone,
}: CameraHistoryProps): ReactNode {
  const api = useLocalApi();
  const coordinator = access === CameraAccess.Coordinator;
  const [retries, setRetries] = useState(0);
  // Only the core knows which event stands, so its answer on the undo decides both buttons;
  // the preview refuses under E8 or E9, and the refusal then says whether the change fits.
  const readUndoOffer = async (asked: {
    readonly coordinator: PersonId;
    readonly camera: string;
  }): Promise<UndoOffer> => {
    const preview = await api.call('/field_register/get_undo_preview', asked);
    if (preview.outcome === CallOutcome.Done) {
      return undoOfferOf(preview.answer.offers_result_change);
    }
    if (exceptionOf(preview) === undefined) {
      return undoOfferOf(undefined);
    }
    const refusal = await api.call('/field_register/get_undo_refusal', asked);
    return undoOfferOf(
      refusal.outcome === CallOutcome.Done ? refusal.answer.offers_result_change : undefined,
    );
  };
  const loaded: Loaded<HistoryData> = useLoaded(
    async () => {
      const profile = await api.call('/field_register/get_camera', { member, camera });
      if (profile.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(profile) };
      }
      if (!coordinator) {
        return {
          kind: 'ready',
          value: { profile: profile.answer, proposal: null, mismatch: null, offer: NO_UNDO },
        };
      }
      const asked = { coordinator: member, camera };
      const [proposal, mismatch, offer] = await Promise.all([
        api.call('/field_register/get_make_model_proposal', asked),
        api.call('/field_register/get_make_model_mismatch', asked),
        offersUndo(profile.answer) ? readUndoOffer(asked) : NO_UNDO,
      ]);
      // What the photos say only helps; a failed read of it leaves the history whole.
      return {
        kind: 'ready',
        value: {
          profile: profile.answer,
          proposal: proposal.outcome === CallOutcome.Done ? proposal.answer : null,
          mismatch: mismatch.outcome === CallOutcome.Done ? mismatch.answer : null,
          offer,
        },
      };
    },
    `${camera}/${String(retries)}`,
  );

  if (loaded.kind === 'loading') {
    return (
      <section className="cameras__history" aria-label={TEXTS.historyEyebrow}>
        <p className="cameras__loading">{TEXTS.loading}</p>
      </section>
    );
  }
  if (loaded.kind === 'failed') {
    return (
      <section className="cameras__history" aria-label={TEXTS.historyEyebrow}>
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {loaded.message}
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
      </section>
    );
  }
  const { profile, proposal, mismatch, offer } = loaded.value;
  const asSummary = summaryOf(camera, profile);
  return (
    <section className="cameras__history" aria-labelledby="camera-history-title">
      <div className="cameras__history-head">
        <div>
          <p className="cameras__eyebrow">{TEXTS.historyEyebrow}</p>
          <h2 id="camera-history-title" className="cameras__history-title">
            <Glyph name="camera" />
            {profile.identifier}
          </h2>
        </div>
        <Badge tone={STATE_TONES[profile.state]} dot>
          {STATE_LABELS[profile.state]}
        </Badge>
      </div>
      {coordinator ? (
        <PhotoFindings
          member={member}
          camera={camera}
          profile={profile}
          proposal={proposal}
          mismatch={mismatch}
          onDone={onDone}
        />
      ) : null}
      <CameraFacts profile={profile} coordinator={coordinator} />
      {coordinator ? (
        <div className="cameras__history-actions">
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="pencil" />}
            onClick={() => {
              onDialog({ kind: 'correct', camera: asSummary, profile });
            }}
          >
            {TEXTS.correctData}
          </Button>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="flag" />}
            onClick={() => {
              onDialog({ kind: 'event', camera: asSummary });
            }}
          >
            {TEXTS.recordEvent}
          </Button>
          <Button
            variant={ButtonVariant.Danger}
            icon={<Glyph name="trash" />}
            onClick={() => {
              onDialog({ kind: 'delete', camera: asSummary });
            }}
          >
            {TEXTS.delete}
          </Button>
        </div>
      ) : null}
      <h3 className="cameras__history-heading">{TEXTS.deployments}</h3>
      {profile.deployments.length === 0 ? (
        <p className="cameras__muted">{TEXTS.noDeployments}</p>
      ) : (
        <ul className="cameras__timeline">
          {[...profile.deployments].reverse().map((deployment) => (
            <li key={deployment.deployment} className="cameras__timeline-item">
              <div>
                <p className="cameras__timeline-title">{placeOf(deployment)}</p>
                <p className="cameras__timeline-sub">
                  {formatMomentDay(deployment.start)} –{' '}
                  {deployment.end === null ? TEXTS.current : formatMomentDay(deployment.end)}
                </p>
              </div>
              <Badge tone={deployment.state === 'Active' ? BadgeTone.Success : BadgeTone.Info} dot>
                {DEPLOYMENT_STATE_LABELS[deployment.state]}
              </Badge>
            </li>
          ))}
        </ul>
      )}
      <div className="cameras__events-head">
        <h3 id="camera-events-title" className="cameras__history-heading">
          {TEXTS.events}
        </h3>
        {coordinator ? (
          <div className="cameras__events-actions">
            {offer.resultChange ? (
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="arrows-clockwise" />}
                onClick={() => {
                  onDialog({ kind: 'change-result', camera: asSummary });
                }}
              >
                {TEXTS.changeResult}
              </Button>
            ) : null}
            {offer.undo ? (
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="arrow-u-up-left" />}
                onClick={() => {
                  onDialog({ kind: 'undo', camera: asSummary, events: profile.events });
                }}
              >
                {TEXTS.undoLast}
              </Button>
            ) : null}
          </div>
        ) : null}
      </div>
      <ol className="cameras__events" aria-labelledby="camera-events-title">
        {historyRows(profile).map((row) => (
          <HistoryRowItem key={rowKey(row)} row={row} />
        ))}
      </ol>
      {coordinator ? (
        <Button
          variant={ButtonVariant.Text}
          icon={<Glyph name="merge" />}
          onClick={() => {
            onDialog({ kind: 'grouping', camera: asSummary });
          }}
        >
          {TEXTS.correctGrouping}
        </Button>
      ) : null}
    </section>
  );
}

// A deployment's key is its identifier, and an event's key is the event's own.
function rowKey(row: HistoryRow): string {
  return row.kind === 'deployment' ? row.deployment.deployment : row.event.event;
}

/**
 * Draws one row of the events, as frames 693:95465 and 691:94529 do: an event with the state it
 * leads to, such as «Retiro con falla → Dañada», a correction with the event it undid, such as
 * «Deshizo "Dada de baja" del 19 oct 2026», or a deployment's start, «Desplegada en RIV07 ·
 * Pajonal alto».
 */
function HistoryRowItem({ row }: { readonly row: HistoryRow }): ReactNode {
  if (row.kind === 'deployment') {
    return (
      <li className="cameras__event">
        <span className="cameras__event-icon">
          <Glyph name="map-pin" />
        </span>
        <div>
          <p className="cameras__timeline-title">{TEXTS.deployedAt(placeOf(row.deployment))}</p>
          <p className="cameras__timeline-sub">{formatMomentDay(row.deployment.start)}</p>
        </div>
      </li>
    );
  }
  const { event, undone } = row;
  const after = stateShownAfter(event.kind);
  let title = TEXTS.eventRow(
    EVENT_TEXTS[event.kind].label,
    after === undefined ? undefined : STATE_LABELS[after],
  );
  if (undone !== undefined) {
    title = TEXTS.undidRow(EVENT_TEXTS[undone.kind].label, undone.date);
  }
  return (
    <li className="cameras__event">
      <span className="cameras__event-icon">
        <Glyph name={EVENT_GLYPHS[event.kind]} />
      </span>
      <div>
        <p className="cameras__timeline-title">{title}</p>
        <p className="cameras__timeline-sub">
          {[formatDay(event.date), event.reason].filter((part) => part !== null).join(' · ')}
        </p>
      </div>
    </li>
  );
}

/**
 * Draws the camera's details as frame 688:93313 lists them.
 *
 * The owner and the comment show only to a coordinator, because typed text can name a private
 * person (D-354, D-635).
 */
function CameraFacts({
  profile,
  coordinator,
}: {
  readonly profile: CameraProfile;
  readonly coordinator: boolean;
}): ReactNode {
  const since = stateDay(profile);
  const facts: [string, string][] = [
    [TEXTS.factIdentifier, profile.identifier],
    [TEXTS.factMakeModel, makeAndModel(profile.camera_make, profile.camera_model)],
    ...(profile.serial_number === null
      ? []
      : ([[TEXTS.factSerial, profile.serial_number]] as [string, string][])),
    ...(coordinator
      ? ([[TEXTS.factOwner, profile.owner ?? TEXTS.noOwner]] as [string, string][])
      : []),
    [
      TEXTS.factState,
      since === undefined
        ? STATE_LABELS[profile.state]
        : TEXTS.stateSince(STATE_LABELS[profile.state], since),
    ],
    [TEXTS.factWhere, whereWords(profile)],
    ...(coordinator
      ? ([[TEXTS.factComment, profile.comment ?? TEXTS.noComment]] as [string, string][])
      : []),
  ];
  return (
    <dl className="cameras__facts">
      {facts.map(([label, value]) => (
        <div key={label} className="cameras__fact">
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/**
 * Writes where the camera stands, as the frames write «Dónde»: the place of its current
 * deployment and its start, «lista para desplegar» (688:93313), the event that left it Faulty
 * and its day (693:95465), the same with the place where a Lost camera was last deployed
 * (691:94529), or «de baja desde» and its day (688:93313).
 */
function whereWords(profile: CameraProfile): string {
  const current = currentDeployment(profile);
  if (current !== undefined) {
    return TEXTS.whereDeployed(placeOf(current), localDayOf(current.start));
  }
  if (profile.state === 'Registered') {
    return TEXTS.ready;
  }
  // The loss ended the camera's latest deployment, so that place is where it went missing.
  const last = deploymentsByStart(profile).at(-1);
  const place = profile.state === 'Lost' && last !== undefined ? placeOf(last) : undefined;
  const event = stateEvent(profile);
  if (event === undefined) {
    // Until the camera's registration reaches this computer, no event stands to name.
    return place ?? TEXTS.noPlace;
  }
  if (profile.state === 'Retired') {
    return TEXTS.whereSince(STATE_LABELS.Retired, event.date);
  }
  const words = TEXTS.whereEvent(whereEventWords(event.kind), event.date);
  return place === undefined ? words : TEXTS.whereLost(place, words);
}

interface PhotoFindingsProps {
  readonly member: PersonId;
  readonly camera: string;
  readonly profile: CameraProfile;
  readonly proposal: Schemas['MakeModelProposal'] | null;
  readonly mismatch: Schemas['MakeModelMismatch'] | null;
  readonly onDone: (outcome: DialogOutcome) => void;
}

// What the photos name, in words: the make, the model and the serial number they carry.
function photoWords(make: string | null, model: string | null, serial: string | null): string {
  const named = makeAndModel(make, model);
  return serial === null ? named : `${named}, ${TEXTS.serial(serial)}`;
}

/**
 * Draws what a card's photos say of the camera: a proposal for an empty make or model (V6), or
 * a warning when they differ from the recorded ones (E7, D-623).
 *
 * Nothing changes without the coordinator's confirmation; «Dejar como está» hides the finding
 * until the panel reads the camera again.
 */
function PhotoFindings({
  member,
  camera,
  profile,
  proposal,
  mismatch,
  onDone,
}: PhotoFindingsProps): ReactNode {
  const api = useLocalApi();
  const [hidden, setHidden] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | undefined>();
  if (hidden || (proposal === null && mismatch === null)) {
    return null;
  }
  const found =
    mismatch === null
      ? {
          make: proposal?.camera_make ?? null,
          model: proposal?.camera_model ?? null,
          serial: proposal?.serial_number ?? null,
          card: proposal?.card ?? '',
        }
      : {
          make: mismatch.photos_make,
          model: mismatch.photos_model,
          serial: mismatch.photos_serial_number,
          card: mismatch.card,
        };
  const save = async (): Promise<void> => {
    setBusy(true);
    const result = await api.call('/field_register/update_camera', {
      coordinator: member,
      camera,
      details: {
        identifier: profile.identifier,
        camera_make: found.make ?? profile.camera_make,
        camera_model: found.model ?? profile.camera_model,
        serial_number: found.serial ?? profile.serial_number,
        owner: profile.owner,
        comment: profile.comment,
      },
    });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      onDone({ notice: TEXTS.proposalSaved(profile.identifier) });
    } else {
      setFailure(failureText(result));
    }
  };
  const words = photoWords(found.make, found.model, found.serial);
  return (
    <div className="cameras__finding">
      <Banner
        tone={mismatch === null ? BannerTone.Info : BannerTone.Warning}
        icon={<Glyph name={mismatch === null ? 'info' : 'warning'} />}
      >
        <strong>
          {mismatch === null ? TEXTS.proposalTitle(found.card) : TEXTS.mismatchTitle(found.card)}
        </strong>{' '}
        {mismatch === null
          ? TEXTS.proposalText(words, profile.identifier)
          : TEXTS.mismatchText(
              words,
              profile.identifier,
              photoWords(
                mismatch.recorded_make,
                mismatch.recorded_model,
                mismatch.recorded_serial_number,
              ),
            )}
      </Banner>
      {failure === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {failure}
        </Banner>
      )}
      <div className="cameras__finding-actions">
        <Button
          variant={ButtonVariant.Secondary}
          icon={<Glyph name="check" />}
          busy={busy}
          onClick={() => {
            void save();
          }}
        >
          {mismatch === null ? TEXTS.useProposal : TEXTS.useMismatch}
        </Button>
        <Button
          variant={ButtonVariant.Soft}
          onClick={() => {
            setHidden(true);
          }}
        >
          {TEXTS.keepAsIs}
        </Button>
      </div>
    </div>
  );
}
