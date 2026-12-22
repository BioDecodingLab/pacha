/**
 * The screen «Campañas y despliegues» of the Figma, with its surveys (UC-35).
 *
 * The screen lists the surveys, opens one with its area, contributors, effort, deployments and
 * species, and offers each act of UC-35 that the person's role allows (D-606, D-791). Every
 * figure comes from the core, which counts a survey's trap-nights inside its own period
 * (D-609).
 */

import { type ReactNode, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Badge, BadgeTone } from '../../components/Badge.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { BriefNoticeProvider, useBriefNotices } from '../../components/BriefNotices.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { type DataColumn, DataTable, ToolsPlacement } from '../../components/DataTable.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { Switch } from '../../components/Switch.tsx';
import type { components } from '../../../shared/api/schema.ts';
import { failureText, type Loaded, useLoaded } from './loading.ts';
import {
  type DeletedSurveyItem,
  type DialogOutcome,
  type SurveyDetail,
  type SurveyDialogState,
  SurveyDialogs,
} from './SurveyDialogs.tsx';
import { isoDay, SurveyAccess, SurveyStatus, surveyStatus } from './survey-view.ts';
import {
  DEPLOYMENT_STATE_LABELS,
  DESIGN_LABELS,
  formatCount,
  formatPeriod,
  STATUS_LABELS,
  TEXTS,
} from './texts.ts';
import './surveys.css';

type Schemas = components['schemas'];
type SurveyListItem = Schemas['SurveyListItem'];

