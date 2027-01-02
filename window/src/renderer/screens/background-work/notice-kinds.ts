/**
 * The table of the kinds of notice that have their own title, tile and act, as the frames of
 * UC-10 draw them (D-1117). A notice carries one text, often JSON, and the window words it from
 * that text (contract of `list_notices`). A kind without a row here, or a text that does not
 * read as its kind's, keeps the plain row of `NoticesScreen`.
 *
 * A new kind is a new row of the table, so no rule of the screen changes (C13 of D-1066).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { Role } from '../../api/sign-in.tsx';
import type { GlyphName } from '../../components/icons.tsx';
import { ROLE_WORDS } from '../../shell/role-texts.ts';
import { calendarDayOf } from '../../text/calendar-day.ts';
import { readKeys } from './notice-view.ts';
import {
  accessPhrase,
  awaitingRoleText,
  computerAddedText,
  COORDINATOR,
  copiesLostText,
  falseSignatureText,
  folderAccessText,
  folderName,
  grantText,
  itemsRemainingText,
  KEPT_CAUSE,
  KEY_REFUSED,
  keptActsText,
  type KeptCause,
  momentText,
  newKeyText,
  roleEndedText,
  type AccessWords,
  type NoticeText,
  type NotShared,
  silentCoordinatorsText,
  unregisteredKeyText,
} from './texts.ts';

type Notice = components['schemas']['Notice'];
type NoticeKind = components['schemas']['NoticeKind'];

/** The act that a notice's row or card offers. */
export const NoticeAct = {
  /** «Entendido», which marks the notice read. */
  Understood: 'Understood',
  /** «Marcar como leído», for a row that no frame draws. */
  MarkRead: 'MarkRead',
  /** «Revisar el acceso», which opens the card with each folder and access. */
  ReviewAccess: 'ReviewAccess',
} as const;

/** One of the acts of a notice. */
export type NoticeAct = (typeof NoticeAct)[keyof typeof NoticeAct];

/** The colour of a row's tile: amber for what waits for her, red for an open folder. */
export type NoticeTone = 'warning' | 'error';

/** What a row and a card show for a notice of a known kind. */
export interface NoticeWords extends NoticeText {
  readonly glyph: GlyphName;
  readonly tone: NoticeTone;
  /** The act, or null where the frame draws none. */
  readonly act: NoticeAct | null;
  /** Whether the bell's dialog «Avisos para coordinadoras» draws the notice as a card. */
  readonly card: boolean;
  /** What the card says after the row's sentence, where the row's frame has no room for it. */
  readonly more?: string;
}

/** What the words of a notice need besides the notice. */
export interface WordsContext {
  /** The present, which tells today from an earlier day. */
  readonly now: Date;
  /** The name of a person, or undefined while the core has not given it. */
  readonly nameOf: (person: string) => string | undefined;
  /** Whether the organisation's folders sit on a network drive (D-812). */
  readonly onDrive: boolean;
}

// UC-10 E15.1 names two causes, and the window matches the core's words for each. The arrival
// check gives a file whose signature fails one of two reasons (`_REASONS` in
// synchronisation/arrival_check.py, codes 4 and 5).
export const FALSE_SIGNATURE_REASONS: ReadonlySet<string> = new Set([
  "the file's first line names another key than the one that signed it",
  'the signature of the file does not check',
]);

// A file whose key has no registration after a day has this reason (`_UNREGISTERED_KEY` in
// synchronisation/file_findings.py). Any other reason rejects a file for another flow, such as
// UC-10 E13, whose frame another task draws.
export const UNREGISTERED_KEY_REASON =
  "no registration of the file's key reached this computer within a day";

// Why an author's acts arrived too late, by the core's words (`_MEMBERSHIP_ENDED` and
// `_ROLE_ENDED` in synchronisation/act_check.py).
export const KEPT_CAUSES: Readonly<Partial<Record<string, KeptCause>>> = {
  "its author's access had ended when it arrived": KEPT_CAUSE.Access,
  "its author's role that allows it had ended when it arrived": KEPT_CAUSE.Role,
};

/**
 * Cuts a key's fingerprint to the characters that tell one computer from another, as frame E12
 * does.
 *
 * @param key - The fingerprint.
 * @returns Its first 8 characters.
 */
export function shortKey(key: string): string {
  return key.slice(0, 8);
}

function textOf(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}

function listOf(value: unknown): readonly unknown[] {
  return Array.isArray(value) ? value : [];
}

function nameOrSomeone(context: WordsContext, person: string | null): string {
  return (person === null ? undefined : context.nameOf(person)) ?? COORDINATOR.aPerson;
}

function momentOf(moment: Date, now: Date): string {
  return momentText(moment, calendarDayOf(moment, now), now);
}

function arrivedAt(notice: Notice, now: Date): string | null {
  return notice.raised_at === null ? null : momentOf(new Date(notice.raised_at), now);
}

