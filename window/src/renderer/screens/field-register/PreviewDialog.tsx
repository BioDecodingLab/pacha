/**
 * What an import would record, with her choices, before she confirms it (UC-13 V6, V9, E14,
 * frame 61:6425). Nothing changes until she confirms (D-363).
 */

import { type ReactNode, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { DoubtControls } from './DoubtControls.tsx';
import { ACTION_LABELS, TEXTS } from './texts.ts';
import {
  type Answer,
  type Built,
  choiceOf,
  confirmable,
  correctionsOf,
  counted,
  dayAt,
  type Doubt,
  endsAtLastPhoto,
  type Grouped,
  groupingsOf,
  withChoice,
  KEEP_NEW,
  type Listed,
  offsetSuffix,
  type Preview,
  resolutionsOf,
} from './view.ts';
import type { components } from '../../../shared/api/schema.ts';
import { formatMomentAt, offsetLabel } from '../deployments/deployment-view.ts';

type Confirmation = components['schemas']['ImportConfirmation'];

export interface PreviewDialogProps {
  readonly preview: Preview;
  /** Where the entries come from, such as «Del 1 ene 2025 al 31 dic 2025». */
  readonly source: string;
  /** The offset of the import's zone, in minutes. */
  readonly offset: number;
  readonly cameras: readonly Listed[];
  readonly stations: readonly Listed[];
  readonly deleted: readonly Listed[];
  /** The recorded deployments that hold media, whose last photo can end them. */
  readonly endable: ReadonlySet<string>;
  /** Whether a renamed question may keep every entry unread, which PACHA cannot tell. */
  readonly mayBeUnread: boolean;
  readonly listsFailed: boolean;
  /** The deployments that start out left out. */
  readonly leftOut: ReadonlySet<string>;
  readonly busy: boolean;
  readonly failure: string | undefined;
  readonly request: Confirmation['request'];
  readonly onClose: () => void;
  readonly onConfirm: (confirmation: Confirmation, deployments: readonly Built[]) => void;
}

// The core writes the moments of a recorded deployment in UTC, so each day is read at the
// import's offset.
function deploymentLine(built: Built, offset: number): string {
  const end = built.end === null ? TEXTS.rebuild.ongoing : dayAt(built.end, offset);
  return [
    // An entry that names no camera shows as one that lacks it (UC-13 E14).
    built.camera_label.trim() === '' ? TEXTS.preview.noCamera : built.camera_label,
    built.station_label,
    `${dayAt(built.start, offset)} – ${end}`,
    counted(built.visits.length, 'visita', 'visitas'),
  ].join(' · ');
}

// One deployment with its visits, which she checks against their entries (UC-13 V9.3), and
// whether this confirmation holds it, so a registered entry need not stop the others (E11).
function Deployment({
  built,
  offset,
  included,
  onInclude,
}: {
  readonly built: Built;
  readonly offset: number;
  readonly included: boolean;
  readonly onInclude: (included: boolean) => void;
}): ReactNode {
  const line = deploymentLine(built, offset);
  return (
    <>
      <p>{line}</p>
      <label className="register-include">
        <input
          type="checkbox"
          aria-label={TEXTS.preview.includeLabel(line)}
          checked={included}
          onChange={(event) => {
            onInclude(event.target.checked);
          }}
        />
        {TEXTS.preview.include}
      </label>
      <details>
        <summary>{TEXTS.preview.visits(counted(built.visits.length, 'visita', 'visitas'))}</summary>
        <ul>
          {built.visits.map((visit) => (
            <li key={visit.visit}>
              {`${ACTION_LABELS[visit.action]} · ${formatMomentAt(visit.moment, offset)}`}
            </li>
          ))}
        </ul>
      </details>
    </>
  );
}

// The choice of one group of spellings: its listed camera or station, or a new one.
function Grouping({
  grouping,
  value,
  onChange,
}: {
  readonly grouping: Grouped;
  readonly value: string;
  readonly onChange: (value: string) => void;
}): ReactNode {
  return (
    <SelectField
      label={grouping.spellings.join(', ')}
      options={[
        // A grouping that shares a name may take «new» from another, and must then show it.
        ...(grouping.mayBeNew || value === KEEP_NEW
          ? [{ value: KEEP_NEW, label: TEXTS.preview.asNew }]
          : []),
        ...(grouping.restorable === undefined
          ? []
          : [{ value: grouping.restorable, label: TEXTS.preview.restore }]),
        ...grouping.options.map((option) => ({ value: option.id, label: option.name })),
      ]}
      value={value}
      onValueChange={onChange}
    />
  );
}

/**
 * Draws the preview and confirms the deployments she can confirm.
 *
 * @param props - The preview, the register's lists and what confirming does.
 * @returns The dialog.
 */
export function PreviewDialog(props: PreviewDialogProps): ReactNode {
  const { preview, offset, endable, onClose } = props;
  const [answers, setAnswers] = useState<ReadonlyMap<string, Answer>>(new Map());
  const [chosen, setChosen] = useState<ReadonlyMap<string, string>>(new Map());
  const [leftOut, setLeftOut] = useState<ReadonlySet<string>>(props.leftOut);
  // A deployment carries its own doubts, a recorded one's among them, and each side of a swap
  // also carries the doubts of the other sides (UC-13 E14.1, rows FR7-3 and FRN-9).
  const clean = preview.deployments.filter((built) => built.doubts.length === 0);
  const doubtful = preview.deployments.filter((built) => built.doubts.length > 0);
  const confirmed = preview.deployments.filter(
    (built) => !leftOut.has(built.built_deployment) && confirmable(built.doubts, answers, endable),
  );
  const groupings = groupingsOf(preview, props.cameras, props.stations, props.deleted);
  // PACHA's new names and restores wait on top; the rest she opens to correct (D-789).
  const proposed = groupings.filter((one) => one.joined === undefined);
  const joined = groupings.filter((one) => !proposed.includes(one));
  const visits = preview.deployments.reduce((sum, built) => sum + built.visits.length, 0);
  const deployments = counted(preview.deployments.length, 'despliegue', 'despliegues');
  const onlyClean =
    confirmed.length === clean.length && clean.every((built) => confirmed.includes(built));
  const confirm = (): void => {
    const doubts: Doubt[] = confirmed.flatMap((built) => built.doubts);
    props.onConfirm(
      {
        request: props.request,
        confirmed_deployments: confirmed.map((built) => built.built_deployment),
        doubt_resolutions: resolutionsOf(doubts, answers, offsetSuffix(offset)),
        grouping_corrections: correctionsOf(groupings, chosen, confirmed),
      },
      confirmed,
    );
  };
  const deploymentOf = (built: Built): ReactNode => (
    <Deployment
      built={built}
      offset={offset}
      included={!leftOut.has(built.built_deployment)}
      onInclude={(included) => {
        const next = new Set(leftOut);
        if (included) {
          next.delete(built.built_deployment);
        } else {
          next.add(built.built_deployment);
        }
        setLeftOut(next);
      }}
    />
  );
  const groupingOf = (grouping: Grouped): ReactNode => (
    <Grouping
      key={grouping.key}
      grouping={grouping}
      value={choiceOf(grouping, chosen)}
      onChange={(value) => {
        setChosen(withChoice(groupings, chosen, grouping, value));
      }}
    />
  );
  const spellingCount = (groups: readonly { spellings: readonly string[] }[]): number =>
    groups.reduce((sum, group) => sum + group.spellings.length, 0);
  return (
    <FrameDialog
      width="table"
      onClose={onClose}
      title={TEXTS.preview.title(counted(visits, 'entrada', 'entradas'), deployments)}
      description={TEXTS.preview.description(props.source, offsetLabel(offset))}
      icon={<Glyph name="arrows-clockwise" />}
    >
      {preview.deployments.length === 0 ? <p>{TEXTS.preview.nothing}</p> : null}
      {props.mayBeUnread ? <p>{TEXTS.preview.mayBeUnread}</p> : null}
      {props.listsFailed ? <p role="alert">{TEXTS.preview.noLists}</p> : null}
      <dl className="register-facts">
        {clean.length === 0 ? null : (
          <>
            <dt>{TEXTS.preview.clean}</dt>
            <dd>
              <ul>
                {clean.map((built) => (
                  <li key={built.built_deployment}>{deploymentOf(built)}</li>
                ))}
              </ul>
            </dd>
          </>
        )}
        {doubtful.map((built) => (
          <div key={built.built_deployment} className="register-facts__row">
            <dt>{TEXTS.preview.doubt}</dt>
            <dd>
              {deploymentOf(built)}
              {built.doubts.map((doubt) => (
                <DoubtControls
                  key={doubt.doubt}
                  doubt={doubt}
                  answer={answers.get(doubt.doubt)}
                  lastPhoto={endsAtLastPhoto(doubt, endable)}
                  onAnswer={(answer) => {
                    setAnswers(new Map(answers).set(doubt.doubt, answer));
                  }}
                />
              ))}
            </dd>
          </div>
        ))}
        {proposed.length === 0 ? null : (
          <>
            <dt>{TEXTS.preview.typed}</dt>
            <dd>
              <p>{TEXTS.preview.typedHelp}</p>
              {proposed.map(groupingOf)}
            </dd>
          </>
        )}
        {preview.cameras.length === 0 ? null : (
          <>
            <dt>{TEXTS.preview.grouped}</dt>
            <dd>
              <p>
                {TEXTS.preview.groupedText(
                  `${counted(preview.cameras.length, 'cámara', 'cámaras')} de ${counted(spellingCount(preview.cameras), 'escritura', 'escrituras')}`,
                  `${counted(preview.stations.length, 'estación', 'estaciones')} de ${String(spellingCount(preview.stations))}`,
                )}
              </p>
              {joined.length === 0 ? null : (
                <details>
                  <summary>{TEXTS.preview.correct}</summary>
                  {joined.map(groupingOf)}
                </details>
              )}
            </dd>
          </>
        )}
      </dl>
      {props.failure === undefined ? null : <p role="alert">{props.failure}</p>}
      <div className="register-actions">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
          {TEXTS.preview.later}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="check-circle" />}
          disabled={confirmed.length === 0}
          busy={props.busy}
          onClick={confirm}
        >
          {onlyClean
            ? TEXTS.preview.confirmClean
            : TEXTS.preview.confirm(counted(confirmed.length, 'despliegue', 'despliegues'))}
        </Button>
      </div>
    </FrameDialog>
  );
}
