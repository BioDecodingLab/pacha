/**
 * The dialogs of a camera's events: record one, undo the last one, and change a retrieval's
 * result (UC-12 Update, V5, V7, V8, E2, E4, E5, E8, E9, E10; frames 694:95711, 688:93313,
 * 691:94529, 691:95092 and 693:95465).
 *
 * Each undo and change of result opens with one plain sentence on what it changes and what it
 * leaves alone, before the coordinator confirms (D-636).
 */

import { type SyntheticEvent, type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type OperationResult } from '../../api/local-api.ts';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { formatMomentDay } from '../surveys/texts.ts';
import {
  type CameraDialog,
  type DialogBaseProps,
  DialogActions,
  DialogFrame,
  FailureBanner,
  placeOf,
  useAct,
} from './CameraDialogs.tsx';
import {
  CHOOSABLE_EVENTS,
  type CameraEventKind,
  type CameraEventView,
  type CameraSummary,
  checkDay,
  DayCheck,
  eventWithId,
  isRetrieval,
  needsLastVerifiedWorking,
  needsReason,
  refusedUndoEvent,
} from './camera-view.ts';
import { exceptionOf, type FailedCall, failureText, type Loaded, useLoaded } from './calls.ts';
import { EVENT_TEXTS, joinWords, makeAndModel, STATE_LABELS, TEXTS } from './texts.ts';

type Schemas = components['schemas'];

/** The address of «Campañas y despliegues», whose visits form records a retrieval (UC-13 V11). */
export const VISITS_ADDRESS = '#/campanas';

// What the event dialog reads when it opens: the dates allowed and the events that fit.
interface EventOptions {
  readonly allowed: Schemas['AllowedDates'];
  readonly possible: readonly CameraEventKind[];
}

/**
 * The dialog that records a dated event (UC-12 Update).
 *
 * The cards name every event with the change of state it makes, and only the events that fit
 * the camera's state can be chosen (E2). The date starts as today by PACHA's clock and must lie
 * within the dates the core allows (E4, D-622, D-637).
 */
