/**
 * The dialogs that create and change an individual (UC-49 main.create, main.update, V2, V4, E1,
 * E3, E5 and E7). The frames are «Nuevo individuo» and the edit state of the detail page.
 */

import { type ReactNode, type SyntheticEvent, useRef, useState } from 'react';

import type { PersonId } from '../../api/current-person.tsx';
import type { Loaded } from '../../api/loaded.ts';
import { CallOutcome } from '../../api/local-api.ts';
import { useLocalApi } from '../../api/LocalApiContext.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { FrameDialog } from '../../components/FrameDialog.tsx';
import { Glyph } from '../../components/icons.tsx';
import { SelectField } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { exceptionOf, failureText } from './calls.ts';
import {
  changeOf,
  checkedPhoto,
  type IndividualView,
  photosOfFlank,
  type SpeciesGroup,
  uploadsOf,
} from './catalogue-view.ts';
import { Characteristics } from './Characteristics.tsx';
import { MediumPhoto } from './MediumPhoto.tsx';
import { PhotoChooser } from './PhotoChooser.tsx';
import type { PhotoTools } from './photo-tools.ts';
import { FLANKS, type Flank, type IndividualState, TEXTS } from './texts.ts';

type Files = Partial<Record<Flank, string>>;

const withFile = (files: Files, flank: Flank, path: string | undefined): Files => {
  const others = Object.fromEntries(Object.entries(files).filter(([side]) => side !== flank));
  return path === undefined ? others : { ...others, [flank]: path };
};

// The flanks whose file the window still decodes; «Guardar» waits for them, since a save made
// meanwhile would leave the photo out.
function useReadings() {
  const [reading, setReading] = useState<readonly Flank[]>([]);
  const note = (flank: Flank, started: boolean): void => {
    setReading((current) => {
      const others = current.filter((each) => each !== flank);
      return started ? [...others, flank] : others;
    });
  };
  return { reading: reading.length > 0, note };
}

function Actions({
  busy,
  onClose,
}: {
  readonly busy: boolean;
  readonly onClose: () => void;
}): ReactNode {
  return (
    <div className="individual-form__actions">
      <Button variant={ButtonVariant.Soft} icon={<Glyph name="close" />} onClick={onClose}>
        {TEXTS.cancel}
      </Button>
      <Button
        variant={ButtonVariant.Primary}
        icon={<Glyph name="check" />}
        type="submit"
        busy={busy}
      >
        {TEXTS.save}
      </Button>
    </div>
  );
}

function Problem({ message }: { readonly message: string | undefined }): ReactNode {
  return message === undefined ? null : (
    <p className="photo-chooser__error" role="alert">
      {message}
    </p>
  );
}

export interface NewIndividualDialogProps {
  readonly member: PersonId;
  readonly groups: readonly SpeciesGroup[];
  readonly tools: PhotoTools;
  readonly onClose: () => void;
  /** Receives no individual when it was saved and then could not be read back. */
  readonly onCreated: (individual: string | undefined, code: string) => void;
}

interface Taken {
  readonly code: string;
  readonly heldBy: IndividualState;
  readonly proposed: string;
}

/**
 * Draws the dialog that creates an individual.
 *
 * @param props - The expert, the species groups and what follows the dialog's end.
 * @returns The dialog.
 */
