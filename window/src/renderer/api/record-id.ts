/**
 * The identifiers that the window makes, such as the one of a partition's lock.
 *
 * The core writes some records under an identifier that the window chose, and it accepts only a
 * UUID version 7, which D-580 asks of every record identifier. `crypto.randomUUID` makes a
 * version 4, so the window builds its own, laid out as `new_record_id` of the core lays it out.
 */

/**
 * Makes a new identifier, a UUID version 7 that starts with the time of this computer.
 *
 * The computer's clock decides nothing here, because locks are ordered by their arrival (D-371).
 * A wrong clock therefore only writes a wrong time into an identifier that the core accepts.
 *
 * @returns The identifier, whose 74 random bits make two of one millisecond differ.
 */
export function newRecordId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const view = new DataView(bytes.buffer);
  const milliseconds = Date.now();
  // RFC 9562 opens a version 7 with 48 bits of milliseconds since 1970, the highest first.
  view.setUint16(0, Math.floor(milliseconds / 2 ** 32));
  view.setUint32(2, milliseconds % 2 ** 32);
  // The version takes the high half of byte 6, and the variant the two highest bits of byte 8.
  // Every other bit stays random.
  view.setUint8(6, 0x70 | (view.getUint8(6) & 0x0f));
  view.setUint8(8, 0x80 | (view.getUint8(8) & 0x3f));
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})/, '$1-$2-$3-$4-');
}
