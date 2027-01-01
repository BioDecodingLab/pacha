/**
 * The parts of the client's guide that two screens share: the founding's cards and the card that
 * replaces the organisation's client (UC-46 main.1, V3, V4, E11).
 *
 * Each part draws only what its props hold. A screen that needs the same chips, guide pages,
 * confirmation or client fields takes them from here, so no screen keeps a copy (D-1117).
 */

import { RadioGroup } from 'radix-ui';
import { type ReactNode, useId } from 'react';

import type { BriefNotices } from '../../components/BriefNotices.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Notice, NoticeKind } from '../../components/Notice.tsx';
import { type FieldCheck, TextField } from '../../components/TextField.tsx';
import {
  type AccountKind,
  audienceDetail,
  type AudienceOption,
  type ClientAudience,
  type ClientGuideStep,
  type ClientProblem,
  requiresSecret,
  type StorageKind,
} from './founding.ts';
import { RadioChips } from './RadioChips.tsx';
import {
  CLIENT_PROBLEMS,
  FOUNDING_TEXTS,
  GUIDE_INSTRUCTIONS,
  PUBLISH_STEP,
  STORAGE_LABELS,
} from './texts.ts';

/** What the chips of the storage and of the kind of account show and report. */
export interface StorageChoiceProps {
  /** The chosen storage; undefined while none is chosen, as the replacing card opens. */
  readonly storage: StorageKind | undefined;
  /** The chosen kind of account; undefined while none is chosen. */
  readonly accountKind: AccountKind | undefined;
  /** The storages offered, in order: a network drive has no client to create or replace (E2). */
  readonly storages: readonly StorageKind[];
  /** The text that marks the storage as missing, once she asked to go on without it. */
  readonly storageMissing?: string | undefined;
  /** The text that marks the kind of account as missing. */
  readonly accountMissing?: string | undefined;
  readonly onStorageChange: (storage: StorageKind) => void;
  readonly onAccountKindChange: (accountKind: AccountKind) => void;
}

/**
 * Draws the chips of the storage and, for a storage that has accounts, of the kind of account.
 *
 * @param props - The choices, what is missing and the acts.
 * @returns The two rows of chips.
 */
export function StorageChoice(props: StorageChoiceProps): ReactNode {
  const texts = FOUNDING_TEXTS.start;
  const organisation =
    props.storage === 'GoogleDrive'
      ? texts.organisationGoogle
      : props.storage === 'OneDrive'
        ? texts.organisationMicrosoft
        : texts.organisationAny;
  return (
    <>
      <RadioChips
        label={texts.storageLabel}
        options={props.storages.map((value) => ({ value, label: STORAGE_LABELS[value] }))}
        value={props.storage}
        missing={props.storageMissing}
        onValueChange={props.onStorageChange}
      />
      {props.storage === 'NetworkDrive' ? null : (
        <RadioChips
          label={texts.accountLabel}
          options={[
            { value: 'Personal', label: texts.personal },
            { value: 'Organisation', label: organisation },
          ]}
          value={props.accountKind}
          missing={props.accountMissing}
          onValueChange={props.onAccountKindChange}
        />
      )}
    </>
  );
}

/** What the choice between the two clients of a Workspace account shows and reports. */
export interface AudienceChoiceProps {
  readonly options: readonly AudienceOption[];
  readonly chosen: ClientAudience | undefined;
  readonly showMissing: boolean;
  readonly onChoose: ((audience: ClientAudience) => void) | undefined;
}

/**
 * Draws the two clients of a Workspace account, each with what Google shows and whom it admits,
 * as the boxes of frame 936:152695 draw them (UC-46 V4.1, D-772).
 *
 * @param props - The clients, the choice, whether it is missing and the act.
 * @returns The question and its radio group.
 */
