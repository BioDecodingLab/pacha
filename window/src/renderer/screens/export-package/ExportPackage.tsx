/**
 * The export screen of UC-11: the coordinator chooses the scope of a package and reads what it
 * will hold, and PACHA writes it and shows the package or its problems (frames 58:5368, 58:5621
 * and 959:174266, D-1117).
 *
 * The screen keeps no model of the package. It builds one request from her choices and asks the
 * core three questions about it in turn: the problems of its metadata, what it would hold, and,
 * once she confirms, to write it. Every rule of the package belongs to the core (D-1057).
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { type PersonId, useCurrentPerson } from '../../api/current-person.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { BriefNoticeProvider, useBriefNotices } from '../../components/BriefNotices.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { BeforeDialog } from './BeforeDialog.tsx';
import { failureText, type Loaded } from './calls.ts';
import { ExportForm } from './ExportForm.tsx';
import {
  type ExportChoices,
  FIRST_CHOICES,
  type ExportRequest,
  requestOf,
  surveyId,
} from './export-form.ts';
import { type Errors, hasErrors, NO_ERRORS, sortProblems, stopsAtStepOne } from './problems.ts';
import { ProblemsBand } from './ProblemsBand.tsx';
import { ReadyPage } from './ReadyPage.tsx';
import {
  type ExportedPackage,
  type ExportPreview,
  packagesOfThisExport,
  reachesNothing,
} from './result-view.ts';
import { scopeValue } from './scope-view.ts';
import { TEXTS, WRITING_TEXTS } from './texts.ts';
import { exportTasksOf, type BackgroundTask } from './use-export-task.ts';
import { type DefaultLicences, type Setup, useSetup } from './use-export-reads.ts';
import { WritingPage } from './WritingPage.tsx';

import './export-package.css';

/** A sentence above the form that says what happened, with its tone. */
interface Notice {
  readonly tone: typeof BannerTone.Info | typeof BannerTone.Error;
  readonly text: string;
}

/** Where the export stands. */
type Stage =
  | { readonly kind: 'form'; readonly errors: Errors; readonly notice?: Notice | undefined }
  | {
      readonly kind: 'before';
      readonly request: ExportRequest;
      readonly preview: ExportPreview;
      readonly busy: boolean;
    }
  | {
      readonly kind: 'writing';
      readonly request: ExportRequest;
      readonly preview: ExportPreview;
      readonly known: ReadonlySet<string>;
      readonly before: readonly ExportedPackage[];
    }
  | {
      readonly kind: 'ready';
      readonly request: ExportRequest;
      readonly preview: ExportPreview;
      readonly packages: readonly ExportedPackage[] | undefined;
    };

const IDLE: Stage = { kind: 'form', errors: NO_ERRORS };

// A heading takes no focus by itself, so the function makes it focusable first.
function focusHeading(page: HTMLElement | null): void {
  const heading = page?.querySelector('h1');
  if (heading !== null && heading !== undefined) {
    heading.tabIndex = -1;
    heading.focus();
  }
}

/**
 * The screen of the route table, for the person who uses PACHA.
 *
 * The core's one enforcement point refuses the operations to a person who is not a coordinator,
 * and the screen words that refusal (D-190).
 *
 * @returns The screen.
 */
export function ExportPackageScreen(): ReactNode {
  const member = useCurrentPerson();
  return <ExportPackage member={member} />;
}

/** What the screen needs from outside. */
export interface ExportPackageProps {
  /** The person who uses PACHA, or none before she enters. */
  readonly member: PersonId | undefined;
}

/**
 * Draws the export screen.
 *
 * @param props - The person.
 * @returns The screen.
 */
