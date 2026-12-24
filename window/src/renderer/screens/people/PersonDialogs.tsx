/**
 * The dialogs of a person's page: the open assignment (E3), the revocation of a computer (V4),
 * setting the person inactive (V9, V10), the recovery of the backups (V9), the exclusion of the
 * answers of a removed role (V12), anonymising (D-770) and deleting.
 */

import { type ReactNode, useState } from 'react';

import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { act, type ActEnd, read, readActiveCoordinators } from './calls.ts';
import { PeopleDialog } from './PeopleDialog.tsx';
import { computerName, dayText, type PersonDetail, type Role, shownName } from './people-view.ts';
import { EFFECTS, ROLE_NAMES, TEXTS } from './texts.ts';
import type { components } from '../../../shared/api/schema.ts';

type Schemas = components['schemas'];

/** What every dialog of the page takes. */
export interface PersonDialogProps {
  readonly coordinator: string;
  readonly detail: PersonDetail;
  readonly onClose: () => void;
}

interface DecisionProps {
  readonly confirm: string;
  readonly icon: GlyphName;
  readonly danger?: boolean | undefined;
  /** Keeps the act off while a warning that the person must see is still being read. */
  readonly held?: boolean | undefined;
  readonly cancel?: string | undefined;
  readonly onCancel: () => void;
  /** Runs the act; the dialog shows its failure and stays open. */
  readonly run: () => Promise<ActEnd>;
}

// The two buttons at the foot of a dialog, with the failure of the act above them.
function Decision({
  confirm,
  icon,
  danger = false,
  held = false,
  cancel = TEXTS.cancel,
  onCancel,
  run,
}: DecisionProps): ReactNode {
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <>
      {failure === null ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {failure}
        </Banner>
      )}
      <div className="people-dialog__foot">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onCancel}>
          {cancel}
        </Button>
        <Button
          variant={danger ? ButtonVariant.Danger : ButtonVariant.Primary}
          icon={<Glyph name={icon} />}
          busy={busy}
          disabled={held}
          onClick={() => {
            setBusy(true);
            void run().then((end) => {
              setBusy(false);
              setFailure(end.failure);
            });
          }}
        >
          {confirm}
        </Button>
      </div>
    </>
  );
}

// V10: the media that only her computer holds, which the person who decides sees first.
function useUnsent(coordinator: string, person: string): Loaded<readonly Schemas['UnsentMedia'][]> {
  const api = useLocalApi();
  return useLoaded(() => read(api, '/media/list_unsent_media', { coordinator, person }), person);
}

function Unsent({ unsent }: { readonly unsent: ReturnType<typeof useUnsent> }): ReactNode {
  if (unsent.kind === 'loading') {
    return <p role="status">{TEXTS.readingUnsent}</p>;
  }
  // A failed read never blocks the act, such as revoking a stolen computer (E12), so the words
  // say what going on would leave unknown.
  if (unsent.kind === 'failed') {
    return (
      <div role="alert">
        <p>{unsent.message}</p>
        <p>{TEXTS.unsentUnknown}</p>
      </div>
    );
  }
  if (unsent.value.length === 0) {
    return null;
  }
  return (
    <div className="people-dialog__list">
      <p>{TEXTS.unsentTitle}</p>
      <ul>
        {unsent.value.map((one) => (
          <li key={one.card}>{TEXTS.unsentLine(one.card, one.media_count)}</li>
        ))}
      </ul>
      <p>{TEXTS.unsentNote}</p>
    </div>
  );
}

/**
 * Words a backup in one line: its place, what it holds and the date of its last run (V9).
 *
 * @param one - The backup; `backup` is its identifier and `place` its name.
 * @param now - The present.
 * @returns The line.
 */
export function backupText(one: Schemas['BackupHeld'], now: Date): string {
  const day = dayText(new Date(`${one.backed_up_on}T12:00:00`), now);
  return TEXTS.backupLine(one.place, one.holds, day);
}

/**
 * E3: her open assignments, which the coordinator replaces or cancels first. The list is read
 * again, since the refusal may come from an assignment given after the page was read.
 */
export function OpenAssignmentDialog({
  coordinator,
  detail,
  onClose,
  onSee,
}: PersonDialogProps & { readonly onSee: () => void }): ReactNode {
  const api = useLocalApi();
  const open = useLoaded(
    () =>
      read(api, '/annotation/list_open_assignments', {
        holder: detail.person,
        member: coordinator,
      }),
    detail.person,
  );
  return (
    <PeopleDialog
      title={TEXTS.openAssignmentTitle(detail.full_name)}
      description={<p>{TEXTS.openAssignmentText}</p>}
      icon={<Glyph name="warning" />}
      warning
      onClose={onClose}
    >
      <ul className="people-dialog__items">
        {(open.kind === 'ready' ? open.value : []).map((one) => (
          <li key={one.assignment}>
            <Glyph name="stack" />
            {one.code ?? TEXTS.unknownBatch}
          </li>
        ))}
      </ul>
      {open.kind === 'failed' ? <p role="alert">{open.message}</p> : null}
      <div className="people-dialog__foot">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
          {TEXTS.cancel}
        </Button>
        <Button variant={ButtonVariant.Primary} icon={<Glyph name="arrow-right" />} onClick={onSee}>
          {TEXTS.seeAssignments}
        </Button>
      </div>
    </PeopleDialog>
  );
}

