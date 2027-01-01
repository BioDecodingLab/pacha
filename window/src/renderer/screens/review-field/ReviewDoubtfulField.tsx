/**
 * The review screen: the doubtful field that waits for an expert, blind, and then the earlier
 * answers and what her answer did (UC-16 main flow, V5, V6, V11 and E5; Figma frames 50:1784,
 * 235:16388, 926:137802 and 927:139341).
 *
 * The screen calls get_next_doubtful_field for the field, get_observation_field for its names,
 * record_answer to save her answer after list_broken_consistency_rules checks it, and
 * get_answered_field to reveal what she could not see. The canvas is the annotation canvas. The
 * top bar carries the batch, her place among the doubtful fields and how many are left.
 */

import { Tooltip } from 'radix-ui';
import {
  type ReactNode,
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';

import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { EmptyState } from '../../components/EmptyState.tsx';
import { Glyph } from '../../components/icons.tsx';
import { type ScreenBar, useScreenBar } from '../../shell/screen-bar.tsx';
import { BatchPaws } from '../annotate-sequence/BatchPaws.tsx';
import { SequenceCanvas } from '../annotate-sequence/Canvas.tsx';
import type { OpenWork } from '../hand-back/hand-back-view.ts';
import { ShortcutsDialog } from '../annotate-sequence/ShortcutsDialog.tsx';
import { SHORTCUT_ROWS } from '../annotate-sequence/shortcuts.ts';
import { SHORTCUT_TEXTS } from '../annotate-sequence/texts.ts';
import { SPECIALIST_TEXTS } from '../escalation/texts.ts';
import { ReviewEnd } from './ReviewEnd.tsx';
import { useReviewBoxes, type ReviewBoxes } from './use-review-boxes.ts';
import { useSequenceDoubts } from './use-sequence-doubts.ts';
import { Blindness, blindnessOf } from './flow-rules.ts';
import { Reviewer, ReviewPanel } from './ReviewPanel.tsx';
import { REVIEW_KEYS, REVIEW_TEXTS } from './review-texts.ts';
import { canvasOf, fieldsLeft } from './review-view.ts';
import { type ShownField, useReviewFlow } from './use-review-flow.ts';

import '../annotate-sequence/annotate-sequence.css';
import '../escalation/escalation.css';
import './review.css';

/** What the screen needs. */
export interface ReviewDoubtfulFieldProps {
  /** The person who reviews. */
  readonly member: string;
  /** The assignment to review, or undefined to take her review work as a whole. */
  readonly assignment?: string | undefined;
  /** Takes her to the home once she ended her batch; the button shows only when this is given. */
  readonly onHome?: (() => void) | undefined;
  /**
   * Whether the screen takes the focus once it shows what it read, because the control that held
   * the focus left with the screen before (WCAG 2.2, criterion 2.4.3).
   */
  readonly takeFocus?: boolean | undefined;
  /**
   * Called when her review work holds no doubtful field and she is in no batch to end, so that
   * the row can offer her the next one. `movedHere` says whether one of her acts brought her
   * here, after which the next screen takes the focus.
   */
  readonly onNoFieldWaits?: ((movedHere: boolean) => void) | undefined;
  /** Called when she closes the card of her ended batch, so that the row starts again. */
  readonly onEndedCardClosed?: (() => void) | undefined;
  /**
   * Opens the hand-back of the review batch she is in (UC-05 V2); the footer shows «Devolver el
   * lote» only while she is in a batch and this is given.
   */
  readonly onHandBack?: ((request: ReviewHandBack) => void) | undefined;
  /** What the person may do with a doubtful field besides answering it; an expert by default. */
  readonly reviewer?: Reviewer | undefined;
}

/** What the hand-back of a review batch needs from the screen that the person leaves. */
export interface ReviewHandBack {
  readonly assignment: string;
  readonly code: string | undefined;
  readonly open: OpenWork;
}

// The keys of this screen's «Atajos» dialog: the two view tools and the act of the footer. The
// keys of the species and of «Duda» and «No hay animal» belong to the annotation screen.
const REVIEW_SHORTCUTS = [
  ...SHORTCUT_ROWS.filter((row) => row.keys === 'Z' || row.keys === 'C'),
  {
    keys: REVIEW_KEYS.done,
    text: SHORTCUT_TEXTS.keys.reviewDone,
    controls: [REVIEW_KEYS.done],
  },
];

/** What the top bar shows of the batch: its code, her place, and how many fields are left. */
interface BatchFacts {
  readonly code: string | undefined;
  readonly left: number | undefined;
}

/**
 * Reads the batch's code and how many fields of it are left for her, for the top bar.
 *
 * Both reads only feed the bar, so a read that fails leaves its part of the bar out and never
 * keeps her from answering.
 *
 * @param member - The person who reviews.
 * @param shown - The field on screen, or undefined while none shows.
 * @returns The code and the count, each undefined until the core gives it.
 */
function useBatchFacts(member: string, shown: ShownField | undefined): BatchFacts {
  const api = useLocalApi();
  const assignment = shown?.under.assignment;
  const field = shown?.field.field;
  const total = shown?.under.position.total;
  const [code, setCode] = useState<{ key: string; value: string | undefined } | undefined>();
  const [left, setLeft] = useState<{ key: string; value: number | undefined } | undefined>();
  useEffect(() => {
    if (assignment === undefined) {
      return undefined;
    }
    let current = true;
    void api.call('/annotation/get_assignment', { holder: member, assignment }).then((result) => {
      if (current) {
        setCode({
          key: assignment,
          value:
            result.outcome === CallOutcome.Done ? (result.answer.code ?? undefined) : undefined,
        });
      }
    });
    return () => {
      current = false;
    };
  }, [api, member, assignment]);
  useEffect(() => {
    if (assignment === undefined || field === undefined || total === undefined) {
      return undefined;
    }
    let current = true;
    void api.call('/annotation/get_review_progress', { member, assignment }).then((result) => {
      if (current) {
        setLeft({
          key: `${assignment}/${field}`,
          value:
            result.outcome === CallOutcome.Done
              ? fieldsLeft(total, result.answer.answered, result.answer.escalated)
              : undefined,
        });
      }
    });
    return () => {
      current = false;
    };
  }, [api, member, assignment, field, total]);
  return {
    code: code?.key === assignment ? code?.value : undefined,
    left: left?.key === `${assignment ?? ''}/${field ?? ''}` ? left.value : undefined,
  };
}

/**
 * Hands the top bar the batch, the place among the doubtful fields and the paws with the count
 * of fields left, as frame 50:1784 draws them.
 *
 * @param shown - The field on screen, or undefined while none shows.
 * @param facts - The code and the count of fields left.
 * @param tools - The controls of the screen at the bar's end, such as the button «Atajos».
 */
function useReviewBar(shown: ShownField | undefined, facts: BatchFacts, tools: ReactNode): void {
  const position = shown?.under.position.position;
  const total = shown?.under.position.total;
  const { code, left } = facts;
  const bar = useMemo((): ScreenBar => {
    const crumbs = [
      ...(code === undefined ? [] : [{ label: REVIEW_TEXTS.batch(code) }]),
      ...(position === undefined || total === undefined
        ? []
        : [{ label: REVIEW_TEXTS.position(position, total) }]),
    ];
    if (left === undefined || position === undefined || total === undefined) {
      return { crumbs, tools };
    }
    return {
      crumbs,
      detail: REVIEW_TEXTS.left(left),
      status: (
        <>
          <BatchPaws
            size={total}
            left={left}
            label={REVIEW_TEXTS.progressLabel(position, total)}
            className="review-paws"
          />
          <span className="annotate-progress__left">{REVIEW_TEXTS.left(left)}</span>
        </>
      ),
      tools,
    };
  }, [code, position, total, left, tools]);
  useScreenBar(bar);
}

function handBackFrom(
  assignment: string,
  code: string | undefined,
  onHandBack: (request: ReviewHandBack) => void,
): (open: OpenWork) => void {
  return (open) => {
    onHandBack({ assignment, code, open });
  };
}

/**
 * Draws the review screen.
 *
 * @param props - The person, her assignment if any, the way home and what the row does next.
 * @returns The screen.
 */
export function ReviewDoubtfulField({
  member,
  assignment: given,
  onHome,
  takeFocus = false,
  onNoFieldWaits,
  onEndedCardClosed,
  onHandBack,
  reviewer = Reviewer.Expert,
}: ReviewDoubtfulFieldProps): ReactNode {
  const flow = useReviewFlow(member, given);
  // The last answered field that she saw in this visit, for «Revisar mis respuestas» (UC-16 V6.2).
  // The panel reports a field once its reveal shows, so a field that she answered earlier and
  // reached with the arrows counts too.
  const [lastAnswered, setLastAnswered] = useState<ShownField | undefined>(undefined);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [noticeSlot, setNoticeSlot] = useState<HTMLElement | null>(null);
  const scope = useRef<HTMLElement | null>(null);
  const read = flow.stage.kind === 'field' ? flow.stage.shown : undefined;
  const facts = useBatchFacts(member, read);
  const doubts = useSequenceDoubts(read);
  const shown = doubts.shown;
  const active = shown?.field;
  const reveal = active === undefined ? undefined : doubts.remembered(active.field)?.reveal;
  const boxes = useReviewBoxes({
    field: active?.field,
    animal: active?.animal ?? null,
    tracks: shown?.under.tracks ?? [],
    // A box that a person placed is part of that person's hidden answer. It stays hidden until
    // she answers the field on screen, and then while she has not answered a doubt about its
    // animal or about no single animal (UC-16 step 2 and V10.1, D-735).
    hidesPlacedBoxes: (track) =>
      reveal === undefined ||
      doubts.unanswered.some((one) => one.animal === null || one.animal === track),
    locked:
      reveal !== undefined ||
      doubts.remembered(active?.field ?? '')?.saving === true ||
      (shown !== undefined &&
        blindnessOf(shown.field.not_blind, shown.offered) === Blindness.Refused),
  });

  // The button «Atajos» stands in the top bar, so the screen hands it up with the batch's levels.
  // Its name «Atajos de teclado» shows in a Radix Primitives tooltip, which opens on keyboard
  // focus as well as on hover (CODING_RULES section 3, D-1106).
  const tools = useMemo(
    () => (
      <Tooltip.Provider delayDuration={300}>
        <Tooltip.Root>
          <Tooltip.Trigger asChild>
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="keyboard" />}
              aria-label={SHORTCUT_TEXTS.buttonLabel}
              aria-haspopup="dialog"
              onClick={() => {
                setShortcutsOpen(true);
              }}
            >
              <span className="annotate-shortcuts__word">{SHORTCUT_TEXTS.button}</span>
            </Button>
          </Tooltip.Trigger>
          <Tooltip.Portal>
            <Tooltip.Content className="tooltip" side="bottom" sideOffset={8}>
              {SHORTCUT_TEXTS.buttonLabel}
            </Tooltip.Content>
          </Tooltip.Portal>
        </Tooltip.Root>
      </Tooltip.Provider>
    ),
    [],
  );
  useReviewBar(shown, facts, tools);
  // After a move, such as the next field, an arrow of the pager or the way back to her answers, the
  // control that she pressed leaves with the field, so the screen takes the focus when the field
  // shows, and her letter keys work on it at once (WCAG 2.2 criterion 2.4.3).
  const movedOn = useRef(takeFocus);
  useEffect(() => {
    if (movedOn.current && flow.stage.kind !== 'loading') {
      movedOn.current = false;
      scope.current?.focus();
    }
  }, [flow.stage]);
  // A read that finds no field while she is in no batch hands the screen back to the row before
  // the window paints, so the sentence «No tienes dudas» never shows to a person who has offers.
  const nothingWaits = flow.stage.kind === 'nothing' && flow.assignment === undefined;
  const handBack = useEffectEvent(() => {
    onNoFieldWaits?.(movedOn.current);
  });
  useLayoutEffect(() => {
    if (nothingWaits) {
      handBack();
    }
  }, [nothingWaits]);
  // A sequence with several doubts gives her the next one that waits before the next sequence
  // (UC-16 V4).
  const moveOn = (): void => {
    movedOn.current = true;
    if (!doubts.pickNext()) {
      flow.next();
    }
  };
  const leave = (): void => {
    movedOn.current = true;
    flow.next();
  };
  const moveTo = (direction: 'Previous' | 'Next'): void => {
    movedOn.current = true;
    flow.move(direction, active?.field);
  };
  // Without an answered field that she saw there is nowhere to go back to, so the end question
  // gets no way and offers the plain state instead.
  const lookAtAnswers =
    lastAnswered === undefined
      ? undefined
      : (): void => {
          movedOn.current = true;
          flow.look(lastAnswered);
        };
  return (
    // The screen takes the focus of a click anywhere on it, so its letter keys work after a click
    // on the photo or the panel, and only there (WCAG 2.2 criterion 2.1.4, D-1106).
    <section ref={scope} className="annotate" aria-label={REVIEW_TEXTS.screenLabel} tabIndex={-1}>
      <div className="annotate__main">
        <Stage
          flow={flow}
          member={member}
          scope={scope}
          onHome={onHome}
          onLook={lookAtAnswers}
          onCardClosed={onEndedCardClosed}
          onRetry={() => {
            movedOn.current = true;
            flow.again();
          }}
          onMove={moveTo}
          noticeRef={setNoticeSlot}
          boxes={boxes}
        />
      </div>
      <aside className="annotate__panel">
        {shown === undefined ? (
          <div className="annotate__panel-body" />
        ) : (
          <ReviewPanel
            key={shown.field.field}
            member={member}
            boxes={boxes}
            remembered={doubts.remembered(shown.field.field)}
            onRemember={doubts.remember}
            doubts={doubts.list(member)}
            doubtUnanswered={doubts.unanswered.length > 0}
            shown={shown}
            scope={scope}
            noticeSlot={noticeSlot}
            onNext={moveOn}
            onLeave={leave}
            onAnswered={setLastAnswered}
            reviewer={reviewer}
            onHandBack={
              onHandBack === undefined || flow.assignment === undefined
                ? undefined
                : handBackFrom(flow.assignment, facts.code, onHandBack)
            }
          />
        )}
      </aside>
      <ShortcutsDialog
        open={shortcutsOpen}
        onOpenChange={setShortcutsOpen}
        rows={REVIEW_SHORTCUTS}
      />
    </section>
  );
}

