import { type ChildProcess, spawn } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import {
  type Command,
  CoreProcess,
  coreEnvironment,
  CoreStartError,
  DUCKDB_EXTENSIONS_VARIABLE,
  installedParts,
  readPublicHalf,
  RELEASE_PUBLIC_HALF_VARIABLE,
  type Spawner,
  VERSION_VARIABLE,
} from './core-process.ts';
import { LaunchKey } from './launch-key.ts';

// Each stand-in core is a Node program that behaves as the core's start does: it reads the key
// from its first input line, reports a port and stops when its input ends.
function standIn(body: string): Command {
  return { program: process.execPath, args: ['-e', body] };
}

const SOUND_CORE = standIn(`
  const { writeFileSync } = require('node:fs');
  const { createInterface } = require('node:readline');
  createInterface({ input: process.stdin }).once('line', (key) => {
    writeFileSync(process.env.KEY_FILE, key);
    process.stdout.write(JSON.stringify({ port: 4321 }) + '\\n');
  });
`);

const SHORT = { start: 5_000, stop: 5_000 };

let folder: string;
// Every child that a recording spawner started, so each test can read its end and the clean-up
// can end a child that a failing test left running.
let children: ChildProcess[];

const recording: Spawner = (program, args, env) => {
  const child = spawn(program, args, { env, stdio: ['pipe', 'pipe', 'inherit'] });
  children.push(child);
  return child;
};

function ended(child: ChildProcess): Promise<NodeJS.Signals | null> {
  return new Promise((resolve) => {
    if (child.exitCode !== null || child.signalCode !== null) {
      resolve(child.signalCode);
    } else {
      child.once('exit', (_code, signal) => {
        resolve(signal);
      });
    }
  });
}

beforeEach(async () => {
  folder = await mkdtemp(join(tmpdir(), 'pacha-core-process-'));
  children = [];
});

afterEach(async () => {
  for (const child of children) {
    child.kill('SIGKILL');
  }
  await rm(folder, { recursive: true, force: true });
});

describe('CoreProcess', () => {
  it('hands the key on the first input line and reads the reported port', async () => {
    const key = LaunchKey.create();
    const keyFile = join(folder, 'key');

    const core = await CoreProcess.start(SOUND_CORE, key, { ...process.env, KEY_FILE: keyFile });
    await core.stop();

    expect(core.origin).toBe('http://127.0.0.1:4321');
    expect(await readFile(keyFile, 'utf8')).toBe(key.handOver());
  });

  it('stops the core by ending its input, and tells each listener that it ended', async () => {
    const core = await CoreProcess.start(SOUND_CORE, LaunchKey.create(), {
      ...process.env,
      KEY_FILE: join(folder, 'key'),
    });
    let ended = false;
    core.onExit(() => {
      ended = true;
    });

    await core.stop();
    await Promise.resolve();

    expect(ended).toBe(true);
  });

  it('kills a core that ignores the end of its input once the stop runs out of time', async () => {
    const stubborn = standIn(`
      process.stdin.resume();
      process.stdout.write('{"port": 4321}\\n');
      setInterval(() => undefined, 1_000);
    `);
    const core = await CoreProcess.start(stubborn, LaunchKey.create(), process.env, undefined, {
      start: 5_000,
      stop: 100,
    });

    await core.stop();

    expect(core.origin).toBe('http://127.0.0.1:4321');
  });

  it('fails the start of a core that ends before it reports a port', async () => {
    const start = CoreProcess.start(standIn('process.exit(2)'), LaunchKey.create(), process.env);

    await expect(start).rejects.toThrow(
      new CoreStartError('The core ended with code 2 before its port.'),
    );
  });

  it('fails the start of a core that stays silent past the start time', async () => {
    const silent = standIn('process.stdin.resume(); setInterval(() => undefined, 1_000);');

    const start = CoreProcess.start(silent, LaunchKey.create(), process.env, undefined, {
      start: 100,
      stop: 100,
    });

    await expect(start).rejects.toThrow('The core reported no port within 100 ms.');
  });

  it.each([
    ['a text without a port', '{"address": 1}'],
    ['a port as text', '{"port": "4321"}'],
    ['JSON that is no object', 'null'],
  ])('fails the start of a core whose first line holds %s', async (_case, line) => {
    const wrong = standIn(
      `process.stdin.resume(); process.stdout.write('${line}\\n'); setInterval(() => undefined, 1_000);`,
    );

    const start = CoreProcess.start(wrong, LaunchKey.create(), process.env, undefined, SHORT);

    await expect(start).rejects.toThrow('The core reported no port on its first line.');
  });

  it('fails the start of a core that reports a port outside 1 to 65535', async () => {
    const outside = standIn(
      `process.stdin.resume(); process.stdout.write('{"port": 0}\\n'); setInterval(() => undefined, 1_000);`,
    );

    const start = CoreProcess.start(outside, LaunchKey.create(), process.env, undefined, SHORT);

    await expect(start).rejects.toThrow(RangeError);
  });

  // Only one core may write the modules' files (D-1057), so a core that started but failed to
  // report must not keep running behind a window that shows no core.
  it.each([
    ['stays silent past the start time', 'process.stdin.resume();'],
    ['writes a first line without a port', `process.stdout.write('{"address": 1}\\n');`],
  ])('ends a core that %s once its start fails', async (_case, body) => {
    const failing = standIn(`${body} setInterval(() => undefined, 1_000);`);

    const start = CoreProcess.start(failing, LaunchKey.create(), process.env, recording, {
      start: 500,
      stop: 100,
    });

    await expect(start).rejects.toThrow(CoreStartError);
    const [child] = children;

    expect(child?.killed).toBe(true);
    expect(child === undefined ? null : await ended(child)).toBe('SIGTERM');
  });

  it('fails the start of a program that does not exist', async () => {
    const missing = { program: join(folder, 'no-core'), args: [] };

    const start = CoreProcess.start(missing, LaunchKey.create(), process.env, undefined, SHORT);

    await expect(start).rejects.toThrow(CoreStartError);
  });
});

