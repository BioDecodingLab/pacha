/**
 * The three dialogs that a save can open: the clash of dates (UC-13 E2, frame 237:34117), the
 * choice of the previous deployment of a station (UC-13 V1, frame 867:111323) and the offer of
 * an Epicollect entry that waits (UC-13 E15, frame 870:112150). The dialog of a visit shows the
 * offer too, inside its own window.
 *
 * All of them reuse the frame of the cameras' dialogs, which keeps the design system's dialog look and
 * the focus rules of Radix (D-1106).
 */

import { type ReactNode, useState } from 'react';

import { type PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome, type OperationAnswer } from '../../api/local-api.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import type { components } from '../../../shared/api/schema.ts';
import {
  DialogFrame,
  type DialogFrameProps,
  FailureBanner,
  useAct,
} from '../cameras/CameraDialogs.tsx';
import { formatDay } from '../surveys/texts.ts';
import { type DeploymentSummary, deploymentName, formatDayHere } from './deployment-view.ts';
import { failureText } from './failure.ts';
import { CHECK_TEXTS, dateConflictText, ENTRY_OFFER_TEXTS, PREVIOUS_TEXTS } from './texts.ts';
import '../cameras/cameras.css';
import './deployments.css';

type DateConflicts = OperationAnswer<'/field_register/list_date_conflicts'>;

/** What the dialog of a clash of dates shows. */
export interface ConflictDialogProps {
  /** The clashes that the core named. */
  readonly conflicts: DateConflicts;
  /** The names of the cameras by identifier, to name the other deployment of an overlap. */
  readonly cameraName: (camera: string | null) => string | undefined;
  /** Closes the dialog and gives the form back to the person. */
  readonly onClose: () => void;
}

/**
 * Says which dates clash, one sentence for each, and gives the form back (UC-13 E2).
 *
 * @param props - The clashes, the camera names and the handler.
 * @returns The dialog.
 */
export function ConflictDialog({ conflicts, cameraName, onClose }: ConflictDialogProps): ReactNode {
  return (
    <DialogFrame
      onClose={onClose}
      title={CHECK_TEXTS.dateConflictsTitle}
      description={CHECK_TEXTS.dateConflictsDescription}
      icon={<Glyph name="warning" />}
    >
      <ul className="deployments__conflicts">
        {conflicts.map((conflict, index) => (
          <li key={`${conflict.kind}-${String(index)}`}>
            {conflictSentence(conflict, cameraName)}
          </li>
        ))}
      </ul>
      <ActionBar placement={ActionBarPlacement.Dialog}>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="arrow-left" />}
          onClick={onClose}
        >
          {CHECK_TEXTS.dateConflictsBack}
        </Button>
      </ActionBar>
    </DialogFrame>
  );
}

/**
 * Words one clash of dates with the other deployment of an overlap (UC-13 E2.1).
 *
 * @param conflict - The clash that the core named.
 * @param cameraName - The names of the cameras by identifier.
 * @returns The sentence.
 */
export function conflictSentence(
  conflict: DateConflicts[number],
  cameraName: (camera: string | null) => string | undefined,
): string {
  const other = conflict.conflicting_deployment;
  const where =
    other === null
      ? undefined
      : `${deploymentName(other.code, cameraName(other.camera))} (${periodOf(other)})`;
  return dateConflictText(conflict.kind, where);
}

function periodOf(deployment: DeploymentSummary): string {
  const end = deployment.end === null ? 'en curso' : formatDayHere(deployment.end);
  return `${formatDayHere(deployment.start)} – ${end}`;
}

/** What the dialog of the previous deployment shows and does. */
export interface PreviousDialogProps {
  /** The coordinator who joins the deployments. */
  readonly member: PersonId;
  /** The new deployment's identifier. */
  readonly deployment: string;
  /** The deployment of the station that ended last before the new one, which PACHA proposes. */
  readonly proposed: DeploymentSummary;
  /** The station's other deployments, for naming another. */
  readonly stationDeployments: readonly DeploymentSummary[];
  /** The names of the cameras by identifier. */
  readonly cameraName: (camera: string | null) => string | undefined;
  /** Ends the step with the text of a notice, or none when the deployment stays alone. */
  readonly onDone: (notice: string) => void;
}

function describe(
  deployment: DeploymentSummary,
  cameraName: (camera: string | null) => string | undefined,
): string {
  const camera = cameraName(deployment.camera) ?? '';
  const code = deployment.code ?? '';
  return deployment.end === null
    ? PREVIOUS_TEXTS.stillOpen(code, camera)
    : PREVIOUS_TEXTS.ended(code, camera, formatDayHere(deployment.end));
}

/**
 * Proposes the station's deployment that ended last as the previous one, and joins the two
 * after the coordinator confirms it or names another (UC-13 V1.2 to V1.4).
 *
 * @param props - The new deployment, the proposal, the station's deployments and the handler.
 * @returns The dialog.
 */
