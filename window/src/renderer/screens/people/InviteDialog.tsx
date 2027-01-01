/**
 * The invitation of a person (UC-36 Create): the form of frame 61:6174, the warning of a
 * repeated full name (V7), and the card of frame 929:158628 with her join code.
 */

import { type ReactNode, type SyntheticEvent, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { type Loaded, useLoaded } from '../../api/loaded.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { ChoiceChips } from '../../components/ChoiceChips.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TextField } from '../../components/TextField.tsx';
import { act, read, withDisplayNames } from './calls.ts';
import { PeopleDialog } from './PeopleDialog.tsx';
import { hasSpecialty, type PersonListItem, type Role, ROLES, shownName } from './people-view.ts';
import { SpecialtyField } from './SpecialtyField.tsx';
import { FOLDER_NAMES, REFUSALS, ROLE_NAMES, TEXTS } from './texts.ts';
import { useTaxonomicGroups } from './use-taxonomic-groups.ts';
import type { components } from '../../../shared/api/schema.ts';

type Invitation = components['schemas']['PersonInvitation'];
type Folder = components['schemas']['FolderKind'];

// The specialist role is granted apart, with an end date (V2).
const INVITE_ROLES: readonly Role[] = ROLES.filter((role) => role !== 'specialist');

interface Errors {
  readonly name?: string | undefined;
  /** Worded when drawn, since the words depend on the storage, which may arrive later. */
  readonly contact?: boolean | undefined;
  readonly roles?: string | undefined;
}

/**
 * What the dialog has read of the organisation's storage: a cloud storage with accounts and codes,
 * a network drive with neither, or nothing yet.
 */
type StorageReading = 'cloud' | 'network-drive' | 'unread';

/** What stops the form: a warning to answer or a failure to read. */
type Stop =
  | { readonly kind: 'same-name'; readonly other: PersonListItem }
  | {
      readonly kind: 'failed';
      readonly message: string;
      /** The contract's name of the refusal, which words a repeated contact by storage. */
      readonly refusal?: string | null;
      readonly record?: PersonListItem;
    };

// The roles and status of another record, which tell two people of one name apart (V7, E1).
function factsOf(one: PersonListItem): string {
  const roles = one.roles.map((role) => {
    const name = ROLE_NAMES[role];
    return name.charAt(0).toLocaleLowerCase() + name.slice(1);
  });
  return [
    roles.join(', ') || TEXTS.awaitsRole.toLocaleLowerCase(),
    TEXTS.statusWord[one.status],
  ].join(', ');
}

// Spanish joins what a negative sentence denies with «ni», as frame 929:158628 writes it.
function neither(items: readonly string[]): string {
  return items.length < 2
    ? (items[0] ?? '')
    : `${items.slice(0, -1).join(', ')} ni ${items.at(-1) ?? ''}`;
}

/** Who invites, and what the dialog tells the screen. */
export interface InviteDialogProps {
  readonly coordinator: string;
  readonly onClose: () => void;
  /** Runs when the person exists, so the listing reads again. */
  readonly onInvited: () => void;
  readonly onOpenPerson: (person: string) => void;
}

/**
 * Draws the invitation and, once the person exists, her join code.
 *
 * @param props - The coordinator and what the dialog tells the screen.
 * @returns The dialog.
 */