export function NewIndividualDialog(props: NewIndividualDialogProps): ReactNode {
  const { member, groups, tools, onClose, onCreated } = props;
  const api = useLocalApi();
  const [species, setSpecies] = useState<string>();
  const [code, setCode] = useState('');
  const [description, setDescription] = useState('');
  const [chosen, setChosen] = useState<readonly string[]>([]);
  const [files, setFiles] = useState<Files>({});
  const [taken, setTaken] = useState<Taken>();
  const [proposed, setProposed] = useState<string>();
  const [problem, setProblem] = useState<string>();
  const [busy, setBusy] = useState(false);
  const readings = useReadings();
  // The proposal of a species chosen earlier must not land after she chose another one.
  const asked = useRef<string>('');

  // The next code never used of a species, or why it cannot be read; no code for a species with
  // no individual, since get_code_proposal answers only for a code in use.
  const readProposal = async (chosenSpecies: string): Promise<Loaded<string | undefined>> => {
    // The list on the page may be narrowed by the filter, so the dialog reads the whole one.
    const all = await api.call('/annotation/list_individuals', {
      expert: member,
      species: chosenSpecies,
      characteristics: [],
    });
    if (all.outcome !== CallOutcome.Done) {
      return { kind: 'failed', message: failureText(all) };
    }
    const first = all.answer[0];
    if (first === undefined) {
      return { kind: 'ready', value: undefined };
    }
    const result = await api.call('/annotation/get_code_proposal', {
      expert: member,
      species: chosenSpecies,
      code: first.code,
    });
    return result.outcome === CallOutcome.Done
      ? { kind: 'ready', value: result.answer.proposed }
      : { kind: 'failed', message: failureText(result) };
  };

  const proposeCode = async (chosenSpecies: string): Promise<void> => {
    asked.current = chosenSpecies;
    const read = await readProposal(chosenSpecies);
    if (asked.current !== chosenSpecies) {
      return;
    }
    if (read.kind === 'failed') {
      setProblem(read.message);
    } else if (read.kind === 'ready' && read.value !== undefined) {
      const next = read.value;
      setCode((current) => (current === '' ? next : current));
      setProposed(next);
    }
  };

  const handleSpecies = (next: string): void => {
    setSpecies(next);
    // A code that PACHA proposed belongs to the species she leaves, and no code is given twice.
    setCode((current) => (current === proposed ? '' : current));
    setProposed(undefined);
    setChosen([]);
    setTaken(undefined);
    setProblem(undefined);
    void proposeCode(next);
  };

  const handleSubmit = async (event: SyntheticEvent): Promise<void> => {
    event.preventDefault();
    const trimmed = code.trim();
    if (species === undefined || trimmed === '') {
      setProblem(TEXTS.speciesAndCode);
      return;
    }
    setBusy(true);
    setProblem(undefined);
    const result = await api.call('/annotation/create_individual', {
      expert: member,
      draft: {
        species,
        code: trimmed,
        characteristics: [...chosen],
        description,
        photos: uploadsOf(files),
      },
    });
    if (result.outcome !== CallOutcome.Done) {
      if (exceptionOf(result) === 'IndividualCodeTaken') {
        const proposal = await api.call('/annotation/get_code_proposal', {
          expert: member,
          species,
          code: trimmed,
        });
        if (proposal.outcome === CallOutcome.Done) {
          setTaken({
            code: trimmed,
            heldBy: proposal.answer.held_by,
            proposed: proposal.answer.proposed,
          });
        } else {
          setProblem(failureText(proposal));
        }
      } else {
        setProblem(failureText(result));
      }
      setBusy(false);
      return;
    }
    const found = await api.call('/annotation/get_individual_by_code', {
      expert: member,
      species,
      code: trimmed,
    });
    setBusy(false);
    // The individual is saved, so the dialog closes and says so even when the read back fails.
    onCreated(found.outcome === CallOutcome.Done ? found.answer.individual : undefined, trimmed);
  };

  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.newTitle}
      description={TEXTS.newLead}
      icon={<Glyph name="paw" />}
      iconTone="blue"
      width="form"
    >
      <form
        className="dialog__form individual-form"
        onSubmit={(event) => void handleSubmit(event)}
        noValidate
      >
        <div className="individual-form__pair">
          <SelectField
            label={TEXTS.species}
            hint={TEXTS.speciesHint}
            options={groups.map((group) => ({
              value: group.species.id,
              label: group.species.name,
            }))}
            value={species}
            onValueChange={handleSpecies}
          />
          <div>
            <TextField
              label={TEXTS.code}
              value={code}
              hint={proposed !== undefined && code === proposed ? TEXTS.codeHint : undefined}
              check={
                taken === undefined
                  ? undefined
                  : { kind: 'error', message: TEXTS.codeTaken(taken.code, taken.heldBy) }
              }
              onChange={(event) => {
                setCode(event.target.value);
                setTaken(undefined);
              }}
            />
            {taken === undefined ? null : (
              <Button
                variant={ButtonVariant.Text}
                onClick={() => {
                  setCode(taken.proposed);
                  setProposed(taken.proposed);
                  setTaken(undefined);
                }}
              >
                {TEXTS.takeCode(taken.proposed)}
              </Button>
            )}
          </div>
        </div>
        {species === undefined ? (
          <p className="individual-note">{TEXTS.chooseSpecies}</p>
        ) : (
          <Characteristics
            key={species}
            member={member}
            species={species}
            chosen={chosen}
            onChoose={setChosen}
          />
        )}
        <TextField
          label={TEXTS.marksDescription}
          optional
          value={description}
          onChange={(event) => {
            setDescription(event.target.value);
          }}
        />
        <fieldset className="individual-form__photos">
          <legend>{TEXTS.photos}</legend>
          {FLANKS.map((flank) => (
            <PhotoChooser
              key={flank}
              flank={flank}
              tools={tools}
              onChoose={(path) => {
                setFiles((current) => withFile(current, flank, path));
              }}
              onReading={(started) => {
                readings.note(flank, started);
              }}
            />
          ))}
        </fieldset>
        <p className="individual-note">{TEXTS.detectorNote}</p>
        <Problem message={problem} />
        <Actions busy={busy || readings.reading} onClose={onClose} />
      </form>
    </FrameDialog>
  );
}