/** What the screen shows and for whom. */
export interface SurveysProps {
  /** The person who uses PACHA, or none before she enters with her account. */
  readonly member: PersonId | undefined;
  /** What her role allows on this screen. */
  readonly access: SurveyAccess;
  /** Today's day, such as «2026-11-12», which places each survey's period. */
  readonly today: string;
  /** The survey open at the start, or none for the list. */
  readonly openSurvey?: string | undefined;
  /** Whether the list shows the deleted surveys at the start. */
  readonly showDeleted?: boolean | undefined;
  /** The dialog open at the start, or none. */
  readonly dialog?: SurveyDialogState | undefined;
  /**
   * Whether the tabs of «Campañas y despliegues» draw the page's header and margins around the
   * screen, so the screen draws its own body only.
   */
  readonly embedded?: boolean | undefined;
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * No operation yet gives the person's own roles, so the screen offers a coordinator's acts and
 * the core's one enforcement point refuses any act outside her role, which the screen words
 * (D-190). The screen reads the person's identifier from the window, once she has entered.
 *
 * @returns The screen.
 */
export function SurveysScreen(): ReactNode {
  const member = useCurrentPerson();
  return <Surveys member={member} access={SurveyAccess.Coordinator} today={isoDay(new Date())} />;
}

/**
 * Draws the surveys screen: the list, or one survey, and the dialog on show.
 *
 * @param props - The person, her access, today, and the state at the start.
 * @returns The screen, with its brief notices.
 */
export function Surveys(props: SurveysProps): ReactNode {
  return (
    <BriefNoticeProvider>
      <SurveysContent {...props} />
    </BriefNoticeProvider>
  );
}

function SurveysContent({
  member,
  access,
  today,
  openSurvey,
  showDeleted = false,
  dialog: firstDialog,
  embedded = false,
}: SurveysProps): ReactNode {
  const notices = useBriefNotices();
  const [open, setOpen] = useState(openSurvey);
  const [deletedShown, setDeletedShown] = useState(showDeleted);
  const [dialog, setDialog] = useState(firstDialog);
  // A save raises the revision, so the list and the survey read the core again.
  const [revision, setRevision] = useState(0);

  const handleDone = (outcome: DialogOutcome): void => {
    setDialog(undefined);
    setRevision(revision + 1);
    if (outcome.open !== undefined) {
      setOpen(outcome.open ?? undefined);
    }
    const { restored } = outcome;
    notices.show({
      text: outcome.notice,
      icon: <Glyph name="check-circle" />,
      action:
        restored === undefined
          ? undefined
          : {
              label: TEXTS.undo,
              onAction: () => {
                setDialog({ kind: 'undo', restored });
              },
            },
    });
  };

  let body: ReactNode;
  if (member === undefined) {
    body = (
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {TEXTS.noMember}
      </Banner>
    );
  } else if (open === undefined) {
    body = (
      <SurveyList
        member={member}
        access={access}
        today={today}
        revision={revision}
        deletedShown={deletedShown}
        onShowDeleted={setDeletedShown}
        onOpen={setOpen}
        onDialog={setDialog}
      />
    );
  } else {
    body = (
      <SurveyPage
        key={open}
        member={member}
        access={access}
        survey={open}
        revision={revision}
        onBack={() => {
          setOpen(undefined);
        }}
        onDialog={setDialog}
      />
    );
  }
  return (
    <div className={embedded ? 'surveys surveys--embedded' : 'surveys'}>
      {embedded ? null : (
        <PageHeader title={TEXTS.screenTitle} description={TEXTS.screenDescription} />
      )}
      {body}
      {member === undefined ? null : (
        <SurveyDialogs
          dialog={dialog}
          member={member}
          onClose={() => {
            setDialog(undefined);
          }}
          onDone={handleDone}
          onSurveyChanged={() => {
            setRevision((current) => current + 1);
          }}
        />
      )}
    </div>
  );
}

/**
 * Draws a failed read with a button that reads again.
 *
 * @param props - The failure's text and the handler of the button.
 * @returns The banner and the button.
 */
function ReadFailure({
  message,
  onRetry,
}: {
  readonly message: string;
  readonly onRetry: () => void;
}): ReactNode {
  return (
    <div className="surveys__failure">
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
        {message}
      </Banner>
      <Button variant={ButtonVariant.Secondary} icon={<Glyph name="spinner" />} onClick={onRetry}>
        {TEXTS.retry}
      </Button>
    </div>
  );
}

/** One row of the list: a live survey, or a deleted one while the list shows them. */
type ListRow =
  | { readonly kind: 'live'; readonly item: SurveyListItem }
  | { readonly kind: 'deleted'; readonly item: DeletedSurveyItem };

const STATUS_TONES: Readonly<Record<SurveyStatus, BadgeTone>> = {
  [SurveyStatus.Upcoming]: BadgeTone.Info,
  [SurveyStatus.Running]: BadgeTone.Success,
  [SurveyStatus.Ended]: BadgeTone.Neutral,
};

interface SurveyListProps {
  readonly member: PersonId;
  readonly access: SurveyAccess;
  readonly today: string;
  readonly revision: number;
  readonly deletedShown: boolean;
  readonly onShowDeleted: (shown: boolean) => void;
  readonly onOpen: (survey: string) => void;
  readonly onDialog: (dialog: SurveyDialogState) => void;
}

/**
 * Draws the list of surveys with their periods and their number of deployments (UC-35
 * Listing), and the deleted ones on demand (UC-35 V2).
 *
 * @param props - The person, her access, today, the revision and the handlers.
 * @returns The list, or its failure.
 */
function SurveyList({
  member,
  access,
  today,
  revision,
  deletedShown,
  onShowDeleted,
  onOpen,
  onDialog,
}: SurveyListProps): ReactNode {
  const api = useLocalApi();
  const [retries, setRetries] = useState(0);
  const coordinator = access === SurveyAccess.Coordinator;
  const withDeleted = coordinator && deletedShown;
  const rows: Loaded<readonly ListRow[]> = useLoaded(
    async () => {
      const live = await api.call('/field_register/list_surveys', { member });
      if (live.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(live) };
      }
      const liveRows = live.answer.map((item): ListRow => ({ kind: 'live', item }));
      if (!withDeleted) {
        return { kind: 'ready', value: liveRows };
      }
      const deleted = await api.call('/field_register/list_deleted_surveys', {
        coordinator: member,
      });
      if (deleted.outcome !== CallOutcome.Done) {
        return { kind: 'failed', message: failureText(deleted) };
      }
      return {
        kind: 'ready',
        value: [...liveRows, ...deleted.answer.map((item): ListRow => ({ kind: 'deleted', item }))],
      };
    },
    `${member}/${String(revision)}/${String(retries)}/${String(withDeleted)}`,
  );

