/**
 * The card «Colaboradores» of a survey's page, where a coordinator adds and removes contributors
 * (UC-35 main-update, step 1, D-607).
 *
 * Each act saves at once. `update_survey` replaces the whole list, by the arbiter's ruling of
 * 15 December 2026, reopenable under D-1114. An act therefore sends the list that the page read,
 * changed by one contributor. The card takes no second act until the page has read the survey
 * again: the core counts her own save as seen, and would accept the older list and undo the first
 * act.
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { CallOutcome } from '../../api/local-api.ts';
import { ContributorsEditor } from './ContributorsEditor.tsx';
import { failureText } from './loading.ts';
import {
  FailureBanner,
  MeanwhileBanner,
  noChanges,
  type SurveyDetail,
  updateRefusal,
} from './SurveyDialogs.tsx';
import { type ChosenContributor, keptContributor } from './survey-view.ts';
import { TEXTS } from './texts.ts';

/** What the card needs from the survey's page. */
export interface SurveyContributorsProps {
  /** The coordinator who acts. */
  readonly member: PersonId;
  /** The survey on show. */
  readonly survey: SurveyDetail;
  /** Whether the survey on show was read before the latest act, so that act may be missing. */
  readonly stale: boolean;
  /** How many acts of a dialog have succeeded, which outdates the card's last refusal. */
  readonly dialogSaves: number;
  /** Receives the notice of a saved change, and makes the page read the survey again. */
  readonly onSaved: (notice: string) => void;
  /** Tells the screen that someone else changed the survey, so the page reads it again. */
  readonly onSurveyChanged: () => void;
  /** Receives the words of a save that failed after she left the survey's page. */
  readonly onUnseenFailure: (notice: string) => void;
}

/**
 * Draws the editor of a survey's contributors and saves each change through the core.
 *
 * When someone else changed the survey meanwhile, nothing is saved, the page reads the survey as
 * it is now and the card says so (UC-35 E5). Every other failure shows its reason. A save that
 * ends badly after she left the page says so in a brief notice, as a saved one does.
 *
 * @param props - The coordinator, the survey and what the page does after an act.
 * @returns The chips, the fields that add a contributor and the outcome of the last act.
 */
export function SurveyContributors({
  member,
  survey,
  stale,
  dialogSaves,
  onSaved,
  onSurveyChanged,
  onUnseenFailure,
}: SurveyContributorsProps): ReactNode {
  const api = useLocalApi();
  const [saving, setSaving] = useState(false);
  const [meanwhile, setMeanwhile] = useState<string | undefined>(undefined);
  const [failure, setFailure] = useState<string | undefined>(undefined);
  const kept = survey.contributors.map((contributor) =>
    keptContributor(contributor, TEXTS.unnamedAccount),
  );
  // A dialog that saved the survey shows it as it is now, so an older refusal would mislead.
  const [seenDialogSaves, setSeenDialogSaves] = useState(dialogSaves);
  if (seenDialogSaves !== dialogSaves) {
    setSeenDialogSaves(dialogSaves);
    setMeanwhile(undefined);
    setFailure(undefined);
  }
  // She may leave the page while a save runs, and the card goes before the save ends.
  const onPage = useRef(true);
  useEffect(() => {
    onPage.current = true;
    return () => {
      onPage.current = false;
    };
  }, []);

  const save = async (
    list: readonly ChosenContributor[],
    notice: string,
    accept: () => void,
    refocus: () => void,
  ): Promise<void> => {
    setSaving(true);
    setMeanwhile(undefined);
    setFailure(undefined);
    const saved = await api.call('/field_register/update_survey', {
      member,
      survey: survey.survey,
      changes: { ...noChanges(), contributors: list.map((chosen) => chosen.entry) },
      // A change of contributors moves no trap-night, so no warning of UC-35 E3 applies.
      warning_confirmed: false,
    });
    setSaving(false);
    if (saved.outcome === CallOutcome.Done) {
      accept();
      onSaved(notice);
      return;
    }
    const meanwhileChanged = updateRefusal(saved) === 'SurveyEditedMeanwhile';
    const reason = meanwhileChanged ? TEXTS.editedMeanwhileDialog : failureText(saved);
    if (meanwhileChanged) {
      // The new list may drop or turn off the button that holds the focus.
      refocus();
      onSurveyChanged();
    }
    if (!onPage.current) {
      onUnseenFailure(TEXTS.contributorsNotSaved(survey.name, reason));
    } else if (meanwhileChanged) {
      setMeanwhile(reason);
    } else {
      setFailure(reason);
    }
  };

  return (
    <div className="survey-card-contributors">
      <MeanwhileBanner message={meanwhile} />
      <ContributorsEditor
        member={member}
        contributors={kept}
        busy={saving || stale}
        emptyText={TEXTS.noContributors}
        legendHidden
        onAdd={(added, accept, refocus) => {
          const notice = TEXTS.contributorAdded(added.name, survey.name);
          void save([...kept, added], notice, accept, refocus);
        }}
        onRemove={(removed, accept, refocus) => {
          void save(
            kept.filter((chosen) => chosen !== removed),
            TEXTS.contributorRemoved(removed.name, survey.name),
            accept,
            refocus,
          );
        }}
      />
      {/* A live region that stays on the page, so a screen reader hears the save start. */}
      <p role="status" className={saving ? 'surveys__text' : 'visually-hidden'}>
        {saving ? TEXTS.savingContributors : ''}
      </p>
      <FailureBanner message={failure} />
    </div>
  );
}
