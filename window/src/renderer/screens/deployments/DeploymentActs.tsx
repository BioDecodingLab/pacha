/**
 * The acts of a coordinator on deployments: the buttons under a page, the list of the deleted
 * ones and the banner that says what an act changed (frames 54:3887 and 789:105916).
 *
 * This module only chooses which dialog is open. Each dialog asks the core for its own act
 * (C15 of D-1066).
 */

import { type ReactNode, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import type { components } from '../../../shared/api/schema.ts';
import type { ActDialogProps, ActDone, ActResult } from './act-dialog.tsx';
import { ACT_LABELS, ACT_TEXTS, REFUSALS, RESULT_TEXTS } from './act-texts.ts';
import { Act, actsFor } from './act-view.ts';
import {
  type CameraSummary,
  type DeploymentDetail,
  filterInput,
  formatDayHere,
  NO_FILTERS,
  type StationOption,
  stationsOf,
  type SurveyListItem,
} from './deployment-view.ts';
import { ChangeDialog, PeriodDialog } from './EditDialogs.tsx';
import { EndDialog, EndMode, ReasonDialog } from './EndDialog.tsx';
import { failureText } from './failure.ts';
import { DeleteDialog, RestoreDialog, UndoRestoreDialog } from './RemovalDialogs.tsx';
import { CARD_TEXTS } from './texts.ts';
import { CardProblemDialog, VisitDialog } from './VisitDialogs.tsx';

const ACT_GLYPHS: Readonly<Record<Act, GlyphName>> = {
  end: 'check-circle',
  lost: 'warning',
  visit: 'plus',
  correct: 'pencil',
  surveys: 'flag',
  period: 'player-pause',
  card: 'image',
  delete: 'trash',
  reason: 'image',
};

/** What the acts under a deployment's page take. */
export interface DeploymentActsProps {
  readonly member: PersonId;
  readonly detail: DeploymentDetail;
  readonly cameras: readonly CameraSummary[];
  readonly surveys: readonly SurveyListItem[];
  /** Rises with each act, so that the restore is read again. */
  readonly revision: number;
  readonly onActed: (done: ActDone) => void;
  /** Reads the page again, after another person changed the deployment. */
  readonly onReload: () => void;
  /** Opens the register's import for an entry of the given day (UC-13 E15). */
  readonly onRegisterEntry: (day: string) => void;
}

/**
 * Draws the buttons of the acts that the deployment's state allows, and the open dialog.
 *
 * @param props - The deployment, the lookups and the handlers.
 * @returns The buttons and the dialog.
 */
export function DeploymentActs({
  member,
  detail,
  cameras,
  surveys,
  revision,
  onActed,
  onReload,
  onRegisterEntry,
}: DeploymentActsProps): ReactNode {
  const api = useLocalApi();
  const [open, setOpen] = useState<Act | 'undo' | undefined>();
  const [stale, setStale] = useState<string | undefined>();
  // UC-13 V10.2: only a deployment with a standing restore has changes to undo.
  const restore: Loaded<boolean> = useLoaded(
    async () => {
      const read = await api.call('/field_register/get_restore_outcome', {
        coordinator: member,
        deployment: detail.deployment,
      });
      return read.outcome === CallOutcome.Done
        ? { kind: 'ready', value: read.answer.undo_changes.length > 0 }
        : { kind: 'failed', message: failureText(read) };
    },
    `${detail.deployment}/${String(revision)}`,
  );
  const { stations, failure: stationsFailure } = useStations(member, open !== undefined, revision);
  const camera = cameras.find((item) => item.camera === detail.camera)?.identifier ?? '';
  const name = [detail.place.code, camera].filter((part) => part !== '').join(' · ');
  const close = (): void => {
    setOpen(undefined);
    setStale(undefined);
  };
  const dialog: ActDialogProps = {
    member,
    detail,
    name,
    camera,
    stale,
    onClose: close,
    onDone: (done) => {
      close();
      onActed(done);
    },
    onStale: () => {
      setStale(REFUSALS.DeploymentEditedMeanwhile);
      onReload();
    },
  };
  // A page read again after a refusal fills the fields with what the deployment holds now.
  const version = JSON.stringify(detail);

  const opened = (): ReactNode => {
    switch (open) {
      case undefined:
        return null;
      case Act.End:
      case Act.Lost:
        return (
          <EndDialog
            key={version}
            {...dialog}
            mode={open === Act.Lost ? EndMode.Lost : EndMode.Retrieved}
            now={new Date()}
            cameras={cameras}
            stations={stations}
          />
        );
      case Act.Correct:
      case Act.Surveys:
        return (
          <ChangeDialog
            key={version}
            {...dialog}
            part={open === Act.Correct ? 'correct' : 'surveys'}
            surveys={surveys}
            cameras={cameras}
            stations={stations}
            stationsFailure={stationsFailure}
          />
        );
      case Act.Reason:
        return <ReasonDialog {...dialog} />;
      case Act.Period:
        return <PeriodDialog {...dialog} />;
      case Act.Visit:
        return (
          <VisitDialog
            {...dialog}
            cameras={cameras}
            stations={stations}
            stationsFailure={stationsFailure}
            onRegisterEntry={onRegisterEntry}
          />
        );
      case Act.Card:
        return <CardProblemDialog {...dialog} />;
      case Act.Delete:
        return <DeleteDialog {...dialog} cameras={cameras} />;
      case 'undo':
        return (
          <UndoRestoreDialog
            member={member}
            deployment={detail.deployment}
            name={name}
            onClose={close}
            onDone={dialog.onDone}
          />
        );
    }
  };

  return (
    <>
      <div className="deployments__acts" role="group" aria-label={ACT_TEXTS.actions}>
        {restore.kind === 'ready' && restore.value ? (
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="arrow-counter-clockwise" />}
            onClick={() => {
              setOpen('undo');
            }}
          >
            {ACT_TEXTS.undoRestore}
          </Button>
        ) : null}
        {actsFor(detail).map((act) => (
          // The frames write «Borrar» in red on the soft button; the word and the bin say what it
          // does without the colour. The button takes no class of its own, so its wrapper does.
          <span key={act} className={act === Act.Delete ? 'deployments__delete' : undefined}>
            <Button
              // «Nuevo despliegue» keeps the screen's one amber button (CODING_RULES, section 3).
              variant={ButtonVariant.Soft}
              icon={<Glyph name={ACT_GLYPHS[act]} />}
              onClick={() => {
                setOpen(act);
              }}
            >
              {ACT_LABELS[act]}
            </Button>
          </span>
        ))}
      </div>
      {opened()}
    </>
  );
}

