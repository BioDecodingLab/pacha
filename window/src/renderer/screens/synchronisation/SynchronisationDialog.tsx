/**
 * The dialog of the Figma frame «Sincronización (UC-10 paso 2, V1–V3)» [51:2790] and its
 * revision of 22 October [749:101575]: whether the computer is synchronised, what the last
 * exchange sent, received and changed, what waits in the outbox, and the button that asks for
 * an exchange (UC-10 main, V1 to V3, E1, E3).
 *
 * The dialog is a Radix Primitives dialog, so the focus stays inside it while it is open, Escape
 * closes it, and the focus goes back to the pill that opened it (D-1106).
 */

import { Dialog } from 'radix-ui';
import { type ReactNode, useId, useRef, useState } from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { ActionBar, ActionBarPlacement } from '../../components/ActionBar.tsx';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { Switch } from '../../components/Switch.tsx';
import '../../components/dialog.css';
import { type DialogContent, contentOf } from './dialog-content.ts';
import { SyncGlyph } from './glyphs.tsx';
import { DIALOG, SIX_STEPS } from './texts.ts';
import { type CallEnd, type Exchange, Phase } from './use-exchange.ts';
import { canRequest, isFailure, offersRecordsOnly, requestIsPrimary } from './sync-view.ts';
import './synchronisation.css';

/** What the dialog shows and does. */
export interface SynchronisationDialogProps {
  /** Whether the dialog is open. */
  readonly open: boolean;
  /** Called when the dialog asks to close: «Cerrar», the cross, Escape or a click outside. */
  readonly onOpenChange: (open: boolean) => void;
  /** What the core said and the request, which the top bar's pill shares with the dialog. */
  readonly exchange: Exchange;
  /** The present, which decides whether a time names its day; tests and stories fix it. */
  readonly now?: Date | undefined;
}

// The band after a request says only what the window knows: the core refused it, or no answer
// came. The tile and the rows already tell the cause that the core logged (D-594).
const REQUEST_BAND: Readonly<Record<CallEnd, string | undefined>> = {
  [CallOutcome.Done]: undefined,
  [CallOutcome.Refused]: DIALOG.refused,
  [CallOutcome.CoreUnavailable]: DIALOG.unanswered,
  [CallOutcome.NotSent]: DIALOG.unanswered,
};

function descriptionOf(exchange: Exchange, content: DialogContent): string | undefined {
  switch (exchange.phase) {
    case Phase.Loading:
      return DIALOG.loading;
    case Phase.Unavailable:
    case Phase.NoPerson:
      return DIALOG.unavailable;
    case Phase.Ready:
      return content.description;
  }
}

/**
 * Draws the dialog over a veil.
 *
 * @param props - The state, what the core said, the handler of closing and the present.
 * @returns The dialog, drawn in a portal at the end of the page.
 */
