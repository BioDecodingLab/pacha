/**
 * The cards of the sign-up screens, one for each step and each refusal of UC-44, as the Figma
 * frames «Registrarse» draw them (D-1117).
 *
 * Each card draws only what its props hold and reports each act, so the stories show every
 * state alone and `SignUp` keeps the flow (C11 of D-1066).
 */

import { type ComponentProps, type ReactNode, type Ref, useId } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Avatar, AvatarTone } from '../../components/Avatar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import { Switch } from '../../components/Switch.tsx';
import { TextField } from '../../components/TextField.tsx';
import { Card } from '../founding/CardFrame.tsx';
import { STORAGE_COMPANY, STORAGE_LABELS } from '../founding/texts.ts';
import {
  type AccountStorage,
  type DiskLockAdvice,
  folderAccessOf,
  type Missing,
  type OrganisationFound,
  type Role,
  rolesText,
  type SharedFolder,
  sharerOrOrganisation,
  type SignUpForm,
} from './sign-up.ts';
import { DISK_LOCK_NAMES, SIGN_UP_TEXTS } from './texts.ts';
import './sign-up.css';

type Schemas = components['schemas'];

/** What every card takes. */
export interface CardBase {
  /** The heading takes the focus when a new card appears. */
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  /** Why the last act did not go through, worded for her. */
  readonly failure?: string | undefined;
  /** An act runs, so the buttons wait. */
  readonly busy?: boolean | undefined;
}

function failureOf(text: string | undefined): { kind: 'message'; text: string } | undefined {
  return text === undefined ? undefined : { kind: 'message', text };
}

/** Why the join card shows again. */
export type JoinProblem =
  /** No code at all: she may found an organisation instead (V3). */
  | { readonly kind: 'missing' }
  /** A text that is no join code (E11), with the field that holds it. */
  | { readonly kind: 'invalid'; readonly field: number }
  /** A code whose client the storage refused at the sign-in (E11), with the field that holds it. */
  | { readonly kind: 'refused-client'; readonly field: number };

const CODE_PROBLEMS = {
  invalid: SIGN_UP_TEXTS.join.invalidCode,
  'refused-client': SIGN_UP_TEXTS.join.refusedClient,
} satisfies Readonly<Record<Exclude<JoinProblem['kind'], 'missing'>, string>>;

/** What the join card shows and reports. */
export interface JoinCardProps extends CardBase {
  /** `offered` is the card of another organisation's folder (V6). */
  readonly variant: 'join' | 'offered';
  readonly codes: readonly string[];
  readonly storage: AccountStorage;
  readonly problem?: JoinProblem | undefined;
  /** The storage refused the access (E10), with what it reaches once the core told it. */
  readonly declined?:
    | { readonly reach?: Schemas['AccessReach'] | undefined; readonly storage: AccountStorage }
    | undefined;
  readonly onCode: (field: number, code: string) => void;
  readonly onSubmit: () => void;
  readonly onAddCode?: (() => void) | undefined;
  readonly onFound?: (() => void) | undefined;
  readonly onNetworkDrive?: (() => void) | undefined;
  /** «No unirme», on the card of another organisation. */
  readonly onDecline?: (() => void) | undefined;
}

/**
 * Draws the first card: the join codes and the sign-in (UC-44 main.1).
 *
 * @param props - The codes, what went wrong and the acts.
 * @returns The card.
 */