export function EventDialog({
  member,
  camera,
  today,
  onClose,
  onDone,
}: DialogBaseProps & { readonly camera: CameraSummary; readonly today: string }): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [kind, setKind] = useState<CameraEventKind | undefined>();
  const [date, setDate] = useState(today);
  const [lastWorking, setLastWorking] = useState('');
  const [reason, setReason] = useState('');
  const [tried, setTried] = useState(false);
  const [rereads, setRereads] = useState(0);
  const options: Loaded<EventOptions> = useLoaded(
    async () => {
      const asked = { coordinator: member, camera: camera.camera };
      const [allowed, possible] = await Promise.all([
        api.call('/field_register/get_allowed_event_dates', asked),
        api.call('/field_register/list_possible_camera_events', asked),
      ]);
      if (allowed.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(allowed) };
      }
      if (possible.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(possible) };
      }
      return { kind: 'ready', value: { allowed: allowed.answer, possible: possible.answer } };
    },
    `${camera.camera}/${String(rereads)}`,
  );

  const allowed = options.kind === 'ready' ? options.value.allowed : undefined;
  const dateCheck =
    allowed === undefined ? DayCheck.Missing : checkDay(date, allowed.earliest, allowed.latest);
  const losing = kind !== undefined && needsLastVerifiedWorking(kind);
  const earliestWorking = allowed?.earliest_last_verified_working ?? allowed?.earliest ?? '';
  const workingCheck = checkDay(lastWorking, earliestWorking, date);
  const reasonMissing = kind !== undefined && needsReason(kind) && reason.trim() === '';
  const retrieval = kind !== undefined && isRetrieval(kind);

  const send = async (): Promise<void> => {
    setTried(true);
    if (
      kind === undefined ||
      retrieval ||
      dateCheck !== DayCheck.Allowed ||
      (losing && workingCheck !== DayCheck.Allowed) ||
      reasonMissing
    ) {
      return;
    }
    const result = await act.run(() =>
      api.call('/field_register/record_camera_event', {
        coordinator: member,
        camera: camera.camera,
        event: {
          kind,
          date,
          last_verified_working: losing ? lastWorking : null,
          reason: needsReason(kind) ? reason.trim() : null,
        },
      }),
    );
    if (result.outcome === CallOutcome.Done) {
      onDone({ notice: TEXTS.eventSaved(camera.identifier, EVENT_TEXTS[kind].label) });
      return;
    }
    switch (exceptionOf(result)) {
      case 'CameraEventNotAllowedFromState':
      case 'CameraEditedMeanwhile':
        // The camera moved on meanwhile, so the dialog reads its state and choices again (E5).
        setKind(undefined);
        setRereads(rereads + 1);
        act.setFailure(TEXTS.eventNotAllowed(camera.identifier));
        break;
      case 'EventDateOutsideAllowedDates':
      case 'LastVerifiedWorkingTooEarly':
        setRereads(rereads + 1);
        break;
      default:
        act.setFailure(failureText(result));
    }
  };

  let dateMessage: string | undefined;
  if (tried && dateCheck === DayCheck.Missing) {
    dateMessage = TEXTS.dateMissing;
  } else if (
    allowed !== undefined &&
    (dateCheck === DayCheck.TooEarly || dateCheck === DayCheck.TooLate)
  ) {
    dateMessage = TEXTS.dateOutside(allowed.earliest, allowed.latest);
  }
  let workingMessage: string | undefined;
  if (tried && workingCheck === DayCheck.Missing) {
    workingMessage = TEXTS.lastWorkingMissing;
  } else if (workingCheck === DayCheck.TooEarly || workingCheck === DayCheck.TooLate) {
    workingMessage = TEXTS.lastWorkingEarly(earliestWorking);
  }
  const what = makeAndModel(camera.camera_make, camera.camera_model);
  return (
    <DialogFrame
      onClose={onClose}
      title={TEXTS.eventTitle(camera.identifier)}
      description={TEXTS.eventDescription(what, STATE_LABELS[camera.state])}
      icon={<Glyph name="flag" />}
      wide
    >
      <form
        className="dialog__form camera-dialog__form"
        noValidate
        onSubmit={(event: SyntheticEvent) => {
          event.preventDefault();
          void send();
        }}
      >
        {options.kind === 'loading' ? <p className="cameras__loading">{TEXTS.loading}</p> : null}
        {options.kind === 'failed' ? <FailureBanner message={options.message} /> : null}
        {options.kind === 'ready' ? (
          <>
            <EventChoices
              camera={camera}
              possible={options.value.possible}
              kind={kind}
              onKind={(next) => {
                setKind(next);
                act.setFailure(undefined);
              }}
            />
            {retrieval ? (
              <div className="camera-dialog__panel">
                <p className="camera-dialog__text">{TEXTS.visitsForm}</p>
                <div className="camera-dialog__buttons">
                  <Button
                    variant={ButtonVariant.Secondary}
                    icon={<Glyph name="arrow-right" />}
                    onClick={() => {
                      onClose();
                      window.location.hash = VISITS_ADDRESS;
                    }}
                  >
                    {TEXTS.openVisits}
                  </Button>
                </div>
              </div>
            ) : (
              <div className="camera-fields">
                <div className="camera-dialog__field">
                  <TextField
                    label={TEXTS.date}
                    type="date"
                    value={date}
                    min={options.value.allowed.earliest}
                    max={options.value.allowed.latest}
                    icon={<Glyph name="calendar" />}
                    check={
                      dateMessage === undefined
                        ? undefined
                        : { kind: 'error', message: dateMessage }
                    }
                    onChange={(event) => {
                      setDate(event.target.value);
                    }}
                  />
                  {dateMessage === undefined ? (
                    <p className="camera-dialog__hint">
                      {TEXTS.allowedDates(
                        options.value.allowed.earliest,
                        options.value.allowed.latest,
                      )}
                    </p>
                  ) : null}
                </div>
                {losing ? (
                  <div className="camera-dialog__field">
                    <TextField
                      label={TEXTS.lastWorking}
                      type="date"
                      value={lastWorking}
                      min={earliestWorking}
                      max={date}
                      icon={<Glyph name="calendar" />}
                      check={
                        workingMessage === undefined
                          ? undefined
                          : { kind: 'error', message: workingMessage }
                      }
                      onChange={(event) => {
                        setLastWorking(event.target.value);
                      }}
                    />
                    {workingMessage === undefined ? (
                      <p className="camera-dialog__hint">{TEXTS.lastWorkingHint}</p>
                    ) : null}
                  </div>
                ) : null}
                {kind !== undefined && needsReason(kind) ? (
                  <div className="camera-dialog__field">
                    <TextField
                      label={TEXTS.reason}
                      value={reason}
                      list="camera-reasons"
                      check={
                        tried && reasonMissing
                          ? { kind: 'error', message: TEXTS.reasonMissing }
                          : undefined
                      }
                      onChange={(event) => {
                        setReason(event.target.value);
                      }}
                    />
                    <datalist id="camera-reasons">
                      <option value={TEXTS.reasonSuggestion} />
                    </datalist>
                    <p className="camera-dialog__hint">{TEXTS.reasonHint}</p>
                  </div>
                ) : null}
              </div>
            )}
          </>
        ) : null}
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={options.kind === 'ready' && !retrieval ? TEXTS.saveEvent : undefined}
          confirmIcon={<Glyph name="check" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

/**
 * Draws the event cards of frame 694:95711 as one group of radio buttons, which the arrow keys
 * move through; an event that does not fit the camera's state stays visible and disabled, and a
 * sentence above names the events that fit (E2).
 */
function EventChoices({
  camera,
  possible,
  kind,
  onKind,
}: {
  readonly camera: CameraSummary;
  readonly possible: readonly CameraEventKind[];
  readonly kind: CameraEventKind | undefined;
  readonly onKind: (kind: CameraEventKind) => void;
}): ReactNode {
  const state = STATE_LABELS[camera.state];
  const fitting = CHOOSABLE_EVENTS.filter((event) => possible.includes(event));
  return (
    <fieldset className="camera-events">
      <legend className="camera-events__legend">{TEXTS.whatHappened}</legend>
      <p className="camera-dialog__hint">
        {fitting.length === 0
          ? TEXTS.nothingFits(camera.identifier, state)
          : TEXTS.possibleFrom(
              camera.identifier,
              state,
              joinWords(fitting.map((event) => `«${EVENT_TEXTS[event].label}»`)),
            )}
      </p>
      <div className="camera-events__grid">
        {CHOOSABLE_EVENTS.map((event) => {
          const enabled = possible.includes(event);
          return (
            <label
              key={event}
              className={`camera-event${kind === event ? ' camera-event--chosen' : ''}${enabled ? '' : ' camera-event--off'}`}
            >
              <input
                type="radio"
                name="camera-event"
                value={event}
                checked={kind === event}
                disabled={!enabled}
                onChange={() => {
                  onKind(event);
                }}
              />
              <span className="camera-event__label">{EVENT_TEXTS[event].label}</span>
              <span className="camera-event__change">{EVENT_TEXTS[event].change}</span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

// The words of a deployment for a sentence: «RIV07 · Pajonal alto» and the day it started.
function deploymentWords(deployment: Schemas['DeploymentSummary']): [string, string] {
  return [placeOf(deployment), formatMomentDay(deployment.start)];
}

/** Which act the core refused, since the refusal's first words name it. */
type RefusedAct = 'undo' | 'change';

/**
 * Draws the refusal of E8 or E9 as frame 693:95465 does: an error box with the deployment that
 * keeps the event, and the way to «Campañas y despliegues», where deployments are corrected
 * (D-625, D-910).
 */
function RefusalContent({
  camera,
  refusal,
  act,
}: {
  readonly camera: CameraSummary;
  readonly refusal: Schemas['UndoRefusal'];
  readonly act: RefusedAct;
}): ReactNode {
  const [place, day] = deploymentWords(refusal.later_deployment);
  const refused = act === 'undo' ? TEXTS.refusedUndo : TEXTS.refusedChange;
  const media = refusal.reason === 'NewerDeploymentHoldsMedia';
  // The photos prove the event under E8; under E9 only the undo would reopen a deployment that
  // the later one overlaps, so the change of result gives no reason beyond the deployment.
  const reasons = [
    ...(media ? [TEXTS.refusalMediaProof] : []),
    ...(!media && act === 'undo' ? [TEXTS.refusalLaterUndo] : []),
    TEXTS.refusalFix,
  ];
  return (
    <>
      <div className="camera-dialog__refusal" role="alert">
        <span className="camera-dialog__refusal-icon" aria-hidden="true">
          <Glyph name="prohibit" />
        </span>
        <div className="camera-dialog__refusal-body">
          <p className="camera-dialog__refusal-text">
            <strong>
              {media
                ? TEXTS.refusalMedia(refused, place, day)
                : TEXTS.refusalLater(refused, camera.identifier, place, day)}
            </strong>{' '}
            {reasons.join(' ')}
          </p>
          <div className="camera-dialog__buttons">
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                window.location.hash = VISITS_ADDRESS;
              }}
            >
              {TEXTS.openVisits}
            </Button>
          </div>
        </div>
      </div>
      {refusal.ended_deployment === null ? null : (
        <p className="camera-dialog__text">
          {TEXTS.refusalEnded(placeOf(refusal.ended_deployment))}
        </p>
      )}
    </>
  );
}

// What the undo dialog shows: the sentence of what changes, or the refusal of E8 or E9.
type UndoView =
  | { readonly kind: 'preview'; readonly preview: Schemas['UndoPreview'] }
  | { readonly kind: 'refused'; readonly refusal: Schemas['UndoRefusal'] };

/** What the undo and the change of result receive. */
interface CameraActProps extends DialogBaseProps {
  readonly camera: CameraSummary;
  readonly onCameraChanged: () => void;
}

// The refusals of the undo and the change that a deployment causes. Another computer may place
// the camera after the dialog read its preview, so the act itself raises them, and
// get_undo_refusal then names the deployment (UC-12 E8.1, E9.1).
const REFUSED_FOR_A_DEPLOYMENT: ReadonlySet<string> = new Set([
  'CameraHasLaterDeployment',
  'NewerDeploymentHoldsMedia',
]);

/**
 * Answers a refused undo or change of result: the refusal of E8 or E9 with its deployment, or
 * the history read again after an edit made meanwhile (E5).
 *
 * @param failed - The act's failed call.
 * @param read - Reads the refusal of the camera's last event.
 * @param onRefused - Shows the refusal in place of the preview.
 * @param onFailure - Shows a failure under the dialog's text.
 * @param onCameraChanged - Makes the screen read the camera again.
 * @param identifier - The camera's label, for the text of an edit made meanwhile.
 */
async function answerRefusedAct(
  failed: FailedCall,
  read: () => Promise<OperationResult<'/field_register/get_undo_refusal'>>,
  onRefused: (refusal: Schemas['UndoRefusal']) => void,
  onFailure: (failure: string) => void,
  onCameraChanged: () => void,
  identifier: string,
): Promise<void> {
  const exception = exceptionOf(failed);
  if (exception === undefined) {
    onFailure(failureText(failed));
    return;
  }
  // Nothing changed, and the camera did change meanwhile, so the history reads again.
  onCameraChanged();
  if (!REFUSED_FOR_A_DEPLOYMENT.has(exception)) {
    onFailure(TEXTS.lastEventChanged(identifier));
    return;
  }
  const refusal = await read();
  if (refusal.outcome === CallOutcome.Done) {
    onRefused(refusal.answer);
  } else {
    onFailure(failureText(refusal));
  }
}

/**
 * The dialog that undoes the camera's last event that stands (V5).
 *
 * PACHA first checks E9, then E8, then V7; the dialog shows the refusal, or the sentence of what
 * the undo changes, with the newer deployment it deletes (V7) and the offer to change a
 * retrieval's result instead (D-624, D-625, D-626). The preview names the event, whose day the
 * dialog reads from the camera's history.
 */
export function UndoDialog({
  member,
  camera,
  events,
  onClose,
  onDone,
  onDialog,
  onCameraChanged,
}: CameraActProps & {
  readonly events: readonly CameraEventView[];
  readonly onDialog: (dialog: CameraDialog) => void;
}): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [refusedLater, setRefusedLater] = useState<Schemas['UndoRefusal'] | undefined>();
  const asked = { coordinator: member, camera: camera.camera };
  const view = useLoaded<UndoView>(async () => {
    const preview = await api.call('/field_register/get_undo_preview', asked);
    if (preview.outcome === CallOutcome.Done) {
      return { kind: 'ready', value: { kind: 'preview', preview: preview.answer } };
    }
    if (exceptionOf(preview) === undefined) {
      return { kind: 'failed', message: failureText(preview) };
    }
    const refusal = await api.call('/field_register/get_undo_refusal', asked);
    return refusal.outcome === CallOutcome.Done
      ? { kind: 'ready', value: { kind: 'refused', refusal: refusal.answer } }
      : { kind: 'failed', message: failureText(refusal) };
  }, camera.camera);
  let shown: UndoView | undefined;
  if (refusedLater !== undefined) {
    shown = { kind: 'refused', refusal: refusedLater };
  } else if (view.kind === 'ready') {
    shown = view.value;
  }
  const preview = shown?.kind === 'preview' ? shown.preview : undefined;
  const send = async (): Promise<void> => {
    if (preview === undefined) {
      return;
    }
    const result = await act.run(() =>
      api.call('/field_register/undo_last_camera_event', { ...asked, event: preview.event }),
    );
    if (result.outcome === CallOutcome.Done) {
      onDone({
        notice: TEXTS.undone(camera.identifier, STATE_LABELS[preview.returns_to_state]),
      });
      return;
    }
    await answerRefusedAct(
      result,
      () => api.call('/field_register/get_undo_refusal', asked),
      setRefusedLater,
      act.setFailure,
      onCameraChanged,
      camera.identifier,
    );
  };
  let offer = false;
  if (shown !== undefined) {
    offer =
      shown.kind === 'preview'
        ? shown.preview.offers_result_change
        : shown.refusal.offers_result_change;
  }
  const refused = shown?.kind === 'refused';
  // A refusal names no event, so the refused undo takes its title from the history, as frame
  // 693:95465 does.
  const standing = refusedUndoEvent(events);
  let named: { readonly kind: CameraEventKind; readonly day: string | undefined } | undefined;
  if (preview !== undefined) {
    named = { kind: preview.event_kind, day: eventWithId(events, preview.event)?.date };
  } else if (refused && standing !== undefined) {
    named = { kind: standing.kind, day: standing.date };
  }
  let title: string = TEXTS.undoLast;
  if (named !== undefined) {
    title = TEXTS.undoTitle(EVENT_TEXTS[named.kind].label, camera.identifier);
  } else if (refused) {
    title = TEXTS.undoTitleOfLast(camera.identifier);
  }
  return (
    <DialogFrame
      onClose={onClose}
      title={title}
      description={TEXTS.undoDescription(named?.day)}
      icon={<Glyph name="arrow-u-up-left" />}
    >
      <form
        className="dialog__form camera-dialog__form"
        onSubmit={(event: SyntheticEvent) => {
          event.preventDefault();
          void send();
        }}
      >
        {view.kind === 'loading' ? <p className="cameras__loading">{TEXTS.loading}</p> : null}
        {view.kind === 'failed' ? <FailureBanner message={view.message} /> : null}
        {shown?.kind === 'refused' ? (
          <RefusalContent camera={camera} refusal={shown.refusal} act="undo" />
        ) : null}
        {preview === undefined ? null : (
          <UndoSentences
            camera={camera}
            eventLabel={EVENT_TEXTS[preview.event_kind].label}
            preview={preview}
          />
        )}
        {offer ? (
          <ResultOffer
            refused={refused}
            retrieval={retrievalWords(camera, named)}
            onChange={() => {
              onDialog({ kind: 'change-result', camera });
            }}
          />
        ) : null}
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={
            preview === undefined || act.failure !== undefined ? undefined : TEXTS.undoConfirm
          }
          confirmIcon={<Glyph name="arrow-u-up-left" />}
          closeLabel={refused ? TEXTS.close : TEXTS.cancel}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}

/**
 * Draws the offer of frames 691:94529 and 693:95465 in a panel of its own: when only the
 * retrieval's result was wrong, a change of result keeps the retrieval (D-626, D-636).
 *
 * Beside a possible undo, the offer is a dashed panel with a soft button (691:94529). Once the
 * undo is refused, the change is the dialog's one way forward, so frame 693:95465 paints the
 * panel amber and makes its button the primary action. The text opens with the retrieval and its
 * day, as frame 691:94529 writes «RIV 210 se retiró el 14 oct 2026 con «Retiro, funciona».».
 */
function ResultOffer({
  refused,
  retrieval,
  onChange,
}: {
  readonly refused: boolean;
  readonly retrieval: string | undefined;
  readonly onChange: () => void;
}): ReactNode {
  const text = refused ? TEXTS.offerRefusedText : TEXTS.offerText;
  return (
    <section
      className={`camera-dialog__offer${refused ? ' camera-dialog__offer--refused' : ''}`}
      aria-labelledby="camera-result-offer"
    >
      <h3 id="camera-result-offer" className="camera-dialog__offer-title">
        {refused ? TEXTS.offerRefusedTitle : TEXTS.offerTitle}
      </h3>
      <p className="camera-dialog__text">
        {retrieval === undefined ? text : `${retrieval} ${text}`}
      </p>
      <div className="camera-dialog__buttons">
        <Button
          variant={refused ? ButtonVariant.Primary : ButtonVariant.Soft}
          icon={<Glyph name="arrows-clockwise" />}
          onClick={onChange}
        >
          {TEXTS.changeResult}
        </Button>
      </div>
    </section>
  );
}

// The sentence that names the retrieval whose result the offer changes, such as «RIV 205 se
// retiró el 2 jun 2026 con «Retiro con falla».», or none while its day is not on this computer.
// The core offers the change only for a retrieval (UC-12 V8.1), so the event is one.
function retrievalWords(
  camera: CameraSummary,
  named: { readonly kind: CameraEventKind; readonly day: string | undefined } | undefined,
): string | undefined {
  if (named?.day === undefined) {
    return undefined;
  }
  return TEXTS.offerRetrieval(camera.identifier, named.day, EVENT_TEXTS[named.kind].label);
}

function UndoSentences({
  camera,
  eventLabel,
  preview,
}: {
  readonly camera: CameraSummary;
  readonly eventLabel: string;
  readonly preview: Schemas['UndoPreview'];
}): ReactNode {
  const newer = preview.newer_deployment;
  return (
    <div className="camera-dialog__sentences">
      <p className="camera-dialog__lead">
        {TEXTS.undoReturns(camera.identifier, STATE_LABELS[preview.returns_to_state], eventLabel)}
      </p>
      <ul className="camera-dialog__list">
        {preview.reopens_deployment ? <li>{TEXTS.undoReopens}</li> : null}
        {preview.nights_returned_to_effort === null ? null : (
          <li>{TEXTS.undoNights(preview.nights_returned_to_effort)}</li>
        )}
        {newer === null ? null : <li>{TEXTS.undoNewer(...deploymentWords(newer))}</li>}
      </ul>
      <p className="camera-dialog__hint">{TEXTS.undoKeeps}</p>
    </div>
  );
}

// What the change of result shows: the sentence of what changes, or the refusal of E9.
type ResultView =
  | { readonly kind: 'preview'; readonly preview: Schemas['ResultChangePreview'] }
  | { readonly kind: 'refused'; readonly refusal: Schemas['UndoRefusal'] };

/**
 * The dialog that changes the result of the camera's retrieval, working to failed or the
 * reverse (V8): the camera's state follows, and the period without work comes or goes with its
 * nights (D-626, D-666, D-784).
 */
export function ChangeResultDialog({
  member,
  camera,
  onClose,
  onDone,
  onCameraChanged,
}: CameraActProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [refusedLater, setRefusedLater] = useState<Schemas['UndoRefusal'] | undefined>();
  const asked = { coordinator: member, camera: camera.camera };
  const view = useLoaded<ResultView>(async () => {
    const preview = await api.call('/field_register/get_result_change_preview', asked);
    if (preview.outcome === CallOutcome.Done) {
      return { kind: 'ready', value: { kind: 'preview', preview: preview.answer } };
    }
    if (exceptionOf(preview) === undefined) {
      return { kind: 'failed', message: failureText(preview) };
    }
    const refusal = await api.call('/field_register/get_undo_refusal', asked);
    return refusal.outcome === CallOutcome.Done
      ? { kind: 'ready', value: { kind: 'refused', refusal: refusal.answer } }
      : { kind: 'failed', message: failureText(refusal) };
  }, camera.camera);
  let shown: ResultView | undefined;
  if (refusedLater !== undefined) {
    shown = { kind: 'refused', refusal: refusedLater };
  } else if (view.kind === 'ready') {
    shown = view.value;
  }
  const preview = shown?.kind === 'preview' ? shown.preview : undefined;
  const send = async (): Promise<void> => {
    if (preview === undefined) {
      return;
    }
    const result = await act.run(() =>
      api.call('/field_register/change_retrieval_result', {
        ...asked,
        event: preview.event,
        result: preview.new_result,
      }),
    );
    if (result.outcome === CallOutcome.Done) {
      onDone({ notice: TEXTS.resultChanged(camera.identifier, STATE_LABELS[preview.new_state]) });
      return;
    }
    await answerRefusedAct(
      result,
      () => api.call('/field_register/get_undo_refusal', asked),
      setRefusedLater,
      act.setFailure,
      onCameraChanged,
      camera.identifier,
    );
  };
  const refused = shown?.kind === 'refused';
  return (
    <DialogFrame
      onClose={onClose}
      title={TEXTS.resultTitle(camera.identifier)}
      description={TEXTS.resultDescription}
      icon={<Glyph name="arrows-clockwise" />}
    >
      <form
        className="dialog__form camera-dialog__form"
        onSubmit={(event: SyntheticEvent) => {
          event.preventDefault();
          void send();
        }}
      >
        {view.kind === 'loading' ? <p className="cameras__loading">{TEXTS.loading}</p> : null}
        {view.kind === 'failed' ? <FailureBanner message={view.message} /> : null}
        {shown?.kind === 'refused' ? (
          <RefusalContent camera={camera} refusal={shown.refusal} act="change" />
        ) : null}
        {preview === undefined ? null : (
          <div className="camera-dialog__sentences">
            <p className="camera-dialog__lead">
              {TEXTS.resultChange(
                camera.identifier,
                STATE_LABELS[camera.state],
                STATE_LABELS[preview.new_state],
              )}
            </p>
            <ul className="camera-dialog__list">
              {preview.nights_leaving_effort === null ? null : (
                <li>{TEXTS.resultLeave(preview.nights_leaving_effort)}</li>
              )}
              {preview.nights_returning_to_effort === null ? null : (
                <li>{TEXTS.resultReturn(preview.nights_returning_to_effort)}</li>
              )}
            </ul>
            <p className="camera-dialog__hint">{TEXTS.resultKeeps}</p>
          </div>
        )}
        <FailureBanner message={act.failure} />
        <DialogActions
          confirmLabel={
            preview === undefined || act.failure !== undefined ? undefined : TEXTS.resultConfirm
          }
          confirmIcon={<Glyph name="arrows-clockwise" />}
          closeLabel={refused ? TEXTS.close : TEXTS.cancel}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}