export function SynchronisationDialog({
  open,
  onOpenChange,
  exchange,
  now,
}: SynchronisationDialogProps): ReactNode {
  const opener = useRef<HTMLElement | null>(null);
  const content = contentOf(exchange.facts, now ?? new Date());
  const description = descriptionOf(exchange, content);
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className={`dialog sync-dialog${isFailure(exchange.facts.standing) ? ' sync-dialog--failure' : ''}`}
            // Without a description, an explicit undefined tells Radix that none is meant.
            {...(description === undefined ? { 'aria-describedby': undefined } : {})}
            // The pill of the top bar opens the dialog from outside Radix's trigger, so the
            // dialog notes the control that held the focus and returns the focus to it when it
            // closes, as ConfirmDialog does (WCAG 2.2, criterion 2.4.3).
            onOpenAutoFocus={() => {
              opener.current =
                document.activeElement instanceof HTMLElement ? document.activeElement : null;
            }}
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            {/* Radix removes the content whenever the dialog closes, so each opening starts with
                the switch off, the six steps folded and no band from the last request. */}
            <SynchronisationPanel exchange={exchange} content={content} description={description} />
            <Dialog.Close className="dialog__close" aria-label={DIALOG.closeDialog}>
              <Glyph name="close" />
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

interface PanelProps {
  readonly exchange: Exchange;
  readonly content: DialogContent;
  readonly description: string | undefined;
}

/**
 * Draws the head, the rows, the switch, the six steps and the buttons of one opening.
 *
 * @param props - What the core said, what to show of it and the line under the title.
 * @returns The dialog's content.
 */
function SynchronisationPanel({ exchange, content, description }: PanelProps): ReactNode {
  const [recordsOnly, setRecordsOnly] = useState(false);
  const [showSteps, setShowSteps] = useState(false);
  const [band, setBand] = useState<string | undefined>(undefined);
  const stepsId = useId();
  const { standing } = exchange.facts;
  const ready = exchange.phase === Phase.Ready;

  const request = async (): Promise<void> => {
    setBand(undefined);
    // The switch counts only where it shows, so a standing that hides it never sends records
    // only by an earlier choice (UC-10 V3).
    const scope = recordsOnly && offersRecordsOnly(standing) ? 'RecordsOnly' : 'RecordsAndMedia';
    setBand(REQUEST_BAND[await exchange.request(scope)]);
  };

  return (
    <div className="sync-dialog__body">
      <div className="dialog__head">
        <span
          className={`dialog__icon sync-dialog__icon sync-dialog__icon--${content.tone}`}
          aria-hidden="true"
        >
          <SyncGlyph name={content.glyph} />
        </span>
        <div className="dialog__texts">
          <Dialog.Title className="dialog__title">{content.title}</Dialog.Title>
          {description === undefined ? null : (
            <Dialog.Description className="dialog__description">{description}</Dialog.Description>
          )}
        </div>
      </div>
      {ready ? (
        <div className="sync-dialog__data">
          {content.rows.length === 0 ? null : (
            <dl className="sync-rows">
              {content.rows.map(({ label, value, note }) => (
                <div key={label} className="sync-rows__row">
                  <dt className="sync-rows__label">{label}</dt>
                  <dd className="sync-rows__value">
                    {value}
                    {note === undefined ? null : <span className="sync-rows__note">{note}</span>}
                  </dd>
                </div>
              ))}
            </dl>
          )}
          {content.unread === undefined ? null : (
            <p className="sync-dialog__unread">{content.unread}</p>
          )}
          {offersRecordsOnly(standing) ? (
            <Switch
              label={DIALOG.recordsOnly}
              checked={recordsOnly}
              onCheckedChange={setRecordsOnly}
            />
          ) : null}
        </div>
      ) : null}
      {exchange.working ? (
        <p className="sync-dialog__status" role="status">
          {DIALOG.working}
        </p>
      ) : null}
      {band === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning" />} role="alert">
          {band}
        </Banner>
      )}
      {ready && showSteps ? <SixSteps id={stepsId} /> : null}
      <ActionBar
        placement={ActionBarPlacement.Dialog}
        leading={
          ready ? (
            <Button
              variant={ButtonVariant.Text}
              aria-expanded={showSteps}
              aria-controls={showSteps ? stepsId : undefined}
              onClick={() => {
                setShowSteps(!showSteps);
              }}
            >
              {showSteps ? DIALOG.hideSteps : DIALOG.showSteps}
            </Button>
          ) : undefined
        }
      >
        <Dialog.Close asChild>
          <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />}>
            {DIALOG.close}
          </Button>
        </Dialog.Close>
        {/* The standing is Unknown until the core answers, and no request goes then. */}
        {canRequest(standing) ? (
          <Button
            variant={requestIsPrimary(standing) ? ButtonVariant.Primary : ButtonVariant.Soft}
            icon={<Glyph name="arrows-clockwise" />}
            busy={exchange.working}
            onClick={() => void request()}
          >
            {DIALOG.request}
          </Button>
        ) : null}
      </ActionBar>
    </div>
  );
}

/**
 * Draws the six steps of an exchange in plain words (D-583).
 *
 * @param props - The identifier that the button of the steps controls.
 * @param props.id - The identifier of the section.
 * @returns A titled, numbered list.
 */
function SixSteps({ id }: { readonly id: string }): ReactNode {
  return (
    <section id={id} className="sync-steps" aria-labelledby={`${id}-title`}>
      <h3 id={`${id}-title`} className="sync-steps__title">
        {DIALOG.stepsTitle}
      </h3>
      <ol className="sync-steps__list">
        {SIX_STEPS.map(({ name, says }) => (
          <li key={name}>
            <strong>{name}.</strong> {says}
          </li>
        ))}
      </ol>
    </section>
  );
}