export function JoinCard(props: JoinCardProps): ReactNode {
  const texts = SIGN_UP_TEXTS.join;
  const offered = props.variant === 'offered';
  const hintId = useId();
  const company = STORAGE_COMPANY[props.storage];
  const problem = props.problem;
  return (
    <Card
      title={offered ? SIGN_UP_TEXTS.offered.title : texts.title}
      headingRef={props.headingRef}
      failure={failureOf(props.failure)}
    >
      <form
        className="sign-up__form"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          props.onSubmit();
        }}
      >
        {offered ? <p className="founding__intro">{SIGN_UP_TEXTS.offered.intro}</p> : null}
        {props.declined === undefined ? null : <Declined declined={props.declined} />}
        {props.codes.map((code, field) => (
          <TextField
            // The fields never move or leave, so their place names each one.
            key={field}
            label={field === 0 ? texts.codeLabel : texts.otherCodeLabel(field + 1)}
            placeholder={
              // The new code replaces the one in the first field, and an added field takes the code
              // of another organisation (UC-44 V5).
              field === 0 && props.declined?.reach?.client_may_be_full === true
                ? SIGN_UP_TEXTS.mayBeFull.codePlaceholder
                : texts.codePlaceholder
            }
            value={code}
            autoComplete="off"
            spellCheck={false}
            aria-describedby={hintId}
            check={
              problem === undefined || problem.kind === 'missing' || problem.field !== field
                ? undefined
                : { kind: 'error', message: CODE_PROBLEMS[problem.kind] }
            }
            onChange={(event) => {
              props.onCode(field, event.target.value);
            }}
          />
        ))}
        <p id={hintId} className="founding__hint">
          {offered ? SIGN_UP_TEXTS.offered.codeHint : texts.codeHint}
        </p>
        {problem?.kind === 'missing' ? (
          <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />} role="alert">
            {texts.missingCode}
          </Banner>
        ) : null}
        {props.onAddCode === undefined ? null : (
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="plus" />}
            onClick={props.onAddCode}
          >
            {texts.addCode}
          </Button>
        )}
        {offered ? (
          <div className="founding__actions">
            <Button variant={ButtonVariant.Soft} onClick={props.onDecline}>
              {SIGN_UP_TEXTS.offered.decline}
            </Button>
            <Button
              variant={ButtonVariant.Primary}
              type="submit"
              icon={<Glyph name="arrow-right" />}
              busy={props.busy}
            >
              {SIGN_UP_TEXTS.offered.join}
            </Button>
          </div>
        ) : (
          <>
            <p className="founding__intro">{texts.onlyMatch}</p>
            <div className="founding__wide sign-up__sign-in">
              <Button variant={ButtonVariant.Secondary} type="submit" busy={props.busy}>
                {texts.signIn(company)}
              </Button>
            </div>
            {props.storage === 'GoogleDrive' ? (
              <p className="founding__hint">{texts.googleWarning}</p>
            ) : null}
            <p className="sign-up__note">
              <Glyph name="info" />
              <span>{texts.log}</span>
            </p>
            {props.onNetworkDrive === undefined ? null : (
              <Button variant={ButtonVariant.Text} onClick={props.onNetworkDrive}>
                {texts.networkDrive}
              </Button>
            )}
            {props.onFound === undefined ? null : <FoundingOffer onFound={props.onFound} />}
          </>
        )}
      </form>
    </Card>
  );
}

/**
 * Offers the founding below the ways to join (UC-44 V3.1). The offer stands from the start,
 * since a newcomer cannot guess that a sign-in with an empty field would bring it up (D-1114).
 */
function FoundingOffer({ onFound }: { readonly onFound: () => void }): ReactNode {
  const sentenceId = useId();
  return (
    <div className="sign-up__founding">
      <p id={sentenceId} className="founding__intro">
        {SIGN_UP_TEXTS.join.foundOffer}
      </p>
      <Button variant={ButtonVariant.Soft} aria-describedby={sentenceId} onClick={onFound}>
        {SIGN_UP_TEXTS.join.found}
      </Button>
    </div>
  );
}

function Declined({
  declined,
}: {
  readonly declined: NonNullable<JoinCardProps['declined']>;
}): ReactNode {
  const texts = SIGN_UP_TEXTS.declined;
  const { reach, storage } = declined;
  if (reach?.client_may_be_full === true) {
    return <ClientMayBeFull />;
  }
  return (
    <div className="sign-up__declined" role="alert">
      <WarningBand>{texts.message(STORAGE_LABELS[storage])}</WarningBand>
      {reach === undefined ? null : (
        <>
          {reach.blocked_by_administrator ? (
            <p className="founding__quiet">{texts.blocked}</p>
          ) : null}
          <dl className="sign-up__facts sign-up__facts--reach">
            <dt>{texts.reachLabel(STORAGE_COMPANY[storage])}</dt>
            <dd>{reach.wording}</dd>
          </dl>
        </>
      )}
    </div>
  );
}

