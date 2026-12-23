/**
 * The file that the expert chooses for one flank, with its preview and its name (UC-49
 * main.create.1, main.update.1, E5, E7).
 */

import { type ChangeEvent, type ReactNode, useEffect, useId, useRef, useState } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { Glyph } from '../../components/icons.tsx';
import { judgesFile } from './catalogue-view.ts';
import type { PhotoTools } from './photo-tools.ts';
import { FLANK_LABELS, type Flank, TEXTS } from './texts.ts';

export interface PhotoChooserProps {
  readonly flank: Flank;
  readonly tools: PhotoTools;
  /** Receives the chosen file's path, or undefined while the draft holds no file of the flank. */
  readonly onChoose: (path: string | undefined) => void;
  /** Told when the window starts and ends decoding a file, so the dialog holds «Guardar». */
  readonly onReading: (reading: boolean) => void;
  /** The photo of the flank that the individual already has, drawn while she chose none. */
  readonly current?: ReactNode;
}

type Choice =
  | { readonly kind: 'none' }
  | { readonly kind: 'reading'; readonly name: string }
  // No preview for a file that the window cannot decode, such as a HEIC or a TIFF photo.
  | { readonly kind: 'chosen'; readonly name: string; readonly preview: string | undefined }
  | { readonly kind: 'unreadable'; readonly name: string };

/**
 * Lets the expert choose the file of one flank and refuses one that cannot be read.
 *
 * @param props - The flank, the computer's photo tools and where the chosen path goes.
 * @returns The field, with the preview and the name of the chosen file.
 */
export function PhotoChooser(props: PhotoChooserProps): ReactNode {
  const { flank, tools, onChoose, onReading, current } = props;
  const id = useId();
  const [choice, setChoice] = useState<Choice>({ kind: 'none' });
  // Counts the files she chose, so a slow decoding never replaces a later choice.
  const turns = useRef(0);
  const preview = choice.kind === 'chosen' ? choice.preview : undefined;
  // The address holds the file's bytes in memory until the page lets it go.
  useEffect(
    () => () => {
      if (preview !== undefined) {
        URL.revokeObjectURL(preview);
      }
    },
    [preview],
  );

  const handleFile = async (event: ChangeEvent<HTMLInputElement>): Promise<void> => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    // Choosing the same file again after a refusal must raise the change again.
    input.value = '';
    if (file === undefined) {
      return;
    }
    turns.current += 1;
    const turn = turns.current;
    setChoice({ kind: 'reading', name: file.name });
    // The draft lets the earlier file go at once, since the page no longer shows it.
    onChoose(undefined);
    onReading(true);
    const judged = judgesFile(file.name);
    const readable = !judged || (await tools.decodes(file));
    if (turn !== turns.current) {
      return;
    }
    onReading(false);
    if (!readable) {
      setChoice({ kind: 'unreadable', name: file.name });
      return;
    }
    const shown = judged ? URL.createObjectURL(file) : undefined;
    setChoice({ kind: 'chosen', name: file.name, preview: shown });
    onChoose(tools.pathOf(file));
  };

  const openPicker = (): void => {
    document.getElementById(id)?.click();
  };
  const label = choice.kind === 'none' ? TEXTS.chooseFile(flank) : TEXTS.chooseOther(flank);
  return (
    <div className="photo-chooser">
      <span className="photo-chooser__flank">{FLANK_LABELS[flank]}</span>
      {preview === undefined ? (
        <Stand choice={choice} current={current} />
      ) : (
        <img className="individual-photo" src={preview} alt={FLANK_LABELS[flank]} />
      )}
      {choice.kind === 'unreadable' ? (
        // The box of frame 960:182475, which holds the way to another file.
        <div className="photo-chooser__refused">
          <span className="photo-chooser__warning" aria-hidden="true">
            <Glyph name="warning-circle" />
          </span>
          <Button
            variant={ButtonVariant.Text}
            icon={<Glyph name="upload" />}
            aria-label={label}
            onClick={openPicker}
          >
            {TEXTS.chooseAnother}
          </Button>
        </div>
      ) : null}
      {choice.kind === 'chosen' ? <span className="photo-chooser__name">{choice.name}</span> : null}
      {choice.kind === 'unreadable' ? (
        <div role="alert">
          <span className="photo-chooser__name">{choice.name}</span>
          <p className="photo-chooser__error photo-chooser__error--strong">
            {TEXTS.unreadableFile}
          </p>
        </div>
      ) : (
        <Button variant={ButtonVariant.Text} icon={<Glyph name="image" />} onClick={openPicker}>
          {label}
        </Button>
      )}
      <input
        id={id}
        className="visually-hidden"
        type="file"
        accept="image/*,.heic,.heif"
        tabIndex={-1}
        // The button above opens it, so a screen reader meets one control of this name.
        aria-hidden="true"
        aria-label={label}
        onChange={(event) => void handleFile(event)}
      />
    </div>
  );
}

// What stands where the preview goes while the draft has none to draw.
function Stand({
  choice,
  current,
}: {
  readonly choice: Choice;
  readonly current: ReactNode;
}): ReactNode {
  if (choice.kind === 'reading') {
    return (
      <span className="individual-mark" role="status">
        {TEXTS.readingPhoto}
      </span>
    );
  }
  if (choice.kind === 'chosen') {
    return <span className="individual-mark">{TEXTS.noPreview}</span>;
  }
  if (current !== undefined) {
    return current;
  }
  return choice.kind === 'none' ? <span className="individual-mark">{TEXTS.noPhoto}</span> : null;
}