  if (rows.kind === 'loading') {
    return <p className="surveys__loading">{TEXTS.loading}</p>;
  }
  if (rows.kind === 'failed') {
    return (
      <ReadFailure
        message={rows.message}
        onRetry={() => {
          setRetries(retries + 1);
        }}
      />
    );
  }
  const liveCount = rows.value.filter((row) => row.kind === 'live').length;
  const newSurvey = coordinator ? (
    <Button
      variant={ButtonVariant.Primary}
      icon={<Glyph name="plus" />}
      onClick={() => {
        onDialog({ kind: 'create' });
      }}
    >
      {TEXTS.newSurvey}
    </Button>
  ) : null;
  return (
    <DataTable
      title={TEXTS.listTitle}
      eyebrow={TEXTS.surveysCount(liveCount)}
      icon={<Glyph name="flag" />}
      description={TEXTS.listDescription}
      toolsPlacement={ToolsPlacement.Below}
      tools={
        coordinator ? (
          <div className="surveys__tools">
            {newSurvey}
            <Switch
              label={TEXTS.showDeleted}
              checked={deletedShown}
              onCheckedChange={onShowDeleted}
            />
          </div>
        ) : undefined
      }
      columns={[
        {
          key: 'survey',
          header: TEXTS.columnSurvey,
          width: 332,
          render: (row: ListRow) =>
            row.kind === 'live' ? (
              <span className="surveys__name">
                <button
                  type="button"
                  className="surveys__open data-cell__main"
                  onClick={() => {
                    onOpen(row.item.survey);
                  }}
                >
                  {row.item.name}
                </button>
                <span className="data-cell__sub">{row.item.code}</span>
              </span>
            ) : (
              <span className="surveys__name">
                <span className="data-cell__main">{row.item.name}</span>
                <span className="data-cell__sub">{row.item.code}</span>
              </span>
            ),
        },
        {
          key: 'period',
          header: TEXTS.columnPeriod,
          width: 272,
          render: (row: ListRow) =>
            row.kind === 'live'
              ? formatPeriod(row.item.period)
              : TEXTS.deletedOn(row.item.deleted_at),
        },
        {
          key: 'deployments',
          header: TEXTS.columnDeployments,
          width: 132,
          render: (row: ListRow) =>
            row.kind === 'live' ? formatCount(row.item.deployments_count) : null,
        },
        {
          key: 'state',
          header: TEXTS.columnState,
          width: 220,
          render: (row: ListRow) => <ListState row={row} today={today} onDialog={onDialog} />,
        },
      ]}
      rows={rows.value}
      rowKey={(row) => `${row.kind}/${row.item.survey}`}
      empty={
        <EmptyState
          icon={<Glyph name="flag" />}
          title={TEXTS.emptyTitle}
          headingLevel={3}
          action={newSurvey ?? undefined}
        >
          {TEXTS.emptyText}
        </EmptyState>
      }
    />
  );
}

/**
 * Draws a row's state: where a live survey's period stands, or a deleted survey's mark and its
 * restore.
 *
 * @param props - The row, today and the handler of the restore.
 * @returns The badge, and the restore of a deleted survey.
 */
function ListState({
  row,
  today,
  onDialog,
}: {
  readonly row: ListRow;
  readonly today: string;
  readonly onDialog: (dialog: SurveyDialogState) => void;
}): ReactNode {
  if (row.kind === 'live') {
    const status = surveyStatus(row.item.period, today);
    return (
      <Badge tone={STATUS_TONES[status]} dot>
        {STATUS_LABELS[status]}
      </Badge>
    );
  }
  const deleted = row.item;
  return (
    <span className="surveys__restore">
      <Badge tone={deleted.needs_fix ? BadgeTone.Warning : BadgeTone.Neutral} dot>
        {deleted.needs_fix ? TEXTS.needsFixBadge : TEXTS.deletedBadge}
      </Badge>
      <Button
        variant={ButtonVariant.Text}
        aria-label={TEXTS.restoreNamed(deleted.name)}
        onClick={() => {
          onDialog({ kind: 'restore', deleted });
        }}
      >
        {TEXTS.restore}
      </Button>
    </span>
  );
}

const DEPLOYMENT_TONES: Readonly<Record<keyof typeof DEPLOYMENT_STATE_LABELS, BadgeTone>> = {
  Active: BadgeTone.Success,
  Ended: BadgeTone.Warning,
  Ingested: BadgeTone.Info,
  Archived: BadgeTone.Neutral,
};

interface SurveyPageProps {
  readonly member: PersonId;
  readonly access: SurveyAccess;
  readonly survey: string;
  readonly revision: number;
  readonly onBack: () => void;
  readonly onDialog: (dialog: SurveyDialogState) => void;
}