/**
 * Why Google may have kept her on its page, and what she then waits for (frame 960:186117). Google
 * tells the person alone that the client is full, so the band states the cause as a condition
 * (UC-44 E14, D-1114).
 */
function ClientMayBeFull(): ReactNode {
  const texts = SIGN_UP_TEXTS.mayBeFull;
  return (
    <div className="sign-up__declined" role="alert">
      <WarningBand>{texts.message}</WarningBand>
      <p className="sign-up__note">
        <Glyph name="clock" />
        <span>{texts.wait}</span>
      </p>
    </div>
  );
}

/** The amber band that the case frames set their main sentence in. */
function WarningBand({ children }: { readonly children: ReactNode }): ReactNode {
  return (
    <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />}>
      {children}
    </Banner>
  );
}

/**
 * One organisation in a list. The avatar shows `by`: who shared its folder, the member herself
 * on the cards that speak of her, or the organisation where the storage names no sharer, as on a
 * network drive (frame 237:76050).
 */
function OrganisationRow({
  organisation,
  children,
}: {
  readonly organisation: {
    readonly name: string;
    /** The line under the name; none for a folder without a sharer. */
    readonly detail?: string | undefined;
    readonly by: string;
  };
  readonly children?: ReactNode;
}): ReactNode {
  return (
    <div className="sign-up__organisation">
      {children}
      <Avatar name={organisation.by} tone={AvatarTone.Amber} decorative />
      <span className="sign-up__organisation-words">
        <span className="sign-up__organisation-name">{organisation.name}</span>
        {organisation.detail === undefined ? null : (
          <span className="founding__quiet">{organisation.detail}</span>
        )}
      </span>
    </div>
  );
}

/** The row of an organisation that she joins, whose storage may name nobody as its sharer. */
function joinedRow(
  found: OrganisationFound,
): ComponentProps<typeof OrganisationRow>['organisation'] {
  return {
    name: found.name,
    detail: found.shared_by === '' ? undefined : SIGN_UP_TEXTS.confirm.sharedBy(found.shared_by),
    by: sharerOrOrganisation(found.shared_by, found.name),
  };
}

/** What the confirmation card shows and reports. */
export interface ConfirmCardProps extends CardBase {
  readonly organisations: readonly OrganisationFound[];
  readonly chosen: ReadonlySet<string>;
  readonly storage: AccountStorage;
  /** She pressed the primary button with no organisation chosen. */
  readonly noneChosen?: boolean | undefined;
  readonly onToggle: (organisation: string) => void;
  readonly onBack: () => void;
  readonly onJoin: () => void;
}

/**
 * Draws the organisations whose folder matches her codes, for her to confirm (main.2, V5).
 *
 * @param props - The organisations, her choice and the acts.
 * @returns The card.
 */
export function ConfirmCard(props: ConfirmCardProps): ReactNode {
  const texts = SIGN_UP_TEXTS.confirm;
  const count = props.organisations.length;
  return (
    <Card
      title={texts.title(count)}
      headingRef={props.headingRef}
      failure={failureOf(props.failure ?? (props.noneChosen === true ? texts.none : undefined))}
      actions={
        <>
          <Button variant={ButtonVariant.Soft} onClick={props.onBack}>
            {SIGN_UP_TEXTS.back}
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrow-right" />}
            busy={props.busy}
            onClick={props.onJoin}
          >
            {texts.join(props.chosen.size)}
          </Button>
        </>
      }
    >
      <p className="founding__intro">{texts.intro(STORAGE_COMPANY[props.storage], count)}</p>
      {props.organisations.map((found, place) => (
        // Two folders may name one organisation, the original and a copy of its founding record,
        // so the place in the core's list tells the rows apart, and the list never changes here.
        // The label's text is the organisation's row inside it, which the rule cannot see.
        // eslint-disable-next-line jsx-a11y-x/label-has-associated-control -- the row names it
        <label key={place} className="sign-up__choice">
          <OrganisationRow organisation={joinedRow(found)}>
            <input
              type="checkbox"
              className="sign-up__check"
              checked={props.chosen.has(found.organisation)}
              onChange={() => {
                props.onToggle(found.organisation);
              }}
            />
          </OrganisationRow>
        </label>
      ))}
      <p className="founding__hint">{texts.signed}</p>
      {count > 1 ? <p className="founding__quiet">{texts.apart}</p> : null}
    </Card>
  );
}

