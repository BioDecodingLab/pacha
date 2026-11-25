/**
 * The cards of the founding screens, one per step of UC-46, as the Figma frames of «Fundar la
 * organización» draw them (D-1117).
 *
 * Each card only draws what its props hold and reports the founder's acts, so the stories show
 * each state alone and `FoundOrganisation.tsx` keeps the flow.
 */

import { RadioGroup } from 'radix-ui';
import { type ReactNode, type Ref, useId } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { type FieldCheck, TextField } from '../../components/TextField.tsx';
import {
  type AccessReach,
  type AccountKind,
  audienceDetail,
  type AudienceOption,
  type ClientAudience,
  type ClientGuideStep,
  type ClientProblem,
  type DetailsDraft,
  type ExistingOrganisation,
  type FoundingSummary,
  RequiredDetail,
  type StorageKind,
  type StoragePlace,
  missingSummary,
} from './founding.ts';
import { RadioChips } from './RadioChips.tsx';
import {
  CHECKLIST_STEPS,
  CLIENT_PROBLEMS,
  FOUNDING_TEXTS,
  GUIDE_INSTRUCTIONS,
  PUBLISH_STEP,
  STORAGE_COMPANY,
  STORAGE_LABELS,
  STORAGE_SHORT,
} from './texts.ts';

/** Why the last act of the founding did not go through. */
export type FoundingFailure =
  /** The cloud store does not answer, with the connection state when PACHA could read it (E3). */
  | {
      readonly kind: 'unreachable';
      readonly connection?: {
        readonly network_answers: boolean;
        readonly storage_answers: boolean;
      };
    }
  /** Any other refusal, worded for the founder. */
  | { readonly kind: 'message'; readonly text: string };

interface CardProps {
  readonly title: string;
  /** The heading takes the focus when the card appears, so a keyboard user starts there. */
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly lead?: ReactNode;
  readonly failure?: FoundingFailure | undefined;
  readonly storage?: StorageKind | undefined;
  readonly actions?: ReactNode;
  readonly children?: ReactNode;
}

function Card({
  title,
  headingRef,
  lead,
  failure,
  storage = 'GoogleDrive',
  actions,
  children,
}: CardProps): ReactNode {
  const headingId = useId();
  return (
    <section className="founding__card" aria-labelledby={headingId}>
      {lead}
      <h1 id={headingId} ref={headingRef} tabIndex={-1} className="founding__title">
        {title}
      </h1>
      {failure === undefined ? null : <FailureBanner failure={failure} storage={storage} />}
      {children}
      {actions === undefined ? null : <div className="founding__actions">{actions}</div>}
    </section>
  );
}

interface FailureBannerProps {
  readonly failure: FoundingFailure;
  readonly storage: StorageKind;
}

function FailureBanner({ failure, storage }: FailureBannerProps): ReactNode {
  const texts = FOUNDING_TEXTS.failure;
  if (failure.kind === 'message') {
    return (
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
        {failure.text}
      </Banner>
    );
  }
  const label = STORAGE_LABELS[storage];
  const connection = failure.connection;
  return (
    <div className="founding__failure" role="alert">
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />}>
        {texts.unreachable(label)}
      </Banner>
      {connection === undefined ? null : (
        <ul className="founding__connection" aria-label={texts.connectionLabel}>
          <li>{connection.network_answers ? texts.networkAnswers : texts.networkSilent}</li>
          <li>
            {connection.storage_answers ? texts.storageAnswers(label) : texts.storageSilent(label)}
          </li>
        </ul>
      )}
      <p className="founding__quiet">{texts.tryAgain}</p>
    </div>
  );
}

function BackButton({ onBack }: { readonly onBack: () => void }): ReactNode {
  return (
    <Button variant={ButtonVariant.Soft} icon={<Glyph name="arrow-left" />} onClick={onBack}>
      {FOUNDING_TEXTS.back}
    </Button>
  );
}

/** What the first card shows and reports. */
export interface StorageCardProps {
  readonly storage: StorageKind;
  readonly accountKind: AccountKind;
  /** Whether the founder already holds a checked client, which opens the sign-in. */
  readonly clientReady: boolean;
  /** The clients a Workspace account may create; null when the guide asks nothing (V4). */
  readonly audiences?: readonly AudienceOption[] | null | undefined;
  readonly audience?: ClientAudience | undefined;
  /** Whether the founder pressed «Continuar» without choosing the client. */
  readonly audienceMissing?: boolean | undefined;
  /** Whether her computer login already holds another storage account (E13). */
  readonly loginInUse?: boolean | undefined;
  readonly busy: boolean;
  readonly failure?: FoundingFailure | undefined;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onStorageChange: (storage: StorageKind) => void;
  readonly onAccountKindChange: (accountKind: AccountKind) => void;
  readonly onAudienceChange?: ((audience: ClientAudience) => void) | undefined;
  /** Opens the client guide, or the login of a network drive, which needs no client (E2). */
  readonly onContinue: () => void;
  readonly onSignIn: () => void;
  /** Closes the notice of E13, which ends the use case. */
  readonly onUnderstood?: (() => void) | undefined;
}