export function AudienceChoice({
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
        aria-invalid={showMissing ? true : undefined}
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

/**
 * Draws the pages of the console, in order, each opening in the coordinator's browser.
 *
 * @param props - The steps that the core listed.
 * @returns A numbered list.
 */
export function ClientGuideSteps({
  steps,
}: {
  readonly steps: readonly ClientGuideStep[];
}): ReactNode {
  const texts = FOUNDING_TEXTS.guide;
  return (
    <ol className="founding__guide" aria-label={texts.stepsLabel}>
      {steps.map((step, index) => (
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
  );
}

/** What the confirmation of the publishing shows and reports. */
export interface PublishConfirmationProps {
  readonly steps: readonly ClientGuideStep[];
  readonly confirmed: boolean;
  /** Whether she asked to go on without confirming. */
  readonly showMissing: boolean;
  readonly onChange: (confirmed: boolean) => void;
}

/**
 * Draws the confirmation that a Google client is published, which the client file cannot show
 * (UC-46 main.1, P1 of get_client_check). A guide without the publishing step draws nothing.
 *
 * @param props - The steps, the state of the confirmation and the act.
 * @returns The checkbox with its hint, or nothing.
 */
export function PublishConfirmation(props: PublishConfirmationProps): ReactNode {
  const texts = FOUNDING_TEXTS.guide;
  const confirmId = useId();
  if (!props.steps.some((step) => step.instruction === PUBLISH_STEP)) {
    return null;
  }
  return (
    <div className="founding__confirm">
      <input
        id={confirmId}
        type="checkbox"
        checked={props.confirmed}
        aria-invalid={props.showMissing ? true : undefined}
        aria-describedby={
          props.showMissing ? `${confirmId}-missing ${confirmId}-hint` : `${confirmId}-hint`
        }
        onChange={(event) => {
          props.onChange(event.target.checked);
        }}
      />
      <label htmlFor={confirmId}>{texts.confirmPublished}</label>
      {props.showMissing ? (
        <p id={`${confirmId}-missing`} className="founding__error">
          {texts.confirmPublishedMissing}
        </p>
      ) : null}
      <p id={`${confirmId}-hint`} className="founding__quiet">
        {texts.confirmPublishedHint}
      </p>
    </div>
  );
}

/** What the fields of the pasted client show and report. */
export interface ClientFieldsProps {
  readonly clientId: string;
  /** Whether she asked to go on without the client's identifier. */
  readonly clientIdMissing: boolean;
  /** Her storage, which decides whether the client has a secret and a day of expiry. */
  readonly storage: StorageKind | undefined;
  readonly secret: string;
  /** Whether she asked to go on without a secret that her storage requires. */
  readonly secretMissing: boolean;
  readonly secretExpiry: string;
  /** The label of the secret's field; the replacing card says «Secreto nuevo del cliente». */
  readonly secretLabel: string;
  /** The label of the field of the day the secret expires. */
  readonly secretExpiryLabel: string;
  /** A line under the day's field, such as the months that remain until it. */
  readonly expiryNote?: ReactNode;
  readonly onClientIdChange: (value: string) => void;
  readonly onSecretChange: (value: string) => void;
  readonly onSecretExpiryChange: (value: string) => void;
}

/**
 * Draws the fields that take what the console gives: the client's identifier, the secret of a
 * Google or a Microsoft client and, for a Microsoft client, the day the secret expires.
 *
 * @param props - The storage, the values, what is missing, the labels and the acts.
 * @returns The fields.
 */
export function ClientFields(props: ClientFieldsProps): ReactNode {
  const texts = FOUNDING_TEXTS.guide;
  const clientIdCheck: FieldCheck | undefined = props.clientIdMissing
    ? { kind: 'error', message: texts.clientIdMissing }
    : undefined;
  const secretCheck: FieldCheck | undefined = props.secretMissing
    ? { kind: 'error', message: texts.secretMissing }
    : undefined;
  const secretHintId = useId();
  // Before she picks a storage there is no client to fill, and a network drive has none.
  const withSecret = props.storage === 'GoogleDrive' || props.storage === 'OneDrive';
  // The hint serves the storage that requires the secret, since its console shows it once.
  const hinted = props.storage !== undefined && requiresSecret(props.storage);
  return (
    <>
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
      {withSecret ? (
        <div className="founding__hinted">
          <TextField
            label={props.secretLabel}
            type="password"
            value={props.secret}
            check={secretCheck}
            aria-describedby={hinted ? secretHintId : undefined}
            autoComplete="off"
            onChange={(event) => {
              props.onSecretChange(event.target.value);
            }}
          />
          {hinted ? (
            <p id={secretHintId} className="founding__hint">
              {texts.secretHint}
            </p>
          ) : null}
        </div>
      ) : null}
      {props.storage === 'OneDrive' ? (
        <>
          <TextField
            label={props.secretExpiryLabel}
            type="date"
            value={props.secretExpiry}
            onChange={(event) => {
              props.onSecretExpiryChange(event.target.value);
            }}
          />
          {props.expiryNote}
        </>
      ) : null}
    </>
  );
}

/** What the problems of a client that failed its check or its sign-in show. */
export interface ClientProblemsContentProps {
  /** What the check or the sign-in found wrong or missing, in the core's order. */
  readonly problems: readonly ClientProblem[];
  /** The console page that fixes the first problem, if there is one. */
  readonly pageToOpen: string | null;
  /** What follows the link and the line, such as the founding's disabled sign-in. */
  readonly children?: ReactNode;
}

/**
 * Draws what the check or the sign-in found wrong in the client, the console page that fixes it and
 * that nothing is saved until the check passes (UC-46 E11).
 *
 * @param props - The problems, the page and what follows them.
 * @returns The introduction, the problems and the way to the page.
 */
export function ClientProblemsContent(props: ClientProblemsContentProps): ReactNode {
  const texts = FOUNDING_TEXTS.clientProblems;
  return (
    <>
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
        {props.children}
      </div>
    </>
  );
}

/** What a join code with its copy button shows and reports. */
export interface JoinCodeBlockProps {
  /** The identifier of the element that names the code, for a screen reader. */
  readonly labelId: string;
  /** The code that members paste at sign-up. */
  readonly code: string;
  /** The text that introduces the code, drawn above it. */
  readonly children: ReactNode;
  readonly onCopy: () => void;
}

/**
 * Draws a join code beside «Copiar el código», with the text that introduces it.
 *
 * @param props - The code, its name, the introduction and the act.
 * @returns The block.
 */
export function JoinCodeBlock(props: JoinCodeBlockProps): ReactNode {
  return (
    <div className="founding__code">
      <div className="founding__code-text">
        {props.children}
        <code className="founding__code-value" aria-labelledby={props.labelId}>
          {props.code}
        </code>
      </div>
      <Button variant={ButtonVariant.Soft} onClick={props.onCopy}>
        {FOUNDING_TEXTS.ready.copyCode}
      </Button>
    </div>
  );
}

/**
 * Copies a join code to the clipboard and tells the person whether it worked.
 *
 * @param code - The join code.
 * @param notices - The brief notices of the screen.
 */
export function copyJoinCode(code: string, notices: BriefNotices): void {
  navigator.clipboard.writeText(code).then(
    () => {
      notices.show({ text: FOUNDING_TEXTS.ready.codeCopied });
    },
    () => {
      notices.show({ text: FOUNDING_TEXTS.ready.codeNotCopied });
    },
  );
}