/** What the card of a network drive shows and reports. */
export interface NetworkCardProps extends CardBase {
  readonly folder: string;
  readonly user: string;
  readonly password: string;
  /** The organisation whose founding record the folder holds, once PACHA read it. */
  readonly found?: OrganisationFound | undefined;
  /** She pressed a button of the card, so each empty field says so. */
  readonly tried?: boolean | undefined;
  readonly onFolder: (folder: string) => void;
  readonly onUser: (user: string) => void;
  readonly onPassword: (password: string) => void;
  readonly onOpen: () => void;
  readonly onNext: () => void;
  readonly onBack: () => void;
  /** Opens the founding, offered when the folder holds no organisation. */
  readonly onFound?: (() => void) | undefined;
}

/**
 * Draws the card of a storage without accounts: its folder and PACHA's own login (E3).
 *
 * @param props - The fields, the organisation found and the acts.
 * @returns The card.
 */
export function NetworkCard(props: NetworkCardProps): ReactNode {
  const texts = SIGN_UP_TEXTS.network;
  const { found } = props;
  const lacking = (
    value: string,
    message: string,
  ): { kind: 'error'; message: string } | undefined =>
    props.tried === true && value === '' ? { kind: 'error', message } : undefined;
  return (
    <Card title={texts.title} headingRef={props.headingRef} failure={failureOf(props.failure)}>
      {/* A folder without a founding record may be the founder's own, so the offer stands
          beside the message that says so, as UC-44 V3.1 does for a storage with accounts
          (D-1114). */}
      {props.onFound !== undefined && props.failure === texts.noOrganisation ? (
        <div className="sign-up__founding">
          <Button variant={ButtonVariant.Soft} onClick={props.onFound}>
            {SIGN_UP_TEXTS.join.found}
          </Button>
        </div>
      ) : null}
      <p className="founding__intro">{texts.intro}</p>
      <form
        className="sign-up__form"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (found === undefined) {
            props.onOpen();
          } else {
            props.onNext();
          }
        }}
      >
        <TextField
          label={texts.folder}
          value={props.folder}
          autoComplete="off"
          icon={<Glyph name="folder-open" />}
          check={
            lacking(props.folder.trim(), texts.folderMissing) ??
            (found === undefined ? undefined : { kind: 'valid', message: texts.folderRead })
          }
          onChange={(event) => {
            props.onFolder(event.target.value);
          }}
        />
        {found === undefined ? null : (
          <OrganisationRow
            organisation={{ name: found.name, detail: texts.signed, by: found.name }}
          />
        )}
        <TextField
          label={texts.user}
          value={props.user}
          autoComplete="username"
          check={lacking(props.user.trim(), texts.loginMissing)}
          onChange={(event) => {
            props.onUser(event.target.value);
          }}
        />
        <TextField
          label={texts.password}
          type="password"
          value={props.password}
          autoComplete="new-password"
          check={lacking(props.password, texts.loginMissing)}
          onChange={(event) => {
            props.onPassword(event.target.value);
          }}
        />
        <p className="founding__hint">{texts.passwordHint}</p>
        <div className="founding__actions">
          <Button variant={ButtonVariant.Soft} onClick={props.onBack}>
            {SIGN_UP_TEXTS.back}
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            type="submit"
            icon={found === undefined ? undefined : <Glyph name="arrow-right" />}
            busy={props.busy}
          >
            {found === undefined ? texts.open : texts.next}
          </Button>
        </div>
      </form>
    </Card>
  );
}

/** What the card of her names shows and reports. */
export interface DetailsCardProps extends CardBase {
  readonly organisation: OrganisationFound;
  readonly recorded: boolean;
  /** The text of the organisation's commitment (D-959). */
  readonly commitment: string;
  readonly form: SignUpForm;
  /** What the form lacks, shown once she tried to enter. */
  readonly missing?: Missing | undefined;
  readonly nameInUse?: boolean | undefined;
  readonly onForm: (form: SignUpForm) => void;
  readonly onCancel: () => void;
  readonly onSubmit: () => void;
  /** «Ya me registré en otra computadora», only where a record matches her account (V4). */
  readonly onAlready?: (() => void) | undefined;
}