/** The computer to revoke, and what the dialog tells the page once it is revoked. */
export interface RevokeDialogProps extends PersonDialogProps {
  readonly computer: Schemas['ConnectedDevice'];
  readonly thisComputer: string;
  readonly now: Date;
  readonly onRevoked: () => void;
}

/** V4: the revocation of one computer, read again first in case someone else revoked it. */
export function RevokeDialog({
  coordinator,
  detail,
  computer,
  thisComputer,
  now,
  onClose,
  onRevoked,
}: RevokeDialogProps): ReactNode {
  const api = useLocalApi();
  const unsent = useUnsent(coordinator, detail.person);
  const fresh = useLoaded(
    () =>
      read(api, '/synchronisation/get_connected_device', {
        member: coordinator,
        person: detail.person,
        computer: computer.computer,
        this_computer: thisComputer,
      }),
    computer.computer,
  );
  const gone = fresh.kind === 'ready' && fresh.value.revoked;
  return (
    <PeopleDialog
      title={TEXTS.revokeTitle(computerName(computer, now))}
      description={
        <>
          <p>{TEXTS.revokeText}</p>
          <p>{TEXTS.revokeNotice(detail.full_name)}</p>
        </>
      }
      icon={<Glyph name="key" />}
      danger
      onClose={onClose}
    >
      <Unsent unsent={unsent} />
      <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
        {gone ? TEXTS.alreadyRevoked : TEXTS.revokeRecover}
      </Banner>
      {gone ? (
        <div className="people-dialog__foot">
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onRevoked}>
            {TEXTS.understood}
          </Button>
        </div>
      ) : (
        <Decision
          confirm={TEXTS.revoke}
          icon="prohibit"
          danger
          held={unsent.kind === 'loading'}
          onCancel={onClose}
          run={async () => {
            const end = await act(api, '/synchronisation/revoke_computer_key', {
              coordinator,
              person: detail.person,
              computer: computer.computer,
            });
            if (end.failure === null) {
              onRevoked();
            }
            return end;
          }}
        />
      )}
    </PeopleDialog>
  );
}

/** Setting a person inactive, with the warnings of her media and of her backups. */
export function DeactivateDialog({
  coordinator,
  detail,
  onClose,
  run,
}: PersonDialogProps & { readonly run: () => Promise<ActEnd> }): ReactNode {
  const unsent = useUnsent(coordinator, detail.person);
  return (
    <PeopleDialog
      title={TEXTS.deactivateTitle(detail.full_name)}
      description={<p>{TEXTS.deactivateText}</p>}
      icon={<Glyph name="prohibit" />}
      danger
      onClose={onClose}
    >
      <Unsent unsent={unsent} />
      <Decision
        confirm={TEXTS.deactivate}
        icon="prohibit"
        danger
        held={unsent.kind === 'loading'}
        onCancel={onClose}
        run={run}
      />
    </PeopleDialog>
  );
}

/** V9: each backup that a former coordinator keeps gets the coordinator who recovers it. */
export function BackupsDialog({
  coordinator,
  detail,
  backups,
  now,
  onClose,
}: PersonDialogProps & {
  readonly backups: readonly Schemas['BackupHeld'][];
  readonly now: Date;
}): ReactNode {
  const api = useLocalApi();
  const active = useLoaded(() => readActiveCoordinators(api, coordinator), detail.person);
  const [keepers, setKeepers] = useState<Readonly<Record<string, string>>>({});
  const [recorded, setRecorded] = useState<ReadonlySet<string>>(new Set());
  const [failure, setFailure] = useState<string | null>(null);
  const others =
    active.kind === 'ready' ? active.value.filter((one) => one.person !== detail.person) : [];
  // `backup` is the place's identifier, which the act takes; `place` is only its name.
  const record = async (backup: string): Promise<void> => {
    const end = await act(api, '/media/record_backup_keeper', {
      coordinator,
      backup_place: backup,
      keeper: keepers[backup] ?? '',
    });
    setFailure(end.failure);
    if (end.failure === null) {
      setRecorded((before) => new Set([...before, backup]));
    }
  };
  return (
    <PeopleDialog
      title={TEXTS.keeperTitle}
      description={<p>{TEXTS.keeperText}</p>}
      icon={<Glyph name="hard-drives" />}
      onClose={onClose}
    >
      <p className="people-dialog__text">{TEXTS.backupsTitle}</p>
      {backups.map((one) => (
        <div key={one.backup} className="people-dialog__keeper">
          <p>{backupText(one, now)}</p>
          <SelectField
            label={TEXTS.keeper(one.place)}
            placeholder={TEXTS.chooseKeeper}
            options={others.map((other) => ({ value: other.person, label: shownName(other) }))}
            value={keepers[one.backup]}
            onValueChange={(keeper) => {
              setKeepers((before) => ({ ...before, [one.backup]: keeper }));
            }}
          />
          <Button
            variant={ButtonVariant.Secondary}
            disabled={keepers[one.backup] === undefined || recorded.has(one.backup)}
            onClick={() => {
              void record(one.backup);
            }}
          >
            {recorded.has(one.backup) ? TEXTS.keeperRecorded : TEXTS.recordKeeper}
          </Button>
        </div>
      ))}
      {active.kind === 'failed' ? <p role="alert">{active.message}</p> : null}
      {failure === null ? null : <p role="alert">{failure}</p>}
      <div className="people-dialog__foot">
        <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
          {TEXTS.understood}
        </Button>
      </div>
    </PeopleDialog>
  );
}

