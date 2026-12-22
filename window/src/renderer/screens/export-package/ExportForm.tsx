/**
 * The form of UC-11 main step 1, as frame 58:5368 draws it: the card of what the package holds,
 * the card of its metadata and the button that starts the check (D-1117).
 *
 * The form holds no state of its own: the screen passes the choices and the errors, so the stage
 * of the export decides what the form shows. Every rule of the package belongs to the core.
 */

import type { ReactNode } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import { Button, ButtonSize, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { SegmentedControl } from '../../components/SegmentedControl.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { Switch } from '../../components/Switch.tsx';
import { TextField } from '../../components/TextField.tsx';
import { type Loaded } from './calls.ts';
import { EVIDENCE_LEVELS, type ExportChoices, FieldKey, locksThePackage } from './export-form.ts';
import type { Errors } from './problems.ts';
import { ScopeField } from './ScopeField.tsx';
import {
  authorsText,
  canSaveDefaults,
  designText,
  licenceOptions,
  type SurveyFacts,
} from './scope-view.ts';
import type { DefaultLicences, Setup } from './use-export-reads.ts';
import { useSurveyFacts } from './use-export-reads.ts';
import { EVIDENCE_TEXTS, TEXTS } from './texts.ts';

import './export-package.css';

/** What the form shows and does. */
export interface ExportFormProps {
  /** The coordinator, whose reads of the surveys the form makes. */
  readonly member: PersonId;
  /** The surveys to choose from, and the default licences in force. */
  readonly setup: Setup;
  /** The licences that the organisation set, which a save of the defaults replaces. */
  readonly defaults: DefaultLicences;
  /** What she chose. */
  readonly choices: ExportChoices;
  /** Called with the new choices at each change. */
  readonly onChange: (choices: ExportChoices) => void;
  /** What to correct, under the fields that hold it. */
  readonly errors: Errors;
  /** Whether the check of the request is under way. */
  readonly busy: boolean;
  /** Called when she asks for the package: the button or Enter in a field. */
  readonly onProduce: () => void;
  /** Called when she asks to keep the two licences as the organisation's defaults (V4). */
  readonly onSaveDefaults: () => void;
}

function IncludesCard(): ReactNode {
  return (
    <section className="export__includes" aria-label={TEXTS.includesLabel}>
      <div className="export__includes-group">
        <h2 className="export__includes-title">
          <span className="export__includes-glyph export__includes-glyph--yes" aria-hidden="true">
            <Glyph name="check-circle" />
          </span>
          {TEXTS.includesTitle}
        </h2>
        <ul className="export__list">
          {TEXTS.includes.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </div>
      <div className="export__includes-group export__includes-group--wide">
        <h2 className="export__includes-title">
          <span className="export__includes-glyph export__includes-glyph--no" aria-hidden="true">
            <Glyph name="prohibit" />
          </span>
          {TEXTS.excludesTitle}
        </h2>
        <div className="export__columns-of-lists">
          {[TEXTS.excludesFirst, TEXTS.excludesSecond].map((lines) => (
            <ul key={lines[0]} className="export__list">
              {lines.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          ))}
        </div>
      </div>
    </section>
  );
}

// The error that a field shows, or none while the field holds no error.
function errorOf(
  message: string | undefined,
): { readonly kind: 'error'; readonly message: string } | undefined {
  return message === undefined ? undefined : { kind: 'error', message };
}

/**
 * Draws the form.
 *
 * @param props - The coordinator, the setup, the choices, the errors and the handlers.
 * @returns The form, whose Enter key and button both ask for the package.
 */
export function ExportForm({
  member,
  setup,
  defaults,
  choices,
  onChange,
  errors,
  busy,
  onProduce,
  onSaveDefaults,
}: ExportFormProps): ReactNode {
  const facts: Loaded<readonly SurveyFacts[]> = useSurveyFacts(member, choices.surveys);
  const surveys = facts.kind === 'ready' ? facts.value : [];
  const factsFailure = facts.kind === 'failed' ? facts.message : undefined;
  const set = <K extends keyof ExportChoices>(key: K, value: ExportChoices[K]): void => {
    onChange({ ...choices, [key]: value });
  };
  const locked = locksThePackage(choices);
  return (
    <form
      className="export__form"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        onProduce();
      }}
    >
      <IncludesCard />
      <div className="export__columns">
        <section className="export__card export__area-content" aria-label={TEXTS.contentTitle}>
          <CardHeader
            title={TEXTS.contentTitle}
            icon={<Glyph name="upload" />}
            iconTone={TileTone.Success}
            headingLevel={2}
          />
          <ScopeField
            surveys={setup.surveys}
            chosen={choices.surveys}
            onChange={(chosen) => {
              set('surveys', chosen);
            }}
            check={errorOf(errors.fields[FieldKey.Scope])}
          />
          <p className="export__note">{TEXTS.scopeNote}</p>
          <div className="export__group">
            {/* The control below names itself by the same words, so a screen reader hears them once. */}
            <span className="field__label" aria-hidden="true">
              {TEXTS.evidence}
            </span>
            <SegmentedControl
              label={TEXTS.evidence}
              options={EVIDENCE_LEVELS.map((level) => ({
                value: level,
                label: EVIDENCE_TEXTS[level].option,
              }))}
              value={choices.evidence}
              onValueChange={(level) => {
                set('evidence', level);
              }}
            />
            <p className="export__note">{TEXTS.evidenceNote}</p>
          </div>
          <Switch
            label={TEXTS.files}
            checked={choices.files}
            onCheckedChange={(on) => {
              set('files', on);
            }}
          />
          <Switch
            label={TEXTS.peopleFiles}
            checked={choices.peopleFiles}
            onCheckedChange={(on) => {
              set('peopleFiles', on);
            }}
          />
          <p className="export__note">{TEXTS.peopleFilesNote}</p>
          {errors.fields[FieldKey.PeopleFiles] === undefined ? null : (
            // The screen moves the focus here when this is the field in error.
            <p className="export__error" role="alert" tabIndex={-1}>
              {errors.fields[FieldKey.PeopleFiles]}
            </p>
          )}
          <Switch
            label={TEXTS.exactPlaces}
            checked={choices.exactPlaces}
            onCheckedChange={(on) => {
              set('exactPlaces', on);
            }}
          />
          <p className="export__note">{TEXTS.lockNote}</p>
          {locked ? (
            <TextField
              label={TEXTS.password}
              hint={TEXTS.passwordHint}
              type="password"
              autoComplete="new-password"
              value={choices.password}
              onChange={(event) => {
                set('password', event.target.value);
              }}
              check={errorOf(errors.fields[FieldKey.Password])}
            />
          ) : null}
        </section>
        <section className="export__card export__area-metadata" aria-label={TEXTS.metadataTitle}>
          <CardHeader
            title={TEXTS.metadataTitle}
            icon={<Glyph name="seal-check" />}
            iconTone={TileTone.Warning}
            headingLevel={2}
          />
          <TextField
            label={TEXTS.title}
            value={choices.title}
            autoComplete="off"
            onChange={(event) => {
              set('title', event.target.value);
            }}
            check={errorOf(errors.fields[FieldKey.Title])}
          />
          <TextField
            label={TEXTS.authors}
            hint={TEXTS.authorsHint}
            readOnly
            value={authorsText(surveys)}
            placeholder={TEXTS.authorsPlaceholder}
            check={errorOf(factsFailure ?? errors.fields[FieldKey.Authors])}
          />
          <TextField
            label={TEXTS.design}
            hint={TEXTS.designHint}
            readOnly
            value={designText(surveys)}
            placeholder={TEXTS.designPlaceholder}
            check={errorOf(errors.fields[FieldKey.Design])}
          />
          <SelectField
            label={TEXTS.dataLicence}
            options={licenceOptions(choices.dataLicence, defaults.data_licence)}
            value={choices.dataLicence === '' ? undefined : choices.dataLicence}
            onValueChange={(licence) => {
              set('dataLicence', licence);
            }}
            placeholder={TEXTS.licencePlaceholder}
            check={errorOf(errors.fields[FieldKey.DataLicence])}
          />
          <SelectField
            label={TEXTS.mediaLicence}
            options={licenceOptions(choices.mediaLicence, defaults.media_licence)}
            value={choices.mediaLicence === '' ? undefined : choices.mediaLicence}
            onValueChange={(licence) => {
              set('mediaLicence', licence);
            }}
            placeholder={TEXTS.licencePlaceholder}
            check={errorOf(errors.fields[FieldKey.MediaLicence])}
          />
          <div className="export__defaults">
            <Button
              variant={ButtonVariant.Text}
              icon={<Glyph name="check" />}
              disabled={!canSaveDefaults(choices.dataLicence, choices.mediaLicence, defaults)}
              onClick={onSaveDefaults}
            >
              {TEXTS.saveDefaults}
            </Button>
          </div>
          <TextField
            label={TEXTS.destination}
            hint={TEXTS.destinationHint}
            icon={<Glyph name="folder-open" />}
            placeholder={TEXTS.destinationExample}
            autoComplete="off"
            spellCheck={false}
            value={choices.destination}
            onChange={(event) => {
              set('destination', event.target.value);
            }}
            check={errorOf(errors.fields[FieldKey.Destination])}
          />
        </section>
        {/* The button comes after both cards in the reading order, so a keyboard asks for the
            package only after the metadata, and the grid puts it under the first card. */}
        <div className="export__area-submit">
          <Button
            variant={ButtonVariant.Primary}
            size={ButtonSize.Large}
            type="submit"
            icon={<Glyph name="upload" />}
            busy={busy}
          >
            {TEXTS.produce}
          </Button>
        </div>
      </div>
    </form>
  );
}