/**
 * Draws the card of her names, the commitment and this computer (main.3).
 *
 * @param props - The organisation, the form and the acts.
 * @returns The card.
 */
export function DetailsCard(props: DetailsCardProps): ReactNode {
  const texts = SIGN_UP_TEXTS.details;
  const { form, missing, organisation } = props;
  const nameHint = useId();
  const displayHint = useId();
  const commitmentHint = useId();
  const computerError = useId();
  const nameError = (
    shown: boolean | undefined,
    message: string,
  ): { kind: 'error'; message: string } | undefined =>
    shown === true ? { kind: 'error', message } : undefined;
  return (
    <Card
      title={texts.title}
      headingRef={props.headingRef}
      failure={failureOf(props.failure)}
      lead={<OrganisationRow organisation={joinedRow(organisation)} />}
    >
      <p className="founding__quiet">
        {texts.organisation(organisation.name)}
        {props.recorded ? ` · ${texts.matched}` : ''}
      </p>
      <form
        className="sign-up__form"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          props.onSubmit();
        }}
      >
        <TextField
          label={texts.fullName}
          value={form.fullName}
          autoComplete="name"
          aria-describedby={nameHint}
          check={nameError(missing?.fullName, texts.fullNameMissing)}
          onChange={(event) => {
            props.onForm({ ...form, fullName: event.target.value });
          }}
        />
        <p id={nameHint} className="founding__hint">
          {props.recorded ? texts.fullNameFilled : texts.fullNameHint}
        </p>
        <TextField
          label={texts.displayName}
          value={form.displayName}
          autoComplete="nickname"
          aria-describedby={displayHint}
          check={
            nameError(props.nameInUse, texts.displayNameInUse) ??
            nameError(missing?.displayName, texts.displayNameMissing)
          }
          onChange={(event) => {
            props.onForm({ ...form, displayName: event.target.value });
          }}
        />
        <p id={displayHint} className="founding__hint">
          {texts.displayNameHint}
        </p>
        <label className="founding__confirm">
          <input
            type="checkbox"
            className="sign-up__check"
            checked={form.commitment}
            aria-invalid={missing?.commitment === true || undefined}
            aria-describedby={commitmentHint}
            onChange={(event) => {
              props.onForm({ ...form, commitment: event.target.checked });
            }}
          />
          <span>
            {texts.accept} {props.commitment}
          </span>
        </label>
        <p id={commitmentHint} className="founding__hint">
          {texts.commitmentHint}
        </p>
        {missing?.commitment === true ? (
          <p className="founding__error" role="alert">
            {texts.commitmentMissing}
          </p>
        ) : null}
        <Switch
          label={texts.computer}
          checked={form.computer}
          describedBy={missing?.computer === true ? computerError : undefined}
          onCheckedChange={(computer) => {
            props.onForm({ ...form, computer });
          }}
        />
        {missing?.computer === true ? (
          <p id={computerError} className="founding__error" role="alert">
            {texts.computerMissing}
          </p>
        ) : null}
        {props.onAlready === undefined ? null : (
          <Button variant={ButtonVariant.Text} onClick={props.onAlready}>
            {texts.already}
          </Button>
        )}
        <div className="founding__actions">
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="close" />}
            onClick={props.onCancel}
          >
            {texts.cancel}
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            type="submit"
            icon={<Glyph name="arrow-right" />}
            busy={props.busy}
          >
            {texts.enter}
          </Button>
        </div>
      </form>
    </Card>
  );
}