/**
 * V12: after the removal of an expert or specialist role, her answers stay or are excluded,
 * with the fields that would leave Final shown first (D-914).
 */
export function ExcludeDialog({
  coordinator,
  detail,
  role,
  onClose,
}: PersonDialogProps & { readonly role: Role }): ReactNode {
  const api = useLocalApi();
  const input = { coordinator, person: detail.person, role };
  const leaving = useLoaded(
    () => read(api, '/annotation/list_fields_leaving_final', input),
    `${detail.person} ${role}`,
  );
  const fields = leaving.kind === 'ready' ? leaving.value : [];
  const sequences = new Set(fields.map((one) => one.sequence)).size;
  return (
    <PeopleDialog
      title={TEXTS.excludeTitle(ROLE_NAMES[role])}
      description={
        leaving.kind === 'ready' ? (
          <p>{TEXTS.excludeText(fields.length, sequences)}</p>
        ) : (
          <p role={leaving.kind === 'failed' ? 'alert' : 'status'}>
            {leaving.kind === 'failed' ? leaving.message : TEXTS.reading}
          </p>
        )
      }
      icon={<Glyph name="warning" />}
      warning
      onClose={onClose}
    >
      {leaving.kind === 'ready' ? (
        <Decision
          confirm={TEXTS.excludeAnswers}
          icon="trash"
          danger
          cancel={TEXTS.keepAnswers}
          onCancel={onClose}
          run={async () => {
            const end = await act(api, '/annotation/exclude_person_answers', input);
            if (end.failure === null) {
              onClose();
            }
            // The contract refuses as invalid a person with no counted answer in the role.
            return end.status === 422 ? { ...end, failure: TEXTS.noAnswers } : end;
          }}
        />
      ) : null}
    </PeopleDialog>
  );
}

/** Anonymising, after the warning of every destructive effect (D-770). */
export function AnonymiseDialog({
  coordinator,
  detail,
  now,
  onClose,
  run,
}: PersonDialogProps & {
  readonly now: Date;
  readonly run: () => Promise<ActEnd>;
}): ReactNode {
  const api = useLocalApi();
  const warning = useLoaded(
    () =>
      read(api, '/synchronisation/get_anonymisation_warning', {
        coordinator,
        person: detail.person,
      }),
    detail.person,
  );
  return (
    <PeopleDialog
      title={TEXTS.anonymiseTitle(detail.full_name)}
      description={
        warning.kind === 'ready' ? (
          <ul>
            {warning.value.effects.map((effect) => (
              <li key={effect}>{EFFECTS[effect]}</li>
            ))}
          </ul>
        ) : (
          <p role={warning.kind === 'failed' ? 'alert' : 'status'}>
            {warning.kind === 'failed' ? warning.message : TEXTS.reading}
          </p>
        )
      }
      icon={<Glyph name="eye-slash" />}
      danger
      onClose={onClose}
    >
      {warning.kind === 'ready' && warning.value.backups_holding_files.length > 0 ? (
        <ul className="people-dialog__list">
          {warning.value.backups_holding_files.map((one) => (
            <li key={one.backup}>{backupText(one, now)}</li>
          ))}
        </ul>
      ) : null}
      <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
        {TEXTS.anonymiseNote(detail.full_name)}
      </Banner>
      {warning.kind === 'ready' ? (
        <Decision confirm={TEXTS.anonymise} icon="eye-slash" danger onCancel={onClose} run={run} />
      ) : null}
    </PeopleDialog>
  );
}

/** Deleting a person, which the core allows only while nothing points at her (E2). */
export function DeleteDialog({
  coordinator,
  detail,
  onClose,
  run,
}: PersonDialogProps & { readonly run: () => Promise<ActEnd> }): ReactNode {
  const unsent = useUnsent(coordinator, detail.person);
  return (
    <PeopleDialog
      title={TEXTS.deleteTitle(detail.full_name)}
      description={<p>{TEXTS.deleteText(detail.contact ?? detail.full_name)}</p>}
      icon={<Glyph name="trash" />}
      danger
      onClose={onClose}
    >
      <Unsent unsent={unsent} />
      <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
        {TEXTS.deleteNote}
      </Banner>
      <Decision
        confirm={TEXTS.delete}
        icon="trash"
        danger
        held={unsent.kind === 'loading'}
        onCancel={onClose}
        run={run}
      />
    </PeopleDialog>
  );
}