/**
 * Draws «Empieza con PACHA»: the storage, the kind of account, a Workspace client's audience
 * and the way into the guide (UC-46 main.1, V4); with E13, the notice that ends the founding.
 *
 * @param props - The choices, the state and the acts.
 * @returns The card.
 */
export function StorageCard(props: StorageCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.start;
  const network = props.storage === 'NetworkDrive';
  const google = props.storage === 'GoogleDrive';
  const audiences = props.loginInUse === true ? null : (props.audiences ?? null);
  if (props.loginInUse === true) {
    return (
      <Card title={texts.title} headingRef={props.headingRef} storage={props.storage}>
        <p className="founding__intro">{texts.intro}</p>
        <StorageChips {...props} />
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />} role="alert">
          {texts.loginInUse}
        </Notice>
        <div className="founding__wide">
          <Button
            variant={ButtonVariant.Primary}
            size={ButtonSize.Large}
            onClick={props.onUnderstood}
          >
            {texts.understood}
          </Button>
        </div>
      </Card>
    );
  }
  return (
    <Card
      title={texts.title}
      headingRef={props.headingRef}
      failure={props.failure}
      storage={props.storage}
    >
      <p className="founding__intro">{texts.intro}</p>
      <StorageChips {...props} />
      {network ? (
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
          <span className="founding__notice-lines">
            {texts.networkDrive.map((line) => (
              <span key={line}>{line}</span>
            ))}
          </span>
        </Notice>
      ) : null}
      {network || audiences !== null ? null : (
        // Frame 936:152695 drops the guide's hint while it asks for the client's audience.
        <p className="founding__quiet">
          {google ? texts.guideHintGoogle : texts.guideHintMicrosoft}
        </p>
      )}
      {audiences === null ? null : (
        <AudienceChoice
          options={audiences}
          chosen={props.audience}
          showMissing={props.audienceMissing === true}
          onChoose={props.onAudienceChange}
        />
      )}
      <div className="founding__wide">
        <Button
          variant={ButtonVariant.Primary}
          size={ButtonSize.Large}
          busy={props.busy}
          onClick={props.onContinue}
        >
          {network ? FOUNDING_TEXTS.next : audiences === null ? texts.createClient : texts.continue}
        </Button>
        {network ? null : (
          // The sign-in waits for a checked client, as the Figma's disabled button shows.
          <Button
            variant={ButtonVariant.Soft}
            size={ButtonSize.Large}
            disabled={!props.clientReady}
            onClick={props.onSignIn}
          >
            {FOUNDING_TEXTS.facts.signIn(STORAGE_COMPANY[props.storage])}
          </Button>
        )}
      </div>
    </Card>
  );
}

function StorageChips(props: StorageCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.start;
  return (
    <>
      <RadioChips
        label={texts.storageLabel}
        options={(['GoogleDrive', 'OneDrive', 'NetworkDrive'] as const).map((value) => ({
          value,
          label: STORAGE_LABELS[value],
        }))}
        value={props.storage}
        onValueChange={props.onStorageChange}
      />
      {props.storage === 'NetworkDrive' ? null : (
        <RadioChips
          label={texts.accountLabel}
          options={[
            { value: 'Personal', label: texts.personal },
            {
              value: 'Organisation',
              label:
                props.storage === 'GoogleDrive'
                  ? texts.organisationGoogle
                  : texts.organisationMicrosoft,
            },
          ]}
          value={props.accountKind}
          onValueChange={props.onAccountKindChange}
        />
      )}
    </>
  );
}

interface AudienceChoiceProps {
  readonly options: readonly AudienceOption[];
  readonly chosen: ClientAudience | undefined;
  readonly showMissing: boolean;
  readonly onChoose: ((audience: ClientAudience) => void) | undefined;
}

// The two clients of a Workspace account, each with what Google shows and whom it admits, as
// the boxes of frame 936:152695 draw them (UC-46 V4.1, D-772).
function AudienceChoice({
  options,
  chosen,
  showMissing,
  onChoose,
}: AudienceChoiceProps): ReactNode {
  const texts = FOUNDING_TEXTS.start;
  const questionId = useId();
  const missingId = useId();
  return (
    <div className="founding__audiences">
      <p id={questionId} className="founding__question">
        {texts.audienceQuestion}
      </p>
      <RadioGroup.Root
        className="founding__audience-list"
        aria-labelledby={questionId}
        aria-describedby={showMissing ? missingId : undefined}
        value={chosen ?? ''}
        onValueChange={(value) => {
          const picked = options.find((option) => option.audience === value);
          if (picked !== undefined) {
            onChoose?.(picked.audience);
          }
        }}
      >
        {options.map((option) => (
          <RadioGroup.Item
            key={option.audience}
            value={option.audience}
            className="founding__audience"
          >
            <span className="founding__audience-name">{texts.audienceNames[option.audience]}</span>
            <span className="founding__audience-detail">{audienceDetail(option, options)}</span>
          </RadioGroup.Item>
        ))}
      </RadioGroup.Root>
      {showMissing ? (
        <p id={missingId} className="founding__error" role="alert">
          {texts.audienceMissing}
        </p>
      ) : null}
    </div>
  );
}

