/**
 * What the screen needs of the computer to take a photo from outside PACHA (UC-49 main.create.1,
 * E5, E7). The screen takes these as a value, so that a test plugs in its own (C12 of D-1066).
 */

/** How the screen reads a file that the expert chose. */
export interface PhotoTools {
  /** Gives the path on this computer, which the core reads the photo from. */
  readonly pathOf: (file: File) => string;
  /** Tells whether the window can decode the file as an image. */
  readonly decodes: (file: File) => Promise<boolean>;
}

/** The tools of the running window. */
export const WINDOW_PHOTO_TOOLS: PhotoTools = {
  pathOf: (file) => window.pacha.pathOfFile(file),
  decodes: async (file) => {
    try {
      const bitmap = await createImageBitmap(file);
      bitmap.close();
      return true;
    } catch {
      // Chromium rejects a damaged or non-image file, and that rejection is the answer (E5).
      return false;
    }
  },
};
