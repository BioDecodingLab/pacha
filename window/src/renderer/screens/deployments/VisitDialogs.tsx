/**
 * The dialogs of what the team found in the field: a visit that never reached Epicollect (frame
 * 786:104945; UC-13 V11) and a card among several that was lost or cannot be read (V12). A
 * visit that waits in Epicollect is offered for registration instead of saved (E15).
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { FailedCall } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SegmentedControl, SegmentLayout } from '../../components/SegmentedControl.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { exceptionOf } from '../cameras/calls.ts';
import { DialogActions, DialogFrame, FailureBanner, useAct } from '../cameras/CameraDialogs.tsx';
import { type ActDialogProps, refusalText, submitted, Labelled } from './act-dialog.tsx';
import { CARD_PROBLEM_TEXTS, HAND_VISIT_TEXTS as TEXTS } from './act-texts.ts';
import { cardIdOf, cardsTakenOut, type HandAction, momentOf } from './act-view.ts';
import { dateConflictsText, type Names, unavailableCameraText } from './change-refusal.ts';
import { formatDayHere, parseNumber, parseOffsetMinutes } from './deployment-view.ts';
import { checkRegistration } from './registration.ts';
import { type EntryOffer, EntryOfferBody, entryOfferFrame } from './SaveDialogs.tsx';
import { VISIT_TEXTS } from './texts.ts';

const NEW_PLACE = 'new';

/** What the visit dialog takes besides what every act does. */
export interface VisitDialogProps extends ActDialogProps, Names {
  /** Why the stations could not be read, which leaves a relocation without its choices. */
  readonly stationsFailure?: string | undefined;
  /** Opens the register's import for an entry of the visit's day (UC-13 E15). */
  readonly onRegisterEntry: (day: string) => void;
}

type Answer = 'none' | 'yes' | 'no';

/**
 * Records by hand a visit that no Epicollect entry reported (UC-13 V11.1, D-665).
 *
 * @param props - The deployment, the cameras, the stations and the handlers.
 * @returns The dialog.
 */