/** What the guide's card shows and reports. */
export interface GuideCardProps {
  readonly storage: StorageKind;
  readonly steps: readonly ClientGuideStep[];
  readonly publishConfirmed: boolean;
  readonly clientId: string;
  readonly secret: string;
  readonly secretExpiry: string;
  /** Whether the founder pressed the check with no client identifier. */
  readonly clientIdMissing: boolean;
  /** Whether the founder pressed the check without confirming that she published the client. */
  readonly publishMissing: boolean;
  readonly busy: boolean;
  readonly failure?: FoundingFailure | undefined;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onPublishConfirmedChange: (confirmed: boolean) => void;
  readonly onClientIdChange: (value: string) => void;
  readonly onSecretChange: (value: string) => void;
  readonly onSecretExpiryChange: (value: string) => void;
  readonly onBack: () => void;
  readonly onCheck: () => void;
}

/**
 * Draws the guide that creates the organisation's client, page by page of the console (D-772).
 *
 * The Figma has no frame of the guide itself, so the card keeps the design system's parts: a
 * numbered list, links that open the console in the browser, and the fields of the client.
 *
 * @param props - The steps, the pasted client, what is missing and the acts.
 * @returns The card.
 */
export function GuideCard(props: GuideCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.guide;
  const confirmId = useId();
  const microsoft = props.storage === 'OneDrive';
  const needsConfirmation = props.steps.some((step) => step.instruction === PUBLISH_STEP);
  const clientIdCheck: FieldCheck | undefined = props.clientIdMissing
    ? { kind: 'error', message: texts.clientIdMissing }
    : undefined;
  return (
    <Card
      title={texts.title}
      headingRef={props.headingRef}
      failure={props.failure}
      storage={props.storage}
      actions={
        <>
          <BackButton onBack={props.onBack} />
          <Button variant={ButtonVariant.Primary} busy={props.busy} onClick={props.onCheck}>
            {texts.check}
          </Button>
        </>
      }
    >
      <p className="founding__intro">{texts.intro}</p>
      <ol className="founding__guide" aria-label={texts.stepsLabel}>
        {props.steps.map((step, index) => (
          <li key={`${step.instruction}-${String(index)}`} className="founding__guide-step">
            <span className="founding__guide-text">
              {GUIDE_INSTRUCTIONS[step.instruction] ?? texts.unknownStep}
            </span>
            {/* The main process opens a console page in the system's browser and never inside
                PACHA's window, so no foreign page runs with the bridge (D-772). */}
            <a
              className="founding__link"
              href={step.page}
              target="_blank"
              rel="noreferrer"
              aria-label={texts.openPageOfStep(index + 1)}
            >
              {texts.openPage}
            </a>
          </li>
        ))}
      </ol>
      {needsConfirmation ? (
        <div className="founding__confirm">
          <input
            id={confirmId}
            type="checkbox"
            checked={props.publishConfirmed}
            aria-invalid={props.publishMissing ? true : undefined}
            aria-describedby={
              props.publishMissing ? `${confirmId}-missing ${confirmId}-hint` : `${confirmId}-hint`
            }
            onChange={(event) => {
              props.onPublishConfirmedChange(event.target.checked);
            }}
          />
          <label htmlFor={confirmId}>{texts.confirmPublished}</label>
          {props.publishMissing ? (
            <p id={`${confirmId}-missing`} className="founding__error">
              {texts.confirmPublishedMissing}
            </p>
          ) : null}
          <p id={`${confirmId}-hint`} className="founding__quiet">
            {texts.confirmPublishedHint}
          </p>
        </div>
      ) : null}
      <TextField
        label={texts.clientId}
        placeholder={texts.clientIdPlaceholder}
        value={props.clientId}
        check={clientIdCheck}
        autoComplete="off"
        spellCheck={false}
        onChange={(event) => {
          props.onClientIdChange(event.target.value);
        }}
      />
      {microsoft ? (
        <>
          <TextField
            label={texts.secret}
            type="password"
            value={props.secret}
            autoComplete="off"
            onChange={(event) => {
              props.onSecretChange(event.target.value);
            }}
          />
          <TextField
            label={texts.secretExpiry}
            type="date"
            value={props.secretExpiry}
            onChange={(event) => {
              props.onSecretExpiryChange(event.target.value);
            }}
          />
        </>
      ) : null}
    </Card>
  );
}

/** What the card of a client that failed its check shows and reports. */
export interface ClientProblemsCardProps {
  readonly storage: StorageKind;
  /** What the check found wrong or missing, in the core's order. */
  readonly problems: readonly ClientProblem[];
  /** The console page that fixes the first problem, if the check named one. */
  readonly pageToOpen: string | null;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  /** Returns to the guide, which keeps the pasted client for the next check (E11.2). */
  readonly onBack: () => void;
}

