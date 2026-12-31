/**
 * The import of an archive of many cards (UC-14 V9, V10 and V11, Figma frame 791:106368): the
 * folder, the proposal of one deployment per station and period, the copy and its result.
 *
 * The core reads a folder of this computer, so the view offers no cloud storage (MI29 in
 * docs/design/media.md). The copy lasts longer than the window's connection to the core, so a lost
 * answer counts as a copy under way, and the import's background task says how far the copy got
 * and how it ended. A fault of the core also leaves a copy to check, since a disk can fail halfway.
 */

import { type ReactNode, useEffect, useEffectEvent, useRef, useState } from 'react';

import { ShellList } from '../../../shared/api/shell-lists.ts';
import type { components } from '../../../shared/api/schema.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useListChanges, useLocalApi } from '../../api/LocalApiContext.tsx';
import { newRecordId } from '../../api/record-id.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { DataTable } from '../../components/DataTable.tsx';
import { Glyph } from '../../components/icons.tsx';
import { ProgressBar } from '../../components/ProgressBar.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { countLabel, dayLabel, sizeLabel } from '../import-card/format.ts';
import {
  type ArchiveJob,
  rememberArchive,
  rememberedArchive,
  restoreArchive,
} from './archive-memory.ts';
import { ArchiveResult, Ending } from './ArchiveResult.tsx';
import { type Deployments, failureText, useDeployments } from './calls.ts';
import type { ShownCard } from './CardMedia.tsx';
import { deploymentName, localMoment } from './card-view.ts';
import { ARCHIVE_TEXTS as TEXTS, FAILURE_TEXTS } from './texts.ts';

type Schemas = components['schemas'];
type Source = Schemas['ArchiveSource'];
type Proposal = Schemas['ArchiveProposal'];
type Proposed = Schemas['ArchiveDeploymentProposal'];
type Card = Schemas['ArchiveCard'];
type Result = Schemas['ArchiveImportResult'];
type Task = Schemas['BackgroundTask'];
type Offer = Schemas['EntryOffer'];
type Survey = Schemas['SurveyListItem'];

// The core reads the folder on this computer whatever the location says (MI29).
const THIS_COMPUTER = 'this computer';

// Where the list of entries starts until she picks dates: before the register held any visit.
const EVERY_ENTRY_SINCE = '2000-01-01';

interface ProposalStage {
  readonly kind: 'proposal';
  readonly source: Source;
  readonly proposal: Proposal;
  // The code that the folders of each new station carry, which names it.
  readonly codes: ReadonlyMap<string, string>;
}

// What the view goes back to when a fault turns out to have copied nothing.
interface Fallback {
  readonly proposed: ProposalStage;
  readonly earlier: ArchiveJob | undefined;
}

type Stage =
  | { readonly kind: 'source' }
  | ProposalStage
  | {
      readonly kind: 'copying';
      readonly job: ArchiveJob;
      // Whether import_archive has yet to answer. Its answer may also be lost: to the window's
      // connection, or to a fault of the core.
      readonly importing: boolean;
      readonly fallback: Fallback | undefined;
      readonly result: Result | undefined;
      readonly task: Task | undefined;
      readonly unread: string | undefined;
    }
  | {
      readonly kind: 'ended';
      readonly job: ArchiveJob;
      readonly ending: Ending;
      readonly result: Result;
      readonly unread: string | undefined;
    };

type Copying = Extract<Stage, { kind: 'copying' }>;
type Ended = Extract<Stage, { kind: 'ended' }>;

// A campaign folder, and the folder of the card that carries it.
interface Campaign {
  readonly folder: string;
  readonly name: string;
}

interface Offers {
  readonly station: string;
  readonly name: string;
  readonly firstPhoto: string;
  readonly offers: readonly Offer[];
  readonly left: ReadonlySet<string>;
  // The period of the entries that she may add (UC-14 V11.2).
  readonly start: string;
  readonly end: string;
  // The campaign folder of the row that she asked for, which the next proposal drops.
  readonly campaign: Campaign | undefined;
  // Tells this list from the list of another row, which a late search must leave alone.
  readonly list: symbol;
  readonly searching: boolean;
  // Why its last search failed, which only this list says.
  readonly unread: string | undefined;
}

// Says whether an answer still counts, since she may move on while the core reads.
type StillWanted = () => boolean;

// A read of the result, and whether this computer never imported the archive (404).
type ResultRead =
  | { readonly result: Result; readonly unread: undefined; readonly never: false }
  | { readonly result: undefined; readonly unread: string; readonly never: boolean };

