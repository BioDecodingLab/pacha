/**
 * The page «Calibración guardada» of UC-47 main.4 (frame 895:120416): the fields judged again
 * and the disagreements that the audit sends to review.
 */

import { type ReactNode, useEffect, useRef } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import type { PersonId } from '../../api/current-person.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { Glyph } from '../../components/icons.tsx';
import { PageHeader } from '../../components/PageHeader.tsx';
import { AuditList } from './AuditList.tsx';
import type { CalibrationNames } from './calls.ts';
import { ChangeList } from './ChangeList.tsx';
import { TEXTS } from './texts.ts';
import { percentDown } from '../consensus-rule/rule-view.ts';

type Result = components['schemas']['CalibrationResult'];

/**
 * Draws the saved calibration.
 *
 * @param props - The person who reads, whether she is also an expert, the result, the names,
 *   the audit line and the way back.
 * @returns The page, which takes the focus when it appears.
 */
export function SavedPage({
  coordinator,
  expert,
  result,
  names,
  line,
  onDone,
}: {
  readonly coordinator: PersonId;
  readonly expert: boolean;
  readonly result: Result;
  readonly names: CalibrationNames;
  readonly line: number;
  readonly onDone: () => void;
}): ReactNode {
  const page = useRef<HTMLDivElement>(null);
  useEffect(() => {
    page.current?.focus();
  }, []);
  const { saved } = TEXTS;
  const changed = result.became_final.length + result.stopped_being_final.length;
  return (
    <div className="calibration-page" ref={page} tabIndex={-1}>
      <PageHeader
        title={saved.title}
        description={saved.description(
          result.signed_by,
          result.replaces !== null,
          result.rule_version,
        )}
        actions={
          <Button variant={ButtonVariant.Primary} icon={<Glyph name="check" />} onClick={onDone}>
            {TEXTS.understood}
          </Button>
        }
      />
      <div className="calibration-columns">
        <section className="rule-card" aria-label={saved.judged}>
          <CardHeader
            title={saved.judged}
            subtitle={saved.judgedNote}
            icon={<Glyph name="sliders" />}
            iconTone={TileTone.Success}
          />
          {changed === 0 ? (
            <p className="calibration-note">{saved.noChanges}</p>
          ) : (
            <>
              <ChangeList
                changes={result.became_final}
                words={(change) => TEXTS.change.became(percentDown(change.sureness))}
              />
              <ChangeList changes={result.stopped_being_final} words={() => TEXTS.change.stopped} />
              <p className="calibration-note">{saved.told}</p>
            </>
          )}
        </section>
        <section className="rule-card" aria-label={saved.audit}>
          <CardHeader
            title={saved.audit}
            subtitle={saved.auditNote}
            icon={<Glyph name="users" />}
            iconTone={TileTone.Violet}
          />
          {result.disagreements.length === 0 ? (
            <p className="calibration-note">{saved.noDisagreements}</p>
          ) : (
            <>
              <p className="calibration-note">{saved.toReview(result.disagreements.length)}</p>
              <AuditList
                coordinator={coordinator}
                findings={result.disagreements}
                names={names}
                line={line}
                // Only the record of what she saw keeps the fields out of an expert's batches,
                // so the page promises it once that record stands (D-782, UC-47 main.4).
                opened={expert ? <p className="calibration-note">{saved.notYourBatches}</p> : null}
              />
              <p className="calibration-note">{saved.restricted}</p>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