/**
 * Draws what PACHA's check found wrong in the client and opens its console page (UC-46 E11).
 *
 * @param props - The problems, the page that fixes them and the way back to the guide.
 * @returns The card.
 */
export function ClientProblemsCard(props: ClientProblemsCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.clientProblems;
  return (
    <Card
      title={FOUNDING_TEXTS.guide.title}
      headingRef={props.headingRef}
      actions={
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="arrow-left" />}
          onClick={props.onBack}
        >
          {texts.backToGuide}
        </Button>
      }
    >
      <p className="founding__intro">{texts.checked}</p>
      <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />} role="alert">
        <span className="founding__notice-lines">
          {props.problems.map((problem) => (
            <span key={problem}>{CLIENT_PROBLEMS[problem]}</span>
          ))}
        </span>
      </Notice>
      <div className="founding__wide">
        {props.pageToOpen === null ? null : (
          // The main process opens a console page in the system's browser, never in the window,
          // so no foreign page runs with the bridge (D-772).
          <a
            className="button button--primary button--large founding__page-button"
            href={props.pageToOpen}
            target="_blank"
            rel="noreferrer"
          >
            <span className="button__label">{texts.openPage}</span>
          </a>
        )}
        <p className="founding__quiet">{texts.nothingSaved}</p>
        {/* The sign-in waits for a client that passes, as the frame's disabled button shows. */}
        <Button variant={ButtonVariant.Soft} size={ButtonSize.Large} disabled>
          {FOUNDING_TEXTS.facts.signIn(STORAGE_COMPANY[props.storage])}
        </Button>
      </div>
    </Card>
  );
}

/** What the card of a declined access shows and reports. */
export interface AccessDeclinedCardProps {
  readonly storage: StorageKind;
  /** What the access reaches, or null when the storage did not say (E9.1). */
  readonly reach: AccessReach | null;
  readonly busy: boolean;
  readonly failure?: FoundingFailure | undefined;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  /** Signs in again through the client she pasted (E9.2). */
  readonly onSignInAgain: () => void;
}

/**
 * Draws «PACHA necesita acceso a tu Drive»: why PACHA needs the access, what it reaches and that
 * nothing was recorded (UC-46 E9).
 *
 * @param props - The storage, what the access reaches and the way back to the sign-in.
 * @returns The card.
 */
export function AccessDeclinedCard(props: AccessDeclinedCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.access;
  const company = STORAGE_COMPANY[props.storage];
  const lead =
    props.reach === null
      ? texts.notGiven(company)
      : props.reach.blocked_by_administrator
        ? texts.blocked
        : texts.declined(company);
  const reach = props.reach === null ? '' : ` ${texts.reach(company, props.reach.wording)}`;
  return (
    <Card
      title={texts.title(STORAGE_SHORT[props.storage])}
      headingRef={props.headingRef}
      failure={props.failure}
      storage={props.storage}
    >
      <p className="founding__intro">{lead}</p>
      <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />} role="alert">
        {`${texts.needed}${reach} ${texts.nothingSaved}`}
      </Notice>
      <div className="founding__wide">
        <Button
          variant={ButtonVariant.Soft}
          size={ButtonSize.Large}
          busy={props.busy}
          onClick={props.onSignInAgain}
        >
          {texts.signInAgain}
        </Button>
      </div>
      <p className="founding__quiet">{texts.keepsClient}</p>
    </Card>
  );
}

/** What the card «Antes de fundar» shows and reports. */
export interface FactsCardProps {
  readonly title: string;
  /** The sentence that names her kind of account, such as «… fundar con una cuenta de Microsoft:». */
  readonly intro: string;
  readonly storage: StorageKind;
  readonly lines: readonly string[];
  readonly busy: boolean;
  readonly failure?: FoundingFailure | undefined;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onBack: () => void;
  readonly onSignIn: () => void;
}

/**
 * Draws «Antes de fundar»: what the founder's kind of account means (D-781).
 *
 * @param props - The title, the facts and the acts.
 * @returns The card.
 */