export interface EditIndividualDialogProps {
  readonly member: PersonId;
  readonly coordinator: boolean;
  readonly view: IndividualView;
  readonly tools: PhotoTools;
  readonly onClose: () => void;
  readonly onSaved: () => void;
  /** Another change reached the core first, so the page shows the individual as it is now (E3). */
  readonly onStale: () => void;
  readonly onGone: () => void;
}

/**
 * Draws the dialog that saves a new version of an individual.
 *
 * @param props - The expert, the version she opened and what follows each way of ending.
 * @returns The dialog.
 */
export function EditIndividualDialog(props: EditIndividualDialogProps): ReactNode {
  const { member, coordinator, view, tools, onClose, onSaved, onStale, onGone } = props;
  const api = useLocalApi();
  const [description, setDescription] = useState(view.description);
  const [chosen, setChosen] = useState<readonly string[]>(view.characteristics);
  const [files, setFiles] = useState<Files>({});
  const [kept, setKept] = useState<readonly Flank[]>([]);
  const [best, setBest] = useState<string>();
  const [problem, setProblem] = useState<string>();
  const [busy, setBusy] = useState(false);
  const readings = useReadings();
  const checked = checkedPhoto(view.photos, { best, files, kept });

  const handleSubmit = async (event: SyntheticEvent): Promise<void> => {
    event.preventDefault();
    const change = changeOf(view, {
      description,
      characteristics: chosen,
      files,
      kept,
      best,
    });
    if (change === undefined) {
      onClose();
      return;
    }
    setBusy(true);
    setProblem(undefined);
    const result = await api.call('/annotation/update_individual', { expert: member, change });
    setBusy(false);
    if (result.outcome === CallOutcome.Done) {
      onSaved();
    } else if (exceptionOf(result) === 'IndividualChangedMeanwhile') {
      onStale();
    } else if (exceptionOf(result) === 'IndividualMergedOrDeleted') {
      onGone();
    } else {
      setProblem(failureText(result));
    }
  };

  return (
    <FrameDialog
      onClose={onClose}
      title={TEXTS.editTitle(view.code)}
      description={TEXTS.editLead}
      icon={<Glyph name="pencil" />}
      iconTone="blue"
      width="form"
    >
      <form
        className="dialog__form individual-form"
        onSubmit={(event) => void handleSubmit(event)}
        noValidate
      >
        <Characteristics
          member={member}
          species={view.species}
          chosen={chosen}
          onChoose={setChosen}
        />
        <TextField
          label={TEXTS.marksDescription}
          optional
          value={description}
          onChange={(event) => {
            setDescription(event.target.value);
          }}
        />
        <fieldset className="individual-form__photos">
          <legend>{TEXTS.photos}</legend>
          {FLANKS.map((flank) => {
            const photos = photosOfFlank(view.photos, flank);
            const chosenFile = files[flank] !== undefined;
            const replacing = chosenFile && !kept.includes(flank);
            const earlier =
              photos.length === 0 ? undefined : (
                <>
                  {photos.map((photo, index) => (
                    <div key={photo.medium} className="individual-form__photo">
                      <MediumPhoto
                        member={member}
                        coordinator={coordinator}
                        medium={photo.medium}
                        state={photo.file_state}
                        eraseReason={photo.erase_reason}
                        label={TEXTS.mediumOf(view.code)}
                      />
                      <label className="individual-form__check">
                        <input
                          type="radio"
                          name="best"
                          checked={checked === photo.medium}
                          onChange={() => {
                            setBest(photo.medium);
                          }}
                        />
                        {TEXTS.showInList(flank, index + 1, photos.length)}
                      </label>
                    </div>
                  ))}
                </>
              );
            return (
              <div key={flank} className="individual-form__flank">
                <PhotoChooser
                  flank={flank}
                  tools={tools}
                  onChoose={(path) => {
                    setFiles((current) => withFile(current, flank, path));
                  }}
                  onReading={(started) => {
                    readings.note(flank, started);
                  }}
                  current={earlier}
                />
                {photos.length > 0 && chosenFile ? (
                  <label className="individual-form__check">
                    <input
                      type="checkbox"
                      checked={!replacing}
                      onChange={(event) => {
                        setKept((current) =>
                          event.target.checked
                            ? [...current, flank]
                            : current.filter((each) => each !== flank),
                        );
                      }}
                    />
                    {TEXTS.keepPrevious(flank)}
                  </label>
                ) : null}
                {/* The kept photos stay on the page, so one can still be shown in the list. */}
                {chosenFile && !replacing ? earlier : null}
              </div>
            );
          })}
        </fieldset>
        <p className="individual-note">{TEXTS.detectorNote}</p>
        <Problem message={problem} />
        <Actions busy={busy || readings.reading} onClose={onClose} />
      </form>
    </FrameDialog>
  );
}
