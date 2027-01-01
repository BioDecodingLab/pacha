/**
 * What PACHA asks a member at its start, after her sign-up: another display name when an
 * earlier member took hers (UC-44 E13), and whether she joins another organisation that shared
 * its folder with her (V6). The second question waits for version 1.0.0, when a computer holds
 * two organisations (`shell/later-parts.ts`, D-1114).
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import type { SignedInPerson } from '../../api/sign-in.tsx';
import { LaterPart, useIsLater } from '../../shell/later-parts.ts';
import { ScreenCovered } from '../../shell/screen-cover.ts';
import { FoundingLayout } from '../founding/FoundingLayout.tsx';
import { readActRefusal } from './sign-up.ts';
import { SignUp } from './SignUp.tsx';
import { ClashCard } from './SignUpCards.tsx';
import { SIGN_UP_TEXTS } from './texts.ts';

/** What the component takes. */
export interface FollowUpsProps {
  /** The member; none while the window knows no person, who has nothing waiting. */
  readonly member: SignedInPerson | undefined;
  /** Tells the window to read her again once her name changed or she joined. */
  readonly onChanged: () => void;
  /** Opens the founding, which the sign-up of another organisation may offer. */
  readonly onFoundInstead: () => void;
  /**
   * She already left the offer since PACHA started, so it does not show again. The caller keeps
   * the answer, because this component leaves with the frame (V6.1).
   */
  readonly offerAnswered: boolean;
  /** Hears that she left the offer. */
  readonly onOfferAnswered: () => void;
  /** The window, which stays mounted behind a question. */
  readonly children: ReactNode;
}

// The question on the screen, with the facts it opened with.
type Question =
  | { readonly kind: 'name'; readonly member: SignedInPerson; readonly taken: string }
  | { readonly kind: 'offer' };

/**
 * Shows what waits for her at the start over the window, which keeps what she typed.
 *
 * A question stays until she answers it, whatever a later reading of the person says, so she
 * reads the result of the organisation that she joins (V6).
 *
 * @param props - The person, the acts and the window's content.
 * @returns The window, hidden while a card of a repeated name or of another organisation shows.
 */
export function FollowUps({
  member,
  onChanged,
  onFoundInstead,
  offerAnswered,
  onOfferAnswered,
  children,
}: FollowUpsProps): ReactNode {
  const api = useLocalApi();
  const person = member?.person;
  const secondOrganisationIsLater = useIsLater(LaterPart.SecondOrganisation);
  const [taken, setTaken] = useState<string | null>(null);
  const [offered, setOffered] = useState(false);
  const [question, setQuestion] = useState<Question | undefined>(undefined);
  const [name, setName] = useState('');
  const [problem, setProblem] = useState<'empty' | 'in-use' | undefined>(undefined);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  // What she was last on in the window, which takes the focus back once the last card leaves.
  const behindRef = useRef<HTMLDivElement>(null);
  const leftRef = useRef<EventTarget | null>(null);

  // A core or a storage that does not answer asks her nothing, and the next reading asks again.
  useEffect(() => {
    if (person === undefined) {
      return undefined;
    }
    let current = true;
    void api.call('/synchronisation/get_display_name_conflict', { person }).then((result) => {
      if (current && result.outcome === CallOutcome.Done) {
        setTaken(result.answer);
      }
    });
    // A computer holds one organisation until a later part, so PACHA offers no other one.
    if (!secondOrganisationIsLater) {
      void api.call('/synchronisation/list_organisations_offered', { person }).then((result) => {
        if (current && result.outcome === CallOutcome.Done) {
          setOffered(result.answer.length > 0);
        }
      });
    }
    return () => {
      current = false;
    };
  }, [api, person, secondOrganisationIsLater]);

  // The name comes before the offer, and neither card takes the place of the other.
  if (question === undefined && member !== undefined) {
    if (taken !== null) {
      setQuestion({ kind: 'name', member, taken });
    } else if (offered && !offerAnswered) {
      setQuestion({ kind: 'offer' });
    }
  }
  // The card of the offer moves the focus itself.
  useEffect(() => {
    if (question?.kind === 'name') {
      headingRef.current?.focus();
    }
  }, [question?.kind]);
  useEffect(() => {
    const behind = behindRef.current;
    const remember = (event: FocusEvent): void => {
      leftRef.current = event.target;
    };
    behind?.addEventListener('focusin', remember);
    return () => {
      behind?.removeEventListener('focusin', remember);
    };
  }, []);
  const covered = question !== undefined;
  // A hidden window loses the focus, so without this a keyboard user would start at the top
  // of the window again (D-1106).
  useEffect(() => {
    if (!covered) {
      (leftRef.current as HTMLElement | null)?.focus();
    }
  }, [covered]);

  const save = (of: PersonId): void => {
    const displayName = name.trim();
    setFailure(undefined);
    if (displayName === '') {
      setProblem('empty');
      return;
    }
    setProblem(undefined);
    setBusy(true);
    void api
      .call('/synchronisation/change_display_name', { person: of, display_name: displayName })
      .then((result) => {
        setBusy(false);
        if (result.outcome === CallOutcome.Done) {
          setTaken(null);
          setQuestion(undefined);
          onChanged();
          return;
        }
        const refusal = readActRefusal(result);
        if (refusal.kind === 'name-in-use') {
          setProblem('in-use');
          return;
        }
        setFailure(refusal.kind === 'message' ? refusal.text : SIGN_UP_TEXTS.failure.fault);
      });
  };

  const leave = (): void => {
    onOfferAnswered();
    setQuestion(undefined);
  };

  const card = (): ReactNode => {
    switch (question?.kind) {
      case undefined:
        return null;
      case 'name':
        return (
          <FoundingLayout
            // Frame 960:186003 marks the stage of the visible name.
            stage={1}
            stages={{ label: SIGN_UP_TEXTS.stagesLabel, names: SIGN_UP_TEXTS.stages }}
          >
            <div className="founding__slot">
              <ClashCard
                headingRef={headingRef}
                member={question.member}
                taken={question.taken}
                name={name}
                problem={problem}
                failure={failure}
                busy={busy}
                onName={setName}
                onSave={() => {
                  save(question.member.person);
                }}
              />
            </div>
          </FoundingLayout>
        );
      case 'offer':
        return (
          <SignUp
            onDecline={leave}
            onDone={leave}
            onRegistered={onChanged}
            onFoundInstead={() => {
              onOfferAnswered();
              onFoundInstead();
            }}
          />
        );
    }
  };

  return (
    <>
      {card()}
      {/* Hidden, the window takes no focus and no screen reader reads it, and it keeps its
          fields. */}
      <ScreenCovered value={covered}>
        <div ref={behindRef} className="sign-up__behind" hidden={covered}>
          {children}
        </div>
      </ScreenCovered>
    </>
  );
}