export function FactsCard(props: FactsCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.facts;
  return (
    <Card
      title={props.title}
      headingRef={props.headingRef}
      failure={props.failure}
      storage={props.storage}
      actions={
        <>
          <BackButton onBack={props.onBack} />
          <Button
            variant={ButtonVariant.Primary}
            busy={props.busy}
            icon={<Glyph name="arrow-right" />}
            onClick={props.onSignIn}
          >
            {texts.signIn(STORAGE_COMPANY[props.storage])}
          </Button>
        </>
      }
    >
      <p className="founding__intro">{props.intro}</p>
      <ul className="founding__facts">
        {props.lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      {props.storage === 'GoogleDrive' ? (
        <p className="founding__quiet">{texts.microsoftNote}</p>
      ) : null}
    </Card>
  );
}

/** What the network drive's card shows and reports. */
export interface NetworkLoginCardProps {
  readonly userName: string;
  readonly password: string;
  /** Whether the founder pressed «Seguir» with a field empty. */
  readonly showMissing: boolean;
  readonly busy: boolean;
  readonly failure?: FoundingFailure | undefined;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onUserNameChange: (value: string) => void;
  readonly onPasswordChange: (value: string) => void;
  readonly onBack: () => void;
  readonly onContinue: () => void;
}

/**
 * Draws «Tu unidad de red»: the user name and the password that PACHA keeps (E2, TC-9).
 *
 * @param props - The login, the state and the acts.
 * @returns The card.
 */
export function NetworkLoginCard(props: NetworkLoginCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.network;
  const hintId = useId();
  // A user name of spaces names nobody, while a password may hold spaces, so only an empty
  // password counts as missing, as the flow decides (UC-46 E2).
  const missing = (empty: boolean): FieldCheck | undefined =>
    props.showMissing && empty ? { kind: 'error', message: texts.missing } : undefined;
  return (
    <Card
      title={texts.title}
      headingRef={props.headingRef}
      failure={props.failure}
      storage="NetworkDrive"
      actions={
        <>
          <BackButton onBack={props.onBack} />
          <Button variant={ButtonVariant.Primary} busy={props.busy} onClick={props.onContinue}>
            {FOUNDING_TEXTS.next}
          </Button>
        </>
      }
    >
      <TextField
        label={texts.user}
        value={props.userName}
        autoComplete="username"
        check={missing(props.userName.trim() === '')}
        onChange={(event) => {
          props.onUserNameChange(event.target.value);
        }}
      />
      <div className="founding__field">
        <TextField
          label={texts.password}
          type="password"
          value={props.password}
          autoComplete="current-password"
          check={missing(props.password === '')}
          aria-describedby={hintId}
          onChange={(event) => {
            props.onPasswordChange(event.target.value);
          }}
        />
        <p id={hintId} className="founding__hint">
          {texts.passwordHint}
        </p>
      </div>
    </Card>
  );
}

/** What the card of the place shows and reports. */
export interface PlaceCardProps {
  readonly storage: StorageKind;
  /** The account the founder signed in with; null on a network drive. */
  readonly account: string | null;
  readonly places: readonly StoragePlace[];
  readonly chosen: string | undefined;
  /** The warnings of the chosen kind of place, worded. */
  readonly advice: readonly string[];
  /** Whether the founder pressed «Usar este lugar» with no place chosen. */
  readonly showNonePicked: boolean;
  readonly failure?: FoundingFailure | undefined;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onChoose: (place: string) => void;
  readonly onBack: () => void;
  readonly onUse: () => void;
}

/**
 * Draws «Elige dónde va la carpeta de la organización» with the advice of the chosen kind of
 * place (D-779, D-955).
 *
 * @param props - The places, the choice, its advice and the acts.
 * @returns The card.
 */
export function PlaceCard(props: PlaceCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.place;
  const listId = useId();
  const own = props.places.filter((place) => place.kind === 'OwnDrive');
  const shared = props.places.filter((place) => place.kind === 'SharedDrive');
  const network = props.places.filter((place) => place.kind === 'NetworkDriveFolder');
  return (
    <Card
      title={texts.title}
      lead={<SignedIn storage={props.storage} account={props.account} />}
      headingRef={props.headingRef}
      failure={props.failure}
      storage={props.storage}
      actions={
        <>
          <BackButton onBack={props.onBack} />
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrow-right" />}
            onClick={props.onUse}
          >
            {texts.usePlace}
          </Button>
        </>
      }
    >
      <p className="founding__intro">{texts.intro}</p>
      {props.places.length === 0 ? (
        <p className="founding__quiet">{texts.noPlaces}</p>
      ) : (
        <RadioGroup.Root
          className="founding__places"
          aria-label={texts.placesLabel}
          aria-describedby={props.showNonePicked ? `${listId}-none` : undefined}
          value={props.chosen ?? ''}
          onValueChange={props.onChoose}
        >
          {own.map((place) => (
            <PlaceRow
              key={place.place}
              place={place}
              name={texts.ownDrive}
              detail={props.account}
            />
          ))}
          {shared.length === 0 ? null : (
            // Frame 179:15228 draws the shared drives' heading as a row like «Mi unidad». The row
            // is no choice, so a screen reader skips it and reads each drive's own kind instead.
            <p className="founding__place founding__places-group" aria-hidden="true">
              <FolderGlyph />
              <span className="founding__place-name">{texts.sharedDrives}</span>
            </p>
          )}
          {shared.map((place) => (
            <PlaceRow
              key={place.place}
              place={place}
              name={place.name}
              detail={texts.sharedDriveKind}
              nested
            />
          ))}
          {network.map((place) => (
            <PlaceRow
              key={place.place}
              place={place}
              name={place.name}
              detail={texts.networkFolderKind}
            />
          ))}
        </RadioGroup.Root>
      )}
      {props.showNonePicked ? (
        <p id={`${listId}-none`} className="founding__error" role="alert">
          {texts.nonePicked}
        </p>
      ) : null}
      {props.advice.length === 0 ? null : (
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />} role="status">
          {props.advice.join(' ')}
        </Notice>
      )}
    </Card>
  );
}

interface PlaceRowProps {
  readonly place: StoragePlace;
  readonly name: string;
  readonly detail: string | null;
  readonly nested?: boolean;
}

