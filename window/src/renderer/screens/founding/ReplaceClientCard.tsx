/**
 * The card that replaces the organisation's client, as frame 936:152574 of the Figma draws it:
 * the founding's layout, a notice, the new secret, the line on its expiry and the block that
 * follows the replacement (UC-46 V3, D-1117).
 *
 * The card only draws what its props hold and reports the coordinator's acts, so the stories
 * show each state alone and `ReplaceClient.tsx` keeps the flow.
 */

import { type ReactNode, type Ref, useId } from 'react';

import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { BackButton, Card, type FoundingFailure } from './CardFrame.tsx';
import {
  AudienceChoice,
  ClientFields,
  ClientGuideSteps,
  ClientProblemsContent,
  JoinCodeBlock,
  PublishConfirmation,
  StorageChoice,
} from './ClientParts.tsx';
import type {
  AccountKind,
  AudienceOption,
  ClientAudience,
  ClientGuideStep,
  ClientProblem,
  StorageKind,
} from './founding.ts';
import { consoleName, dayLabel, expiryLine, ReplaceFact } from './replace-client.ts';
import { FOUNDING_TEXTS, REPLACE_TEXTS } from './texts.ts';

// A network drive has no client to replace (UC-46 E2), so the card offers the two storages that do.
const REPLACE_STORAGES: readonly StorageKind[] = ['GoogleDrive', 'OneDrive'];

/** What follows the command: PACHA signed the client record, and the code is read or not. */
export interface SignedClient {
  /** The new join code, or undefined while PACHA could not read it. */
  readonly code: string | undefined;
}

/** What the card shows and reports. */
export interface ReplaceClientCardProps {
  /** The UTC day the current secret expires, as `2028-12-01`, when PACHA reminds her. */
  readonly renewalDay: string | undefined;
  readonly storage: StorageKind | undefined;
  readonly accountKind: AccountKind | undefined;
  /** The clients a Workspace account may create; null when the guide asks nothing (V4). */
  readonly audiences: readonly AudienceOption[] | null;
  readonly audience: ClientAudience | undefined;
  /** The pages of the guide for her choice, or undefined while she has not made it. */
  readonly steps: readonly ClientGuideStep[] | undefined;
  readonly publishConfirmed: boolean;
  readonly clientId: string;
  readonly secret: string;
  readonly secretExpiry: string;
  /** Today's day on her computer's calendar, which the line on the new expiry counts from. */
  readonly today: string;
  /** The facts she owes, marked once she asked to replace without them. */
  readonly missing: readonly ReplaceFact[];
  /** What the check found wrong in the client; empty when it found nothing or did not run. */
  readonly problems: readonly ClientProblem[];
  readonly pageToOpen: string | null;
  /** Set once PACHA signed the client record. */
  readonly signed: SignedClient | undefined;
  readonly busy: boolean;
  readonly failure?: FoundingFailure | undefined;
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  /** The block after the replacement takes the focus when it appears. */
  readonly signedRef?: Ref<HTMLDivElement> | undefined;
  readonly onStorageChange: (storage: StorageKind) => void;
  readonly onAccountKindChange: (accountKind: AccountKind) => void;
  readonly onAudienceChange: (audience: ClientAudience) => void;
  readonly onPublishConfirmedChange: (confirmed: boolean) => void;
  readonly onClientIdChange: (value: string) => void;
  readonly onSecretChange: (value: string) => void;
  readonly onSecretExpiryChange: (value: string) => void;
  readonly onBack: () => void;
  readonly onReplace: () => void;
  readonly onCopyCode: () => void;
  readonly onReadCodeAgain: () => void;
}

/**
 * Draws «Reemplazar el cliente de la organización».
 *
 * The form takes the founding's parts, and it stays on the card after the replacement, locked,
 * so the coordinator sees what PACHA signed. The notice opens with the day the current secret
 * expires only when PACHA reminded her (UC-51 main.2).
 *
 * @param props - The choices, what she pasted, the states of the act and the acts.
 * @returns The card.
 */
