/**
 * The import of the field register from a file or from Epicollect, from the reading of its
 * questions to the confirmation (UC-13 V6, V8, V9, V14, E8, E10, E11, E14).
 *
 * The flow changes nothing until she confirms (D-363); saving the mapping is the one act
 * before the confirmation, which the core records once for every later import (D-650).
 */

import { type ReactNode, useEffect, useEffectEvent, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import type { FailedCall } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { formatMomentAt, offsetDuration, offsetLabel } from '../deployments/deployment-view.ts';
import { EVERY_DEPLOYMENT, failureText, isFault } from './calls.ts';
import { ChangedAnswers } from './ChangedAnswers.tsx';
import { Choice } from './Choice.tsx';
import type { Choices } from './ImportChoices.tsx';
import { MappingStep } from './MappingStep.tsx';
import { rememberedMapping, rememberMapping, rememberOffset } from './memory.ts';
import { PreviewDialog } from './PreviewDialog.tsx';
import { CHANGE_LABELS, CONNECTION_FAILURES, FILE_PROBLEMS, TEXTS } from './texts.ts';
import {
  type Built,
  type Changed,
  counted,
  currentMatches,
  dayAt,
  dayLabel,
  endsAtLastPhoto,
  faultCause,
  goneTitles,
  type Listed,
  localDay,
  losesNeededTitle,
  type Match,
  momentHere,
  numberedFromOne,
  type Preview,
} from './view.ts';

type Schemas = components['schemas'];

/** Where the flow reads from: a file, the connected project, or only its questions (V8). */
export type ImportSource =
  | { readonly kind: 'file'; readonly path: string; readonly choices: Choices }
  | {
      readonly kind: 'project';
      readonly period: Schemas['Period'];
      readonly choices: Choices;
    }
  | { readonly kind: 'connect' };

/** What the register holds that the preview needs beside its own reading. */
interface Register {
  readonly cameras: readonly Listed[];
  readonly stations: readonly Listed[];
  /** The deleted cameras that a written name may restore (D-789). */
  readonly deleted: readonly Listed[];
  /** The deployments that the register already holds. */
  readonly recorded: ReadonlySet<string>;
  /** The camera, when it still names one, and the station of each of those deployments. */
  readonly held: readonly { readonly camera: string | null; readonly station: string }[];
  /** Whether a list could not be read, so a known name may show as new. */
  readonly listsFailed: boolean;
}

interface Found extends Register {
  readonly preview: Preview;
  /** The recorded deployments that hold media, whose last photo can end them. */
  readonly endable: ReadonlySet<string>;
  /** Whether a renamed question may keep every entry unread, which PACHA cannot tell. */
  readonly mayBeUnread: boolean;
}

type Step =
  | { readonly kind: 'reading' }
  | { readonly kind: 'failed'; readonly message: string }
  | { readonly kind: 'questions'; readonly changed: readonly Changed[] }
  | {
      readonly kind: 'mapping';
      readonly questions: readonly string[];
      readonly known: readonly Match[];
      readonly changed: readonly Changed[];
      readonly blind: boolean;
      readonly note?: string | undefined;
    }
  | (Found & {
      readonly kind: 'changes';
      readonly changes: readonly Schemas['VisitAnswerChange'][];
    })
  | (Found & {
      readonly kind: 'preview';
      /** The deployments that start out left out, as PACHA holds some of their entries. */
      readonly leftOut: ReadonlySet<string>;
      readonly failure?: string | undefined;
    })
  | {
      readonly kind: 'conflict';
      readonly lines: readonly string[];
      readonly registered: ReadonlySet<string>;
      /** Whether a named deployment stays ticked, as PACHA could not find who holds it. */
      readonly unsure: boolean;
    };

/** Who registered a deployment's entries, «none» when none is, «unknown» when PACHA cannot say. */
type Registration = 'none' | 'unknown' | { readonly by: string; readonly at: string };

export interface ImportFlowProps {
  readonly member: PersonId;
  readonly source: ImportSource;
  /** Says whether the flow shows a page of its own, so the tab gives way to it. */
  readonly onPage: (shown: boolean) => void;
  /** Ends the flow, with the sentence that says what it did, if it did anything. */
  readonly onClose: (done?: string) => void;
}

// The file's name without its folders, on Windows or elsewhere.
function fileName(path: string): string {
  return path.split(/[/\\]/).at(-1) ?? path;
}

/**
 * Runs the steps of one import.
 *
 * @param props - The coordinator, the source and what the end does.
 * @returns The step on show.
 */
export function ImportFlow({ member, source, onPage, onClose }: ImportFlowProps): ReactNode {
  const api = useLocalApi();
  const [step, setStep] = useState<Step>({ kind: 'reading' });
  const [busy, setBusy] = useState(false);
  const [leave, setLeave] = useState(true);
  const path = source.kind === 'file' ? source.path : null;
  const request: Schemas['ImportRequest'] | undefined =
    source.kind === 'connect'
      ? undefined
      : {
          period: source.kind === 'project' ? source.period : null,
          register_file: path,
          surveys: [...source.choices.surveys],
          utc_offset: offsetDuration(source.choices.offset),
        };

  const isMapping = step.kind === 'mapping';
  useEffect(() => {
    onPage(isMapping);
    return () => {
      onPage(false);
    };
  }, [isMapping, onPage]);

  // Words a refused read: the core stops on a file it cannot read, so the flow asks why (E10),
  // and a project that did not answer says so with the last read (E9).
  const fail = async (result: FailedCall): Promise<void> => {
    let message = failureText(result);
    if (path !== null && isFault(result)) {
      const problem = await api.call('/field_register/get_register_file_problem', {
        coordinator: member,
        register_file: path,
      });
      if (problem.outcome === CallOutcome.Done) {
        message = FILE_PROBLEMS[problem.answer];
      }
    } else if (source.kind !== 'file') {
      const state = await api.call('/field_register/get_epicollect_connection', {
        coordinator: member,
      });
      if (state.outcome === CallOutcome.Done && state.answer.failure !== null) {
        const { failure, last_read_at: read } = state.answer;
        const last =
          read === null ? TEXTS.project.neverRead : TEXTS.project.lastRead(momentHere(read));
        message = `${CONNECTION_FAILURES[failure]} ${last}`;
      }
    }
    setStep({ kind: 'failed', message });
  };

  const map = async (
    changed: readonly Changed[],
    { note, first = false }: { readonly note?: string; readonly first?: boolean } = {},
  ): Promise<void> => {
    const current = currentMatches(rememberedMapping(), changed);
    let form: readonly string[] | null = null;
    if (path === null) {
      const result = await api.call('/field_register/list_form_questions', { coordinator: member });
      if (result.outcome !== CallOutcome.Done) {
        await fail(result);
        return;
      }
      form = result.answer.map((question) => question.title);
    }
    const gone = goneTitles(current, changed, form);
    const known = current.filter((match) => !gone.has(match.question));
    // A file's columns are known only from what differs and what this computer saved.
    const listed = [...known.map((m) => m.question), ...changed.map((c) => c.question)];
    const questions = form ?? [...new Set(listed)].filter((title) => !gone.has(title));
    // With a partial list and no copy of a mapping saved elsewhere, a save would drop it.
    const blind = path !== null && !first && current.length === 0;
    setStep({ kind: 'mapping', questions, known, changed, blind, note });
  };

  const readRegister = async (): Promise<Register> => {
    const [cameras, deployments, deleted] = await Promise.all([
      api.call('/field_register/list_cameras', { member, owner: null, state: null }),
      api.call('/field_register/list_deployments', { member, filter: EVERY_DEPLOYMENT }),
      api.call('/field_register/list_deleted_cameras', { coordinator: member }),
    ]);
    const held = deployments.outcome === CallOutcome.Done ? deployments.answer : [];
    // The stations of the register are those its deployments stand at; no operation lists
    // the stations alone.
    const stations = new Map(
      held.flatMap((d) => (d.place === null ? [] : [[d.station, d.place.code] as const])),
    );
    return {
      cameras: (cameras.outcome === CallOutcome.Done ? cameras.answer : []).map((c) => ({
        id: c.camera,
        name: c.identifier,
      })),
      stations: [...stations].map(([id, name]) => ({ id, name })),
      // A camera whose identifier a live one now carries cannot come back as it was (D-674).
      deleted: (deleted.outcome === CallOutcome.Done ? deleted.answer : [])
        .filter((offer) => !offer.needs_fix)
        .map(({ camera }) => ({ id: camera.camera, name: camera.identifier })),
      recorded: new Set(held.map((d) => d.deployment)),
      held,
      listsFailed: [cameras, deployments, deleted].some((r) => r.outcome !== CallOutcome.Done),
    };
  };

  // Whether the register holds a visit that PACHA read from an entry, or cannot say.
  const holdsReadVisit = async (): Promise<boolean> => {
    const listed = await api.call('/field_register/list_deployments', {
      member,
      filter: EVERY_DEPLOYMENT,
    });
    if (listed.outcome !== CallOutcome.Done) {
      return true;
    }
    for (const { deployment } of listed.answer) {
      const detail = await api.call('/field_register/get_deployment', { deployment, member });
      if (
        detail.outcome !== CallOutcome.Done ||
        detail.answer.visits.some((visit) => !visit.added_by_hand)
      ) {
        return true;
      }
    }
    return false;
  };

  // Whether no mapping is saved yet, so the matching page opens by itself and may save (UC-13
  // V6.1, V8.3). No operation reads the mapping back, so anything short of proof says no, and
  // a save that could drop saved matches stays closed (D-650).
  const isFirstImport = async (changed: readonly Changed[]): Promise<boolean> => {
    if (
      request === undefined ||
      rememberedMapping().length > 0 ||
      changed.some((c) => c.change !== 'New')
    ) {
      return false;
    }
    const titles = changed.map((c) => c.question);
    if (path === null) {
      // With a saved match, the form holds a question that the core does not call new.
      const form = await api.call('/field_register/list_form_questions', { coordinator: member });
      return (
        form.outcome === CallOutcome.Done && form.answer.every((q) => titles.includes(q.title))
      );
    }
    if (!numberedFromOne(titles)) {
      return false;
    }
    // The core reads no entry without a mapping, and a visit read from one proves a mapping.
    const preview = await api.call('/field_register/get_import_preview', {
      coordinator: member,
      request,
    });
    return (
      preview.outcome === CallOutcome.Done &&
      preview.answer.deployments.length === 0 &&
      !(await holdsReadVisit())
    );
  };

  // The recorded deployments of the preview's missing retrievals that hold media, since the
  // core ends a deployment at its last photo only where one exists (UC-13 E14.1).
  const endableOf = async (
    preview: Preview,
    recorded: ReadonlySet<string>,
  ): Promise<ReadonlySet<string>> => {
    const asked = preview.deployments
      .flatMap((built) => built.doubts)
      .flatMap((doubt) => (endsAtLastPhoto(doubt, recorded) ? [doubt.built_deployment ?? ''] : []));
    const held = await Promise.all(
      asked.map(async (deployment) => {
        const detail = await api.call('/field_register/get_deployment', { deployment, member });
        return detail.outcome === CallOutcome.Done && detail.answer.media_count > 0
          ? [deployment]
          : [];
      }),
    );
    return new Set(held.flat());
  };

  const read = async (
    changed: readonly Changed[],
    {
      askChanges = true,
      leftOut = new Set<string>(),
    }: { readonly askChanges?: boolean; readonly leftOut?: ReadonlySet<string> } = {},
  ): Promise<void> => {
    if (request === undefined) {
      return;
    }
    setStep({ kind: 'reading' });
    const input = { coordinator: member, request };
    const preview = await api.call('/field_register/get_import_preview', input);
    if (preview.outcome !== CallOutcome.Done) {
      // A needed question that is missing refuses the preview (P4), so she matches again.
      await (isFault(preview) && changed.length > 0
        ? map(changed, { note: TEXTS.mapping.missingNeeded })
        : fail(preview));
      return;
    }
    // The core cannot read a needed datum whose question was renamed: it skips the entries or
    // dates them by their creation. She matches that question before PACHA shows what it read,
    // and only the copy of the mapping tells whether the question fills a needed datum (UC-13 E8,
    // D-650).
    const current = currentMatches(rememberedMapping(), changed);
    if (losesNeededTitle(current, goneTitles(current, changed, null))) {
      await map(changed, { note: TEXTS.mapping.missingNeeded });
      return;
    }
    const [changes, register] = await Promise.all([
      api.call('/field_register/list_visit_answer_changes', input),
      readRegister(),
    ]);
    if (changes.outcome !== CallOutcome.Done) {
      await fail(changes);
      return;
    }
    const found: Found = {
      ...register,
      preview: preview.answer,
      endable: await endableOf(preview.answer, register.recorded),
      // The core refuses the preview when a needed question is missing, so only a renamed
      // question can leave the entries unread without a refusal (UC-13 E8, D-650).
      mayBeUnread:
        changed.some((c) => c.change === 'Renamed') &&
        current.length === 0 &&
        preview.answer.deployments.length === 0,
    };
    setStep(
      askChanges && changes.answer.length > 0
        ? { ...found, kind: 'changes', changes: changes.answer }
        : { ...found, kind: 'preview', leftOut },
    );
  };

  const start = useEffectEvent(async (): Promise<void> => {
    if (source.kind === 'connect') {
      await map([]);
      return;
    }
    rememberOffset(source.choices.offset);
    const changed = await api.call('/field_register/list_changed_questions', {
      coordinator: member,
      register_file: path,
    });
    if (changed.outcome !== CallOutcome.Done) {
      await fail(changed);
    } else if (changed.answer.length === 0) {
      await read([]);
    } else if (await isFirstImport(changed.answer)) {
      await map(changed.answer, { first: true });
    } else {
      setStep({ kind: 'questions', changed: changed.answer });
    }
  });
  useEffect(() => {
    // The first step waits for a tick, so the effect itself sets no state.
    void Promise.resolve().then(() => start());
  }, []);

  const save = async (matches: Match[]): Promise<void> => {
    if (step.kind !== 'mapping') {
      return;
    }
    setBusy(true);
    const result = await api.call('/field_register/save_form_mapping', {
      coordinator: member,
      matches,
    });
    setBusy(false);
    if (result.outcome !== CallOutcome.Done) {
      setStep({ ...step, note: failureText(result) });
      return;
    }
    rememberMapping(matches);
    if (source.kind === 'connect') {
      onClose(TEXTS.mapping.saved);
    } else {
      await read([]);
    }
  };

  // Finds who registered an entry of one deployment (UC-13 E11.1). The other computer may have
  // recorded its station under another name or a numbered code, so PACHA asks at each station
  // where the register now holds that camera.
  const registrationOf = async (
    built: Built,
    register: Register,
    offset: number,
  ): Promise<Registration> => {
    const listed = register.cameras.find((one) => one.name === built.camera_label)?.id;
    // A deployment may mix registered and new entries, so every visit is asked about (FRC-6).
    for (const visit of built.visits) {
      const camera = listed ?? visit.camera;
      const stations = new Set(
        register.held.filter((one) => one.camera === camera).map((one) => one.station),
      );
      for (const station of stations) {
        const found = await api.call('/field_register/get_existing_registration', {
          coordinator: member,
          camera,
          station,
          day: localDay(visit.moment, offset),
          action: visit.action,
        });
        if (found.outcome !== CallOutcome.Done) {
          return 'unknown';
        }
        const { registered_at: at, registered_by: by } = found.answer ?? {};
        if (at && by) {
          return { at, by };
        }
      }
    }
    // A list that could not be read may hide the camera or its station.
    return register.listsFailed ? 'unknown' : 'none';
  };

  const nameOf = async (person: string): Promise<string> => {
    const result = await api.call('/synchronisation/get_person', {
      coordinator: member,
      person,
    });
    return result.outcome === CallOutcome.Done
      ? (result.answer.display_name ?? result.answer.full_name)
      : TEXTS.conflict.other;
  };

  // Says who registered each entry that the core refused to record again (E11).
  const explain = async (deployments: readonly Built[], offset: number): Promise<void> => {
    const register = await readRegister();
    const asked = await Promise.all(
      deployments.map(async (built) => ({
        built,
        registration: await registrationOf(built, register, offset),
      })),
    );
    const said = async (registration: Registration): Promise<string> => {
      if (typeof registration === 'string') {
        return TEXTS.conflict.unknown;
      }
      const when = formatMomentAt(registration.at, offset);
      return registration.by === member
        ? TEXTS.conflict.byYou(when)
        : TEXTS.conflict.by(await nameOf(registration.by), when);
    };
    const held = asked.filter(({ registration }) => registration !== 'none');
    // When none shows a registration, every deployment is named, as one of them holds it.
    const named = held.length > 0 ? held : asked;
    const lines = await Promise.all(
      named.map(async ({ built, registration }) =>
        TEXTS.conflict.line(
          `${built.camera_label} · ${built.station_label} · ${dayAt(built.start, offset)}`,
          await said(registration),
        ),
      ),
    );
    const registered = asked
      .filter(({ registration }) => typeof registration !== 'string')
      .map(({ built }) => built.built_deployment);
    const unsure = named.some(({ registration }) => typeof registration === 'string');
    setStep({ kind: 'conflict', lines, registered: new Set(registered), unsure });
  };

  const confirm = async (
    confirmation: Schemas['ImportConfirmation'],
    deployments: readonly Built[],
  ): Promise<void> => {
    if (step.kind !== 'preview' || source.kind === 'connect') {
      return;
    }
    setBusy(true);
    const result = await api.call('/field_register/confirm_import', {
      coordinator: member,
      confirmation,
    });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      onClose(TEXTS.preview.done(counted(deployments.length, 'despliegue', 'despliegues')));
    } else if (result.outcome === CallOutcome.Refused && result.refusal.status === 409) {
      await explain(deployments, source.choices.offset);
    } else {
      const cause = isFault(result)
        ? faultCause(confirmation, deployments, step.recorded)
        : undefined;
      const failure = cause === undefined ? failureText(result) : TEXTS.preview.faults[cause];
      setStep({ ...step, failure });
    }
  };

  const close = (): void => {
    onClose();
  };
  const fileLine = (file: string, choices: Choices): string => {
    const format = /\.(csv|json)$/i.exec(file)?.[1];
    const names = choices.surveyNames ?? [];
    return [
      TEXTS.mapping.fileLine(
        format === undefined ? '' : ` (${format.toUpperCase()})`,
        offsetLabel(choices.offset),
      ),
      names.length === 0 ? '' : TEXTS.mapping.surveyLine(names.join(', ')),
    ].join('');
  };
  const sourceLine = (): string => {
    if (source.kind === 'file') {
      return TEXTS.preview.fileSource(fileName(source.path));
    }
    return source.kind === 'project'
      ? TEXTS.preview.period(dayLabel(source.period.start), dayLabel(source.period.end))
      : '';
  };

  switch (step.kind) {
    case 'reading':
      return <p role="status">{TEXTS.flow.reading}</p>;
    case 'failed':
      return (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          <p>{TEXTS.flow.failed}</p>
          <p>{step.message}</p>
          <Button variant={ButtonVariant.Text} onClick={close}>
            {TEXTS.flow.back}
          </Button>
        </Banner>
      );
    case 'questions': {
      const kinds = new Set(step.changed.map((c) => c.change));
      const [kind] = kinds;
      return (
        <FrameDialog
          onClose={close}
          title={TEXTS.questions.title}
          description={TEXTS.questions.description}
          icon={<Glyph name="upload" />}
          iconTone="green"
        >
          <dl className="register-facts">
            <dt>{path === null ? TEXTS.questions.form : TEXTS.questions.file}</dt>
            <dd>
              {source.kind === 'file'
                ? TEXTS.questions.saved(fileName(source.path))
                : TEXTS.questions.connected}
            </dd>
            <dt>
              {kinds.size === 1 && kind !== undefined
                ? TEXTS.questions.kinds[kind]
                : TEXTS.questions.change}
            </dt>
            <dd>
              {step.changed.map(({ question, change }) => (
                <p key={question}>{CHANGE_LABELS[change](question)}</p>
              ))}
              <Choice
                label={TEXTS.questions.change}
                options={[
                  { value: 'leave', label: TEXTS.questions.leave },
                  { value: 'match', label: TEXTS.questions.match },
                ]}
                value={leave ? 'leave' : 'match'}
                onChange={(value) => {
                  setLeave(value === 'leave');
                }}
              />
            </dd>
            <dt>{TEXTS.questions.ifMissing}</dt>
            <dd>{TEXTS.questions.ifMissingText}</dd>
          </dl>
          <div className="register-actions">
            <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={close}>
              {TEXTS.questions.cancel}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="arrow-right" />}
              onClick={() => {
                void (leave ? read(step.changed) : map(step.changed));
              }}
            >
              {TEXTS.questions.next}
            </Button>
          </div>
        </FrameDialog>
      );
    }
    case 'mapping':
      return (
        <MappingStep
          questions={step.questions}
          known={step.known}
          changed={step.changed}
          blind={step.blind}
          sourceTitle={path === null ? TEXTS.mapping.projectSource : fileName(path)}
          sourceLine={
            source.kind === 'file'
              ? fileLine(source.path, source.choices)
              : TEXTS.mapping.projectLine
          }
          note={step.note}
          saveLabel={
            source.kind === 'connect' ? TEXTS.mapping.saveOnly : TEXTS.mapping.importDeployments
          }
          busy={busy}
          onBack={close}
          onSave={(matches) => {
            void save(matches);
          }}
        />
      );
    case 'changes':
      return source.kind === 'connect' ? null : (
        <ChangedAnswers
          member={member}
          changes={step.changes}
          offset={source.choices.offset}
          onConfirmed={() => {
            // The core now keeps Epicollect's present answers as the imported ones of each
            // visit that a choice named (QFR4-11), so this read need not ask about them again.
            void read([], { askChanges: false });
          }}
          onSkip={() => {
            setStep({ ...step, kind: 'preview', leftOut: new Set() });
          }}
        />
      );
    case 'preview':
      return request === undefined || source.kind === 'connect' ? null : (
        <PreviewDialog
          preview={step.preview}
          source={sourceLine()}
          offset={source.choices.offset}
          cameras={step.cameras}
          stations={step.stations}
          deleted={step.deleted}
          endable={step.endable}
          mayBeUnread={step.mayBeUnread}
          listsFailed={step.listsFailed}
          leftOut={step.leftOut}
          busy={busy}
          failure={step.failure}
          request={request}
          onClose={close}
          onConfirm={(confirmation, deployments) => {
            void confirm(confirmation, deployments);
          }}
        />
      );
    case 'conflict':
      return (
        <FrameDialog
          onClose={close}
          title={TEXTS.conflict.title}
          description={TEXTS.conflict.text}
          icon={<Glyph name="warning" />}
        >
          {step.lines.map((line) => (
            <p key={line}>{line}</p>
          ))}
          {step.unsure ? <p>{TEXTS.conflict.leftOut}</p> : null}
          <div className="register-actions">
            <Button variant={ButtonVariant.Soft} onClick={close}>
              {TEXTS.conflict.close}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              onClick={() => {
                void read([], { askChanges: false, leftOut: step.registered });
              }}
            >
              {TEXTS.conflict.again}
            </Button>
          </div>
        </FrameDialog>
      );
  }
}
