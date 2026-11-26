/**
 * The cards of the files that an import sets apart, and of the two changes that another
 * computer makes while she imports.
 *
 * Step 2 lists the files without a readable time (UC-14 E5), of another camera (E7), with one
 * name (E10) and already under another deployment (E11), and asks about an arrival photo (E19).
 * Step 3 shows the files that another computer's import recorded (E16) and a deployment that
 * changed meanwhile (E17). The cards follow Figma frames 237:36392, 237:36826, 237:37477,
 * 237:37694, 886:117080 and 886:117331 (D-1117); no frame draws E19, so its card takes the parts
 * of the preview's cards.
 */

import type { ReactNode } from 'react';

import type { components } from '../../../shared/api/schema.ts';
import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { momentLabel } from './format.ts';
import type { RecordedElsewhere } from './import-flow.ts';
import {
  ARRIVAL,
  CHANGED,
  ELSEWHERE,
  OTHER_CAMERA,
  OTHER_DEPLOYMENT,
  SAME_NAME,
  SET_APART,
  WITHOUT_TIME,
} from './texts.ts';

type Schemas = components['schemas'];

// A card lists at most this many files, because a card of 212 files from another camera would
// push the confirmation out of sight; the rest are counted.
const LISTED_FILES = 12;

/** The names of a card's files, at most twelve, then how many more. */
function FileNames({ names }: { readonly names: readonly string[] }): ReactNode {
  const rest = names.length - LISTED_FILES;
  return (
    <ul className="import-files__list">
      {names.slice(0, LISTED_FILES).map((name) => (
        <li key={name}>{name}</li>
      ))}
      {rest > 0 ? <li className="import-files__more">{SET_APART.more(rest)}</li> : null}
    </ul>
  );
}

/** Two or more answers to one question, the chosen one pressed, as the E2 card draws them. */
function Answers({
  question,
  id,
  answers,
  busy,
}: {
  readonly question: string;
  readonly id: string;
  readonly answers: readonly {
    readonly label: string;
    readonly chosen: boolean;
    readonly onChoose: () => void;
  }[];
  readonly busy: boolean;
}): ReactNode {
  return (
    <div className="import-question" role="group" aria-labelledby={id}>
      <p className="import-question__text" id={id}>
        {question}
      </p>
      {answers.map(({ label, chosen, onChoose }) => (
        <Button
          key={label}
          variant={ButtonVariant.Soft}
          size={ButtonSize.Medium}
          icon={chosen ? <Glyph name="check" /> : undefined}
          aria-pressed={chosen}
          disabled={busy}
          onClick={() => {
            if (!chosen) {
              onChoose();
            }
          }}
        >
          {label}
        </Button>
      ))}
    </div>
  );
}

/** What the card of the files without a readable time shows and offers. */
export interface WithoutTimeCardProps {
  /** The files that carry no readable time (UC-14 E5.1). */
  readonly files: readonly Schemas['FileView'][];
  /** The card's name. */
  readonly card: string;
  /** Her answer, until she gives none. */
  readonly choice: Schemas['FilesWithoutTimeChoice'] | undefined;
  /** Records her answer. */
  readonly onChoose: (choice: Schemas['FilesWithoutTimeChoice']) => void;
}

/**
 * Lists the files without a readable time and asks what PACHA does with them (UC-14 E5).
 *
 * @param props - The files and her answer.
 * @returns The card.
 */
export function WithoutTimeCard({
  files,
  card,
  choice,
  onChoose,
}: WithoutTimeCardProps): ReactNode {
  return (
    <section className="import-card" aria-label={WITHOUT_TIME.title}>
      <CardHeader
        title={WITHOUT_TIME.title}
        subtitle={WITHOUT_TIME.subtitle(files.length, card)}
        icon={<Glyph name="clock" />}
        iconTone={TileTone.Warning}
      />
      <FileNames names={files.map(({ file_name }) => file_name)} />
      <p className="import-card__body">{WITHOUT_TIME.body}</p>
      <Answers
        question={WITHOUT_TIME.question}
        id="import-without-time-question"
        busy={false}
        answers={[
          {
            label: WITHOUT_TIME.importThem,
            chosen: choice === 'ImportWithFileSystemDate',
            onChoose: () => {
              onChoose('ImportWithFileSystemDate');
            },
          },
          {
            label: WITHOUT_TIME.leaveOut,
            chosen: choice === 'LeaveOut',
            onChoose: () => {
              onChoose('LeaveOut');
            },
          },
        ]}
      />
      {choice === undefined ? null : (
        <p className="import-card__note" role="status">
          {choice === 'LeaveOut' ? WITHOUT_TIME.leaveOutChosen : WITHOUT_TIME.importChosen}
        </p>
      )}
    </section>
  );
}