// A card of the bell's dialog, which every frame of the UC-10 bell draws amber with «Entendido».
function card(text: NoticeText, glyph: GlyphName): NoticeWords {
  return { ...text, glyph, tone: 'warning', act: NoticeAct.Understood, card: true };
}

function computerAdded(notice: Notice, context: WordsContext): NoticeWords | undefined {
  const keys = readKeys(notice.text);
  const person = textOf(keys?.['person']);
  const act = textOf(keys?.['act']);
  if (person === null) {
    return undefined;
  }
  const name = nameOrSomeone(context, person);
  const when = arrivedAt(notice, context.now);
  // The command that wrote the registration tells a new key after a restore (E12) from a
  // second computer (V6).
  if (act === 'make_computer_key') {
    return card(newKeyText(name, when), 'key');
  }
  return act === 'register_computer_key' ? card(computerAddedText(name, when), 'key') : undefined;
}

function rejectedFile(notice: Notice): NoticeWords | undefined {
  const keys = readKeys(notice.text);
  const reason = textOf(keys?.['reason']);
  const key = textOf(keys?.['computer_key']);
  if (reason === null || key === null) {
    return undefined;
  }
  if (reason === UNREGISTERED_KEY_REASON) {
    return card(unregisteredKeyText(shortKey(key)), 'warning');
  }
  return FALSE_SIGNATURE_REASONS.has(reason)
    ? card(falseSignatureText(shortKey(key)), 'warning')
    : undefined;
}

// The core lists two things under this kind: the items left in the shared drive, as a bare
// number (UC-10 E27), and the deployments that lost their only backup, under a key (UC-15 V6.2).
function itemsRemaining(notice: Notice): NoticeWords | undefined {
  const items = Number(notice.text ?? '');
  if (notice.text !== null && Number.isInteger(items)) {
    return card(itemsRemainingText(items), 'hard-drives');
  }
  const deployments = readKeys(notice.text)?.['deployments'];
  if (typeof deployments !== 'number') {
    return undefined;
  }
  // No frame of UC-10 draws this one, so it stays a row of «Avisos» with the usual mark.
  return {
    ...copiesLostText(deployments),
    glyph: 'hard-drives',
    tone: 'warning',
    act: NoticeAct.MarkRead,
    card: false,
  };
}

function silentCoordinators(notice: Notice): NoticeWords | undefined {
  const stopped = readKeys(notice.text)?.['stopped'];
  if (!Array.isArray(stopped)) {
    return undefined;
  }
  const checks = stopped.filter((check) => typeof check === 'string');
  // The frame of E28 draws the row without an act, since the notice ends by itself once a
  // coordinator's computer synchronises.
  return {
    ...silentCoordinatorsText(checks),
    glyph: 'warning',
    tone: 'warning',
    act: null,
    card: false,
  };
}

function accessWords(access: unknown, context: WordsContext): AccessWords | undefined {
  if (typeof access !== 'object' || access === null) {
    return undefined;
  }
  const keys = access as Readonly<Record<string, unknown>>;
  const audience = textOf(keys['audience']);
  const folder = textOf(keys['folder']);
  if (audience === null || folder === null) {
    return undefined;
  }
  const holder = textOf(keys['holder']);
  const name = holder === null ? null : nameOrSomeone(context, holder);
  const account = textOf(keys['account']);
  const phrase = accessPhrase(folder, audience, name, account, context.onDrive);
  // The core leaves out an account that may be a member's whose contact it could not read, so
  // that no notice holds her address (D-770). OneDrive may also give an account without its
  // address. An access of one account then names nobody.
  const isUnknown = audience === 'Account' && holder === null && account === null;
  return {
    phrase,
    removed: keys['removed'] === true,
    unknownIn: isUnknown ? (folderName(folder) ?? 'una carpeta') : null,
    grant: grantOf(phrase, keys, context),
  };
}

// The core names a granter who is a member by her identifier, and any other by the account; the
// storage may report neither, and no day either (UC-10 E10.1, D-595).
function grantOf(
  phrase: string,
  keys: Readonly<Record<string, unknown>>,
  context: WordsContext,
): string | null {
  const member = textOf(keys['granter']);
  const granter = member === null ? textOf(keys['granted_by']) : nameOrSomeone(context, member);
  const at = textOf(keys['granted_at']);
  return grantText(phrase, granter, at === null ? null : momentOf(new Date(at), context.now));
}

function isRole(value: unknown): value is Role {
  return typeof value === 'string' && Object.hasOwn(ROLE_WORDS, value);
}

// The same kind tells a person that a coordinator removed one of their roles, whose text names
// the role alone (UC-16 E7.1). The core writes the role by its value in the schema.
function roleEnded(role: unknown): NoticeWords | undefined {
  if (!isRole(role)) {
    return undefined;
  }
  return {
    ...roleEndedText(ROLE_WORDS[role]),
    glyph: 'user',
    tone: 'warning',
    act: NoticeAct.MarkRead,
    card: false,
  };
}

