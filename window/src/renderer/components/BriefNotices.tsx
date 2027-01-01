/**
 * The timing of the brief notices: a screen calls `show` after an act, and the notice appears at
 * the foot of the window and leaves by itself, as the Figma's «Aviso breve · guardado»
 * [178:15231] draws it (D-1117).
 *
 * The notices are Radix Primitives toasts, so the timer pauses while the pointer rests on a
 * notice or the keyboard focus is inside one, F8 moves the focus to the notices, and Escape
 * closes the notice that holds the focus (D-1106).
 */

import { Toast } from 'radix-ui';
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
} from 'react';

import { COMPONENT_TEXTS } from './component-texts.ts';
import { Glyph } from './icons.tsx';
import './notice.css';

/**
 * How long a notice without an action stays, in milliseconds: three seconds to read a notice of
 * about ten words, and two more to find it at the foot of the window. The timer stops while the
 * pointer or the focus rests on the notice.
 */
export const BRIEF_NOTICE_DURATION = 5000;

/** What one brief notice says. */
export interface BriefNotice {
  /** What happened, in one short sentence: «Cambios guardados.». */
  readonly text: string;
  /** The icon at the start; a tick in a circle unless the screen gives another. */
  readonly icon?: ReactNode;
  /**
   * The action at the end, such as «Deshacer». A notice with an action stays until the person
   * acts or closes it with Escape, because a timer would take the action away from someone who
   * reads or types slowly (WCAG 2.2, criterion 2.2.1).
   */
  readonly action?: { readonly label: string; readonly onAction: () => void } | undefined;
}

/** What a screen can do with the brief notices. */
export interface BriefNotices {
  /** Shows a notice at the foot of the window. */
  readonly show: (notice: BriefNotice) => void;
}

const BriefNoticesContext = createContext<BriefNotices | null>(null);

interface ShownNotice {
  readonly id: number;
  readonly notice: BriefNotice;
}

/** What the provider holds. */
export interface BriefNoticeProviderProps {
  /** How long a notice without an action stays; the default suits every screen. */
  readonly duration?: number | undefined;
  /** The screens that show notices. */
  readonly children: ReactNode;
}

/**
 * Holds the brief notices of the window and draws them at its foot, newest last.
 *
 * Each notice is a polite announcement, so a screen reader reads it after the sentence it is on,
 * and the region that holds them is named «Avisos breves (F8)».
 *
 * @param props - The duration and the screens.
 * @returns The screens, followed by the region of the notices.
 */
export function BriefNoticeProvider({
  duration = BRIEF_NOTICE_DURATION,
  children,
}: BriefNoticeProviderProps): ReactNode {
  const [shown, setShown] = useState<readonly ShownNotice[]>([]);
  // A counter outside the state gives each notice its own key, even when a screen shows two in
  // the same event.
  const lastId = useRef(0);
  const show = useCallback((notice: BriefNotice): void => {
    lastId.current += 1;
    const id = lastId.current;
    setShown((current) => [...current, { id, notice }]);
  }, []);
  const remove = (id: number): void => {
    setShown((current) => current.filter((item) => item.id !== id));
  };
  const value = useMemo(() => ({ show }), [show]);
  return (
    <BriefNoticesContext.Provider value={value}>
      <Toast.Provider duration={duration} swipeDirection="down" label={COMPONENT_TEXTS.briefNotice}>
        {children}
        {shown.map(({ id, notice }) => (
          <Toast.Root
            key={id}
            type="background"
            className={notice.action === undefined ? 'toast toast--brief' : 'toast'}
            duration={notice.action === undefined ? duration : Infinity}
            onOpenChange={(open) => {
              if (!open) {
                remove(id);
              }
            }}
          >
            <span className="toast__icon" aria-hidden="true">
              {notice.icon ?? <Glyph name="check-circle" />}
            </span>
            <Toast.Description className="toast__text">{notice.text}</Toast.Description>
            {notice.action === undefined ? null : (
              <Toast.Action
                className="toast__action"
                altText={notice.action.label}
                onClick={notice.action.onAction}
              >
                {notice.action.label}
              </Toast.Action>
            )}
          </Toast.Root>
        ))}
        <Toast.Viewport className="brief-notices" label={COMPONENT_TEXTS.briefNotices} />
      </Toast.Provider>
    </BriefNoticesContext.Provider>
  );
}

/**
 * Gives the brief notices of the window to a screen.
 *
 * @returns The notices' `show`.
 * @throws Error when no `BriefNoticeProvider` holds the screen, a mistake of the code.
 */
export function useBriefNotices(): BriefNotices {
  const notices = useContext(BriefNoticesContext);
  if (notices === null) {
    throw new Error('useBriefNotices needs a BriefNoticeProvider above the screen.');
  }
  return notices;
}
