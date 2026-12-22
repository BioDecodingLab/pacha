/**
 * What the dialog before the writing and the page «Paquete listo» say of a preview and of the
 * packages that the destination holds (UC-11 main steps 2 to 4).
 */

import type { components } from '../../../shared/api/schema.ts';
import type { ExportRequest } from './export-form.ts';
import { type LeftOutPlace, MARK_TEXTS, REFERENCES_ONLY_LINE, leftOutLine } from './texts.ts';

type Schemas = components['schemas'];

/** What the core says the export would hold, with what it leaves out. */
export type ExportPreview = Schemas['ExportPreview'];

/** One package that the destination holds. */
export type ExportedPackage = Schemas['ExportedPackage'];

// The order in which frame 959:174266 lists what stays out, then the reasons that only a package
// for publication meets.
const LEFT_OUT_ORDER: readonly Schemas['ExportLeftOutReason'][] = [
  'MediaShowingPeople',
  'ExactCoordinates',
  'FieldBelowEvidenceLevel',
  'RestrictedField',
  'MediumInPapeleraOrErased',
  'PersonOrVehicleInAnswerOrProposal',
  'NoPersonAnswer',
  'ProtectedStation',
  'ClipSound',
  'UnclassifiedSequence',
];

/**
 * Tells whether nothing of the scope reaches the evidence level (UC-11 E1).
 *
 * The core lists a package only when it holds an observation at the chosen level.
 *
 * @param preview - What `get_export_preview` gave.
 * @returns True when the preview names no package.
 */
export function reachesNothing(preview: ExportPreview): boolean {
  return preview.packages.length === 0;
}

/**
 * Writes what the export leaves out, one line for each reason that counted something, after the
 * line of the files when only their references go in.
 *
 * @param preview - What `get_export_preview` gave.
 * @param content - Whether the request asks for the files or only for their references.
 * @param place - Whether the dialog or the result lists the lines.
 * @returns The lines in the order of frame 959:174266; empty when nothing stays out.
 */
export function leftOutLines(
  preview: ExportPreview,
  content: ExportRequest['media_content'],
  place: LeftOutPlace,
): readonly string[] {
  const counted = preview.left_out
    .filter(({ count }) => count > 0)
    .toSorted((a, b) => LEFT_OUT_ORDER.indexOf(a.reason) - LEFT_OUT_ORDER.indexOf(b.reason))
    .map(({ reason, count }) => leftOutLine(reason, count, place));
  return content === 'ReferencesOnly' ? [REFERENCES_ONLY_LINE, ...counted] : counted;
}

/**
 * Names the marks that the package will carry, in the words of its sidecar.
 *
 * @param preview - What `get_export_preview` gave.
 * @returns The marks joined by «» y «», people first; none when the package needs no lock.
 */
export function marksText(preview: ExportPreview): string | undefined {
  const marks = (['InternalPeople', 'InternalExactCoordinates'] as const)
    .filter((mark) => preview.package_marks.includes(mark))
    .map((mark) => MARK_TEXTS[mark]);
  return marks.length === 0 ? undefined : marks.join('» y «');
}

/**
 * Lists the species that the packages hold, each once, in the order that the packages give them.
 *
 * @param preview - What `get_export_preview` gave.
 * @returns The distinct species of every package.
 */
export function speciesOf(preview: ExportPreview): readonly string[] {
  return [...new Set(preview.packages.flatMap((entry) => entry.species))];
}

/**
 * Finds the packages that an export wrote among the ones its destination holds.
 *
 * `list_exported_packages` lists every package of the folder, the ones of earlier exports too.
 * The core never writes a name that the folder already holds, so the packages of this export are
 * the ones whose names are new since before it.
 *
 * @param before - The packages that the destination held before the export started.
 * @param after - The packages that it holds after the export ended.
 * @returns The packages to show on the page «Paquete listo»; empty when the folder holds none
 * that is new.
 */
export function packagesOfThisExport(
  before: readonly ExportedPackage[],
  after: readonly ExportedPackage[],
): readonly ExportedPackage[] {
  const known = new Set(before.map(({ name }) => name));
  return after.filter(({ name }) => !known.has(name));
}