export function VisitDialog({
  member,
  detail,
  name,
  camera,
  cameras,
  stations,
  stationsFailure,
  onClose,
  onDone,
  onRegisterEntry,
}: VisitDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const offset = parseOffsetMinutes(detail.utc_offset);
  const [action, setAction] = useState<HandAction>('revision');
  const [moment, setMoment] = useState('');
  const [on, setOn] = useState<'yes' | 'no'>('yes');
  const [cardOut, setCardOut] = useState('');
  const [cardIn, setCardIn] = useState('');
  const [brought, setBrought] = useState<string | undefined>();
  const [station, setStation] = useState<string | undefined>();
  const [place, setPlace] = useState({ code: '', name: '', latitude: '', longitude: '' });
  const [clockWrong, setClockWrong] = useState<Answer>('none');
  const [clockShowed, setClockShowed] = useState('');
  const [problem, setProblem] = useState<string | undefined>();
  // The visit that was looked up, while an entry of Epicollect that waits holds it.
  const [waiting, setWaiting] = useState<Pick<EntryOffer, 'action' | 'place' | 'day'>>();
  const relocation = action === 'relocation';
  const newPlace = relocation && station === NEW_PLACE;
  // Only an Active deployment can end again, so an ended one takes only a missed revision.
  const active = detail.state === 'Active';
  const choices = active
    ? (['revision', 'retrieval', 'swap', 'relocation'] as const)
    : (['revision'] as const);

  const newStation = () => {
    const latitude = parseNumber(place.latitude);
    const longitude = parseNumber(place.longitude);
    return place.code.trim() === '' ||
      place.name.trim() === '' ||
      latitude === undefined ||
      longitude === undefined
      ? undefined
      : {
          code: place.code.trim(),
          location_name: place.name.trim(),
          coordinates: { latitude, longitude },
        };
  };

  const placeOf = (asked: string): string => {
    if (asked === detail.station) {
      return detail.place.location_name ?? detail.place.code;
    }
    const listed = stations.find((item) => item.station === asked);
    return listed?.locationName ?? listed?.code ?? '';
  };

  const invalid = (): string | undefined => {
    if (moment === '') {
      return TEXTS.needsMoment;
    }
    if (action === 'swap' && brought === undefined) {
      return TEXTS.needsBrought;
    }
    if (relocation && station === undefined) {
      return TEXTS.needsStation;
    }
    return newPlace && newStation() === undefined ? TEXTS.needsNewStation : undefined;
  };

  // UC-13 E1.1 and E2.1: a camera that cannot go out is named with its state, and a date that
  // clashes is named with what it clashes with.
  const refusal = async (failed: FailedCall, moment: string): Promise<string> => {
    const exception = exceptionOf(failed);
    if (exception === 'CameraNotAvailable' && action === 'swap' && brought !== undefined) {
      return unavailableCameraText(api, member, brought, cameras);
    }
    return exception === 'DatesConflict'
      ? dateConflictsText(
          api,
          member,
          {
            camera: detail.camera,
            deployment: detail.deployment,
            start: null,
            end: null,
            visit_moment: moment,
          },
          cameras,
        )
      : refusalText(failed);
  };

  const send = async (): Promise<void> => {
    const found = invalid();
    setProblem(found);
    if (found !== undefined) {
      return;
    }
    await act.run(async () => {
      // UC-13 E15.1: PACHA says where the visit already is before it saves it. An entry of a
      // relocation starts a deployment at the new point (V9.2), and a new station holds none.
      const asked = relocation ? (newPlace ? undefined : station) : detail.station;
      let unlooked = false;
      if (asked !== undefined) {
        const day = moment.slice(0, 10);
        const found = await checkRegistration(
          api,
          member,
          { camera: detail.camera, station: asked, day, action },
          offset,
        );
        if (found.kind === 'stopped') {
          act.setFailure(found.message);
          return;
        }
        if (found.kind === 'waiting') {
          setWaiting({ action, place: placeOf(asked), day });
          return;
        }
        unlooked = found.kind === 'unlooked';
      }
      const idOf = async (label: string): Promise<string | null> =>
        label.trim() === '' ? null : await cardIdOf(label.trim());
      const at = momentOf(moment, offset) ?? '';
      const recorded = await api.call('/field_register/add_visit_by_hand', {
        coordinator: member,
        deployment: detail.deployment,
        visit: {
          action,
          moment: at,
          camera_on: on === 'yes',
          card_out: await idOf(cardOut),
          card_in: await idOf(cardIn),
          camera_brought: action === 'swap' ? (brought ?? null) : null,
          station: relocation && !newPlace ? (station ?? null) : null,
          new_station: newPlace ? (newStation() ?? null) : null,
          clock_found_wrong: clockWrong === 'none' ? null : clockWrong === 'yes',
          // A time typed before she changed her answer is not sent.
          camera_time_before_correction:
            clockWrong === 'yes' ? momentOf(clockShowed, offset) : null,
        },
      });
      if (recorded.outcome === CallOutcome.Done) {
        onDone({ notice: unlooked ? `${TEXTS.saved} ${TEXTS.unlooked}` : TEXTS.saved });
        return;
      }
      act.setFailure(await refusal(recorded, at));
    });
  };

  const text = (
    label: string,
    value: string,
    change: (next: string) => void,
    type = 'text',
  ): ReactNode => (
    <TextField
      label={label}
      type={type}
      value={value}
      onChange={(event) => {
        change(event.target.value);
        setProblem(undefined);
      }}
    />
  );
  const offer: EntryOffer | undefined =
    waiting === undefined
      ? undefined
      : {
          ...waiting,
          camera,
          onCorrect: () => {
            setWaiting(undefined);
          },
          onRegister: () => {
            onClose();
            onRegisterEntry(waiting.day);
          },
        };
  // One frame holds the form and the offer, so that closing it gives the focus back to the
  // button that opened the visit (D-1106), and the fields keep what she typed (E15.2).
  const frame =
    offer === undefined
      ? {
          onClose,
          title: TEXTS.title,
          description: `${name} · ${TEXTS.intro}`,
          icon: <Glyph name="plus" />,
          wide: true,
        }
      : entryOfferFrame(offer);
  const form = (
    <form className="deployments__dialog-form" onSubmit={submitted(send)} noValidate>
      <div className="deployments__fields">
        <div className="deployments__pair">
          <SelectField<HandAction>
            label={TEXTS.action}
            value={action}
            options={choices.map((value) => ({
              value,
              label: TEXTS.actions[value],
            }))}
            onValueChange={(chosen) => {
              setAction(chosen);
              setProblem(undefined);
              act.setFailure(undefined);
            }}
          />
          {text(TEXTS.moment, moment, setMoment, 'datetime-local')}
        </div>
        <Labelled label={TEXTS.on} wide>
          <SegmentedControl<'yes' | 'no'>
            label={TEXTS.on}
            layout={SegmentLayout.Equal}
            value={on}
            onValueChange={setOn}
            options={[
              { value: 'yes', label: TEXTS.yes },
              { value: 'no', label: TEXTS.no },
            ]}
          />
        </Labelled>
        <div className="deployments__pair">
          {text(TEXTS.cardOut, cardOut, setCardOut)}
          {text(TEXTS.cardIn, cardIn, setCardIn)}
        </div>
        <p className="deployments__outside">{TEXTS.cardsHint}</p>
        {action === 'swap' ? (
          <SelectField
            label={TEXTS.brought}
            value={brought}
            options={cameras
              .filter((item) => item.state === 'Registered')
              .map((item) => ({ value: item.camera, label: item.identifier }))}
            onValueChange={(chosen) => {
              setBrought(chosen);
              setProblem(undefined);
            }}
          />
        ) : null}
        {relocation ? (
          <SelectField
            label={TEXTS.station}
            value={station}
            options={[
              ...stations
                .filter((item) => item.station !== detail.station)
                .map((item) => ({ value: item.station, label: item.code })),
              { value: NEW_PLACE, label: TEXTS.otherStation },
            ]}
            onValueChange={(chosen) => {
              setStation(chosen);
              setProblem(undefined);
            }}
          />
        ) : null}
        {newPlace ? (
          <div className="deployments__quad">
            {text(TEXTS.code, place.code, (code) => {
              setPlace({ ...place, code });
            })}
            {text(TEXTS.place, place.name, (next) => {
              setPlace({ ...place, name: next });
            })}
            {text(TEXTS.latitude, place.latitude, (latitude) => {
              setPlace({ ...place, latitude });
            })}
            {text(TEXTS.longitude, place.longitude, (longitude) => {
              setPlace({ ...place, longitude });
            })}
          </div>
        ) : null}
        <Labelled label={TEXTS.clockWrong}>
          <SegmentedControl<Answer>
            label={TEXTS.clockWrong}
            value={clockWrong}
            onValueChange={setClockWrong}
            options={[
              { value: 'none', label: TEXTS.noAnswer },
              { value: 'yes', label: TEXTS.yes },
              { value: 'no', label: TEXTS.no },
            ]}
          />
        </Labelled>
        {clockWrong === 'yes'
          ? text(TEXTS.clockShowed, clockShowed, setClockShowed, 'datetime-local')
          : null}
      </div>
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {active ? TEXTS.after[action](camera) : TEXTS.pastRevision}
      </Banner>
      <FailureBanner message={problem ?? act.failure ?? stationsFailure} />
      <DialogActions
        confirmLabel={TEXTS.confirm}
        confirmIcon={<Glyph name="check-circle" />}
        busy={act.busy}
      />
    </form>
  );
  return (
    <DialogFrame {...frame}>
      {offer === undefined ? form : <EntryOfferBody {...offer} />}
    </DialogFrame>
  );
}