/** What the ready card shows: what the core said of her sign-up and of this computer. */
export interface ReadyCardProps extends CardBase {
  readonly organisation: OrganisationFound;
  /** The name she wrote; none for a member who only added this computer. */
  readonly displayName?: string | undefined;
  /** Her full name, whose initials the avatar shows when the card has no display name. */
  readonly fullName: string;
  readonly roles: readonly Role[];
  readonly recorded: boolean;
  /** She added this computer to a record that exists (V4). */
  readonly returning: boolean;
  readonly networkDrive: boolean;
  /** The lock to turn on; null for a locked disk; undefined when PACHA could not ask. */
  readonly lock: DiskLockAdvice | null | undefined;
  /** The name of the next organisation she chose, if one remains (V5). */
  readonly next?: string | undefined;
  readonly onContinue: () => void;
  /** «Ir al inicio» without the next organisation, once the core refused it (V5). */
  readonly onLeave?: (() => void) | undefined;
}

/**
 * Draws what PACHA did at her sign-up (main.4, V4, V7, V8, E2).
 *
 * @param props - The roles, the disk's lock and the act that leaves.
 * @returns The card.
 */
export function ReadyCard(props: ReadyCardProps): ReactNode {
  const texts = SIGN_UP_TEXTS.ready;
  const { organisation, roles, returning } = props;
  const access = folderAccessOf(roles);
  const words = [
    props.displayName,
    rolesText(roles),
    returning ? texts.recognised : props.recorded ? SIGN_UP_TEXTS.details.matched : undefined,
  ];
  return (
    <Card
      title={returning ? texts.titleReturning : texts.title}
      headingRef={props.headingRef}
      failure={failureOf(props.failure)}
      lead={
        <OrganisationRow
          organisation={{
            name: organisation.name,
            detail: words.filter((word) => word !== undefined).join(' · '),
            by: props.displayName ?? props.fullName,
          }}
        />
      }
      actions={
        <>
          <Leave onLeave={props.onLeave} />
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrow-right" />}
            busy={props.busy}
            onClick={props.onContinue}
          >
            {props.next === undefined ? texts.start : texts.nextOrganisation(props.next)}
          </Button>
        </>
      }
    >
      {roles.length === 0 ? (
        <WarningBand>
          {texts.awaiting}
          {props.networkDrive ? ` ${texts.awaitingDrive}` : ''}
        </WarningBand>
      ) : null}
      {props.lock === undefined || props.lock === null ? null : (
        <>
          <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />} role="alert">
            {texts.unlocked(DISK_LOCK_NAMES[props.lock])}
          </Banner>
          <p className="founding__quiet">{texts.unlockedRecheck}</p>
        </>
      )}
      <ul className="sign-up__done">
        <Disk lock={props.lock} />
        <Done>{(returning ? texts.keyAdded : texts.key)(organisation.name)}</Done>
        {returning ? <Done>{texts.told}</Done> : null}
        <Done>{texts.folders[access]}</Done>
        {access === 'coordinator' ? <Done>{texts.coordinatorLock}</Done> : null}
      </ul>
      {returning ? (
        <p className="sign-up__note">
          <Glyph name="info" />
          <span>{texts.arrives}</span>
        </p>
      ) : null}
      <p className="sign-up__note">
        <Glyph name="info" />
        <span>{texts.readable}</span>
      </p>
    </Card>
  );
}

// The second way out of a card whose own act may fail again.
function Leave({ onLeave }: { readonly onLeave: (() => void) | undefined }): ReactNode {
  return onLeave === undefined ? null : (
    <Button variant={ButtonVariant.Soft} onClick={onLeave}>
      {SIGN_UP_TEXTS.ready.start}
    </Button>
  );
}

// The disk's row says what PACHA found, also when it could not look (V7).
function Disk({ lock }: { readonly lock: ReadyCardProps['lock'] }): ReactNode {
  const texts = SIGN_UP_TEXTS.ready;
  if (lock === null) {
    return <Done>{texts.locked}</Done>;
  }
  return (
    <Done icon="warning">
      {lock === undefined ? texts.diskUnread : texts.diskOpen(DISK_LOCK_NAMES[lock])}
    </Done>
  );
}

function Done({
  icon = 'check-circle',
  children,
}: {
  readonly icon?: GlyphName;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <li className={icon === 'warning' ? 'sign-up__done--warning' : undefined}>
      <Glyph name={icon} />
      <span>{children}</span>
    </li>
  );
}