/** What the card of the files of another camera shows and offers. */
export interface OtherCameraCardProps {
  /** The files whose serial number names another camera (UC-14 E7.1). */
  readonly files: readonly Schemas['FileView'][];
  /** One visit per deployment of another camera among the card's visits. */
  readonly options: readonly Schemas['CardVisit'][];
  /** The deployment where she placed them, if she placed them. */
  readonly placedIn: string | undefined;
  /** Whether a reading is under way, which disables the choice. */
  readonly busy: boolean;
  /** Places the files in a deployment, and PACHA reads the card again (UC-14 E7.2, E7.3). */
  readonly onPlace: (deployment: string) => void;
}

/**
 * Lists the files of another camera and asks which deployment they belong to (UC-14 E7).
 *
 * @param props - The files, the deployments she may choose and her answer.
 * @returns The card.
 */
export function OtherCameraCard({
  files,
  options,
  placedIn,
  busy,
  onPlace,
}: OtherCameraCardProps): ReactNode {
  return (
    <section className="import-card" aria-label={OTHER_CAMERA.title}>
      <CardHeader
        title={OTHER_CAMERA.title}
        subtitle={OTHER_CAMERA.subtitle(files.length)}
        icon={<Glyph name="camera" />}
        iconTone={TileTone.Warning}
      />
      <FileNames names={files.map(({ file_name }) => file_name)} />
      <p className="import-card__note">{OTHER_CAMERA.method}</p>
      {options.length === 0 ? (
        <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
          {OTHER_CAMERA.nowhere}
        </Banner>
      ) : (
        <Answers
          question={OTHER_CAMERA.question}
          id="import-other-camera-question"
          busy={busy}
          answers={options.map((visit) => ({
            label: OTHER_CAMERA.option(visit.station, visit.moment),
            chosen: visit.deployment === placedIn,
            onChoose: () => {
              onPlace(visit.deployment);
            },
          }))}
        />
      )}
      {placedIn === undefined ? null : (
        <p className="import-card__note" role="status">
          {OTHER_CAMERA.placed}
        </p>
      )}
    </section>
  );
}

/**
 * Shows the files that share a name, told apart by their time and size (UC-14 E10).
 *
 * The card asks nothing: PACHA imports every file, since the fingerprint names the medium.
 *
 * @param props - The names and their files.
 * @returns The card.
 */
export function SameNameCard({
  groups,
}: {
  readonly groups: readonly Schemas['SameNameFiles'][];
}): ReactNode {
  return (
    <section className="import-card" aria-label={SAME_NAME.title}>
      <CardHeader
        title={SAME_NAME.title}
        subtitle={SAME_NAME.subtitle}
        icon={<Glyph name="warning" />}
        iconTone={TileTone.Warning}
      />
      <dl className="import-same-name">
        {groups.map(({ file_name, files }) => (
          <div key={file_name} className="import-same-name__group">
            <dt className="import-card__label">{file_name}</dt>
            {files.map(({ file, time, size_bytes }) => (
              <dd key={file} className="import-same-name__file">
                {SAME_NAME.file(time, size_bytes)}
              </dd>
            ))}
          </div>
        ))}
      </dl>
    </section>
  );
}

/** What the card of the files already under another deployment shows and offers. */
export interface OtherDeploymentCardProps {
  /** The files that PACHA already holds under another deployment (UC-14 E11.1). */
  readonly files: readonly Schemas['FileInOtherDeployment'][];
  /** Whether she left them out. */
  readonly leftOut: boolean;
  /** Leaves them out (UC-14 E11.2). */
  readonly onLeaveOut: () => void;
}

/**
 * Lists the files already under another deployment, with that deployment (UC-14 E11).
 *
 * Moving them is another flow (UC-14 V3), so the card offers only to leave them out.
 *
 * @param props - The files and her answer.
 * @returns The card.
 */