// Frame 179:15228 opens each place with a folder; the place's name carries the meaning.
function FolderGlyph(): ReactNode {
  return (
    <span className="founding__place-icon" aria-hidden="true">
      <Glyph name="folder-open" />
    </span>
  );
}

function PlaceRow({ place, name, detail, nested = false }: PlaceRowProps): ReactNode {
  return (
    <RadioGroup.Item
      value={place.place}
      className={nested ? 'founding__place founding__place--nested' : 'founding__place'}
    >
      <FolderGlyph />
      <span className="founding__place-name">{name}</span>
      {detail === null ? null : <span className="founding__place-detail">{detail}</span>}
    </RadioGroup.Item>
  );
}

/** What the founding form shows and reports. */
export interface DetailsCardProps {
  /** The folder that the founding will create, such as «Fauna / PACHA · Fundación Páramo Vivo». */
  readonly folder: string;
  readonly draft: DetailsDraft;
  /** The required fields found missing at the last attempt (E10). */
  readonly missing: readonly RequiredDetail[];
  readonly busy: boolean;
  readonly failure?: FoundingFailure | undefined;
  readonly storage: StorageKind;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onChange: (draft: DetailsDraft) => void;
  readonly onBack: () => void;
  readonly onFound: () => void;
}

/**
 * Draws «Funda tu organización»: the folder, the organisation's name and the founder's names
 * (UC-46 main.3, D-777, D-811).
 *
 * @param props - The folder, the draft, what is missing and the acts.
 * @returns The card.
 */
export function DetailsCard(props: DetailsCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.details;
  const isMissing = (field: RequiredDetail): boolean => props.missing.includes(field);
  const error = (field: RequiredDetail, message: string): FieldCheck | undefined =>
    isMissing(field) ? { kind: 'error', message } : undefined;
  const set = (field: keyof DetailsDraft, value: string): void => {
    props.onChange({ ...props.draft, [field]: value });
  };
  return (
    <Card
      title={texts.title}
      headingRef={props.headingRef}
      failure={props.failure}
      storage={props.storage}
      actions={
        <>
          <BackButton onBack={props.onBack} />
          <Button
            variant={ButtonVariant.Primary}
            size={ButtonSize.Large}
            icon={<Glyph name="check-circle" />}
            busy={props.busy}
            onClick={props.onFound}
          >
            {texts.found}
          </Button>
        </>
      }
    >
      {props.missing.length === 0 ? null : (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="info" />} role="alert">
          {missingSummary(props.missing)}
        </Banner>
      )}
      <FolderLine label={texts.folder} folder={props.folder} />
      <TextField
        label={texts.organisationName}
        value={props.draft.organisationName}
        check={error(RequiredDetail.OrganisationName, texts.missing)}
        autoComplete="organization"
        onChange={(event) => {
          set('organisationName', event.target.value);
        }}
      />
      <HintedField hint={isMissing(RequiredDetail.FullName) ? undefined : texts.fullNameHint}>
        {(hintId) => (
          <TextField
            label={texts.fullName}
            value={props.draft.fullName}
            check={error(RequiredDetail.FullName, texts.fullNameMissing)}
            autoComplete="name"
            aria-describedby={hintId}
            onChange={(event) => {
              set('fullName', event.target.value);
            }}
          />
        )}
      </HintedField>
      <HintedField hint={isMissing(RequiredDetail.DisplayName) ? undefined : texts.displayNameHint}>
        {(hintId) => (
          <TextField
            label={texts.displayName}
            value={props.draft.displayName}
            check={error(RequiredDetail.DisplayName, texts.missing)}
            autoComplete="nickname"
            aria-describedby={hintId}
            onChange={(event) => {
              set('displayName', event.target.value);
            }}
          />
        )}
      </HintedField>
      {/* E10 and P3 of found_organisation require only the three names; the contact may stay
          empty, so the field carries the design system's mark «opcional». */}
      <TextField
        label={texts.contact}
        type="email"
        optional
        value={props.draft.contact}
        autoComplete="email"
        onChange={(event) => {
          set('contact', event.target.value);
        }}
      />
    </Card>
  );
}

function HintedField({
  hint,
  children,
}: {
  readonly hint: string | undefined;
  readonly children: (hintId: string | undefined) => ReactNode;
}): ReactNode {
  const hintId = useId();
  return (
    <div className="founding__field">
      {children(hint === undefined ? undefined : hintId)}
      {hint === undefined ? null : (
        <p id={hintId} className="founding__hint">
          {hint}
        </p>
      )}
    </div>
  );
}

function FolderLine({
  label,
  folder,
}: {
  readonly label: string;
  readonly folder: string;
}): ReactNode {
  const labelId = useId();
  return (
    <div className="founding__folder-field">
      <p id={labelId} className="founding__folder-label">
        {label}
      </p>
      <p className="founding__folder" aria-labelledby={labelId}>
        <span className="founding__folder-icon" aria-hidden="true">
          <Glyph name="folder-open" />
        </span>
        <span className="founding__folder-path">{folder}</span>
        <span className="founding__folder-tick" aria-hidden="true">
          <Glyph name="check-circle" />
        </span>
      </p>
    </div>
  );
}