function Stage({
  flow,
  member,
  scope,
  onHome,
  onLook,
  onCardClosed,
  onRetry,
  onMove,
  noticeRef,
  boxes,
}: {
  readonly flow: ReturnType<typeof useReviewFlow>;
  readonly member: string;
  readonly scope: React.RefObject<HTMLElement | null>;
  readonly onHome: (() => void) | undefined;
  readonly onLook: (() => void) | undefined;
  readonly onCardClosed: (() => void) | undefined;
  readonly onRetry: () => void;
  readonly onMove: (direction: 'Previous' | 'Next') => void;
  readonly noticeRef: (slot: HTMLElement | null) => void;
  readonly boxes: ReviewBoxes;
}): ReactNode {
  const { stage } = flow;
  if (stage.kind === 'loading') {
    return (
      <div className="annotate__state" role="status">
        <p>{REVIEW_TEXTS.loading}</p>
      </div>
    );
  }
  if (stage.kind === 'failed') {
    return (
      <div className="annotate__state">
        <EmptyState
          icon={<Glyph name="warning-circle" />}
          title={stage.message}
          headingLevel={2}
          action={
            <Button variant={ButtonVariant.Secondary} onClick={onRetry}>
              {REVIEW_TEXTS.retry}
            </Button>
          }
        >
          {null}
        </EmptyState>
      </div>
    );
  }
  if (stage.kind === 'nothing') {
    return (
      <ReviewEnd
        member={member}
        assignment={flow.assignment}
        onHome={onHome}
        onLook={onLook}
        onCardClosed={onCardClosed}
      />
    );
  }
  const { under } = stage.shown;
  const { position, total } = under.position;
  return (
    <SequenceCanvas
      key={under.sequence}
      sequence={canvasOf(under)}
      annotator={member}
      scope={scope}
      noticeRef={noticeRef}
      boxTools={boxes}
      headerEnd={
        <div className="review-pager" role="group" aria-label={REVIEW_TEXTS.pagerLabel}>
          <button
            type="button"
            className="review-pager__button"
            aria-label={REVIEW_TEXTS.previousField}
            disabled={position <= 1}
            onClick={() => {
              onMove('Previous');
            }}
          >
            <Glyph name="caret-left" />
          </button>
          <span className="review-pager__place">
            {under.batch === null
              ? SPECIALIST_TEXTS.pager(position, total)
              : REVIEW_TEXTS.pagerPosition(position, total)}
          </span>
          <button
            type="button"
            className="review-pager__button"
            aria-label={REVIEW_TEXTS.nextField}
            disabled={position >= total}
            onClick={() => {
              onMove('Next');
            }}
          >
            <Glyph name="chevron-right" />
          </button>
        </div>
      }
    />
  );
}