export function InviteDialog({
  coordinator,
  onClose,
  onInvited,
  onOpenPerson,
}: InviteDialogProps): ReactNode {
  const api = useLocalApi();
  const [name, setName] = useState('');
  const [contact, setContact] = useState('');
  const [roles, setRoles] = useState<readonly Role[]>(['annotator']);
  const [errors, setErrors] = useState<Errors>({});
  const [stop, setStop] = useState<Stop>();
  const [busy, setBusy] = useState(false);
  const [invited, setInvited] = useState<Invitation>();
  // Set when the person exists and her join code could not be read. Her name words the dialog's
  // title, and her contact reads the code again.
  const [unread, setUnread] = useState<{ readonly name: string; readonly contact: string }>();
  const [copied, setCopied] = useState(false);
  const [specialty, setSpecialty] = useState<readonly string[]>([]);
  const species = useTaxonomicGroups(coordinator);
  // None means that the founding record carries no client, as on a network drive (D-812).
  const client = useLoaded(
    () => read(api, '/synchronisation/get_storage_client', { coordinator }),
    coordinator,
  );
  let storage: StorageReading = 'unread';
  if (client.kind === 'ready') {
    storage = client.value === null ? 'network-drive' : 'cloud';
  }

  // The join code shows only here, and Create step 2 asks for it, so a failed read keeps the
  // dialog open to read it again.
  const readInvitation = async (person: { name: string; contact: string }): Promise<void> => {
    const invitation = await api.call('/synchronisation/get_person_invitation', {
      coordinator,
      contact: person.contact,
    });
    if (invitation.outcome === CallOutcome.Done) {
      setInvited(invitation.answer);
      setUnread(undefined);
    } else {
      setUnread(person);
    }
  };

  const create = async (): Promise<void> => {
    const person = { full_name: name.trim(), contact: contact.trim(), roles: [...roles] };
    const end = await act(api, '/synchronisation/create_person', {
      coordinator,
      // A role that judges no species sends no specialty, even one chosen before (D-768).
      person: { ...person, specialty: hasSpecialty(roles) ? [...specialty] : [] },
    });
    if (end.failure !== null) {
      // E1: the refusal names no record, so the core is asked which one holds the contact.
      const held =
        end.refusal === 'ContactAlreadyRegistered'
          ? await api.call('/synchronisation/get_person_by_contact', {
              coordinator,
              contact: person.contact,
            })
          : undefined;
      const holder = held?.outcome === CallOutcome.Done ? held.answer : null;
      const record = holder && (await withDisplayNames(api, coordinator, [holder]))[0];
      setStop({
        kind: 'failed',
        message: end.failure,
        refusal: end.refusal,
        ...(record && { record }),
      });
      return;
    }
    onInvited();
    await readInvitation({ name: person.full_name, contact: person.contact });
  };

  const run = async (checkName: boolean): Promise<void> => {
    setBusy(true);
    setStop(undefined);
    if (checkName) {
      // V7: another member with the same full name is a warning, never a refusal.
      const same: Loaded<PersonListItem | null> = await read(
        api,
        '/synchronisation/get_person_by_full_name',
        { coordinator, full_name: name.trim() },
      );
      // A failed read must not pass for «nobody has this name».
      if (same.kind !== 'ready') {
        setStop({
          kind: 'failed',
          message: same.kind === 'failed' ? same.message : TEXTS.readFailed,
        });
        setBusy(false);
        return;
      }
      if (same.value !== null) {
        setStop({ kind: 'same-name', other: same.value });
        setBusy(false);
        return;
      }
    }
    await create();
    setBusy(false);
  };

  const submit = (event: SyntheticEvent): void => {
    event.preventDefault();
    const missing: Errors = {
      name: name.trim() === '' ? TEXTS.nameMissing : undefined,
      contact: contact.trim() === '' ? true : undefined,
      roles: roles.length === 0 ? TEXTS.rolesMissing : undefined,
    };
    setErrors(missing);
    if (Object.values(missing).every((error) => error === undefined)) {
      void run(true);
    }
  };

  if (invited !== undefined) {
    const shared = invited.shared_folders;
    const apart = (Object.keys(FOLDER_NAMES) as Folder[]).filter((one) => !shared.includes(one));
    const listed = new Intl.ListFormat('es').format(shared.map((one) => FOLDER_NAMES[one]));
    const denied = neither(apart.map((one) => FOLDER_NAMES[one]));
    const code = invited.join_code;
    return (
      <PeopleDialog
        title={TEXTS.registeredTitle(invited.full_name)}
        description={
          <p>
            {`${invited.roles.map((role) => ROLE_NAMES[role]).join(', ')}, ${TEXTS.statusWord[invited.status]}. `}
            {code === null ? '' : TEXTS.registeredShared(listed, denied)}
          </p>
        }
        icon={<Glyph name="check-circle" />}
        onClose={onClose}
      >
        {code === null ? (
          <p className="people-dialog__text">{TEXTS.noJoinCode}</p>
        ) : (
          <>
            <div className="people-dialog__code">
              <TextField label={TEXTS.joinCode} value={code} readOnly required={false} />
              <Button
                variant={ButtonVariant.Soft}
                icon={<Glyph name="copy" />}
                onClick={() => {
                  void navigator.clipboard.writeText(code).then(() => {
                    setCopied(true);
                  });
                }}
              >
                {TEXTS.copy}
              </Button>
            </div>
            <p className="people-dialog__text" role="status">
              {copied ? TEXTS.copied : TEXTS.joinHint}
            </p>
          </>
        )}
        <div className="people-dialog__foot">
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
            {TEXTS.understood}
          </Button>
        </div>
      </PeopleDialog>
    );
  }

  if (unread !== undefined) {
    return (
      <PeopleDialog
        title={TEXTS.registeredTitle(unread.name)}
        description={
          <p role="alert">{storage === 'cloud' ? TEXTS.unreadCode : TEXTS.unreadInvitation}</p>
        }
        icon={<Glyph name="warning" />}
        warning
        onClose={onClose}
      >
        <div className="people-dialog__foot">
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
            {TEXTS.understood}
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrows-clockwise" />}
            onClick={() => {
              void readInvitation(unread);
            }}
          >
            {TEXTS.readAgain}
          </Button>
        </div>
      </PeopleDialog>
    );
  }

  const lead = {
    cloud: TEXTS.inviteLead,
    'network-drive': TEXTS.inviteLeadNetworkDrive,
    unread: TEXTS.inviteLeadUnread,
  }[storage];
  const repeated = storage === 'cloud' ? REFUSALS.ContactAlreadyRegistered : TEXTS.contactHeld;
  const missingContact = storage === 'cloud' ? TEXTS.contactMissing : TEXTS.contactAnyMissing;

  return (
    <PeopleDialog
      title={TEXTS.inviteTitle}
      description={<p>{lead}</p>}
      icon={<Glyph name="user-plus" />}
      onClose={onClose}
    >
      <form className="people-dialog__form" noValidate onSubmit={submit}>
        <TextField
          label={TEXTS.fullName}
          value={name}
          check={errors.name ? { kind: 'error', message: errors.name } : undefined}
          onChange={(event) => {
            setName(event.target.value);
            setStop(undefined);
          }}
        />
        <TextField
          label={storage === 'cloud' ? TEXTS.contact : TEXTS.contactAny}
          icon={<Glyph name="envelope" />}
          type={storage === 'cloud' ? 'email' : 'text'}
          value={contact}
          check={errors.contact ? { kind: 'error', message: missingContact } : undefined}
          onChange={(event) => {
            setContact(event.target.value);
            setStop(undefined);
          }}
        />
        <ChoiceChips
          label={TEXTS.roles}
          options={INVITE_ROLES.map((role) => ({ value: role, label: ROLE_NAMES[role] }))}
          value={roles}
          onValueChange={setRoles}
        />
        <p className="people-dialog__text">{errors.roles ?? TEXTS.specialistApart}</p>
        {hasSpecialty(roles) && (
          <>
            <p className="people__role-name">{TEXTS.specialty}</p>
            <SpecialtyField list={species} value={specialty} onValueChange={setSpecialty} />
          </>
        )}
        {stop?.kind === 'failed' && (
          <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
            {stop.refusal === 'ContactAlreadyRegistered' ? repeated : stop.message}
            {stop.record === undefined
              ? ''
              : ` ${TEXTS.heldBy(shownName(stop.record), factsOf(stop.record), contact.trim())}`}
          </Banner>
        )}
        {stop?.kind === 'failed' && stop.record !== undefined && (
          <Button
            variant={ButtonVariant.Text}
            onClick={() => {
              onOpenPerson(stop.record?.person ?? '');
            }}
          >
            {TEXTS.openRecord}
          </Button>
        )}
        {stop?.kind === 'same-name' && (
          <>
            <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />} role="alert">
              {TEXTS.sameName(shownName(stop.other), factsOf(stop.other))}
            </Banner>
            <div className="people-dialog__choices">
              <Button
                variant={ButtonVariant.Text}
                onClick={() => {
                  onOpenPerson(stop.other.person);
                }}
              >
                {TEXTS.openRecord}
              </Button>
              <Button
                variant={ButtonVariant.Secondary}
                busy={busy}
                onClick={() => {
                  void run(false);
                }}
              >
                {TEXTS.otherPerson}
              </Button>
            </div>
          </>
        )}
        <div className="people-dialog__foot">
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
            {TEXTS.cancel}
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            type="submit"
            busy={busy}
            icon={<Glyph name="envelope" />}
          >
            {TEXTS.inviteConfirm}
          </Button>
        </div>
      </form>
    </PeopleDialog>
  );
}