describe('installedParts', () => {
  it('finds the packed core and what it needs in the resources that electron-builder fills', () => {
    expect(installedParts('/opt/PACHA/resources', 'linux')).toEqual({
      core: { program: join('/opt/PACHA/resources', 'core', 'pacha-core'), args: [] },
      rclone: join('/opt/PACHA/resources', 'rclone', 'rclone'),
      duckdbExtensions: join('/opt/PACHA/resources', 'duckdb-extensions'),
      releaseKey: join('/opt/PACHA/resources', 'release', 'public-half.txt'),
    });
  });

  it('names both programs with .exe on Windows', () => {
    const parts = installedParts('C:/PACHA/resources', 'win32');

    expect(parts.core.program.endsWith('pacha-core.exe')).toBe(true);
    expect(parts.rclone.endsWith('rclone.exe')).toBe(true);
  });
});

describe('coreEnvironment', () => {
  const settings = {
    dataFolder: '/home/ana/core',
    version: '1.1.0',
    rclone: '/opt/PACHA/rclone',
    duckdbExtensions: '/opt/PACHA/duckdb-extensions',
    releasePublicHalf: 'MCowBQYDK2VwAyEA',
  };

  it('hands the core the version that Electron reports for the window, beside its folder', () => {
    const environment = coreEnvironment({ PATH: '/usr/bin' }, settings);

    expect(environment).toEqual({
      PATH: '/usr/bin',
      PACHA_DATA_DIR: '/home/ana/core',
      PACHA_VERSION: '1.1.0',
      PACHA_RCLONE: '/opt/PACHA/rclone',
      PACHA_DUCKDB_EXTENSIONS: '/opt/PACHA/duckdb-extensions',
      PACHA_RELEASE_PUBLIC_HALF: 'MCowBQYDK2VwAyEA',
    });
    expect(VERSION_VARIABLE).toBe('PACHA_VERSION');
  });

  it('replaces a version that the window inherited from its own environment', () => {
    const environment = coreEnvironment({ PACHA_VERSION: '9.9' }, settings);

    expect(environment[VERSION_VARIABLE]).toBe('1.1.0');
  });

  it('replaces a folder of DuckDB extensions that the window inherited', () => {
    const environment = coreEnvironment(
      { [DUCKDB_EXTENSIONS_VARIABLE]: '/home/ana/.duckdb/extensions' },
      settings,
    );

    // DuckDB loads the folder's files as code, so only the installer's folder counts (D-1066).
    expect(environment[DUCKDB_EXTENSIONS_VARIABLE]).toBe('/opt/PACHA/duckdb-extensions');
  });

  it('replaces a public half that the window inherited, even when the installer carries none', () => {
    const environment = coreEnvironment(
      { [RELEASE_PUBLIC_HALF_VARIABLE]: 'a half from the shell of the person' },
      { ...settings, releasePublicHalf: '' },
    );

    // An empty value makes the core fall back to the half that its source names (C50 of D-1075).
    expect(environment[RELEASE_PUBLIC_HALF_VARIABLE]).toBe('');
  });
});

describe('readPublicHalf', () => {
  it('reads the text that the installer carries, without the line end', async () => {
    const file = join(folder, 'public-half.txt');
    await writeFile(file, 'MCowBQYDK2VwAyEA\n');

    expect(await readPublicHalf(file)).toBe('MCowBQYDK2VwAyEA');
  });

  it('gives an empty text when the installer carries no half', async () => {
    expect(await readPublicHalf(join(folder, 'missing.txt'))).toBe('');
  });

  it('throws a fault that is not a missing file', async () => {
    // A folder in the file's place gives EISDIR, which the main process must not hide.
    await expect(readPublicHalf(folder)).rejects.toThrow();
  });
});
