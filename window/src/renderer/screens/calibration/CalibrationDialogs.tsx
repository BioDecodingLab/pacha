/**
 * The dialogs of UC-47: the values she accepts or keeps (frame 61:6283), and why nothing counts
 * yet or any more (frames 237:79197, 237:79432, 893:118495, 893:118785, 893:119075 and
 * 893:119365).
 */

import { Dialog } from 'radix-ui';
import type { ReactNode, RefObject } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph, type GlyphName } from '../../components/icons.tsx';
import {
  changedRows,
  dayText,
  fieldRows,
  figure,
  groupRows,
  percent,
  tail,
  timeOfDay,
} from './calibration-view.ts';
import type { CalibrationNames } from './calls.ts';
import { TEXTS } from './texts.ts';
import type { Calibration, Cause, Flow } from './use-calibration.ts';

/**
 * Words when the values that she reviewed were computed, naming the day when it is not today.
 *
 * @param iso - The instant.
 * @param now - The present.
 * @returns The words, such as «las 06:00» or «el 12 oct a las 06:00».
 */
export function sinceWhen(iso: string, now: Date): string {
  return new Date(iso).toDateString() === now.toDateString()
    ? TEXTS.dialog.atTime(timeOfDay(iso))
    : TEXTS.dialog.onDay(dayText(iso), timeOfDay(iso));
}

function causeText(cause: Cause, preview: ReviewFlow['preview']): [string, string] {
  switch (cause.kind) {
    case 'ruleChanged': {
      const { changed_by, rule_version, changed_at } = cause.change;
      return [
        TEXTS.dialog.ruleChanged,
        TEXTS.dialog.newVersion(changed_by, rule_version, timeOfDay(changed_at)),
      ];
    }
    case 'recalculated': {
      const { since, from } = cause;
      return [
        TEXTS.dialog.recalculated,
        since === null || from === null
          ? TEXTS.dialog.sinceUnknown
          : TEXTS.dialog.since(
              sinceWhen(from, new Date()),
              since.expert_confirmed_fields,
              since.changed_fields,
              since.other_answers,
            ),
      ];
    }
    case 'asked':
      return [
        TEXTS.dialog.ready,
        TEXTS.dialog.changes(preview.become_final.length, preview.stop_being_final.length),
      ];
  }
}

type ReviewFlow = Extract<Flow, { readonly kind: 'review' }>;