export function ExportPackage({ member }: ExportPackageProps): ReactNode {
  const [retries, setRetries] = useState(0);
  const setup: Loaded<Setup> = useSetup(member, retries);
  let body: ReactNode;
  if (member === undefined) {
    body = (
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {TEXTS.noMember}
      </Banner>
    );
  } else if (setup.kind === 'loading') {
    body = <p className="export__loading">{TEXTS.loading}</p>;
  } else if (setup.kind === 'failed') {
    body = (
      <div className="export__failure">
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {setup.message}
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
  } else {
    return (
      <BriefNoticeProvider>
        <ExportFlow member={member} setup={setup.value} />
      </BriefNoticeProvider>
    );
  }
  return (
    <div className="export">
      <PageHeader title={TEXTS.screenTitle} description={TEXTS.screenDescription} />
      {body}
    </div>
  );
}

function firstChoices(defaults: DefaultLicences): ExportChoices {
  return {
    ...FIRST_CHOICES,
    dataLicence: defaults.data_licence,
    mediaLicence: defaults.media_licence,
  };
}

interface ExportFlowProps {
  readonly member: PersonId;
  readonly setup: Setup;
}

// The screen once the surveys and the default licences are read: the form, the dialog, the page
// that waits for the core and the page of the result.
function ExportFlow({ member, setup }: ExportFlowProps): ReactNode {
  const api = useLocalApi();
  const notices = useBriefNotices();
  const root = useRef<HTMLDivElement>(null);
  const [defaults, setDefaults] = useState(setup.defaults);
  const [choices, setChoices] = useState(() => firstChoices(setup.defaults));
  const [stage, setStage] = useState<Stage>(IDLE);
  const [checking, setChecking] = useState(false);

  // A stage that moves the person to a new page puts the focus on the page's heading, so a screen
  // reader announces where the export stands. A form that returns with errors puts it on the first
  // field in error, or on the band when every problem went there, so the keyboard keeps its place
  // (WCAG 2.2, 2.4.3 and 3.3.1, D-1106).
  useEffect(() => {
    if (stage.kind === 'writing' || stage.kind === 'ready') {
      focusHeading(root.current);
    } else if (stage.kind === 'form' && hasErrors(stage.errors)) {
      const find = (selector: string): HTMLElement | null | undefined =>
        root.current?.querySelector<HTMLElement>(selector);
      // One selector for both marks of a field in error gives the first one in the order of the
      // page: the refusal under the people switch is a line of text without `aria-invalid`.
      (find('[aria-invalid="true"], .export__error') ?? find('.export__band'))?.focus();
    }
  }, [stage]);

  const toForm = (notice: Notice | undefined, errors: Errors = NO_ERRORS): void => {
    setStage({ kind: 'form', errors, notice });
  };

  // What stopped the request: the problems of the last run, which the core keeps after a failure
  // (UC-11 E3). When it names none, the page says that the causes are unknown.
  async function showProblems(request: ExportRequest): Promise<void> {
    const result = await api.call('/publication/list_export_problems', {
      coordinator: member,
      request,
    });
    const errors = result.outcome === CallOutcome.Done ? sortProblems(result.answer) : NO_ERRORS;
    if (hasErrors(errors)) {
      toForm(undefined, errors);
    } else {
      toForm({ tone: BannerTone.Error, text: WRITING_TEXTS.failedUnread });
    }
  }

  async function produce(): Promise<void> {
    setChecking(true);
    try {
      const request = requestOf(choices);
      const problems = await api.call('/publication/list_export_problems', {
        coordinator: member,
        request,
      });
      if (problems.outcome !== CallOutcome.Done) {
        toForm({ tone: BannerTone.Error, text: failureText(problems) });
        return;
      }
      const errors = stopsAtStepOne(choices, problems.answer);
      if (hasErrors(errors)) {
        toForm(undefined, errors);
        return;
      }
      const preview = await api.call('/publication/get_export_preview', {
        coordinator: member,
        request,
      });
      if (preview.outcome !== CallOutcome.Done) {
        toForm({ tone: BannerTone.Error, text: failureText(preview) });
      } else if (reachesNothing(preview.answer)) {
        toForm({ tone: BannerTone.Info, text: TEXTS.noPackages });
      } else {
        setStage({ kind: 'before', request, preview: preview.answer, busy: false });
      }
    } finally {
      setChecking(false);
    }
  }

  // She confirmed what goes in and what stays out. The call returns once the core lists the work,
  // so the screen first notes the export tasks and the packages that exist, to tell this export's
  // from the earlier ones (UC-11 main steps 3 and 4).
  async function confirm(request: ExportRequest, preview: ExportPreview): Promise<void> {
    setStage({ kind: 'before', request, preview, busy: true });
    const [tasks, packages] = await Promise.all([
      api.call('/desktop_shell/list_background_tasks', { member }),
      api.call('/publication/list_exported_packages', {
        coordinator: member,
        destination: request.destination,
      }),
    ]);
    if (tasks.outcome !== CallOutcome.Done) {
      toForm({ tone: BannerTone.Error, text: failureText(tasks) });
      return;
    }
    if (packages.outcome !== CallOutcome.Done) {
      toForm({ tone: BannerTone.Error, text: failureText(packages) });
      return;
    }
    const written = await api.call('/publication/export_package', { coordinator: member, request });
    if (written.outcome === CallOutcome.Done) {
      setStage({
        kind: 'writing',
        request,
        preview,
        known: exportTasksOf(tasks.answer),
        before: packages.answer,
      });
    } else if (written.outcome === CallOutcome.Refused && written.refusal.status === 409) {
      // The package failed the validation or the scan on the calling thread (UC-11 E3, E8).
      await showProblems(request);
    } else {
      toForm({ tone: BannerTone.Error, text: failureText(written) });
    }
  }

  // The core stopped working on the export's task: the package stands at the destination, or the
  // export left nothing there (UC-11 main step 4, E3).
  async function ended(
    task: BackgroundTask,
    request: ExportRequest,
    preview: ExportPreview,
    before: readonly ExportedPackage[],
  ): Promise<void> {
    if (task.state === 'Finished') {
      const after = await api.call('/publication/list_exported_packages', {
        coordinator: member,
        destination: request.destination,
      });
      setStage({
        kind: 'ready',
        request,
        preview,
        packages:
          after.outcome === CallOutcome.Done
            ? packagesOfThisExport(before, after.answer)
            : undefined,
      });
    } else if (task.state === 'Failed') {
      await showProblems(request);
    } else {
      toForm({ tone: BannerTone.Info, text: WRITING_TEXTS.stopped });
    }
  }

  async function saveDefaults(): Promise<void> {
    const saved = await api.call('/publication/set_default_licences', {
      coordinator: member,
      default_data_licence: choices.dataLicence,
      default_media_licence: choices.mediaLicence,
    });
    if (saved.outcome !== CallOutcome.Done) {
      toForm({ tone: BannerTone.Error, text: failureText(saved) });
      return;
    }
    const now = await api.call('/publication/get_default_licences', { coordinator: member });
    if (now.outcome === CallOutcome.Done) {
      setDefaults(now.answer);
    }
    notices.show({ text: TEXTS.defaultsSaved });
  }

  if (stage.kind === 'writing') {
    const { request, preview, known, before } = stage;
    return (
      <div className="export" ref={root}>
        <WritingPage
          member={member}
          known={known}
          onEnded={(task) => {
            void ended(task, request, preview, before);
          }}
          onFocusLost={() => {
            focusHeading(root.current);
          }}
        />
      </div>
    );
  }
  if (stage.kind === 'ready') {
    return (
      <div className="export" ref={root}>
        <ReadyPage
          request={stage.request}
          preview={stage.preview}
          packages={stage.packages}
          onAnother={() => {
            setChoices(firstChoices(defaults));
            setStage(IDLE);
          }}
        />
      </div>
    );
  }
  const errors = stage.kind === 'form' ? stage.errors : NO_ERRORS;
  const notice = stage.kind === 'form' ? stage.notice : undefined;
  return (
    <div className="export" ref={root}>
      <PageHeader title={TEXTS.screenTitle} description={TEXTS.screenDescription} />
      {notice === undefined ? null : (
        <Banner
          tone={notice.tone}
          icon={<Glyph name={notice.tone === BannerTone.Error ? 'warning-circle' : 'info'} />}
          role={notice.tone === BannerTone.Error ? 'alert' : 'status'}
        >
          {notice.text}
        </Banner>
      )}
      {setup.surveys.length === 0 ? (
        <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
          {TEXTS.noSurveys}
        </Banner>
      ) : null}
      <ProblemsBand problems={errors.others} />
      <ExportForm
        member={member}
        setup={setup}
        defaults={defaults}
        choices={choices}
        onChange={setChoices}
        errors={errors}
        busy={checking}
        onProduce={() => {
          void produce();
        }}
        onSaveDefaults={() => {
          void saveDefaults();
        }}
      />
      {stage.kind === 'before' ? (
        <BeforeDialog
          // The scope of the checked request: she can still change the form while the core checks.
          scope={
            scopeValue(
              stage.request.scope.surveys.map(surveyId),
              setup.surveys,
              (survey) => survey.name,
            ) ?? ''
          }
          request={stage.request}
          preview={stage.preview}
          busy={stage.busy}
          onCancel={() => {
            setStage(IDLE);
          }}
          onConfirm={() => {
            void confirm(stage.request, stage.preview);
          }}
        />
      ) : null}
    </div>
  );
}