// The stations of every deployment, whatever the filters of the list show, so that a dialog can
// offer them (UC-13 Update and V11). Read once a dialog needs them.
function useStations(
  member: PersonId,
  needed: boolean,
  revision: number,
): { readonly stations: readonly StationOption[]; readonly failure: string | undefined } {
  const api = useLocalApi();
  const every: Loaded<readonly StationOption[]> = useLoaded(
    async () => {
      if (!needed) {
        return { kind: 'ready', value: [] };
      }
      const read = await api.call('/field_register/list_deployments', {
        member,
        filter: filterInput(NO_FILTERS),
      });
      return read.outcome === CallOutcome.Done
        ? { kind: 'ready', value: stationsOf(read.answer) }
        : { kind: 'failed', message: failureText(read) };
    },
    `${member}/${String(needed)}/${String(revision)}`,
  );
  return {
    stations: every.kind === 'ready' ? every.value : [],
    failure: every.kind === 'failed' ? every.message : undefined,
  };
}

/** What the list of deleted deployments takes. */
export interface DeletedDeploymentsProps {
  readonly member: PersonId;
  readonly cameras: readonly CameraSummary[];
  readonly revision: number;
  readonly onActed: (done: ActDone) => void;
}

type Offer = components['schemas']['DeletedDeploymentOffer'];

/**
 * Lists the deployments that were deleted and restores one (UC-13 V10.1, D-674).
 *
 * @param props - The lookups and the handlers.
 * @returns The list and the open restore dialog.
 */