/** A dialog's card: a tile, a title, its text, what it holds and its buttons. */
function Card({
  open,
  glyph,
  warning,
  title,
  text,
  onClose,
  opener,
  children,
}: {
  readonly open: boolean;
  readonly glyph: GlyphName;
  /** Whether the tile warns, as for a change that happened while she reviewed. */
  readonly warning: boolean;
  readonly title: string;
  readonly text: string;
  readonly onClose: () => void;
  /** Where the focus goes back once the dialog closes. */
  readonly opener: RefObject<HTMLElement | null>;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) {
          onClose();
        }
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-veil">
          <Dialog.Content
            className={`dialog dialog--plain calibration-dialog${warning ? ' calibration-dialog--warning' : ''}`}
            onCloseAutoFocus={(event) => {
              // No trigger opens these dialogs, so Radix has no element to give the focus back
              // to. The focus trap of a dialog that took this one's place keeps it there.
              event.preventDefault();
              opener.current?.focus();
            }}
          >
            <div className="dialog__head">
              <span className="dialog__icon" aria-hidden="true">
                <Glyph name={glyph} />
              </span>
              <div className="dialog__texts">
                <Dialog.Title className="dialog__title">{title}</Dialog.Title>
                <Dialog.Description className="dialog__description">{text}</Dialog.Description>
              </div>
              <Dialog.Close className="dialog__close" aria-label={TEXTS.close}>
                <Glyph name="close" />
              </Dialog.Close>
            </div>
            {children}
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** One button that closes a notice, or computes the values again. */
function Notice({
  title,
  text,
  action,
  glyph,
  warningTile,
  onAct,
  onClose,
  opener,
}: {
  readonly title: string;
  readonly text: string;
  readonly action: string;
  readonly glyph: GlyphName;
  readonly warningTile: boolean;
  readonly onAct: () => void;
  readonly onClose: () => void;
  readonly opener: RefObject<HTMLElement | null>;
}): ReactNode {
  return (
    <Card
      open
      glyph="warning"
      warning={warningTile}
      title={title}
      text={text}
      onClose={onClose}
      opener={opener}
    >
      <div className="calibration-dialog__actions">
        <Button variant={ButtonVariant.Primary} icon={<Glyph name={glyph} />} onClick={onAct}>
          {action}
        </Button>
      </div>
    </Card>
  );
}

function ReviewContent({
  flow,
  names,
  line,
  onAccept,
  onDecline,
}: {
  readonly flow: ReviewFlow;
  readonly names: CalibrationNames;
  readonly line: number;
  readonly onAccept: () => void;
  readonly onDecline: () => void;
}): ReactNode {
  const { preview } = flow;
  const rows = changedRows([...groupRows(preview), ...fieldRows(preview)]);
  const groups = new Set(preview.group_reliabilities.map((each) => each.group));
  const models = [...new Set(preview.model_precisions.map((each) => each.model))];
  const audited = preview.audit.length;
  return (
    <>
      <div className="calibration-dialog__scroll">
        {rows.length === 0 && models.length === 0 ? (
          <p className="calibration-note">{TEXTS.dialog.noValueChanges}</p>
        ) : (
          <dl className="calibration-dialog__values">
            {rows.map((row) => (
              <div key={`${row.person}/${row.target}`}>
                <dt>{names.person(row.person)}</dt>
                <dd>
                  {figure(row.inUse)} → {figure(row.reliability)}
                  <span className="calibration-list__sub">
                    {groups.has(row.target) ? names.group(row.target) : names.field(row.target)}
                  </span>
                </dd>
              </div>
            ))}
            {models.map((model) => (
              <div key={model}>
                <dt>{TEXTS.names.model(tail(model))}</dt>
                <dd>{TEXTS.dialog.modelNote}</dd>
              </div>
            ))}
          </dl>
        )}
        <p>{audited === 0 ? TEXTS.audit.none : TEXTS.audit.found(audited, percent(line))}</p>
        <p>{TEXTS.audit.methods}</p>
      </div>
      {flow.error === undefined ? null : (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {flow.error}
        </Banner>
      )}
      <div className="calibration-dialog__actions calibration-dialog__actions--ruled">
        <Button
          variant={ButtonVariant.Soft}
          icon={<Glyph name="close" />}
          onClick={onDecline}
          busy={flow.sending}
        >
          {TEXTS.dialog.keep}
        </Button>
        <Button
          variant={ButtonVariant.Primary}
          icon={<Glyph name="check-circle" />}
          onClick={onAccept}
          busy={flow.sending}
        >
          {TEXTS.dialog.accept}
        </Button>
      </div>
    </>
  );
}

/**
 * Draws the dialog that the flow calls for, if it calls for one.
 *
 * @param props - The calibration's flow, the names, the audit line and where the focus returns.
 * @returns The dialog, or nothing.
 */
export function CalibrationDialogs({
  calibration,
  names,
  line,
  opener,
}: {
  readonly calibration: Calibration;
  readonly names: CalibrationNames;
  readonly line: number;
  readonly opener: RefObject<HTMLElement | null>;
}): ReactNode {
  const { flow, dismiss, calibrate } = calibration;
  switch (flow.kind) {
    case 'review': {
      const [title, text] = causeText(flow.cause, flow.preview);
      return (
        <Card
          open={flow.open}
          glyph={flow.cause.kind === 'asked' ? 'sliders' : 'warning'}
          warning={flow.cause.kind !== 'asked'}
          title={title}
          text={text}
          onClose={() => {
            calibration.setOpen(false);
          }}
          opener={opener}
        >
          <ReviewContent
            flow={flow}
            names={names}
            line={line}
            onAccept={calibration.accept}
            onDecline={calibration.decline}
          />
        </Card>
      );
    }
    case 'nothing':
      return (
        <Notice
          title={TEXTS.nothing.title}
          text={TEXTS.nothing.text}
          action={TEXTS.understood}
          glyph="arrow-counter-clockwise"
          warningTile
          onAct={dismiss}
          onClose={dismiss}
          opener={opener}
        />
      );
    case 'arrived':
      return (
        <Notice
          title={TEXTS.arrived.title}
          text={TEXTS.arrived.text(flow.entry.saved_by, timeOfDay(flow.entry.saved_at))}
          action={TEXTS.dialog.review}
          glyph="arrows-clockwise"
          warningTile
          onAct={calibrate}
          onClose={dismiss}
          opener={opener}
        />
      );
    case 'uncounted': {
      const { why, preview } = flow;
      const [title, text] =
        why.kind === 'otherCounted'
          ? [
              TEXTS.otherCounted.title,
              TEXTS.otherCounted.text(why.entry.saved_by, timeOfDay(why.entry.saved_at)),
            ]
          : [
              TEXTS.ruleFirst.title,
              TEXTS.ruleFirst.text(
                why.change.changed_by,
                timeOfDay(why.change.changed_at),
                why.change.rule_version,
                preview.replaces !== null,
              ),
            ];
      return (
        <Notice
          title={title}
          text={text}
          action={TEXTS.dialog.review}
          glyph="arrows-clockwise"
          warningTile
          onAct={calibrate}
          onClose={dismiss}
          opener={opener}
        />
      );
    }
    default:
      return null;
  }
}
