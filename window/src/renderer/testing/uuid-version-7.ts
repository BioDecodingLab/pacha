/**
 * The written form of a UUID version 7, which the tests of the identifiers that the window makes
 * share.
 */

/** The canonical lower-case form: a version of 7 and a variant of binary 10, as RFC 9562 asks. */
export const UUID_VERSION_7 =
  /^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
