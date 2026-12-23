/**
 * The «Despliegues» part of the screen «Campañas y despliegues» (UC-13): the list of
 * deployments with its filters and figures, one deployment's page under it, the deleted
 * deployments, and the form that records a new one.
 *
 * The screen reads the core through the local API and keeps no deployment of its own. A coordinator
 * lists, records, ends, changes, deletes and restores deployments. An expert or a specialist
 * reads them at the generalised position, with no act (D-672, QA-0). The core's one enforcement
 * point judges every act (D-190).
 */

import { type ReactNode, useEffect, useState } from 'react';

import { type PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { BriefNoticeProvider, useBriefNotices } from '../../components/BriefNotices.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { hashOf } from '../../shell/screen-route.ts';
import { screenId } from '../../shell/navigation.ts';
import { CameraDialogs } from '../cameras/CameraDialogs.tsx';
import { recordedNames } from '../cameras/camera-view.ts';
import { isoDay } from '../surveys/survey-view.ts';
import type { ActDone, ActResult } from './act-dialog.tsx';
import { DeletedDeployments, ResultBanner } from './DeploymentActs.tsx';
import { DeploymentCard } from './DeploymentCard.tsx';
import { DeploymentList } from './DeploymentList.tsx';
import { NewDeployment } from './NewDeployment.tsx';
import {
  type CameraSummary,
  computerOffset,
  type DeploymentAccess,
  DeploymentAccess as Access,
  type DeploymentSummary,
  emptyForm,
  filterInput,
  type FormValues,
  type ListFilters,
  NO_FILTERS,
  stationsOf,
  type SurveyListItem,
} from './deployment-view.ts';
import { failureText } from './failure.ts';
import { SCREEN_TEXTS } from './texts.ts';
import './deployments.css';

/** What the screen shows at its start, which the stories and the tests set. */
export interface DeploymentsProps {
  /** The person who uses PACHA, or none before she enters with her account. */
  readonly member: PersonId | undefined;
  /** What her roles allow, or none when they allow nothing here. */
  readonly access: DeploymentAccess | undefined;
  /** The deployment whose page shows at the start; the list's first when absent. */
  readonly selected?: string | undefined;
  /** The filters at the start. */
  readonly filters?: ListFilters | undefined;
  /** The form at the start, or none for the list. */
  readonly form?: Partial<FormValues> | undefined;
  /** Whether the part sits under the tabs of «Campañas y despliegues», which draw the margins. */
  readonly embedded?: boolean | undefined;
  /** Called when the form opens or closes, so the tabs give way to the form's own header. */
  readonly onFormChange?: ((open: boolean) => void) | undefined;
  /** Opens the register's import for an entry of the given day (UC-13 E15). */
  readonly onRegisterEntry?: ((day: string) => void) | undefined;
}

/**
 * Draws the deployments with their brief notices.
 *
 * @param props - The person, her access and the state at the start.
 * @returns The part of the screen.
 */
export function Deployments(props: DeploymentsProps): ReactNode {
  return (
    <BriefNoticeProvider>
      <DeploymentsContent {...props} />
    </BriefNoticeProvider>
  );
}

interface References {
  readonly cameras: readonly CameraSummary[];
  readonly surveys: readonly SurveyListItem[];
}

function DeploymentsContent({
  member,
  access,
  selected: firstSelected,
  filters: firstFilters = NO_FILTERS,
  form: firstForm,
  embedded = false,
  onFormChange,
  onRegisterEntry,
}: DeploymentsProps): ReactNode {
  const api = useLocalApi();
  const notices = useBriefNotices();
  const [selected, setSelected] = useState(firstSelected);
  const [filters, setFilters] = useState(firstFilters);
  const [form, setForm] = useState<FormValues | undefined>(() =>
    firstForm === undefined
      ? undefined
      : { ...emptyForm(computerOffset(new Date())), ...firstForm },
  );
  const [cameraDialog, setCameraDialog] = useState(false);
  const [showDeleted, setShowDeleted] = useState(false);
  const [result, setResult] = useState<ActResult | undefined>();
  // A save raises the revision, so the lists and the page read the core again.
  const [revision, setRevision] = useState(0);
  const [retries, setRetries] = useState(0);
  const reads = access !== undefined && member !== undefined;
  const open = form !== undefined;
  useEffect(() => {
    onFormChange?.(open);
  }, [open, onFormChange]);

  // The cameras and the surveys name the columns, fill the filters and fill the form.
  const references: Loaded<References> = useLoaded(
    async () => {
      if (!reads) {
        return { kind: 'ready', value: { cameras: [], surveys: [] } };
      }
      const cameras = await api.call('/field_register/list_cameras', {
        member,
        owner: null,
        state: null,
      });
      if (cameras.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(cameras) };
      }
      const surveys = await api.call('/field_register/list_surveys', { member });
      if (surveys.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(surveys) };
      }
      return { kind: 'ready', value: { cameras: cameras.answer, surveys: surveys.answer } };
    },
    `${member ?? ''}/${String(revision)}/${String(retries)}`,
  );
  const rows: Loaded<readonly DeploymentSummary[]> = useLoaded(
    async () => {
      if (!reads) {
        return { kind: 'ready', value: [] };
      }
      // The form offers every station that holds a deployment, so while it is open the list is read
      // without the filters (UC-13 Create, step 1).
      const result = await api.call('/field_register/list_deployments', {
        member,
        filter: open ? filterInput(NO_FILTERS) : filterInput(filters),
      });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${member ?? ''}/${String(revision)}/${String(retries)}/${JSON.stringify(filters)}/${String(open)}`,
  );

  // Every act changes what the lists and the page read, so both read the core again.
  const acted = ({ notice, result: changed, select }: ActDone): void => {
    setRevision((count) => count + 1);
    setResult(changed);
    if (select !== undefined) {
      setSelected(select ?? undefined);
    }
    if (notice !== undefined) {
      notices.show({ text: notice, icon: <Glyph name="check-circle" /> });
    }
  };
  const retry = (
    <Button
      variant={ButtonVariant.Secondary}
      icon={<Glyph name="spinner" />}
      onClick={() => {
        setRetries((count) => count + 1);
      }}
    >
      {SCREEN_TEXTS.retry}
    </Button>
  );
  const frame = (body: ReactNode): ReactNode => (
    <div className={embedded ? 'deployments' : 'deployments deployments--page'}>{body}</div>
  );

  if (member === undefined) {
    return frame(
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {SCREEN_TEXTS.noMember}
      </Banner>,
    );
  }
  if (access === undefined) {
    return frame(
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {SCREEN_TEXTS.noAccess}
      </Banner>,
    );
  }
  if (references.kind === 'loading' || rows.kind === 'loading') {
    return frame(<p className="deployments__loading">{SCREEN_TEXTS.loading}</p>);
  }
  const failed =
    references.kind === 'failed'
      ? references.message
      : rows.kind === 'failed'
        ? rows.message
        : undefined;
  if (failed !== undefined || references.kind !== 'ready' || rows.kind !== 'ready') {
    return frame(
      <div className="deployments__failure">
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {failed ?? ''}
        </Banner>
        {retry}
      </div>,
    );
  }
  const { cameras, surveys } = references.value;

  if (form !== undefined && access === Access.Coordinator) {
    return frame(
      <>
        <NewDeployment
          member={member}
          cameras={cameras}
          surveys={surveys}
          stations={stationsOf(rows.value)}
          initial={form}
          onCancel={() => {
            // UC-13 V3: nothing was sent, so closing the form changes nothing.
            setForm(undefined);
          }}
          onGoToCameras={() => {
            window.location.hash = hashOf(screenId('camaras'));
          }}
          onRegisterEntry={(day) => {
            setForm(undefined);
            onRegisterEntry?.(day);
          }}
          onRegisterCamera={() => {
            setCameraDialog(true);
          }}
          onSaved={(saved, notice) => {
            setForm(undefined);
            setRevision((count) => count + 1);
            if (saved.deployment !== undefined) {
              setSelected(saved.deployment);
            }
            if (notice !== undefined) {
              notices.show({ text: notice, icon: <Glyph name="check-circle" /> });
            }
          }}
        />
        <CameraDialogs
          dialog={cameraDialog ? { kind: 'register' } : undefined}
          member={member}
          today={isoDay(new Date())}
          names={recordedNames(cameras)}
          onClose={() => {
            setCameraDialog(false);
          }}
          onDialog={() => undefined}
          onDone={(outcome) => {
            // UC-13 V4: the camera is registered, so the form reads the cameras again and offers
            // it. `create_camera` answers no identifier, so she picks the new camera herself.
            setCameraDialog(false);
            setRevision((count) => count + 1);
            notices.show({ text: outcome.notice, icon: <Glyph name="check-circle" /> });
          }}
          onCameraChanged={() => undefined}
        />
      </>,
    );
  }
  const shown = selected ?? rows.value[0]?.deployment;
  return frame(
    <>
      {result === undefined ? null : (
        <ResultBanner
          member={member}
          result={result}
          onActed={acted}
          onDismiss={() => {
            setResult(undefined);
          }}
        />
      )}
      <DeploymentList
        rows={rows.value}
        cameras={cameras}
        surveys={surveys}
        filters={filters}
        onFilters={setFilters}
        access={access}
        selected={shown}
        onSelect={setSelected}
        onNew={() => {
          setForm(emptyForm(computerOffset(new Date())));
        }}
        showDeleted={showDeleted}
        onToggleDeleted={() => {
          setShowDeleted((shownNow) => !shownNow);
        }}
      />
      {showDeleted && access === Access.Coordinator ? (
        <DeletedDeployments member={member} cameras={cameras} revision={revision} onActed={acted} />
      ) : null}
      {shown === undefined ? null : (
        <DeploymentCard
          key={shown}
          member={member}
          access={access}
          deployment={shown}
          cameras={cameras}
          revision={revision}
          surveys={surveys}
          onActed={acted}
          onReload={() => {
            setRevision((count) => count + 1);
          }}
          onRegisterEntry={(day) => {
            onRegisterEntry?.(day);
          }}
        />
      )}
    </>,
  );
}