export function OtherDeploymentCard({
  files,
  leftOut,
  onLeaveOut,
}: OtherDeploymentCardProps): ReactNode {
  const groups = new Map<string, Schemas['FileInOtherDeployment'][]>();
  for (const file of files) {
    groups.set(file.deployment, [...(groups.get(file.deployment) ?? []), file]);
  }
  return (
    <section className="import-card" aria-label={OTHER_DEPLOYMENT.title}>
      <CardHeader
        title={OTHER_DEPLOYMENT.title}
        subtitle={OTHER_DEPLOYMENT.subtitle(files.length)}
        icon={<Glyph name="warning" />}
        iconTone={TileTone.Warning}
      />
      {[...groups.values()].map((group) => {
        const [first] = group;
        return first === undefined ? null : (
          <div key={first.deployment} className="import-files">
            <h3 className="import-card__label">
              {OTHER_DEPLOYMENT.group(group.length, first.code, first.survey_name)}
            </h3>
            <FileNames names={group.map(({ file }) => file.file_name)} />
          </div>
        );
      })}
      <div className="import-actions">
        <Button
          variant={ButtonVariant.Soft}
          size={ButtonSize.Medium}
          icon={leftOut ? <Glyph name="check" /> : undefined}
          aria-pressed={leftOut}
          onClick={() => {
            if (!leftOut) {
              onLeaveOut();
            }
          }}
        >
          {OTHER_DEPLOYMENT.leaveOut}
        </Button>
      </div>
      {leftOut ? (
        <p className="import-card__note" role="status">
          {OTHER_DEPLOYMENT.leftOut}
        </p>
      ) : null}
    </section>
  );
}

/** What the question on an arrival photo shows and offers. */
export interface ArrivalPhotoCardProps {
  /** The arrival photo, with the camera's time and the visit's (UC-14 E19.1). */
  readonly question: Schemas['ArrivalPhotoQuestion'];
  /** Whether a reading is under way, which disables the answers. */
  readonly busy: boolean;
  /** Gives her answer, and PACHA reads the card again (UC-14 E19.2 to E19.4). */
  readonly onAnswer: (showsTeam: boolean) => void;
}

/**
 * Shows an arrival photo beside the visit's time and asks whether it shows the team arriving.
 *
 * @param props - The question.
 * @returns The card.
 */
export function ArrivalPhotoCard({ question, busy, onAnswer }: ArrivalPhotoCardProps): ReactNode {
  const photo = question.arrival_photo.split(/[\\/]/).at(-1) ?? question.arrival_photo;
  return (
    <section className="import-card import-card--warning" aria-label={ARRIVAL.title}>
      <CardHeader
        title={ARRIVAL.title}
        subtitle={ARRIVAL.subtitle(question.visit_time)}
        icon={<Glyph name="clock" />}
        iconTone={TileTone.Warning}
      />
      <dl className="import-facts">
        <dt>{ARRIVAL.photo}</dt>
        <dd>{photo}</dd>
        <dt>{ARRIVAL.camera}</dt>
        <dd>{momentLabel(question.camera_time)}</dd>
        <dt>{ARRIVAL.visit}</dt>
        <dd>{momentLabel(question.visit_time)}</dd>
      </dl>
      <p className="import-card__note">{ARRIVAL.method}</p>
      <div className="import-actions">
        <Button
          variant={ButtonVariant.Soft}
          size={ButtonSize.Medium}
          disabled={busy}
          onClick={() => {
            onAnswer(true);
          }}
        >
          {ARRIVAL.yes}
        </Button>
        <Button
          variant={ButtonVariant.Soft}
          size={ButtonSize.Medium}
          disabled={busy}
          onClick={() => {
            onAnswer(false);
          }}
        >
          {ARRIVAL.no}
        </Button>
      </div>
    </section>
  );
}

/** What the cards of another computer's import show. */
export interface ElsewhereCardsProps {
  /** The files that the other import recorded, summed up. */
  readonly summary: RecordedElsewhere;
  /** The files the card holds, as the preview counted them. */
  readonly total: number;
  /** The card's name. */
  readonly card: string;
}

