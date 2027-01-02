/**
 * One person's page, frame 53:3183: her data, roles, activity, computers and assignments, with
 * every act of UC-36 Update and Delete.
 */

import { type ReactNode, useMemo, useRef, useState } from 'react';

import { useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { useBriefNotices } from '../../components/BriefNotices.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { Switch } from '../../components/Switch.tsx';
import { TextField } from '../../components/TextField.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { act, type ActEnd, read, readActiveCoordinators } from './calls.ts';
import { ANOTHER_PERSON, EntryQuestion } from './EntryQuestion.tsx';
import {
  AnonymiseDialog,
  BackupsDialog,
  backupText,
  DeactivateDialog,
  DeleteDialog,
  ExcludeDialog,
  OpenAssignmentDialog,
  RevokeDialog,
} from './PersonDialogs.tsx';
import { SpecialtyField } from './SpecialtyField.tsx';
import { SpecialtyText } from './SpecialtyText.tsx';
import {
  agoText,
  computerName,
  dayText,
  formOf,
  fullNameText,
  hasSpecialty,
  percentDone,
  type PersonDetail,
  type Role,
  roleChanges,
  type RoleForm,
  ROLES,
  rolesStatusAndContact,
  shownName,
  specialtyChange,
} from './people-view.ts';
import {
  ASSIGNMENT_STATES,
  FOLDER_NAMES,
  ROLE_HINTS,
  ROLE_NAMES,
  SECURITY_ACTS,
  TEXTS,
} from './texts.ts';
import { useRecordedEntries } from './use-recorded-entries.ts';
import { useTaxonomicGroups } from './use-taxonomic-groups.ts';
import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

type PageDialog =
  | { readonly kind: 'deactivate' }
  | { readonly kind: 'open-assignment' }
  | { readonly kind: 'anonymise' }
  | { readonly kind: 'delete' }
  | { readonly kind: 'revoke'; readonly computer: Schemas['ConnectedDevice'] }
  | { readonly kind: 'backups'; readonly backups: readonly Schemas['BackupHeld'][] }
  | { readonly kind: 'exclude'; readonly role: Role };

/** Who looks at whom, and what the page tells the screen. */
export interface PersonPageProps {
  readonly coordinator: string;
  readonly person: string;
  readonly thisComputer: string;
  readonly now: Date;
  readonly onBack: () => void;
  /** Runs after an act, so the listing reads again. */
  readonly onChanged: () => void;
  /** Runs when the person no longer exists, with the words that say what was withdrawn. */
  readonly onDeleted: (words: string) => void;
}

/**
 * Reads one person and draws her page once the core answers.
 *
 * @param props - Who looks at whom, and what the page tells the screen.
 * @returns The page, a reading line or the failure with a retry.
 */
export function PersonPage(props: PersonPageProps): ReactNode {
  const api = useLocalApi();
  const [revision, setRevision] = useState(0);
  // The dialogs and the message live here, above the form, so a new reading of the person keeps
  // the warnings that follow an act (V9, V12). The first of the queue shows.
  const [dialogs, setDialogs] = useState<readonly PageDialog[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const detail = useLoaded(
    () =>
      read(api, '/synchronisation/get_person', {
        coordinator: props.coordinator,
        person: props.person,
      }),
    `${props.person} ${String(revision)}`,
  );
  const reload = (): void => {
    setRevision((current) => current + 1);
  };
  const back = (
    <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />} onClick={props.onBack}>
      {TEXTS.backToPeople}
    </Button>
  );
  if (detail.kind !== 'ready') {
    return (
      <>
        {back}
        {detail.kind === 'loading' ? (
          <p role="status">{TEXTS.reading}</p>
        ) : (
          <>
            <p role="alert">{detail.message}</p>
            <Button variant={ButtonVariant.Secondary} onClick={reload}>
              {TEXTS.retry}
            </Button>
          </>
        )}
      </>
    );
  }
  return (
    <>
      {back}
      <PersonForm
        {...props}
        // Every heading and dialog of the page reads the name from here, never a blank one.
        detail={{ ...detail.value, full_name: shownName(detail.value) }}
        writtenName={detail.value.full_name}
        fullName={fullNameText(detail.value)}
        revision={revision}
        dialogs={dialogs}
        setDialogs={setDialogs}
        message={message}
        setMessage={setMessage}
        reload={reload}
      />
    </>
  );
}

// A refusal of a join tells about the entry: the person of the page holds no record and no
// assignment yet.
function joinFailure(end: ActEnd, entryName: string): string | null {
  switch (end.refusal) {
    case 'PersonHoldsRecords':
      return TEXTS.entryHoldsRecords(entryName);
    case 'PersonHoldsOpenAssignment':
      return TEXTS.entryHoldsAssignment(entryName);
    case 'AnonymisedStaysInactive':
      return TEXTS.entryAnonymised;
    default:
      return end.failure;
  }
}

interface PersonFormProps extends PersonPageProps {
  readonly detail: PersonDetail;
  /** The full name that she wrote, empty until an exchange reads her person file (D-770). */
  readonly writtenName: string;
  /** What the field «Nombre completo» reads, which may differ from the page's name of her. */
  readonly fullName: string;
  readonly revision: number;
  readonly dialogs: readonly PageDialog[];
  readonly setDialogs: (dialogs: readonly PageDialog[]) => void;
  readonly message: string | null;
  readonly setMessage: (message: string | null) => void;
  readonly reload: () => void;
}

function PersonForm({
  coordinator,
  thisComputer,
  now,
  detail,
  writtenName,
  fullName,
  revision,
  dialogs,
  setDialogs,
  message,
  setMessage,
  reload,
  onBack,
  onChanged,
  onDeleted,
}: PersonFormProps): ReactNode {
  const api = useLocalApi();
  const notices = useBriefNotices();
  const person = detail.person;
  const held = detail.roles.map((one) => one.role);
  const [form, setForm] = useState<RoleForm>(() => formOf(detail));
  const [specialty, setSpecialty] = useState<readonly string[]>(detail.specialty);
  const entries = useRecordedEntries(coordinator, detail, revision);
  const [answer, setAnswer] = useState<string | null>(null);
  // An entry that the last reading no longer gives takes her answer with her.
  const known = entries.kind === 'ready' ? entries.value : [];
  const entry = known.find((one) => one.person === answer) ?? null;
  const asksWho = entries.kind === 'failed' || known.length > 0;
  const dataCard = useRef<HTMLElement>(null);
  // The switches and chips start again from what she holds whenever a new reading differs (E8).
  // The page keeps its elements, so a save leaves the keyboard focus on its button (D-1106).
  const reading = JSON.stringify([detail.roles, detail.specialty, detail.status]);
  const [shownReading, setShownReading] = useState(reading);
  if (shownReading !== reading) {
    setShownReading(reading);
    setForm(formOf(detail));
    setSpecialty(detail.specialty);
    setAnswer(null);
  }
  // An entry's roles and specialty replace what the form holds, and the coordinator may then
  // change them. Another answer after an entry starts the form again without her changes, since
  // the form does not tell them from the entry's, and nobody else may keep a role of the entry.
  const answerEntry = (next: string): void => {
    const source = known.find((one) => one.person === next) ?? (entry === null ? null : detail);
    if (source !== null) {
      setForm(formOf(source));
      setSpecialty(source.specialty);
    }
    setMessage(null);
    setAnswer(next);
  };
  const species = useTaxonomicGroups(coordinator);
  const [busy, setBusy] = useState(false);
  const lastAct = useLoaded(
    () => read(api, '/synchronisation/get_latest_security_act', { member: coordinator, person }),
    `${person} ${String(revision)}`,
  );
  const dialog = dialogs[0];
  const setDialog = (next: PageDialog): void => {
    setDialogs([next]);
  };
  const close = (): void => {
    setDialogs(dialogs.slice(1));
  };
  // Frame 53:3183 draws the person's name after «Personas» in the top bar's path.
  const bar = useMemo<ScreenBar>(
    () => ({ crumbs: [{ label: detail.full_name }] }),
    [detail.full_name],
  );
  useScreenBar(bar);
  // A former coordinator may still keep backups, whose next keeper a coordinator records once
  // she hands them over (V9); an active coordinator keeps them as part of her own work.
  const keeps = held.includes('coordinator') && detail.status === 'Active';
  const kept = useLoaded(
    async () =>
      keeps
        ? { kind: 'ready' as const, value: [] }
        : read(api, '/media/list_backups_kept', { coordinator, person }),
    // The key names `keeps` too, since the reading that turns it arrives after the revision.
    `${person} ${String(revision)} ${String(keeps)}`,
  );

  const done = (text: string): void => {
    setDialogs([]);
    setMessage(null);
    notices.show({ text });
    reload();
    onChanged();
  };

  // E6 names who must make the change, and the advice of E2 depends on whether she is still
  // active.
  const explain = async (end: ActEnd): Promise<ActEnd> => {
    if (end.refusal === 'PersonHoldsRecords') {
      const advice = detail.status === 'Active' ? TEXTS.retireFirst : TEXTS.retiredAlready;
      return { ...end, failure: `${end.failure ?? ''} ${advice}` };
    }
    if (end.refusal !== 'OwnChangeNeedsAnotherCoordinator') {
      return end;
    }
    const active = await readActiveCoordinators(api, coordinator);
    const others =
      active.kind === 'ready'
        ? active.value.filter((one) => one.person !== person).map(shownName)
        : [];
    if (others.length === 0) {
      return end;
    }
    const names = new Intl.ListFormat('es', { type: 'disjunction' }).format(others);
    return { ...end, failure: TEXTS.anotherCoordinator(names) };
  };

  // What a refusal changes on the page. The dialog that asked for the act says the words itself,
  // so the page stays silent there and a screen reader hears them once.
  const redirect = (end: ActEnd): void => {
    if (end.refusal === 'PersonHoldsOpenAssignment') {
      setDialog({ kind: 'open-assignment' });
    }
    // E8: a change that lost to someone else's shows the person as she is now.
    if (end.refusal === 'PersonChangedMeanwhile') {
      setMessage(end.failure);
      setDialogs([]);
      reload();
    }
  };

  // V12 and V9: what the coordinator still has to decide once a role or the access is gone.
  const followUps = async (changes: Schemas['PersonChanges']): Promise<readonly PageDialog[]> => {
    const removed = changes.roles_to_remove;
    const judged = removed
      .filter((role) => role === 'expert' || role === 'specialist')
      .map((role): PageDialog => ({ kind: 'exclude', role }));
    const lost =
      held.includes('coordinator') &&
      (removed.includes('coordinator') || changes.status === 'Inactive');
    if (!lost) {
      return judged;
    }
    const kept = await read(api, '/media/list_backups_kept', { coordinator, person });
    // A read that fails opens no dialog. The card of kept backups reads again and says so.
    return kept.kind === 'ready' && kept.value.length > 0
      ? [...judged, { kind: 'backups', backups: kept.value }]
      : judged;
  };

  const update = async (changes: Schemas['PersonChanges']): Promise<ActEnd> => {
    const sent = await act(api, '/synchronisation/update_person', { coordinator, person, changes });
    const joined = known.find((one) => one.person === changes.recorded_as);
    if (sent.failure !== null && joined !== undefined) {
      // Another coordinator may have changed the entry, so the question reads the entries again.
      reload();
      return { ...sent, failure: joinFailure(sent, shownName(joined)) };
    }
    if (sent.failure !== null) {
      const end = await explain(sent);
      redirect(end);
      return end;
    }
    done(joined === undefined ? TEXTS.saved : TEXTS.entryJoined(detail.full_name));
    setDialogs(await followUps(changes));
    return sent;
  };

  // An act asked from the page itself says its refusal on the page.
  const change = async (changes: Schemas['PersonChanges']): Promise<void> => {
    const end = await update(changes);
    if (end.failure !== null) {
      setMessage(end.failure);
    }
  };

  // V3: an inactive person becomes active with a role granted again, or, when she still holds
  // her roles, with the status that the coordinator chooses.
  const reactivate = async (): Promise<void> => {
    await change({
      roles_to_grant: [],
      roles_to_remove: [],
      specialty: null,
      status: 'Active',
    });
  };

  const save = async (): Promise<void> => {
    if (asksWho && entry === null && answer !== ANOTHER_PERSON) {
      setMessage(TEXTS.entryUnanswered);
      return;
    }
    // A role is what confirms a sign-up (UC-44 E2), so no answer saves without one.
    if (asksWho && form.roles.length === 0) {
      setMessage(TEXTS.rolesMissing);
      return;
    }
    const roles = roleChanges(held, form);
    if (roles === 'incomplete') {
      setMessage(TEXTS.specialistMissing);
      return;
    }
    const groupsChosen = specialtyChange(detail.specialty, specialty, form.roles);
    if (roles === null && groupsChosen === null) {
      setMessage(TEXTS.noChanges);
      return;
    }
    setBusy(true);
    await change({
      roles_to_grant: roles?.roles_to_grant ?? [],
      roles_to_remove: roles?.roles_to_remove ?? [],
      specialty: groupsChosen,
      status: null,
      ...(entry === null ? {} : { recorded_as: entry.person }),
    });
    setBusy(false);
  };

  const newSpecialist = form.roles.includes('specialist') && !held.includes('specialist');
  const specialist = detail.roles.find((one) => one.role === 'specialist');
  const folders = new Intl.ListFormat('es').format(
    detail.shared_folders.map((one) => FOLDER_NAMES[one]),
  );

  return (
    <>
      <PageHeader
        title={detail.full_name}
        description={rolesStatusAndContact(detail)}
        actions={
          <>
            {detail.status === 'Inactive' && (
              <Button
                variant={ButtonVariant.Secondary}
                icon={<Glyph name="arrow-counter-clockwise" />}
                onClick={() => {
                  void reactivate();
                }}
              >
                {TEXTS.reactivate}
              </Button>
            )}
            {detail.status === 'Active' && (
              <span className="people__leave">
                <Button
                  variant={ButtonVariant.Text}
                  icon={<Glyph name="prohibit" />}
                  onClick={() => {
                    setDialog({ kind: 'deactivate' });
                  }}
                >
                  {TEXTS.deactivate}
                </Button>
              </span>
            )}
            <Button
              variant={ButtonVariant.Primary}
              icon={<Glyph name="check-circle" />}
              // Until the entries are read, a save could confirm her without the question.
              busy={busy || entries.kind === 'loading'}
              onClick={() => {
                void save();
              }}
            >
              {TEXTS.save}
            </Button>
          </>
        }
      />
      {message === null ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {message}
        </Banner>
      )}
      <EntryQuestion
        name={detail.full_name}
        fullName={writtenName}
        entries={entries}
        answer={answer}
        onAnswer={answerEntry}
        onReadAgain={reload}
        below={dataCard}
      />
      <div className="people__columns">
        <div className="people__column">
          <section
            className="people__card"
            aria-label={TEXTS.dataTitle}
            ref={dataCard}
            tabIndex={-1}
          >
            <CardHeader
              title={TEXTS.dataTitle}
              subtitle={TEXTS.dataSubtitle}
              icon={<Glyph name="user" />}
              iconTone={TileTone.Warning}
            />
            <dl className="people__data">
              <dt>{TEXTS.fullName}</dt>
              <dd>{fullName}</dd>
              <dt>{TEXTS.displayName}</dt>
              <dd>{detail.display_name ?? TEXTS.noDisplayName}</dd>
              <dt>{TEXTS.sharedFolders}</dt>
              <dd>{folders || TEXTS.noFolders}</dd>
            </dl>
          </section>
          <section className="people__card" aria-label={TEXTS.rolesTitle}>
            <CardHeader
              title={TEXTS.rolesTitle}
              subtitle={TEXTS.rolesSubtitle}
              icon={<Glyph name="shield-check" />}
              iconTone={TileTone.Info}
            />
            {ROLES.map((role) => (
              <div key={role} className="people__role">
                <div>
                  <p className="people__role-name">{ROLE_NAMES[role]}</p>
                  <p className="people__sub" id={`people-role-${role.replace(' ', '-')}`}>
                    {ROLE_HINTS[role]}
                  </p>
                  {detail.roles
                    .filter((one) => one.role === role)
                    .map((one) => (
                      <p key={one.role} className="people__sub">
                        {TEXTS.granted(one.granted_by, dayText(new Date(one.granted_at), now))}
                      </p>
                    ))}
                </div>
                <Switch
                  label={ROLE_NAMES[role]}
                  describedBy={`people-role-${role.replace(' ', '-')}`}
                  checked={form.roles.includes(role)}
                  onCheckedChange={(checked) => {
                    setMessage(null);
                    setForm((before) => ({
                      ...before,
                      roles: checked
                        ? [...before.roles, role]
                        : before.roles.filter((one) => one !== role),
                    }));
                  }}
                />
              </div>
            ))}
            {specialist?.ends_on ? (
              <p className="people__sub">
                {TEXTS.specialistUntil(dayText(new Date(`${specialist.ends_on}T12:00:00`), now))}
              </p>
            ) : null}
            {specialist?.escalation_days && specialist.review_batch_days ? (
              <p className="people__sub">
                {TEXTS.timeLimits(specialist.escalation_days, specialist.review_batch_days)}
              </p>
            ) : null}
            {newSpecialist && (
              <div className="people__limits">
                <TextField
                  label={TEXTS.endsOn}
                  type="date"
                  value={form.endsOn}
                  onChange={(event) => {
                    setForm((before) => ({ ...before, endsOn: event.target.value }));
                  }}
                />
                <TextField
                  label={TEXTS.escalationDays}
                  type="number"
                  min={1}
                  value={form.escalationDays}
                  onChange={(event) => {
                    setForm((before) => ({ ...before, escalationDays: event.target.value }));
                  }}
                />
                <TextField
                  label={TEXTS.batchDays}
                  type="number"
                  min={1}
                  value={form.batchDays}
                  onChange={(event) => {
                    setForm((before) => ({ ...before, batchDays: event.target.value }));
                  }}
                />
              </div>
            )}
          </section>
          {hasSpecialty(form.roles) && (
            <section className="people__card" aria-label={TEXTS.specialty}>
              <CardHeader
                title={TEXTS.specialty}
                subtitle={TEXTS.specialtySubtitle}
                icon={<Glyph name="paw" />}
                iconTone={TileTone.Info}
              />
              <SpecialtyText groups={species.groups} held={detail.specialty} />
              <SpecialtyField
                list={species}
                value={specialty}
                onValueChange={(chosen) => {
                  setMessage(null);
                  setSpecialty(chosen);
                }}
              />
            </section>
          )}
          <section className="people__card" aria-label={TEXTS.activityTitle}>
            <CardHeader
              title={TEXTS.activityTitle}
              subtitle={TEXTS.activitySubtitle}
              icon={<Glyph name="list-checks" />}
              iconTone={TileTone.Warning}
            />
            <p className="people__role-name">
              {detail.imported + detail.started + detail.accepted === 0
                ? TEXTS.noActivity
                : TEXTS.activity(detail.imported, detail.started, detail.accepted)}
            </p>
            {lastAct.kind === 'ready' && (
              <p className="people__sub">
                {TEXTS.lastAct(
                  SECURITY_ACTS[lastAct.value.act],
                  agoText(lastAct.value.counts_from, now),
                  lastAct.value.made_by,
                )}
              </p>
            )}
            <div className="people__danger">
              <Button
                variant={ButtonVariant.Text}
                icon={<Glyph name="eye-slash" />}
                // E7: only an inactive person is anonymised; the note below says so.
                disabled={detail.status === 'Active'}
                onClick={() => {
                  setDialog({ kind: 'anonymise' });
                }}
              >
                {TEXTS.anonymise}
              </Button>
              <Button
                variant={ButtonVariant.Text}
                icon={<Glyph name="trash" />}
                onClick={() => {
                  setDialog({ kind: 'delete' });
                }}
              >
                {TEXTS.delete}
              </Button>
            </div>
            <p className="people__sub">{TEXTS.dangerNote}</p>
          </section>
        </div>
        <div className="people__column">
          <section className="people__card" aria-label={TEXTS.devicesTitle}>
            <CardHeader
              title={TEXTS.devicesTitle}
              subtitle={TEXTS.devicesSubtitle}
              icon={<Glyph name="key" />}
              iconTone={TileTone.Warning}
            />
            {detail.devices.length === 0 && <p>{TEXTS.noDevices}</p>}
            <ul className="people__items">
              {detail.devices.map((device) => (
                <li key={device.computer}>
                  <Glyph name="cpu" />
                  <div>
                    <p className="people__role-name">{computerName(device, now)}</p>
                    <p className="people__sub">
                      {!device.revoked
                        ? TEXTS.lastSync(agoText(device.last_synchronised, now))
                        : device.revoked_at === null
                          ? TEXTS.revokedWaiting(device.revoked_by ?? '')
                          : TEXTS.revoked(agoText(device.revoked_at, now), device.revoked_by ?? '')}
                    </p>
                  </div>
                  {!device.revoked && (
                    <Button
                      variant={ButtonVariant.Text}
                      icon={<Glyph name="prohibit" />}
                      aria-label={TEXTS.revokeNamed(computerName(device, now))}
                      onClick={() => {
                        setDialog({ kind: 'revoke', computer: device });
                      }}
                    >
                      {TEXTS.revoke}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
            <p className="people__sub">{TEXTS.revokeNote}</p>
          </section>
          <section
            className="people__card"
            id="people-assignments"
            tabIndex={-1}
            aria-label={TEXTS.assignmentsTitle}
          >
            <CardHeader
              title={TEXTS.assignmentsTitle}
              subtitle={TEXTS.assignmentsSubtitle}
              icon={<Glyph name="stack" />}
              iconTone={TileTone.Warning}
            />
            {detail.assignments.length === 0 && <p>{TEXTS.noAssignments}</p>}
            <ul className="people__items">
              {detail.assignments.map((one) => {
                const percent = one.state === 'Being worked' ? percentDone(one) : null;
                return (
                  <li key={one.assignment}>
                    <Glyph name="stack" />
                    <div>
                      <p className="people__role-name">{one.code ?? TEXTS.unknownBatch}</p>
                      <p className="people__sub">
                        {ASSIGNMENT_STATES[one.state]}
                        {percent === null ? '' : ` · ${String(percent)} %`}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>
          {kept.kind === 'failed' && <p role="alert">{kept.message}</p>}
          {kept.kind === 'ready' && kept.value.length > 0 && (
            <section className="people__card" aria-label={TEXTS.keptTitle}>
              <CardHeader
                title={TEXTS.keptTitle}
                subtitle={TEXTS.keptSubtitle}
                icon={<Glyph name="hard-drives" />}
                iconTone={TileTone.Warning}
              />
              <ul className="people__items">
                {kept.value.map((one) => (
                  <li key={one.backup}>
                    <Glyph name="hard-drives" />
                    <div>{backupText(one, now)}</div>
                  </li>
                ))}
              </ul>
              <Button
                variant={ButtonVariant.Secondary}
                onClick={() => {
                  setDialog({ kind: 'backups', backups: kept.value });
                }}
              >
                {TEXTS.recordKeepers}
              </Button>
            </section>
          )}
        </div>
      </div>

      {dialog?.kind === 'open-assignment' && (
        <OpenAssignmentDialog
          coordinator={coordinator}
          detail={detail}
          onClose={close}
          onSee={() => {
            close();
            // The dialog gives the focus back as it closes, so the card takes it afterwards.
            setTimeout(() => document.getElementById('people-assignments')?.focus());
          }}
        />
      )}
      {dialog?.kind === 'revoke' && (
        <RevokeDialog
          coordinator={coordinator}
          detail={detail}
          computer={dialog.computer}
          thisComputer={thisComputer}
          now={now}
          onClose={close}
          onRevoked={() => {
            done(TEXTS.deviceRevoked);
          }}
        />
      )}
      {dialog?.kind === 'deactivate' && (
        <DeactivateDialog
          coordinator={coordinator}
          detail={detail}
          onClose={close}
          run={() =>
            update({
              roles_to_grant: [],
              roles_to_remove: [],
              specialty: null,
              status: 'Inactive',
            })
          }
        />
      )}
      {dialog?.kind === 'backups' && (
        <BackupsDialog
          coordinator={coordinator}
          detail={detail}
          backups={dialog.backups}
          now={now}
          onClose={() => {
            close();
            // The card lists what she still keeps after the new keepers.
            reload();
          }}
        />
      )}
      {dialog?.kind === 'exclude' && (
        <ExcludeDialog
          key={dialog.role}
          coordinator={coordinator}
          detail={detail}
          role={dialog.role}
          onClose={close}
        />
      )}
      {dialog?.kind === 'anonymise' && (
        <AnonymiseDialog
          coordinator={coordinator}
          detail={detail}
          now={now}
          onClose={close}
          run={async () => {
            const end = await act(api, '/synchronisation/anonymise_person', {
              coordinator,
              person,
            });
            if (end.failure === null) {
              done(TEXTS.anonymised);
              onBack();
            } else {
              redirect(end);
            }
            return end;
          }}
        />
      )}
      {dialog?.kind === 'delete' && (
        <DeleteDialog
          coordinator={coordinator}
          detail={detail}
          onClose={close}
          run={async () => {
            const end = await act(api, '/synchronisation/delete_person', { coordinator, person });
            if (end.failure !== null) {
              return explain(end);
            }
            const removal = await read(api, '/synchronisation/get_person_removal', {
              coordinator,
              person,
            });
            const withdrawn = removal.kind === 'ready' ? removal.value : undefined;
            const folders = new Intl.ListFormat('es').format(
              (withdrawn?.withdrawn_folders ?? []).map((one) => FOLDER_NAMES[one]),
            );
            const left = withdrawn?.backups_not_cleaned ?? [];
            const words = TEXTS.deleted(detail.full_name, folders || 'las carpetas');
            onDeleted(
              left.length === 0
                ? words
                : `${words} ${TEXTS.notCleaned} ${left.map((one) => one.place).join(', ')}.`,
            );
            return end;
          }}
        />
      )}
    </>
  );
}
