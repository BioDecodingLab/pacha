/**
 * The pages' typed door to the local API, through the bridge of the preload script.
 *
 * The paths come from the TypeScript types that openapi-typescript generates from the local
 * API's OpenAPI document, so a screen compiles only against addresses that the core serves
 * (D-1050, S1 of D-1061).
 */

import type { LocalApiCall, LocalApiReply, PachaBridge } from '../../shared/bridge.ts';
import type { paths } from '../../shared/api/schema.ts';

/** An address of the local API, as the generated contract names it. */
export type LocalApiPath = Extract<keyof paths, string>;

/** A call whose path the generated contract holds. */
export type TypedLocalApiCall = LocalApiCall & { readonly path: LocalApiPath };

/**
 * Sends one call to the local API through the main process, which adds the launch key.
 *
 * @param call - The method, path and input of the call.
 * @param bridge - The bridge of the preload script; tests hand in a fake.
 * @returns The core's answer, a refusal, or the news that no core answers.
 */
export function requestLocalApi(
  call: TypedLocalApiCall,
  bridge: PachaBridge = window.pacha,
): Promise<LocalApiReply> {
  return bridge.request(call);
}
