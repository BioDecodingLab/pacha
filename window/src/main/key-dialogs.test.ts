import { describe, expect, it, vi } from 'vitest';

import { CoreStartError, SecureStoreSilentError } from './core-process.ts';
import { KEY_LOSS_MESSAGE, STORE_SILENT_MESSAGE, tellingOfTheKey } from './key-dialogs.ts';

describe('tellingOfTheKey', () => {
  it('says that what had not left this computer is lost when the core lost its key', async () => {
    const show = vi.fn();
    const core = { keyLost: true };

    const started = await tellingOfTheKey(Promise.resolve(core), show);

    expect(started).toBe(core);
    expect(show).toHaveBeenCalledExactlyOnceWith(KEY_LOSS_MESSAGE);
    expect(KEY_LOSS_MESSAGE.message).toBe('Se perdió lo que esta computadora no había enviado');
  });

  it('shows nothing at a start whose files open', async () => {
    const show = vi.fn();

    await tellingOfTheKey(Promise.resolve({ keyLost: false }), show);

    expect(show).not.toHaveBeenCalled();
  });

  it('says that the secure store does not answer, and passes the failure on', async () => {
    const show = vi.fn();
    const silent = new SecureStoreSilentError();

    await expect(tellingOfTheKey(Promise.reject(silent), show)).rejects.toBe(silent);

    expect(show).toHaveBeenCalledExactlyOnceWith(STORE_SILENT_MESSAGE);
    expect(STORE_SILENT_MESSAGE.message).toBe('El almacén seguro del sistema no responde');
  });

  it('shows nothing when the core fails for another reason', async () => {
    const show = vi.fn();
    const failure = new CoreStartError('The core ended with code 2 before its port.');

    await expect(tellingOfTheKey(Promise.reject(failure), show)).rejects.toBe(failure);

    expect(show).not.toHaveBeenCalled();
  });
});