/**
 * Shows the files that another computer's import of the same card recorded (UC-14 E16.1).
 *
 * @param props - The summary, the card's file count and its name.
 * @returns The band and the two cards.
 */
export function ElsewhereCards({ summary, total, card }: ElsewhereCardsProps): ReactNode {
  const { count, who, first, last } = summary;
  return (
    <>
      <Banner tone={BannerTone.Warning} icon={<Glyph name="stack" />}>
        {ELSEWHERE.band(count, total, card, who, first, last)}
      </Banner>
      <div className="import-result">
        <section className="import-card" aria-label={ELSEWHERE.title}>
          <CardHeader
            title={ELSEWHERE.title}
            subtitle={ELSEWHERE.subtitle}
            icon={<Glyph name="stack" />}
            iconTone={TileTone.Warning}
          />
          <dl className="import-facts import-facts--strong-values">
            <dt>{ELSEWHERE.files}</dt>
            <dd>{ELSEWHERE.filesValue(count, total)}</dd>
            <dt>{ELSEWHERE.who}</dt>
            <dd>{ELSEWHERE.whoValue(who)}</dd>
            <dt>{ELSEWHERE.from}</dt>
            <dd>{ELSEWHERE.fromValue}</dd>
            <dt>{ELSEWHERE.when}</dt>
            <dd>{ELSEWHERE.whenValue(first, last)}</dd>
          </dl>
        </section>
        <section className="import-card" aria-label={ELSEWHERE.how}>
          <CardHeader
            title={ELSEWHERE.how}
            subtitle={ELSEWHERE.howSubtitle}
            icon={<Glyph name="list-checks" />}
            iconTone={TileTone.Warning}
          />
          <p className="import-card__body">{ELSEWHERE.howFingerprint}</p>
          <p className="import-card__body">{ELSEWHERE.howGroup}</p>
          <p className="import-card__body">{ELSEWHERE.howCancel}</p>
        </section>
      </div>
    </>
  );
}

/** What the card of a deployment changed meanwhile shows and offers. */
export interface ChangedCardsProps {
  /** The deployment as it is now (UC-14 E17.1). */
  readonly status: Schemas['DeploymentStatus'];
  /** The card's name. */
  readonly card: string;
  /** Whether a call is under way, which disables the acts. */
  readonly busy: boolean;
  /** Restores the deleted deployment, then PACHA reads the card again (UC-13 V10). */
  readonly onRestore: () => void;
  /** Returns to step 2 to choose another visit and its deployment. */
  readonly onChooseAnother: () => void;
  /** Reads the card again once she corrected the deployment's dates. */
  readonly onReadAgain: () => void;
}

/**
 * Shows the deployment as it is now and what she can do with it (UC-14 E17).
 *
 * @param props - The deployment and her acts.
 * @returns The band and the card.
 */
export function ChangedCards({
  status,
  card,
  busy,
  onRestore,
  onChooseAnother,
  onReadAgain,
}: ChangedCardsProps): ReactNode {
  return (
    <>
      <Banner
        tone={BannerTone.Warning}
        icon={<Glyph name={status.deleted ? 'trash' : 'calendar'} />}
      >
        {status.deleted
          ? CHANGED.deleted(status.code, card)
          : CHANGED.dates(status.code, status.start, status.end, card)}
      </Banner>
      <section className="import-card" aria-label={CHANGED.card}>
        <CardHeader
          title={CHANGED.card}
          subtitle={CHANGED.cardSubtitle(status.code)}
          icon={<Glyph name="flag" />}
          iconTone={TileTone.Warning}
        />
        <div className="import-actions">
          <Button
            variant={ButtonVariant.Primary}
            icon={<Glyph name="arrows-clockwise" />}
            busy={busy}
            disabled={busy}
            onClick={status.deleted ? onRestore : onReadAgain}
          >
            {status.deleted ? CHANGED.restore : CHANGED.readAgain}
          </Button>
          <Button
            variant={ButtonVariant.Soft}
            icon={<Glyph name="flag" />}
            disabled={busy}
            onClick={onChooseAnother}
          >
            {CHANGED.another}
          </Button>
        </div>
        {status.deleted ? null : <p className="import-card__note">{CHANGED.datesNote}</p>}
        <p className="import-card__note">{CHANGED.note}</p>
      </section>
    </>
  );
}