export function DeletedDeployments({
  member,
  cameras,
  revision,
  onActed,
}: DeletedDeploymentsProps): ReactNode {
  const api = useLocalApi();
  const [restoring, setRestoring] = useState<Offer | undefined>();
  const offers: Loaded<readonly Offer[]> = useLoaded(
    async () => {
      const read = await api.call('/field_register/list_deleted_deployments', {
        coordinator: member,
      });
      return read.outcome === CallOutcome.Done
        ? { kind: 'ready', value: read.answer }
        : { kind: 'failed', message: failureText(read) };
    },
    `${member}/${String(revision)}`,
  );
  const nameOf = ({ deployment }: Offer): string =>
    [deployment.place?.code, cameras.find((item) => item.camera === deployment.camera)?.identifier]
      .filter((part) => part !== undefined && part !== '')
      .join(' · ');
  return (
    <section className="deployments__deleted" aria-label={ACT_TEXTS.deletedTitle}>
      <h2 className="deployments__page-title">{ACT_TEXTS.deletedTitle}</h2>
      {offers.kind === 'loading' ? <p>{ACT_TEXTS.loading}</p> : null}
      {offers.kind === 'failed' ? (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {offers.message}
        </Banner>
      ) : null}
      {offers.kind === 'ready' && offers.value.length === 0 ? <p>{ACT_TEXTS.noDeleted}</p> : null}
      <ul className="deployments__deleted-rows">
        {(offers.kind === 'ready' ? offers.value : []).map((offer) => (
          <li key={offer.deployment.deployment}>
            <span className="data-cell__main">{nameOf(offer)}</span>
            <span>
              {formatDayHere(offer.deployment.start)} –{' '}
              {offer.deployment.end === null
                ? CARD_TEXTS.open
                : formatDayHere(offer.deployment.end)}
            </span>
            <span className="deployments__chips">
              <Badge tone={BadgeTone.Error}>{ACT_TEXTS.deleted}</Badge>
              {offer.needs_fix ? (
                <Badge tone={BadgeTone.Warning}>{ACT_TEXTS.needsFix}</Badge>
              ) : null}
            </span>
            <Button
              variant={ButtonVariant.Soft}
              icon={<Glyph name="arrow-counter-clockwise" />}
              aria-label={ACT_TEXTS.restoreNamed(nameOf(offer))}
              onClick={() => {
                setRestoring(offer);
              }}
            >
              {ACT_TEXTS.restore}
            </Button>
          </li>
        ))}
      </ul>
      {restoring === undefined ? null : (
        <RestoreDialog
          member={member}
          deleted={restoring.deployment}
          needsFix={restoring.needs_fix}
          name={nameOf(restoring)}
          cameras={cameras}
          onClose={() => {
            setRestoring(undefined);
          }}
          onDone={(done) => {
            setRestoring(undefined);
            onActed(done);
          }}
        />
      )}
    </section>
  );
}

/**
 * Says what an act changed, and offers to undo a restore (frames 786:105435 and 789:105916).
 *
 * @param props - The member, the result and the handlers.
 * @returns The banner, and the undo dialog while it is open.
 */
export function ResultBanner({
  member,
  result,
  onActed,
  onDismiss,
}: {
  readonly member: PersonId;
  readonly result: ActResult;
  readonly onActed: (done: ActDone) => void;
  readonly onDismiss: () => void;
}): ReactNode {
  const [undoing, setUndoing] = useState(false);
  const { undo } = result;
  return (
    <Banner tone={BannerTone.Success} icon={<Glyph name="check-circle" />} role="status">
      <p className="deployments__result-title">{result.title}</p>
      <ul className="deployments__lines">
        {result.lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      <div className="deployments__result-acts">
        {undo === undefined ? null : (
          <>
            <Button
              variant={ButtonVariant.Secondary}
              icon={<Glyph name="arrow-counter-clockwise" />}
              onClick={() => {
                setUndoing(true);
              }}
            >
              {ACT_TEXTS.undo}
            </Button>
            <span>{RESULT_TEXTS.undoHint}</span>
          </>
        )}
        <Button variant={ButtonVariant.Text} icon={<Glyph name="close" />} onClick={onDismiss}>
          {RESULT_TEXTS.close}
        </Button>
      </div>
      {undoing && undo !== undefined ? (
        <UndoRestoreDialog
          member={member}
          deployment={undo.deployment}
          name={undo.name}
          onClose={() => {
            setUndoing(false);
          }}
          onDone={(done) => {
            setUndoing(false);
            onDismiss();
            onActed(done);
          }}
        />
      ) : null}
    </Banner>
  );
}