/**
 * Draws one survey: its name, period, design, area, contributors and effort, its deployments
 * with the nights each counts there, and its species to date (UC-35 Retrieve).
 *
 * The core gives each role what it may see: no area and no deployments for an annotator or an
 * ML practitioner, and no name typed by hand for anyone but a coordinator (D-791, D-928).
 *
 * @param props - The person, her access, the survey, the revision and the handlers.
 * @returns The survey's page, or its failure.
 */
function SurveyPage({
  member,
  access,
  survey,
  revision,
  onBack,
  onDialog,
}: SurveyPageProps): ReactNode {
  const api = useLocalApi();
  const [retries, setRetries] = useState(0);
  const detail: Loaded<SurveyDetail> = useLoaded(
    async () => {
      const result = await api.call('/field_register/get_survey', { member, survey });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${String(revision)}/${String(retries)}`,
  );

  const back = (
    <div className="surveys__back">
      <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />} onClick={onBack}>
        {TEXTS.back}
      </Button>
    </div>
  );
  if (detail.kind !== 'ready') {
    return (
      <>
        {back}
        {detail.kind === 'loading' ? (
          <p className="surveys__loading">{TEXTS.loading}</p>
        ) : (
          <ReadFailure
            message={detail.message}
            onRetry={() => {
              setRetries(retries + 1);
            }}
          />
        )}
      </>
    );
  }
  const value = detail.value;
  const coordinator = access === SurveyAccess.Coordinator;
  let actions: ReactNode = null;
  if (coordinator) {
    actions = (
      <>
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="pencil" />}
          onClick={() => {
            onDialog({ kind: 'edit', survey: value });
          }}
        >
          {TEXTS.edit}
        </Button>
        <Button
          variant={ButtonVariant.Danger}
          icon={<Glyph name="trash" />}
          onClick={() => {
            onDialog({ kind: 'delete', survey: value });
          }}
        >
          {TEXTS.deleteSurvey}
        </Button>
      </>
    );
  } else if (access === SurveyAccess.Expert) {
    actions = (
      <Button
        variant={ButtonVariant.Soft}
        icon={<Glyph name="pencil" />}
        onClick={() => {
          onDialog({ kind: 'design', survey: value });
        }}
      >
        {TEXTS.editDesign}
      </Button>
    );
  }
  return (
    <>
      {access === SurveyAccess.Expert ? (
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          <strong>{TEXTS.expertLead}</strong> {TEXTS.expertNote}
        </Banner>
      ) : null}
      {back}
      <section className="surveys__card" aria-labelledby="survey-title">
        <div className="surveys__head">
          <div>
            <p className="surveys__eyebrow">{TEXTS.surveyEyebrow(value.code)}</p>
            <h2 id="survey-title" className="surveys__title">
              <span className="surveys__title-icon" aria-hidden="true">
                <Glyph name="flag" />
              </span>
              {value.name}
            </h2>
          </div>
          {actions === null ? null : <div className="surveys__actions">{actions}</div>}
        </div>
        <SurveyFacts survey={value} />
      </section>
      {value.deployments === null ? null : (
        <DeploymentsTable survey={value} coordinator={coordinator} onDialog={onDialog} />
      )}
      <section className="surveys__card" aria-labelledby="survey-species">
        <p className="surveys__eyebrow">{TEXTS.speciesEyebrow}</p>
        <h3 id="survey-species" className="surveys__subtitle">
          {TEXTS.speciesTitle}
        </h3>
        {value.species.length === 0 ? (
          <p className="surveys__text">{TEXTS.noSpecies}</p>
        ) : (
          <ul className="surveys__chips">
            {value.species.map((species) => (
              <li key={species} className="surveys__chip">
                {species}
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

/**
 * Draws a survey's facts as a list of names and values.
 *
 * @param props - The survey.
 * @returns The list.
 */
function SurveyFacts({ survey }: { readonly survey: SurveyDetail }): ReactNode {
  const { area } = survey;
  let areaText: string | undefined;
  if (area !== null) {
    const [south, north] = area.positions;
    areaText =
      south === undefined || north === undefined
        ? TEXTS.noArea
        : TEXTS.area(
            area.precision,
            TEXTS.corners(south.latitude, south.longitude, north.latitude, north.longitude),
          );
  } else if (survey.deployments !== null) {
    areaText = TEXTS.noArea;
  }
  return (
    <dl className="surveys__facts">
      <dt>{TEXTS.fieldPeriod}</dt>
      <dd>{formatPeriod(survey.period)}</dd>
      <dt>{TEXTS.fieldDesign}</dt>
      <dd>{DESIGN_LABELS[survey.design]}</dd>
      {areaText === undefined ? null : (
        <>
          <dt>{TEXTS.fieldArea}</dt>
          <dd>{areaText}</dd>
        </>
      )}
      <dt>{TEXTS.fieldContributors}</dt>
      <dd>
        {survey.contributors.length === 0 ? (
          TEXTS.noContributors
        ) : (
          <ul className="surveys__chips">
            {survey.contributors.map((contributor) => (
              <li key={`${contributor.name}/${contributor.role}`} className="surveys__chip">
                {contributor.is_account ? (
                  <span className="surveys__chip-icon" aria-hidden="true">
                    <Glyph name="user" />
                  </span>
                ) : null}
                <span>
                  {contributor.name} · {contributor.role}
                  {contributor.is_account ? (
                    <span className="surveys__hidden"> ({TEXTS.accountMark})</span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        )}
        {survey.contributors.some((contributor) => contributor.is_account) ? (
          <p className="surveys__legend">
            <span className="surveys__chip-icon" aria-hidden="true">
              <Glyph name="user" />
            </span>
            {TEXTS.accountLegend}
          </p>
        ) : null}
      </dd>
      <dt>{TEXTS.fieldEffort}</dt>
      <dd>
        <strong>{TEXTS.trapNights(survey.trap_nights)}</strong>
        {TEXTS.effortRest(survey.deployments?.length)}
      </dd>
    </dl>
  );
}

/**
 * Draws a survey's deployments, each with its state and the nights it counts inside the
 * survey's period (D-609), and the coordinator's acts on them (UC-35 V3, E3).
 *
 * @param props - The survey, whether the person coordinates and the handler of the dialogs.
 * @returns The table.
 */
function DeploymentsTable({
  survey,
  coordinator,
  onDialog,
}: {
  readonly survey: SurveyDetail;
  readonly coordinator: boolean;
  readonly onDialog: (dialog: SurveyDialogState) => void;
}): ReactNode {
  const deployments = survey.deployments ?? [];
  type Row = (typeof deployments)[number];
  const columns: DataColumn<Row>[] = [
    {
      key: 'deployment',
      header: TEXTS.columnDeployment,
      width: 232,
      render: (row: Row) => <span className="data-cell__main">{row.code}</span>,
    },
    {
      key: 'state',
      header: TEXTS.columnState,
      width: 242,
      render: (row: Row) => (
        <Badge tone={DEPLOYMENT_TONES[row.state]} dot>
          {DEPLOYMENT_STATE_LABELS[row.state]}
        </Badge>
      ),
    },
    {
      key: 'nights',
      header: TEXTS.columnNights,
      width: 262,
      render: (row: Row) => formatCount(row.nights_counted),
    },
  ];
  if (coordinator) {
    columns.push({
      key: 'remove',
      header: TEXTS.removeDeployment,
      // Frame 699:96285 draws this column without a header, since each button names its act.
      headerHidden: true,
      width: 240,
      render: (row: Row) => (
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="x-circle" />}
          aria-label={TEXTS.removeNamed(row.code)}
          onClick={() => {
            onDialog({ kind: 'remove', survey, deployment: row });
          }}
        >
          {TEXTS.removeDeployment}
        </Button>
      ),
    });
  }
  return (
    <DataTable
      title={TEXTS.deploymentsCount(deployments.length)}
      eyebrow={TEXTS.deploymentsEyebrow}
      icon={<Glyph name="map-pin" />}
      description={
        coordinator ? (
          <span className="surveys__note">
            <span className="surveys__note-icon" aria-hidden="true">
              <Glyph name="warning" />
            </span>
            {TEXTS.deploymentsWarning}
          </span>
        ) : undefined
      }
      tools={
        coordinator ? (
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="plus" />}
            onClick={() => {
              onDialog({ kind: 'add', survey });
            }}
          >
            {TEXTS.addDeployments}
          </Button>
        ) : undefined
      }
      columns={columns}
      rows={deployments}
      rowKey={(row) => row.deployment}
      empty={<p className="surveys__text">{TEXTS.noDeployments}</p>}
    />
  );
}