/** What the card of a place that already holds the organisation shows and reports. */
export interface FolderTakenCardProps {
  /** The organisation that the folder's valid founding record names (V1). */
  readonly existing: ExistingOrganisation;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onOtherName: () => void;
}

/**
 * Draws the end of the founding when the place already holds the organisation (V1).
 *
 * @param props - The organisation found, checked against its record, and the way back.
 * @returns The card.
 */
export function FolderTakenCard({
  existing,
  headingRef,
  onOtherName,
}: FolderTakenCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.folderTaken;
  return (
    <Card
      title={texts.existsTitle}
      headingRef={headingRef}
      actions={
        <Button variant={ButtonVariant.Primary} onClick={onOtherName}>
          {texts.otherName}
        </Button>
      }
    >
      <p className="founding__intro">
        {texts.exists(existing.organisation_name, existing.founder)}
      </p>
      <p className="founding__quiet">{texts.existsNext}</p>
    </Card>
  );
}

/** What the card of a folder without a valid founding record shows and reports. */
export interface FolderInvalidCardProps {
  readonly storage: StorageKind;
  /** The account the founder signed in with; null on a network drive. */
  readonly account: string | null;
  readonly places: readonly StoragePlace[];
  /** The place she picked, which holds the folder. */
  readonly chosen: string;
  /** The folder's name, such as «PACHA · Fundación Páramo Vivo». */
  readonly folderName: string;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onOtherPlace: () => void;
  readonly onOtherName: () => void;
}

/**
 * Draws the place she picked with the folder that holds no valid founding record (UC-46 E12).
 *
 * Frame 938:152865 shows the places again, with the folder under the place she picked. The rows
 * offer no choice here: «Elegir otro lugar» opens the choice again.
 *
 * @param props - The places, the folder and the two ways on.
 * @returns The card.
 */
export function FolderInvalidCard(props: FolderInvalidCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.folderInvalid;
  const place = FOUNDING_TEXTS.place;
  // The rows follow the place card's order, and the folder's row sits under the place she
  // picked, one step further in.
  const rowsOf = (kind: StoragePlace['kind']): readonly ReactNode[] =>
    props.places
      .filter((candidate) => candidate.kind === kind)
      .flatMap((candidate) => {
        const nested = kind === 'SharedDrive';
        const row = (
          <li key={candidate.place} className={nested ? `${PLACE} ${PLACE}--nested` : PLACE}>
            <FolderGlyph />
            <span className="founding__place-name">{placeName(candidate)}</span>
            <PlaceDetail detail={placeDetail(candidate, props.account)} />
          </li>
        );
        return candidate.place === props.chosen
          ? [
              row,
              <li
                key={`${candidate.place}-folder`}
                className={`${PLACE} ${PLACE}--marked ${PLACE}--${nested ? 'deeper' : 'nested'}`}
              >
                <FolderGlyph />
                <span className="founding__place-name">{props.folderName}</span>
                <PlaceDetail detail={texts.noRecord} />
              </li>,
            ]
          : [row];
      });
  const shared = rowsOf('SharedDrive');
  return (
    <Card
      title={place.title}
      lead={<SignedIn storage={props.storage} account={props.account} />}
      headingRef={props.headingRef}
      actions={
        <>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="arrow-left" />}
            onClick={props.onOtherPlace}
          >
            {texts.otherPlace}
          </Button>
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrow-right" />}
            onClick={props.onOtherName}
          >
            {FOUNDING_TEXTS.folderTaken.otherName}
          </Button>
        </>
      }
    >
      <p className="founding__intro">{place.intro}</p>
      <ul className="founding__places" aria-label={place.placesLabel}>
        {rowsOf('OwnDrive')}
        {shared.length === 0 ? null : (
          <li className={`${PLACE} founding__places-group`}>
            <FolderGlyph />
            <span className="founding__place-name">{place.sharedDrives}</span>
          </li>
        )}
        {shared}
        {rowsOf('NetworkDriveFolder')}
      </ul>
      <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />} role="alert">
        {texts.invalid}
      </Notice>
      <p className="founding__quiet">{texts.next}</p>
    </Card>
  );
}

const PLACE = 'founding__place';

function PlaceDetail({ detail }: { readonly detail: string | null }): ReactNode {
  return detail === null ? null : <span className="founding__place-detail">{detail}</span>;
}

function placeName(place: StoragePlace): string {
  return place.kind === 'OwnDrive' ? FOUNDING_TEXTS.place.ownDrive : place.name;
}

function placeDetail(place: StoragePlace, account: string | null): string | null {
  const texts = FOUNDING_TEXTS.place;
  switch (place.kind) {
    case 'OwnDrive':
      return account;
    case 'SharedDrive':
      return texts.sharedDriveKind;
    case 'NetworkDriveFolder':
      return texts.networkFolderKind;
  }
}