export function PreviousDialog({
  member,
  deployment,
  proposed,
  stationDeployments,
  cameraName,
  onDone,
}: PreviousDialogProps): ReactNode {
  const api = useLocalApi();
  const act = useAct();
  const [chosen, setChosen] = useState(proposed.deployment);
  const options = stationDeployments.map((candidate) => ({
    value: candidate.deployment,
    label: describe(candidate, cameraName),
  }));
  const skip = (): void => {
    onDone(PREVIOUS_TEXTS.skipped);
  };
  const join = (): void => {
    void act.run(async () => {
      const joined = await api.call('/field_register/join_deployment_group', {
        coordinator: member,
        deployment,
        previous: chosen,
      });
      if (joined.outcome !== CallOutcome.Done) {
        act.setFailure(failureText(joined));
        return;
      }
      // UC-13 V1.4: the group shows both deployments, their recording time added up and the
      // time between them left out of the effort.
      const group = await api.call('/field_register/get_deployment_group', {
        coordinator: member,
        deployment,
      });
      onDone(
        group.outcome === CallOutcome.Done
          ? PREVIOUS_TEXTS.joinedWith(
              group.answer.recording_nights,
              group.answer.nights_between_not_counted,
            )
          : PREVIOUS_TEXTS.joined,
      );
    });
  };
  return (
    <DialogFrame
      onClose={skip}
      title={PREVIOUS_TEXTS.title}
      description={PREVIOUS_TEXTS.description}
      icon={<Glyph name="merge" />}
      wide
    >
      <div className="deployments__previous">
        <FailureBanner message={act.failure} />
        <SelectField
          label={PREVIOUS_TEXTS.proposed}
          options={options}
          value={chosen}
          onValueChange={setChosen}
          placeholder={PREVIOUS_TEXTS.otherPlaceholder}
        />
      </div>
      <ActionBar placement={ActionBarPlacement.Dialog}>
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={skip}>
          {PREVIOUS_TEXTS.skip}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="merge" />}
          busy={act.busy}
          onClick={join}
        >
          {PREVIOUS_TEXTS.join}
        </Button>
      </ActionBar>
    </DialogFrame>
  );
}

/** What the offer of an Epicollect entry that waits names and does. */
export interface EntryOffer {
  /** What she typed: the placement of a new deployment, or a visit of one. */
  readonly action: components['schemas']['VisitAction'];
  /** The camera's identifier, as she reads it. */
  readonly camera: string;
  /** The station's place, as she reads it. */
  readonly place: string;
  /** The day at the place, written year-month-day. */
  readonly day: string;
  /** Goes back to what she typed, which PACHA does not save (E15.2). */
  readonly onCorrect: () => void;
  /** Opens the import of the field register from that day (E15.2, V9). */
  readonly onRegister: () => void;
}

/**
 * Gives the title, the line, the icon and the closing of the offer's dialog.
 *
 * Closing the dialog corrects, so no way out of it saves what she typed (E15.2).
 *
 * @param offer - The offer.
 * @returns The properties of the dialog's frame.
 */
export function entryOfferFrame(offer: EntryOffer): Omit<DialogFrameProps, 'children'> {
  const { placementTitle, visitTitle, subjects } = ENTRY_OFFER_TEXTS;
  return {
    title: offer.action === 'placement' ? placementTitle : visitTitle,
    description: ENTRY_OFFER_TEXTS.offer(
      subjects[offer.action],
      offer.camera,
      offer.place,
      formatDay(offer.day),
    ),
    icon: <Glyph name="copy" />,
    onClose: offer.onCorrect,
  };
}

/**
 * Says that PACHA never saves a visit twice, over the two ways out of the offer (E15.2).
 *
 * @param props - The offer.
 * @returns The content of the offer's dialog.
 */
export function EntryOfferBody({ onCorrect, onRegister }: EntryOffer): ReactNode {
  return (
    <div className="deployments__offer">
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {ENTRY_OFFER_TEXTS.neverTwice}
      </Banner>
      <ActionBar placement={ActionBarPlacement.Screen}>
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="pencil" />} onClick={onCorrect}>
          {CHECK_TEXTS.fix}
        </Button>
        <Button variant={ButtonVariant.Primary} icon={<Glyph name="check" />} onClick={onRegister}>
          {ENTRY_OFFER_TEXTS.register}
        </Button>
      </ActionBar>
    </div>
  );
}

/**
 * Offers the Epicollect entry that waits instead of the save of a new deployment (E15.1).
 *
 * @param props - The offer.
 * @returns The dialog.
 */
export function EntryOfferDialog(offer: EntryOffer): ReactNode {
  return (
    <DialogFrame {...entryOfferFrame(offer)}>
      <EntryOfferBody {...offer} />
    </DialogFrame>
  );
}