// The core names each share that the storage refused by its folder and the person, and the words
// name a person once with every folder that she lacks (UC-36 main-create.2). A share without a
// folder is the shared drive's, which a coordinator joins as a member (D-878).
function notSharedWords(shares: readonly unknown[], context: WordsContext): readonly NotShared[] {
  const lacking = new Map<string, NotShared>();
  for (const share of shares) {
    if (typeof share !== 'object' || share === null) {
      continue;
    }
    const keys = share as Readonly<Record<string, unknown>>;
    const kind = textOf(keys['folder']);
    const person = textOf(keys['person']);
    if (person === null) {
      continue;
    }
    const { name, folders, drive } = lacking.get(person) ?? {
      name: nameOrSomeone(context, person),
      folders: [],
      drive: false,
    };
    lacking.set(
      person,
      kind === null
        ? { name, folders, drive: true }
        : { name, folders: [...folders, folderName(kind) ?? 'una carpeta'], drive },
    );
  }
  return [...lacking.values()];
}

// An alert of the access check names accesses or folders (UC-10 E10).
function folderAccess(notice: Notice, context: WordsContext): NoticeWords | undefined {
  const keys = readKeys(notice.text);
  const accesses = listOf(keys?.['accesses']).flatMap(
    (access) => accessWords(access, context) ?? [],
  );
  const sharingOff = listOf(keys?.['sharing_turned_off']).flatMap((kind) =>
    typeof kind === 'string' ? (folderName(kind) ?? []) : [],
  );
  const notShared = notSharedWords(listOf(keys?.['not_shared']), context);
  if (accesses.length === 0 && sharingOff.length === 0 && notShared.length === 0) {
    return roleEnded(keys?.['role']);
  }
  const grants = accesses.flatMap((access) => access.grant ?? []);
  return {
    ...folderAccessText({ accesses, sharingOff, notShared, onDrive: context.onDrive }),
    ...(grants.length > 0 && { more: grants.join(' ') }),
    glyph: 'warning-circle',
    tone: 'error',
    act: NoticeAct.ReviewAccess,
    card: false,
  };
}

function awaitingRole(notice: Notice, context: WordsContext): NoticeWords | undefined {
  const members = listOf(readKeys(notice.text)?.['members']).flatMap((member) =>
    typeof member === 'string' ? nameOrSomeone(context, member) : [],
  );
  if (members.length === 0) {
    return undefined;
  }
  return {
    ...awaitingRoleText(members),
    glyph: 'user',
    tone: 'warning',
    act: NoticeAct.MarkRead,
    card: false,
  };
}

function keptActs(notice: Notice, context: WordsContext): NoticeWords | undefined {
  const keys = readKeys(notice.text);
  const author = textOf(keys?.['author']);
  const acts = keys?.['acts'];
  if (author === null || typeof acts !== 'number') {
    return undefined;
  }
  // A cause that the window does not know yet names both ends, so the sentence stays true.
  const cause = KEPT_CAUSES[textOf(keys?.['cause']) ?? ''] ?? KEPT_CAUSE.Either;
  return card(keptActsText(nameOrSomeone(context, author), acts, cause), 'warning');
}

const KINDS: Readonly<
  Partial<Record<NoticeKind, (notice: Notice, context: WordsContext) => NoticeWords | undefined>>
> = {
  ComputerAdded: computerAdded,
  // UC-10 E15.2 has the card name the person record, the account that wrote the registration
  // and the computer (contract of `reject_key_registration`). The core does not raise this
  // notice yet, so the words come from the kind alone until it does.
  KeyRegistrationRefused: () => card(KEY_REFUSED, 'warning'),
  RecordFileRejected: rejectedFile,
  ItemsRemaining: itemsRemaining,
  NoCoordinatorSynchronised: silentCoordinators,
  FolderAccess: folderAccess,
  MemberAwaitingRole: awaitingRole,
  RecordsKeptNotCounted: keptActs,
};

/**
 * Words a notice from its kind and its text.
 *
 * @param notice - The notice.
 * @param context - The present and the names of people.
 * @returns The words, or undefined for a notice that keeps the plain row.
 */
export function noticeWords(notice: Notice, context: WordsContext): NoticeWords | undefined {
  return KINDS[notice.kind]?.(notice, context);
}

/**
 * Lists the people whose names the notices' words ask for.
 *
 * @param notices - The notices.
 * @returns Each person's identifier, once.
 */
export function peopleNamedIn(notices: readonly Notice[]): readonly string[] {
  const asked = new Set<string>();
  const context: WordsContext = {
    now: new Date(0),
    onDrive: false,
    nameOf: (person) => {
      asked.add(person);
      return undefined;
    },
  };
  for (const notice of notices) {
    noticeWords(notice, context);
  }
  return [...asked];
}
