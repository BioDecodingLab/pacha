/**
 * The parts that the calibration puts on the consensus rule page, which is where UC-47 starts
 * (frame 53:3750): the button of its header, the card of its figures, its notices and dialogs,
 * and the two pages that take the rule page's place.
 */

import { type ReactNode, useEffect, useRef, useState } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import type { PersonId } from '../../api/current-person.tsx';
import { useLoaded } from '../../api/loaded.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import type { NameState } from '../consensus-rule/calls.ts';
import { CalibrationDialogs } from './CalibrationDialogs.tsx';
import { namesOf, readCounted, readPeople } from './calls.ts';
import { LearnedCard } from './LearnedCard.tsx';
import { ReportPage } from './ReportPage.tsx';
import { SavedPage } from './SavedPage.tsx';
import { TEXTS } from './texts.ts';
import { type CatchUp, useCalibration } from './use-calibration.ts';
import './calibration.css';

/** How long the page waits before it asks whether an accepted calibration counts. */
export const CALIBRATION_RETRY_MS = 5_000;

/** The parts that the rule page draws. */
export interface CalibrationSection {
  readonly action: ReactNode;
  readonly card: ReactNode;
  readonly notices: ReactNode;
  readonly dialogs: ReactNode;
  /** The page that takes the rule page's place, or null while the rule page shows. */
  readonly page: ReactNode | null;
}

/** Where the focus goes once the rule page shows again. */
type ReturnPoint = 'calibrate' | 'report';

/**
 * Builds the calibration's parts of the rule page.
 *
 * @param props - The coordinator, whether she is also an expert, the parameters of the rule in
 *   force, the names that the rule page read, how the page catches up with a newer version and
 *   how long to wait before asking again.
 * @returns The parts.
 */
export function useCalibrationSection({
  coordinator,
  expert,
  parameters,
  named,
  catchUp,
  retryMs = CALIBRATION_RETRY_MS,
}: {
  readonly coordinator: PersonId;
  /** Whether she also answers as an expert, whose batches the audit's fields must miss. */
  readonly expert: boolean;
  readonly catchUp: CatchUp;
  readonly parameters: components['schemas']['RuleParameters'];
  readonly named: NameState;
  readonly retryMs?: number;
}): CalibrationSection {
  const api = useLocalApi();
  const calibration = useCalibration(coordinator, retryMs, catchUp);
  const { flow } = calibration;
  const [reporting, setReporting] = useState(false);
  const people = useLoaded(
    async () => ({ kind: 'ready', value: await readPeople(api, coordinator) }),
    coordinator,
  );
  const counted = useLoaded(
    async () => readCounted(api, coordinator),
    `${coordinator}/${String(calibration.saves)}`,
  );
  const names = namesOf(
    people.kind === 'ready' ? people.value : new Map(),
    named,
    parameters.accepted_ranks,
  );

  const calibrateButton = useRef<HTMLButtonElement>(null);
  const reportButton = useRef<HTMLButtonElement>(null);
  const returnTo = useRef<ReturnPoint | null>(null);
  useEffect(() => {
    const target = returnTo.current === 'report' ? reportButton : calibrateButton;
    if (returnTo.current !== null && target.current !== null) {
      returnTo.current = null;
      target.current.focus();
    }
  });

  const species = (scientificName: string): string => {
    const known = named.kind === 'ready' ? [...named.value.species.values()] : [];
    const name = known.find((each) => each.scientificName === scientificName)?.name;
    return name === undefined ? scientificName : `${name} (${scientificName})`;
  };

  let page: ReactNode | null = null;
  if (reporting) {
    page = (
      <ReportPage
        coordinator={coordinator}
        context={{ names, species }}
        onBack={() => {
          returnTo.current = 'report';
          setReporting(false);
        }}
      />
    );
  } else if (flow.kind === 'saved') {
    page = (
      <SavedPage
        coordinator={coordinator}
        expert={expert}
        result={flow.result}
        names={names}
        line={parameters.audit_line}
        onDone={() => {
          returnTo.current = 'calibrate';
          calibration.dismiss();
        }}
      />
    );
  }

  const busy =
    flow.kind === 'asking' || flow.kind === 'waiting' || (flow.kind === 'review' && flow.sending);
  return {
    page,
    action: (
      <Button
        ref={calibrateButton}
        variant={ButtonVariant.Soft}
        icon={<Glyph name="sliders" />}
        busy={busy}
        onClick={calibration.calibrate}
      >
        {TEXTS.calibrate}
      </Button>
    ),
    card: (
      <LearnedCard
        coordinator={coordinator}
        preview={flow.kind === 'review' || flow.kind === 'waiting' ? flow.preview : undefined}
        counted={counted}
        names={names}
        line={parameters.audit_line}
        onDecide={
          flow.kind === 'review'
            ? () => {
                calibration.setOpen(true);
              }
            : undefined
        }
        onReport={() => {
          setReporting(true);
        }}
        reportRef={reportButton}
      />
    ),
    notices: <Notices calibration={calibration} />,
    dialogs: (
      <CalibrationDialogs
        calibration={calibration}
        names={names}
        line={parameters.audit_line}
        opener={calibrateButton}
      />
    ),
  };
}

function Notices({
  calibration,
}: {
  readonly calibration: ReturnType<typeof useCalibration>;
}): ReactNode {
  const { flow } = calibration;
  switch (flow.kind) {
    case 'asking':
      return (
        <p className="calibration-note" role="status">
          {TEXTS.calculating}
        </p>
      );
    case 'failed':
      return (
        <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />} role="alert">
          {flow.message}
        </Banner>
      );
    case 'waiting': {
      const words = flow.unread ? TEXTS.unread : TEXTS.waiting;
      return (
        <div className="calibration-notice">
          <Banner tone={BannerTone.Warning} icon={<Glyph name="clock" />} role="alert">
            <strong>{words.title}. </strong>
            {words.text}
          </Banner>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="arrows-clockwise" />}
            onClick={calibration.readAgain}
          >
            {TEXTS.waiting.readAgain}
          </Button>
        </div>
      );
    }
    case 'declined':
      return (
        <div className="calibration-notice">
          <Banner tone={BannerTone.Info} icon={<Glyph name="info" />} role="status">
            {TEXTS.declined}
          </Banner>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="check" />}
            onClick={calibration.dismiss}
          >
            {TEXTS.understood}
          </Button>
        </div>
      );
    default:
      return null;
  }
}