// A read of the task that the result names.
type TaskRead =
  | { readonly task: Task; readonly unread: undefined }
  | { readonly task: undefined; readonly unread: string };

// A read of a station's unregistered entries.
type OthersRead =
  | { readonly others: readonly Offer[]; readonly unread: undefined }
  | { readonly others: undefined; readonly unread: string };

const today = (): string => localMoment(new Date()).slice(0, 10);

// How the task of an import says that it ended; a task in any other state is still under way.
function endingOf(state: Schemas['TaskState'] | undefined): Ending | undefined {
  if (state === 'Cancelled') {
    return Ending.Cancelled;
  }
  if (state === 'Failed' || state === 'Interrupted') {
    return Ending.Stopped;
  }
  return state === 'Finished' ? Ending.Done : undefined;
}

// Counts what she starts, such as a step of the view, so that a late answer can tell whether she
// started another one since it was asked for.
function useTurns(): { readonly watch: () => StillWanted; readonly start: () => StillWanted } {
  const turn = useRef(0);
  const watch = (): StillWanted => {
    const asked = turn.current;
    return () => turn.current === asked;
  };
  const start = (): StillWanted => {
    turn.current += 1;
    return watch();
  };
  return { watch, start };
}

// A copy entered when one of its cards is in the result, whose earlier imports have other visits.
function copyEntered(job: ArchiveJob, result: Result): boolean {
  const visits = new Set(Object.values(job.cards).map((card) => card.visit));
  return result.imported_cards.some((card) => visits.has(card.visit.visit));
}

/** What the archive import needs. */
export interface ArchiveImportProps {
  /** The coordinator. */
  readonly person: string;
  /** Whether its tab is the one in view. */
  readonly shown: boolean;
  /** Called when she decides on the files of a waiting card. */
  readonly onOpenCard: (card: ShownCard) => void;
}

/**
 * Draws the import of an archive.
 *
 * @param props - Who imports, whether the view shows and where a waiting card goes.
 * @returns The view.
 */
