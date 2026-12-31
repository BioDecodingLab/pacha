/**
 * The card that asks for the station of a card folder whose name matches none (UC-14 main.1).
 *
 * The card follows the «Origen y destino» card of the Figma frame 887:116045 (D-1117): the
 * folder, the «Estación» select and a note that says what PACHA keeps.
 */

import type { ReactNode } from 'react';

import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { SelectField, type SelectOption } from '../../components/SelectField.tsx';
import { TextField } from '../../components/TextField.tsx';
import { STATION } from './texts.ts';

/** What the card shows and does. */
export interface StationCardProps {
  /** The card's folder, as she gave it. */
  readonly folder: string;
  /** The name under which PACHA keeps her choice: the camera's code or the whole folder name. */
  readonly folderName: string;
  /** The stations that the folder may come from, in the order the list shows them. */
  readonly stations: readonly SelectOption<string>[];
  /** The station she picked, or undefined while she picked none. */
  readonly picked: string | undefined;
  /** Whether PACHA is saving her choice. */
  readonly saving: boolean;
  /** Called with the station that she picks in the list. */
  readonly onPick: (station: string) => void;
  /** Called with the station that she confirms. */
  readonly onConfirm: (station: string) => void;
  /** Called when she goes back to give another folder. */
  readonly onBack: () => void;
}

/**
 * Draws the choice of the folder's station.
 *
 * @param props - The folder, the stations, her pick and what she may do.
 * @returns The card.
 */
export function StationCard({
  folder,
  folderName,
  stations,
  picked,
  saving,
  onPick,
  onConfirm,
  onBack,
}: StationCardProps): ReactNode {
  return (
    <form
      className="import-card import-choose"
      aria-label={STATION.title}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (picked !== undefined) {
          onConfirm(picked);
        }
      }}
    >
      <CardHeader title={STATION.title} icon={<Glyph name="stack" />} iconTone={TileTone.Success} />
      <TextField
        label={STATION.folder}
        icon={<Glyph name="folder-open" />}
        value={folder}
        readOnly
      />
      {stations.length === 0 ? (
        <p className="import-card__note">{STATION.none}</p>
      ) : (
        <>
          <SelectField
            label={STATION.label}
            icon={<Glyph name="map-pin" />}
            options={stations}
            value={picked}
            placeholder={STATION.placeholder}
            disabled={saving}
            onValueChange={onPick}
          />
          <p className="import-card__note">{STATION.note(folderName)}</p>
        </>
      )}
      <div className="import-actions">
        {stations.length === 0 ? null : (
          <Button
            variant={ButtonVariant.Primary}
            type="submit"
            icon={<Glyph name="check" />}
            busy={saving}
            // A busy button keeps the focus, which a refused save must not take from her.
            disabled={picked === undefined}
          >
            {saving ? STATION.saving : STATION.confirm}
          </Button>
        )}
        <Button variant={ButtonVariant.Soft} disabled={saving} onClick={onBack}>
          {STATION.back}
        </Button>
      </div>
    </form>
  );
}