function SignedIn({
  storage,
  account,
}: {
  readonly storage: StorageKind;
  readonly account: string | null;
}): ReactNode {
  return account === null ? null : (
    <p className="founding__signed-in">
      {FOUNDING_TEXTS.place.signedIn(account, STORAGE_LABELS[storage])}
    </p>
  );
}

/** What the card of a founding whose summary waits shows and reports. */
export interface SummaryUnreadCardProps {
  /** How many reads of the summary failed; each new failure announces itself again. */
  readonly failures: number;
  readonly busy: boolean;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  /** Reads the summary again, and nothing else, since the organisation exists. */
  readonly onReadAgain: () => void;
}

/**
 * Draws the founded organisation whose summary the core could not read yet (UC-46 main.4).
 *
 * @param props - The count of failed reads and the act that reads the summary again.
 * @returns The card.
 */
export function SummaryUnreadCard(props: SummaryUnreadCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.summaryUnread;
  return (
    <Card
      title={texts.title}
      headingRef={props.headingRef}
      actions={
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="arrows-clockwise" />}
          busy={props.busy}
          onClick={props.onReadAgain}
        >
          {texts.readAgain}
        </Button>
      }
    >
      <p className="founding__intro">{texts.founded}</p>
      {/* A new element per failure makes a screen reader announce a second failure too, which
          an alert with the same text would not. */}
      <Banner
        key={props.failures}
        tone={BannerTone.Error}
        icon={<Glyph name="warning" />}
        role="alert"
      >
        {texts.failed}
      </Banner>
      <p className="founding__quiet">{texts.keepsCode}</p>
    </Card>
  );
}

/** What the last card shows and reports. */
export interface ReadyCardProps {
  readonly summary: FoundingSummary;
  /** The place's name as the founder picked it, such as «Fauna». */
  readonly placeName: string;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onCopyCode: () => void;
  readonly onGoHome: () => void;
}

/**
 * Draws «Tu organización está lista»: the folder, the join code, the keys and what is left
 * (UC-46 main.4, D-772, D-813, D-954, D-1004).
 *
 * @param props - What the founding wrote and the acts.
 * @returns The card.
 */
export function ReadyCard({
  summary,
  placeName,
  headingRef,
  onCopyCode,
  onGoHome,
}: ReadyCardProps): ReactNode {
  const texts = FOUNDING_TEXTS.ready;
  const joinId = useId();
  const recoveryId = useId();
  const checklistId = useId();
  return (
    <Card
      title={texts.title}
      headingRef={headingRef}
      actions={
        <Button
          variant={ButtonVariant.Primary}
          size={ButtonSize.Large}
          icon={<Glyph name="check-circle" />}
          onClick={onGoHome}
        >
          {texts.goHome}
        </Button>
      }
    >
      <div className="founding__field">
        <FolderLine
          label={FOUNDING_TEXTS.details.folder}
          folder={`${placeName} / ${summary.folder_name}`}
        />
        <p className="founding__hint">{texts.folderNote}</p>
      </div>
      {summary.sharing_lock === 'NotAllowed' ? (
        <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
          {texts.sharingNotAllowed(placeName)}
        </Notice>
      ) : null}
      {summary.disk_lock === 'NotLocked' ? (
        <Notice kind={NoticeKind.Working} icon={<Glyph name="warning" />}>
          {texts.diskNotLocked}
        </Notice>
      ) : null}
      {summary.join_code === null ? null : (
        <div className="founding__code">
          <div className="founding__code-text">
            <p id={joinId} className="founding__subheading">
              {texts.joinCode}
            </p>
            <p className="founding__hint">{texts.joinCodeNote}</p>
            <code className="founding__code-value" aria-labelledby={joinId}>
              {summary.join_code}
            </code>
          </div>
          <Button variant={ButtonVariant.Soft} onClick={onCopyCode}>
            {texts.copyCode}
          </Button>
        </div>
      )}
      <p className="founding__small">{texts.keys}</p>
      {summary.recovery_code === '' ? null : (
        <div className="founding__code-text">
          <p id={recoveryId} className="founding__subheading">
            {texts.recoveryCode}
          </p>
          <code className="founding__code-value" aria-labelledby={recoveryId}>
            {summary.recovery_code}
          </code>
          <p className="founding__hint">{texts.recoveryCodeNote}</p>
        </div>
      )}
      <div className="founding__checklist">
        <h2 id={checklistId} className="founding__subheading">
          {texts.checklistTitle}
        </h2>
        <ul aria-labelledby={checklistId}>
          {summary.checklist.map((item) => (
            <li
              key={item.step}
              className={item.marked ? 'founding__item founding__item--marked' : 'founding__item'}
            >
              <span className="founding__item-mark" aria-hidden="true">
                {item.marked ? <Glyph name="check" /> : null}
              </span>
              <span>{CHECKLIST_STEPS[item.step] ?? item.step}</span>
              <span className="visually-hidden">
                , {item.marked ? texts.marked : texts.pending}
              </span>
            </li>
          ))}
        </ul>
        <p className="founding__hint">{texts.checklistNote}</p>
      </div>
    </Card>
  );
}