export function ArchiveImport({ person, shown, onOpenCard }: ArchiveImportProps): ReactNode {
  const api = useLocalApi();
  const [folder, setFolder] = useState('');
  const [pattern, setPattern] = useState<string>(TEXTS.defaultPattern);
  const [touched, setTouched] = useState(false);
  const [stage, setStage] = useState<Stage>({ kind: 'source' });
  // The step whose tree PACHA reads, so that a step she reaches meanwhile is not busy.
  const [reading, setReading] = useState<Stage>();
  const busy = reading === stage;
  const steps = useTurns();
  // The entries that she asked for on a row of the proposal.
  const asks = useTurns();
  const [problem, setProblem] = useState<string>();
  const [left, setLeft] = useState<ReadonlySet<string>>(new Set());
  const [surveys, setSurveys] = useState<ReadonlyMap<string, string>>(new Map());
  const [mappings, setMappings] = useState<ReadonlyMap<string, string>>(new Map());
  const [offers, setOffers] = useState<Offers>();
  // The campaign folder of each deployment that she registered, by the folder of its first card.
  const [campaigns, setCampaigns] = useState<ReadonlyMap<string, string>>(new Map());
  // A change of the register reads the deployments again, to name the new one.
  const [registered, setRegistered] = useState(0);
  const [surveysAsked, setSurveysAsked] = useState(0);
  const deployments = useDeployments(person, String(registered));
  const known = useLoaded(
    async (): Promise<Loaded<readonly Survey[]>> => {
      const result = await api.call('/field_register/list_surveys', { member: person });
      return result.outcome === CallOutcome.Done
        ? { kind: 'ready', value: result.answer }
        : { kind: 'failed', message: failureText(result) };
    },
    `${person}:${String(surveysAsked)}`,
  );
  const named: Deployments = deployments.kind === 'ready' ? deployments.value : new Map();

  function readEnded(asked: Stage): void {
    setReading((now) => (now === asked ? undefined : now));
  }

  async function folderStation(
    cardFolder: string,
    wanted: StillWanted,
  ): Promise<Schemas['FolderStation'] | undefined> {
    const result = await api.call('/media/get_folder_station', {
      coordinator: person,
      card_folder: cardFolder,
    });
    if (result.outcome !== CallOutcome.Done) {
      if (wanted()) {
        setProblem(failureText(result));
      }
      return undefined;
    }
    return result.answer;
  }

  // The core opens a photo of every card folder, so she may leave before the proposal arrives.
  async function propose(source: Source, here: StillWanted): Promise<void> {
    const result = await api.call('/media/get_archive_proposal', { coordinator: person, source });
    if (result.outcome !== CallOutcome.Done) {
      if (here()) {
        setProblem(failureText(result));
      }
      return;
    }
    const codes = new Map<string, string>();
    for (const row of result.answer.new_deployments) {
      const [first] = row.cards;
      if (first !== undefined) {
        const found = await folderStation(first.folder, here);
        codes.set(row.station, found?.folder_name ?? first.card_label);
      }
    }
    if (here()) {
      setStage({ kind: 'proposal', source, proposal: result.answer, codes });
    }
  }

  async function readTree(): Promise<void> {
    const here = steps.watch();
    setReading(stage);
    setProblem(undefined);
    const saved = await api.call('/media/save_folder_name_pattern', {
      coordinator: person,
      folder_name_pattern: pattern.trim(),
    });
    if (!here()) {
      return;
    }
    if (saved.outcome === CallOutcome.Done) {
      setLeft(new Set());
      setSurveys(new Map());
      setCampaigns(new Map());
      // The entries of the archive read before are not wanted on this one.
      setOffers(undefined);
      await propose({ location: THIS_COMPUTER, top_folder: folder.trim() }, here);
    } else {
      const invalid = saved.outcome === CallOutcome.Refused && saved.refusal.status === 422;
      setProblem(invalid ? TEXTS.patternProblem : failureText(saved));
    }
    readEnded(stage);
  }

  async function readTask(task: string): Promise<TaskRead> {
    const read = await api.call('/desktop_shell/get_background_task', { member: person, task });
    return read.outcome === CallOutcome.Done
      ? { task: read.answer, unread: undefined }
      : { task: undefined, unread: failureText(read) };
  }

  async function readResult(source: Source): Promise<ResultRead> {
    const read = await api.call('/media/get_archive_import_result', {
      coordinator: person,
      source,
    });
    if (read.outcome === CallOutcome.Done) {
      return { result: read.answer, unread: undefined, never: false };
    }
    const never = read.outcome === CallOutcome.Refused && read.refusal.status === 404;
    return { result: undefined, unread: failureText(read), never };
  }

  // A read may answer after she left the copy that asked for it, or after import_archive
  // answered, so it changes only the stage that still waits for it.
  function amend(asked: Copying, change: (now: Copying) => Stage): void {
    setStage((now) =>
      now.kind === 'copying' && now.job === asked.job && now.importing === asked.importing
        ? change(now)
        : now,
    );
  }

  async function follow(copying: Copying): Promise<void> {
    const read = await readResult(copying.job.source);
    const tracked = read.result === undefined ? undefined : await readTask(read.result.task);
    const ending = endingOf(tracked?.task?.state);
    const nothingEntered =
      read.never ||
      (ending !== undefined && read.result !== undefined && !copyEntered(copying.job, read.result));
    if (copying.fallback !== undefined && nothingEntered) {
      const { proposed, earlier } = copying.fallback;
      restoreArchive(person, copying.job, earlier);
      amend(copying, () => proposed);
      return;
    }
    // import_archive answers as usual after a cancel or a full disk, so only the task tells the
    // endings apart. While the import runs, the view waits for its answer.
    const ended = copying.importing ? undefined : ending;
    const { result } = read;
    amend(copying, (now) =>
      ended !== undefined && result !== undefined
        ? { kind: 'ended', job: now.job, ending: ended, result, unread: undefined }
        : {
            ...now,
            result: result ?? now.result,
            task: tracked?.task ?? now.task,
            unread: read.unread ?? tracked?.unread,
          },
    );
  }

  // A card leaves the waiting list once she resolves it, so the result is read again (D-684).
  async function reread(ended: Ended): Promise<void> {
    const read = await readResult(ended.job.source);
    setStage((now) =>
      now.kind === 'ended' && now.job === ended.job
        ? { ...now, result: read.result ?? now.result, unread: read.unread }
        : now,
    );
  }

  // The core reads the archive's whole folder tree for each result, so only the tab in view asks.
  function refresh(): void {
    if (!shown) {
      return;
    }
    if (stage.kind === 'copying') {
      void follow(stage);
    } else if (stage.kind === 'ended') {
      void reread(stage);
    }
  }

  useListChanges(ShellList.BackgroundTasks, refresh);
  const refreshWhenShown = useEffectEvent(refresh);
  useEffect(() => {
    if (shown) {
      // The read starts once the tab has drawn, outside the effect's own run.
      queueMicrotask(() => {
        refreshWhenShown();
      });
    }
  }, [shown]);

  async function importArchive(
    proposed: Extract<Stage, { kind: 'proposal' }>,
    confirmed: readonly Proposed[],
  ): Promise<void> {
    const { source } = proposed;
    const cards = confirmed.flatMap((each) => each.cards);
    const job: ArchiveJob = {
      // Only the window keeps this identifier. It takes the form of a record's all the same, so
      // that the window makes its identifiers in one way (D-580).
      id: newRecordId(),
      source,
      total: cards.length,
      cards: Object.fromEntries(
        cards.flatMap(({ card_label, folder, visit }) =>
          visit === null ? [] : [[card_label, { visit, folder }]],
        ),
      ),
    };
    const earlier = rememberedArchive(person);
    // She may leave during a long copy, so the way back is kept before the copy starts.
    rememberArchive(person, job);
    const copying = {
      kind: 'copying',
      job,
      importing: true,
      fallback: undefined,
      result: undefined,
      task: undefined,
      unread: undefined,
    } as const;
    setProblem(undefined);
    // A row of the proposal that she asked for must not report on the copy.
    asks.start();
    setStage(copying);
    const done = await api.call('/media/import_archive', {
      coordinator: person,
      confirmation: {
        source,
        confirmed_deployments: confirmed.map((each) => each.key),
        folder_mappings: [],
        skipped_folders: [],
        survey_choices: confirmed.flatMap((each) => {
          const survey = surveys.get(each.key) ?? defaultSurvey(each);
          return survey === '' ? [] : [{ deployment: each.key, survey }];
        }),
      },
    });
    // A fault of the core (500 or 503) can strike after cards entered, unlike a refusal.
    const fault =
      done.outcome === CallOutcome.Refused &&
      (done.refusal.status === 500 || done.refusal.status === 503);
    if (done.outcome === CallOutcome.NotSent || (done.outcome === CallOutcome.Refused && !fault)) {
      restoreArchive(person, job, earlier);
      setProblem(failureText(done));
      setStage(proposed);
      return;
    }
    if (done.outcome === CallOutcome.Refused) {
      setProblem(failureText(done));
    }
    const answered: Copying = {
      ...copying,
      importing: false,
      fallback: fault ? { proposed, earlier } : undefined,
    };
    setStage(answered);
    await follow(answered);
  }

  async function resume(job: ArchiveJob): Promise<void> {
    const copying = {
      kind: 'copying',
      job,
      importing: false,
      fallback: undefined,
      result: undefined,
      task: undefined,
      unread: undefined,
    } as const;
    steps.start();
    setProblem(undefined);
    setStage(copying);
    await follow(copying);
  }

  // The name of the campaign folder of a deployment that she registered in this view.
  function folderCampaign(proposed: Proposed): string | undefined {
    const [first] = proposed.cards;
    return first === undefined ? undefined : campaigns.get(first.folder);
  }

  // The survey that the campaign folder's name matches, or none (UC-14 V9.2, D-655).
  function defaultSurvey(proposed: Proposed): string {
    const name = folderCampaign(proposed) ?? proposed.survey_name;
    const match =
      known.kind === 'ready' ? known.value.find((each) => each.name === name) : undefined;
    return match?.survey ?? '';
  }

  async function cancel(task: string): Promise<void> {
    // She may leave the copy before the core refuses, and its reason belongs to the copy alone.
    const here = steps.watch();
    // The task's own state says when the cancel took effect, so nothing else changes here.
    const result = await api.call('/desktop_shell/cancel_task', { member: person, task });
    if (result.outcome !== CallOutcome.Done && here()) {
      setProblem(failureText(result));
    }
  }

  async function unregistered(station: string, start: string, end: string): Promise<OthersRead> {
    const read = await api.call('/field_register/list_unregistered_entries', {
      coordinator: person,
      station,
      period: { start, end },
    });
    return read.outcome === CallOutcome.Done
      ? { others: read.answer, unread: undefined }
      : { others: undefined, unread: failureText(read) };
  }

  // Adds the entries of others to those she keeps marked, which the dates never drop.
  function offering(asked: Offers, others: readonly Offer[]): Offers {
    const marked = asked.offers.filter((each) => !asked.left.has(each.entry));
    const kept = new Set(marked.map((each) => each.entry));
    const added = others.filter((each) => !kept.has(each.entry));
    return {
      ...asked,
      offers: [...marked, ...added].sort((a, b) => a.moment.localeCompare(b.moment)),
      left: new Set(added.map((each) => each.entry)),
    };
  }

  // Marks the entries around the card's first photo (V11.1) and offers the station's other
  // unregistered entries for her to add (V11.2).
  async function offerEntries(
    station: string,
    name: string,
    firstPhoto: string,
    campaign: Campaign | undefined,
    wanted: StillWanted,
  ): Promise<void> {
    setProblem(undefined);
    const around = await api.call('/field_register/list_card_entries', {
      coordinator: person,
      station,
      first_photo_time: firstPhoto,
    });
    if (!wanted()) {
      return;
    }
    if (around.outcome !== CallOutcome.Done) {
      setProblem(failureText(around));
      return;
    }
    const asked = {
      station,
      name,
      firstPhoto,
      campaign,
      start: EVERY_ENTRY_SINCE,
      end: today(),
      offers: around.answer.filter((each) => !each.registered),
      left: new Set<string>(),
      list: Symbol(station),
      searching: false,
      unread: undefined,
    };
    const read = await unregistered(station, asked.start, asked.end);
    if (!wanted()) {
      return;
    }
    if (read.others === undefined) {
      setProblem(read.unread);
      return;
    }
    setOffers(offering(asked, read.others));
  }

  async function searchEntries(asked: Offers): Promise<void> {
    setProblem(undefined);
    setOffers({ ...asked, searching: true, unread: undefined });
    const read = await unregistered(asked.station, asked.start, asked.end);
    // Only the list that asked takes the answer or its reason, and it keeps what she changed.
    setOffers((now) => {
      if (now?.list !== asked.list) {
        return now;
      }
      const idle = { ...now, searching: false, unread: read.unread };
      return read.others === undefined ? idle : offering(idle, read.others);
    });
  }

  async function offerForCard(card: Card): Promise<void> {
    const wanted = asks.start();
    setProblem(undefined);
    const found = await folderStation(card.folder, wanted);
    if (found === undefined || !wanted()) {
      return;
    }
    if (found.station === null) {
      setProblem(FAILURE_TEXTS.unknown);
      return;
    }
    const code = [...named.values()].find((each) => each.station === found.station)?.place?.code;
    await offerEntries(
      found.station,
      code ?? found.folder_name,
      card.first_photo_time,
      undefined,
      wanted,
    );
  }

  async function register(source: Source, chosen: Offers): Promise<void> {
    const here = steps.watch();
    setReading(stage);
    setProblem(undefined);
    const result = await api.call('/field_register/register_deployment_from_entries', {
      coordinator: person,
      station: chosen.station,
      entries: chosen.offers
        .filter((each) => !chosen.left.has(each.entry))
        .map((each) => each.entry),
    });
    if (result.outcome === CallOutcome.Done) {
      if (chosen.campaign !== undefined) {
        setCampaigns(new Map(campaigns).set(chosen.campaign.folder, chosen.campaign.name));
      }
      setRegistered((count) => count + 1);
      await propose(source, here);
      // The list that she asked for on another row meanwhile stays open.
      setOffers((now) => (now?.list === chosen.list ? undefined : now));
    } else if (here()) {
      setProblem(failureText(result));
    }
    readEnded(stage);
  }

  // A mapping names the code that the folder carries, so it serves the camera's later cards too
  // (MI23 and MQ21 in docs/design/media.md).
  async function saveMapping(source: Source, name: string, station: string): Promise<void> {
    const here = steps.watch();
    setReading(stage);
    setProblem(undefined);
    const found = await folderStation(name, here);
    if (found !== undefined) {
      const result = await api.call('/media/save_folder_mapping', {
        coordinator: person,
        folder_name: found.folder_name,
        station,
      });
      if (result.outcome === CallOutcome.Done) {
        await propose(source, here);
      } else if (here()) {
        setProblem(failureText(result));
      }
    }
    readEnded(stage);
  }

  // Only the proposal names deployments, so only there does a failed read of them matter.
  const unnamed =
    stage.kind === 'proposal' && deployments.kind === 'failed' ? deployments.message : undefined;
  const failed = problem ?? unnamed;
  const alert =
    failed === undefined ? null : (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
        {failed}
      </Banner>
    );
  const unreadAlert = (unread: string): ReactNode => (
    <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
      {TEXTS.unread(unread)}
    </Banner>
  );

  if (stage.kind === 'source') {
    const last = rememberedArchive(person);
    return (
      <form
        className="import-card"
        aria-labelledby="archive-source"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          setTouched(true);
          if (folder.trim() !== '') {
            void readTree();
          }
        }}
      >
        <h2 id="archive-source" className="import-card__title">
          {TEXTS.sourceTitle}
        </h2>
        <p>{TEXTS.intro}</p>
        {alert}
        <TextField
          label={TEXTS.folder}
          hint={TEXTS.folderHint}
          value={folder}
          onChange={(event) => {
            setFolder(event.target.value);
          }}
          check={
            touched && folder.trim() === ''
              ? { kind: 'error', message: TEXTS.folderMissing }
              : undefined
          }
        />
        <TextField
          label={TEXTS.pattern}
          hint={TEXTS.patternHint}
          value={pattern}
          onChange={(event) => {
            setPattern(event.target.value);
          }}
        />
        <div className="archive-proposal__acts">
          <Button variant={ButtonVariant.Primary} type="submit" busy={busy} disabled={busy}>
            {TEXTS.read}
          </Button>
          {last === undefined ? null : (
            <Button
              variant={ButtonVariant.Soft}
              onClick={() => {
                void resume(last);
              }}
            >
              {TEXTS.lastResult}
            </Button>
          )}
        </div>
        {busy ? <p role="status">{TEXTS.reading}</p> : null}
      </form>
    );
  }

  const toSource = (): void => {
    steps.start();
    // A row of the proposal that she asked for must not report on the origin.
    asks.start();
    setProblem(undefined);
    setStage({ kind: 'source' });
  };

  if (stage.kind === 'copying') {
    // The archive's task counts whole cards, and only those of this import (D-574).
    const done = stage.task?.units_done ?? 0;
    const total = stage.task?.units_total ?? stage.job.total;
    const task = stage.result?.task;
    return (
      <section className="import-card" aria-labelledby="archive-copying">
        <h2 id="archive-copying" className="import-card__title">
          {TEXTS.copyingTitle}
        </h2>
        <Banner tone={BannerTone.Info} icon={<Glyph name="arrows-clockwise" />}>
          {TEXTS.background}
        </Banner>
        {alert}
        {stage.unread === undefined ? null : unreadAlert(stage.unread)}
        <p role="status">{TEXTS.copying(done, total)}</p>
        <ProgressBar label={TEXTS.progress} done={done} total={total} />
        <div className="archive-proposal__acts">
          {stage.unread === undefined ? null : (
            <Button
              variant={ButtonVariant.Soft}
              onClick={() => {
                void follow(stage);
              }}
            >
              {TEXTS.readAgain}
            </Button>
          )}
          {stage.unread === undefined || stage.importing ? null : (
            <Button variant={ButtonVariant.Soft} onClick={toSource}>
              {TEXTS.back}
            </Button>
          )}
          <Button
            variant={ButtonVariant.Danger}
            disabled={task === undefined}
            onClick={() => {
              if (task !== undefined) {
                void cancel(task);
              }
            }}
          >
            {TEXTS.cancel}
          </Button>
        </div>
      </section>
    );
  }

  if (stage.kind === 'ended') {
    return (
      <div className="archive-proposal">
        {stage.unread === undefined ? null : (
          <>
            {unreadAlert(stage.unread)}
            <div>
              <Button
                variant={ButtonVariant.Soft}
                onClick={() => {
                  void reread(stage);
                }}
              >
                {TEXTS.readAgain}
              </Button>
            </div>
          </>
        )}
        <ArchiveResult
          job={stage.job}
          ending={stage.ending}
          result={stage.result}
          onOpenCard={onOpenCard}
          onAgain={toSource}
        />
      </div>
    );
  }

  const { source, proposal, codes } = stage;
  const rows = [...proposal.registered_deployments, ...proposal.new_deployments];
  const confirmed = proposal.registered_deployments.filter((each) => !left.has(each.key));
  const cards = confirmed.reduce((sum, each) => sum + each.cards.length, 0);
  const { estimate } = proposal;
  // No operation lists the stations, so a station is known by a deployment or by its folders.
  const stations = new Map([
    ...[...named.values()].flatMap((each) => {
      const code = each.place?.code;
      return code === undefined ? [] : [[each.station, code] as const];
    }),
    ...codes,
  ]);
  const stationName = (station: string): string => stations.get(station) ?? TEXTS.unknownStation;
  // Two deployments of one station differ by their period, which the name carries.
  const rowName = (row: Proposed): string =>
    row.deployment === null ? stationName(row.station) : deploymentName(named.get(row.deployment));
  if (
    rows.length === 0 &&
    proposal.cards_without_visit.length === 0 &&
    proposal.unmatched_folders.length === 0
  ) {
    return (
      <section className="import-card" aria-label={TEXTS.proposalTitle}>
        {alert}
        <p role="status">{TEXTS.nothing}</p>
        <div>
          <Button variant={ButtonVariant.Soft} onClick={toSource}>
            {TEXTS.back}
          </Button>
        </div>
      </section>
    );
  }
  return (
    <div className="archive-proposal">
      {alert}
      {known.kind === 'failed' ? (
        <>
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
            {TEXTS.surveysUnread(known.message)}
          </Banner>
          <div>
            <Button
              variant={ButtonVariant.Soft}
              onClick={() => {
                setSurveysAsked(surveysAsked + 1);
              }}
            >
              {FAILURE_TEXTS.retry}
            </Button>
          </div>
        </>
      ) : null}
      <DataTable<Proposed>
        title={TEXTS.proposalTitle}
        description={TEXTS.proposalText}
        rows={rows}
        rowKey={(row) => row.key}
        columns={[
          {
            key: 'station',
            header: TEXTS.station,
            width: 110,
            render: (row) => stationName(row.station),
          },
          {
            key: 'cards',
            header: TEXTS.cards,
            width: 200,
            render: (row) => row.cards.map((card) => card.card_label).join(', '),
          },
          {
            key: 'files',
            header: TEXTS.files,
            width: 90,
            render: (row) => countLabel(row.cards.reduce((sum, card) => sum + card.file_count, 0)),
          },
          {
            key: 'deployment',
            header: TEXTS.deployment,
            width: 240,
            render: (row) => (row.deployment === null ? TEXTS.notYet : rowName(row)),
          },
          {
            key: 'survey',
            header: TEXTS.survey,
            width: 240,
            render: (row) => {
              if (row.deployment === null) {
                return row.survey_name === null ? null : TEXTS.folderSays(row.survey_name);
              }
              const campaign = folderCampaign(row);
              let hint: string | undefined;
              if (campaign !== undefined) {
                hint = TEXTS.folderSays(campaign);
              } else if (row.survey_name !== null) {
                hint = TEXTS.registerSays(row.survey_name);
              }
              return (
                <SelectField
                  label={TEXTS.surveyName(rowName(row))}
                  labelHidden
                  hint={hint}
                  value={surveys.get(row.key) ?? defaultSurvey(row)}
                  onValueChange={(value) => {
                    setSurveys(new Map(surveys).set(row.key, value === NONE ? '' : value));
                  }}
                  placeholder={TEXTS.noSurvey}
                  options={[
                    { value: NONE, label: TEXTS.noSurvey },
                    ...(known.kind === 'ready' ? known.value : []).map((each) => ({
                      value: each.survey,
                      label: each.name,
                    })),
                  ]}
                />
              );
            },
          },
          {
            key: 'confirm',
            header: TEXTS.confirm,
            width: 160,
            render: (row) =>
              row.deployment === null ? (
                <Button
                  variant={ButtonVariant.Soft}
                  aria-label={TEXTS.proposeName(rowName(row))}
                  onClick={() => {
                    const [first] = row.cards;
                    if (first !== undefined) {
                      const campaign =
                        row.survey_name === null
                          ? undefined
                          : { folder: first.folder, name: row.survey_name };
                      void offerEntries(
                        row.station,
                        rowName(row),
                        first.first_photo_time,
                        campaign,
                        asks.start(),
                      );
                    }
                  }}
                >
                  {TEXTS.propose}
                </Button>
              ) : (
                <input
                  type="checkbox"
                  className="archive-proposal__check"
                  aria-label={TEXTS.confirmName(rowName(row))}
                  checked={!left.has(row.key)}
                  onChange={() => {
                    const next = new Set(left);
                    if (!next.delete(row.key)) {
                      next.add(row.key);
                    }
                    setLeft(next);
                  }}
                />
              ),
          },
        ]}
      />
      {proposal.cards_without_visit.length === 0 ? null : (
        <section className="import-card" aria-labelledby="archive-without-visit">
          <h2 id="archive-without-visit" className="import-card__title">
            {TEXTS.withoutVisit}
          </h2>
          <ul className="archive-proposal__list">
            {proposal.cards_without_visit.map((card) => (
              <li key={card.folder}>
                <span>{`${card.card_label} · ${dayLabel(card.first_photo_time)}`}</span>
                <Button
                  variant={ButtonVariant.Soft}
                  aria-label={TEXTS.withoutVisitName(card.card_label)}
                  onClick={() => {
                    void offerForCard(card);
                  }}
                >
                  {TEXTS.propose}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {offers === undefined ? null : (
        <section className="import-card" aria-labelledby="archive-entries">
          <h2 id="archive-entries" className="import-card__title">
            {TEXTS.entriesTitle(offers.name)}
          </h2>
          <div className="archive-proposal__acts">
            <TextField
              label={TEXTS.from}
              type="date"
              value={offers.start}
              onChange={(event) => {
                setOffers({ ...offers, start: event.target.value });
              }}
            />
            <TextField
              label={TEXTS.until}
              type="date"
              value={offers.end}
              onChange={(event) => {
                setOffers({ ...offers, end: event.target.value });
              }}
            />
            <Button
              variant={ButtonVariant.Soft}
              busy={offers.searching}
              disabled={offers.start === '' || offers.end === ''}
              onClick={() => {
                void searchEntries(offers);
              }}
            >
              {TEXTS.search}
            </Button>
          </div>
          {offers.unread === undefined ? null : (
            <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
              {offers.unread}
            </Banner>
          )}
          {offers.offers.length === 0 ? (
            <p>
              {TEXTS.noEntries} <a href="#/campanas">Campañas y despliegues</a>
            </p>
          ) : (
            <>
              <p>{TEXTS.entriesText(dayLabel(offers.firstPhoto))}</p>
              <ul className="archive-proposal__list">
                {offers.offers.map((offer) => (
                  <li key={offer.entry}>
                    <label>
                      <input
                        type="checkbox"
                        checked={!offers.left.has(offer.entry)}
                        onChange={() => {
                          const next = new Set(offers.left);
                          if (!next.delete(offer.entry)) {
                            next.add(offer.entry);
                          }
                          setOffers({ ...offers, left: next });
                        }}
                      />
                      {TEXTS.entryName(
                        TEXTS.actions[offer.action],
                        dayLabel(offer.moment),
                        offer.camera_label,
                      )}
                    </label>
                  </li>
                ))}
              </ul>
              <div>
                <Button
                  variant={ButtonVariant.Soft}
                  busy={busy}
                  disabled={busy || offers.left.size === offers.offers.length}
                  onClick={() => {
                    void register(source, offers);
                  }}
                >
                  {TEXTS.register}
                </Button>
              </div>
            </>
          )}
        </section>
      )}
      {proposal.unmatched_folders.length === 0 ? null : (
        <section className="import-card" aria-labelledby="archive-unmatched">
          <h2 id="archive-unmatched" className="import-card__title">
            {TEXTS.unmatched}
          </h2>
          <p>{TEXTS.unmatchedText}</p>
          <ul className="archive-proposal__list">
            {proposal.unmatched_folders.map((name) => (
              <li key={name}>
                <SelectField
                  label={TEXTS.mapping(name)}
                  placeholder={TEXTS.mappingPlaceholder}
                  value={mappings.get(name)}
                  onValueChange={(station) => {
                    setMappings(new Map(mappings).set(name, station));
                  }}
                  options={[...stations].map(([value, label]) => ({ value, label }))}
                />
                <Button
                  variant={ButtonVariant.Soft}
                  aria-label={TEXTS.saveMapping(name)}
                  disabled={busy || mappings.get(name) === undefined}
                  onClick={() => {
                    void saveMapping(source, name, mappings.get(name) ?? '');
                  }}
                >
                  {TEXTS.save}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="import-card">
        {estimate.minimum_days > 0 ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="clock" />}>
            {TEXTS.estimate(
              sizeLabel(estimate.total_size),
              driveLimitLabel(estimate.daily_limit),
              estimate.minimum_days,
            )}
          </Banner>
        ) : null}
        <p>{TEXTS.waits}</p>
        {busy ? <p role="status">{TEXTS.reading}</p> : null}
        <div className="archive-proposal__acts">
          <Button
            variant={ButtonVariant.Primary}
            // A proposal that PACHA reads again may add the deployment that she just registered.
            disabled={cards === 0 || known.kind !== 'ready' || busy}
            onClick={() => {
              void importArchive(stage, confirmed);
            }}
          >
            {TEXTS.import(cards)}
          </Button>
          <Button variant={ButtonVariant.Soft} onClick={toSource}>
            {TEXTS.back}
          </Button>
        </div>
      </div>
    </div>
  );
}

// Radix Select takes no empty value, so «Sin campaña» has a value of its own.
const NONE = 'none';

// Drive counts its daily limit in gigabytes of 2^30 bytes, so the core sends 750 × 2^30, and the
// screen says 750 GB as UC-14 V9.4 does.
function driveLimitLabel(bytes: number): string {
  return `${countLabel(Math.round(bytes / 2 ** 30))}\u00a0GB`;
}