/** What a card that ends a try shows: E4, E5, E7, E12, and a summary that did not come. */
export type StopCardProps = CardBase &
  (
    | {
        readonly kind: 'no-organisation';
        readonly account: string;
        readonly onFound: () => void;
        readonly onBack: () => void;
      }
    | {
        readonly kind: 'unsigned';
        readonly folders: readonly SharedFolder[];
        readonly storage: AccountStorage;
        readonly onBack: () => void;
      }
    | {
        readonly kind: 'mismatch';
        readonly folders: readonly SharedFolder[];
        readonly onBack: () => void;
      }
    | { readonly kind: 'login-in-use'; readonly onBack: () => void }
    | {
        readonly kind: 'unread';
        readonly onRetry: () => void;
        readonly onLeave: () => void;
      }
    | {
        readonly kind: 'not-joined';
        readonly organisation: string;
        /** The organisation that holds her record. */
        readonly joined: string;
        /** The next organisation she chose, if one remains (V5). */
        readonly next?: string | undefined;
        /** PACHA could not confirm an act there, so the card cannot say that nothing was saved. */
        readonly unconfirmed?: boolean | undefined;
        readonly onContinue: () => void;
        /** «Ir al inicio» without the next organisation, once the core refused it. */
        readonly onLeave?: (() => void) | undefined;
      }
  );

/**
 * Draws a card that says why the sign-up stops, and what she can do next.
 *
 * @param props - The kind of stop with its facts and acts.
 * @returns The card.
 */
export function StopCard(props: StopCardProps): ReactNode {
  const understood = (onBack: () => void): ReactNode => (
    <Button variant={ButtonVariant.Primary} onClick={onBack}>
      {SIGN_UP_TEXTS.understood}
    </Button>
  );
  const common = { headingRef: props.headingRef, failure: failureOf(props.failure) };
  switch (props.kind) {
    case 'no-organisation': {
      const texts = SIGN_UP_TEXTS.noOrganisation;
      return (
        <Card
          {...common}
          title={texts.title}
          actions={
            <>
              <Button variant={ButtonVariant.Soft} onClick={props.onFound}>
                {SIGN_UP_TEXTS.join.found}
              </Button>
              <Button variant={ButtonVariant.Primary} onClick={props.onBack}>
                {texts.otherAccount}
              </Button>
            </>
          }
        >
          <WarningBand>{texts.message(props.account)}</WarningBand>
          <p className="founding__quiet">{texts.advice}</p>
        </Card>
      );
    }
    case 'unsigned': {
      const texts = SIGN_UP_TEXTS.unsigned;
      return (
        <Card
          {...common}
          title={texts.title}
          actions={
            <Button variant={ButtonVariant.Primary} onClick={props.onBack}>
              {texts.otherCode}
            </Button>
          }
        >
          <WarningBand>{texts.message}</WarningBand>
          {props.folders.map((folder, place) => (
            // Two folders may have one name, so the place in the core's list tells them apart.
            <dl key={place} className="sign-up__facts">
              <dt>{texts.folder}</dt>
              <dd>{folder.folder}</dd>
              {folder.shared_by === '' ? null : (
                <>
                  <dt>{texts.sharedBy}</dt>
                  <dd>{folder.shared_by}</dd>
                </>
              )}
              <dt>{texts.where}</dt>
              <dd>
                {/* A folder without a sharer may lie in her own drive, outside the list of the
                    folders shared with her. */}
                {(folder.shared_by === '' ? texts.ownPlace : texts.place)(
                  STORAGE_LABELS[props.storage],
                )}
              </dd>
            </dl>
          ))}
        </Card>
      );
    }
    case 'mismatch': {
      const texts = SIGN_UP_TEXTS.mismatch;
      return (
        <Card {...common} title={texts.title} actions={understood(props.onBack)}>
          <WarningBand>{texts.message}</WarningBand>
          <p className="founding__label">{texts.listLabel}</p>
          {props.folders.map((folder, place) => (
            <OrganisationRow
              // Two folders may have one name, so the place in the core's list tells them apart.
              key={place}
              organisation={{
                name: folder.folder,
                detail:
                  folder.shared_by === '' ? texts.notShared : texts.sharedBy(folder.shared_by),
                by: sharerOrOrganisation(folder.shared_by, folder.folder),
              }}
            />
          ))}
          <p className="founding__quiet">{texts.advice}</p>
        </Card>
      );
    }
    case 'login-in-use': {
      const texts = SIGN_UP_TEXTS.loginInUse;
      return (
        <Card {...common} title={texts.title} actions={understood(props.onBack)}>
          <WarningBand>{texts.message}</WarningBand>
          <p className="founding__quiet">{texts.ownLogin}</p>
          <p className="founding__quiet">{texts.oneAccount}</p>
        </Card>
      );
    }
    case 'unread':
      return (
        <Card
          {...common}
          title={SIGN_UP_TEXTS.ready.unreadTitle}
          actions={
            <>
              <Leave onLeave={props.onLeave} />
              <Button variant={ButtonVariant.Primary} busy={props.busy} onClick={props.onRetry}>
                {SIGN_UP_TEXTS.ready.readAgain}
              </Button>
            </>
          }
        >
          <p className="founding__intro">{SIGN_UP_TEXTS.ready.unread}</p>
        </Card>
      );
    case 'not-joined': {
      const texts = SIGN_UP_TEXTS.notJoined;
      const unconfirmed = props.unconfirmed === true;
      return (
        <Card
          {...common}
          title={(unconfirmed ? texts.unconfirmedTitle : texts.title)(props.organisation)}
          actions={
            <>
              <Leave onLeave={props.onLeave} />
              <Button
                variant={ButtonVariant.Primary}
                icon={<Glyph name="arrow-right" />}
                busy={props.busy}
                onClick={props.onContinue}
              >
                {props.next === undefined
                  ? SIGN_UP_TEXTS.ready.start
                  : SIGN_UP_TEXTS.ready.nextOrganisation(props.next)}
              </Button>
            </>
          }
        >
          <WarningBand>
            {(unconfirmed ? texts.unconfirmedMessage : texts.message)(
              props.organisation,
              props.joined,
            )}
          </WarningBand>
        </Card>
      );
    }
  }
}