export function ReplaceClientCard(props: ReplaceClientCardProps): ReactNode {
  const signed = props.signed !== undefined;
  const marked = (fact: ReplaceFact): boolean => props.missing.includes(fact);
  const notice = REPLACE_TEXTS.notice;
  const lead = notice.create(consoleName(props.storage));
  return (
    <Card
      title={REPLACE_TEXTS.title}
      headingRef={props.headingRef}
      failure={props.failure}
      storage={props.storage}
      actions={
        <>
          <BackButton onBack={props.onBack} />
          {signed ? null : (
            // The coordinator's amber action of the screen, as the frame draws it. The command
            // leaves only after the check, and a signed record is never signed twice.
            <Button
              variant={ButtonVariant.Primary}
              size={ButtonSize.Large}
              busy={props.busy}
              icon={<Glyph name="check-circle" />}
              onClick={props.onReplace}
            >
              {REPLACE_TEXTS.replace}
            </Button>
          )}
        </>
      }
    >
      <Notice kind={NoticeKind.Warning} icon={<Glyph name="info" />}>
        {props.renewalDay === undefined
          ? lead
          : `${notice.expires(dayLabel(props.renewalDay))} ${lead}`}
      </Notice>
      {/* A disabled fieldset locks every control inside it while the act runs and after PACHA
          signed, so the form cannot change under the check or the signed record. */}
      <fieldset className="replace__form" disabled={props.busy || signed}>
        <StorageChoice
          storage={props.storage}
          accountKind={props.accountKind}
          storages={REPLACE_STORAGES}
          storageMissing={marked(ReplaceFact.Storage) ? REPLACE_TEXTS.storageMissing : undefined}
          accountMissing={
            marked(ReplaceFact.AccountKind) ? REPLACE_TEXTS.accountMissing : undefined
          }
          onStorageChange={props.onStorageChange}
          onAccountKindChange={props.onAccountKindChange}
        />
        {props.audiences === null || props.audiences.length === 0 ? null : (
          <AudienceChoice
            options={props.audiences}
            chosen={props.audience}
            showMissing={marked(ReplaceFact.Audience)}
            onChoose={props.onAudienceChange}
          />
        )}
        {props.steps === undefined ? null : (
          <>
            <p className="founding__intro">{FOUNDING_TEXTS.guide.intro}</p>
            <ClientGuideSteps steps={props.steps} />
            <PublishConfirmation
              steps={props.steps}
              confirmed={props.publishConfirmed}
              showMissing={marked(ReplaceFact.Publishing)}
              onChange={props.onPublishConfirmedChange}
            />
          </>
        )}
        <ClientFields
          clientId={props.clientId}
          clientIdMissing={marked(ReplaceFact.ClientId)}
          storage={props.storage}
          secret={props.secret}
          secretMissing={marked(ReplaceFact.ClientSecret)}
          secretExpiry={props.secretExpiry}
          secretLabel={REPLACE_TEXTS.secret}
          secretExpiryLabel={REPLACE_TEXTS.secretExpiry}
          expiryNote={
            props.secretExpiry === '' ? null : (
              <p className="founding__hint">{expiryLine(props.secretExpiry, props.today)}</p>
            )
          }
          onClientIdChange={props.onClientIdChange}
          onSecretChange={props.onSecretChange}
          onSecretExpiryChange={props.onSecretExpiryChange}
        />
      </fieldset>
      {props.problems.length === 0 ? null : (
        <ClientProblemsContent problems={props.problems} pageToOpen={props.pageToOpen} />
      )}
      {props.signed === undefined ? null : (
        <SignedBlock
          signed={props.signed}
          storage={props.storage}
          busy={props.busy}
          blockRef={props.signedRef}
          onCopyCode={props.onCopyCode}
          onReadCodeAgain={props.onReadCodeAgain}
        />
      )}
    </Card>
  );
}

interface SignedBlockProps {
  readonly signed: SignedClient;
  /** The storage of the signed client, which words what a kept identifier asks of people. */
  readonly storage: StorageKind | undefined;
  readonly busy: boolean;
  readonly blockRef: Ref<HTMLDivElement> | undefined;
  readonly onCopyCode: () => void;
  readonly onReadCodeAgain: () => void;
}

// The block of frame 936:152574 that follows the replacement. A record that is signed stays
// signed whether or not the code could be read, so no text here says that nothing was recorded.
function SignedBlock({
  signed,
  storage,
  busy,
  blockRef,
  onCopyCode,
  onReadCodeAgain,
}: SignedBlockProps): ReactNode {
  const texts = REPLACE_TEXTS.signed;
  const leadId = useId();
  const code = signed.code;
  return (
    <div
      ref={blockRef}
      className="replace__block"
      role="group"
      aria-labelledby={leadId}
      tabIndex={-1}
    >
      {code === undefined ? (
        <>
          <p id={leadId} className="replace__lead">
            {`${texts.lead} ${texts.codeNotRead}`}
          </p>
          <div className="founding__wide">
            <Button
              variant={ButtonVariant.Soft}
              size={ButtonSize.Large}
              busy={busy}
              onClick={onReadCodeAgain}
            >
              {texts.readAgain}
            </Button>
          </div>
          <p className="founding__hint">{texts.alreadySigned}</p>
        </>
      ) : (
        <>
          <JoinCodeBlock labelId={leadId} code={code} onCopy={onCopyCode}>
            <p id={leadId} className="replace__lead">
              {`${texts.lead} ${texts.codeIs}`}
            </p>
          </JoinCodeBlock>
          <p className="founding__hint">
            {texts.afterwards(
              storage === 'GoogleDrive' ? texts.keptGoogleClient : texts.keptClient,
            )}
          </p>
        </>
      )}
    </div>
  );
}

/** What the card shows while the window holds no person. */
export interface NoPersonCardProps {
  readonly headingRef?: Ref<HTMLHeadingElement> | undefined;
  readonly onBack: () => void;
}

/**
 * Draws the card when PACHA does not know who uses this computer: it says so and acts on
 * nothing, as the import screen does.
 *
 * @param props - The way back.
 * @returns The card.
 */
export function NoPersonCard(props: NoPersonCardProps): ReactNode {
  return (
    <Card
      title={REPLACE_TEXTS.title}
      headingRef={props.headingRef}
      actions={<BackButton onBack={props.onBack} />}
    >
      <EmptyState icon={<Glyph name="hand" />} title={REPLACE_TEXTS.noPersonTitle} headingLevel={2}>
        {REPLACE_TEXTS.noPerson}
      </EmptyState>
    </Card>
  );
}