/**
 * Records that one of the cards taken out was lost or cannot be read (UC-13 V12.1, D-668).
 *
 * @param props - The deployment and the handlers.
 * @returns The dialog.
 */
export function CardProblemDialog({
  member,
  detail,
  name,
  onClose,
  onDone,
}: ActDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const cards = cardsTakenOut(detail);
  const [card, setCard] = useState<string | undefined>();
  const [problem, setProblem] = useState<'lost' | 'unreadable'>('unreadable');
  const [reason, setReason] = useState('');
  const [missing, setMissing] = useState<string | undefined>();
  const send = async (): Promise<void> => {
    if (card === undefined || reason.trim() === '') {
      setMissing(
        card === undefined ? CARD_PROBLEM_TEXTS.needsCard : CARD_PROBLEM_TEXTS.needsReason,
      );
      return;
    }
    setMissing(undefined);
    await act.run(async () => {
      const recorded = await api.call('/media/record_card_problem', {
        coordinator: member,
        card,
        problem,
        reason: reason.trim(),
      });
      if (recorded.outcome === CallOutcome.Done) {
        onDone({ notice: CARD_PROBLEM_TEXTS.saved });
      } else {
        act.setFailure(refusalText(recorded));
      }
    });
  };
  return (
    <DialogFrame
      onClose={onClose}
      title={CARD_PROBLEM_TEXTS.title}
      description={`${name} · ${CARD_PROBLEM_TEXTS.description}`}
      icon={<Glyph name="warning" />}
    >
      <form className="deployments__dialog-form" onSubmit={submitted(send)} noValidate>
        <div className="deployments__fields">
          <SelectField
            label={CARD_PROBLEM_TEXTS.card}
            value={card}
            options={cards.map((item) => ({
              value: item.card,
              label: CARD_PROBLEM_TEXTS.option(
                formatDayHere(item.moment),
                VISIT_TEXTS[item.action].toLowerCase(),
              ),
            }))}
            onValueChange={(chosen) => {
              setCard(chosen);
              setMissing(undefined);
            }}
          />
          <Labelled label={CARD_PROBLEM_TEXTS.what}>
            <SegmentedControl<'lost' | 'unreadable'>
              label={CARD_PROBLEM_TEXTS.what}
              value={problem}
              onValueChange={setProblem}
              options={[
                { value: 'unreadable', label: CARD_PROBLEM_TEXTS.unreadable },
                { value: 'lost', label: CARD_PROBLEM_TEXTS.lost },
              ]}
            />
          </Labelled>
          <TextField
            label={CARD_PROBLEM_TEXTS.reason}
            value={reason}
            onChange={(event) => {
              setReason(event.target.value);
              setMissing(undefined);
            }}
          />
        </div>
        <FailureBanner message={missing ?? act.failure} />
        <DialogActions
          confirmLabel={CARD_PROBLEM_TEXTS.confirm}
          confirmIcon={<Glyph name="check-circle" />}
          busy={act.busy}
        />
      </form>
    </DialogFrame>
  );
}