/** What the card of a repeated display name shows and reports. */
export interface ClashCardProps extends CardBase {
  /** Who she is, which the header row shows as frame «E13» draws it. */
  readonly member: {
    readonly organisationName: string;
    readonly displayName: string;
    readonly roles: readonly Role[];
  };
  /** The name that another member counted first. */
  readonly taken: string;
  readonly name: string;
  readonly problem?: 'empty' | 'in-use' | undefined;
  readonly onName: (name: string) => void;
  readonly onSave: () => void;
}

/**
 * Draws the card that asks for another display name (E13).
 *
 * @param props - The taken name, the new one and the act.
 * @returns The card.
 */
export function ClashCard(props: ClashCardProps): ReactNode {
  const texts = SIGN_UP_TEXTS.clash;
  const details = SIGN_UP_TEXTS.details;
  const hint = useId();
  return (
    <Card
      title={texts.title}
      headingRef={props.headingRef}
      failure={failureOf(props.failure)}
      lead={
        <OrganisationRow
          organisation={{
            name: props.member.organisationName,
            detail: `${props.member.displayName} · ${rolesText(props.member.roles)}`,
            by: props.member.displayName,
          }}
        />
      }
    >
      <WarningBand>{texts.message(props.taken)}</WarningBand>
      <form
        className="sign-up__form"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          props.onSave();
        }}
      >
        <TextField
          label={details.displayName}
          value={props.name}
          autoComplete="nickname"
          aria-describedby={hint}
          check={
            props.problem === undefined
              ? undefined
              : {
                  kind: 'error',
                  message:
                    props.problem === 'empty'
                      ? details.displayNameMissing
                      : details.displayNameInUse,
                }
          }
          onChange={(event) => {
            props.onName(event.target.value);
          }}
        />
        <p id={hint} className="founding__hint">
          {texts.hint}
        </p>
        <p className="founding__quiet">{texts.keeps}</p>
        <div className="founding__actions">
          <Button
            variant={ButtonVariant.Primary}
            type="submit"
            icon={<Glyph name="check" />}
            busy={props.busy}
          >
            {texts.save}
          </Button>
        </div>
      </form>
    </Card>
  );
}
