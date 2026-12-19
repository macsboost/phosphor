import assert from 'node:assert/strict';
import {readFileSync, writeFileSync, existsSync} from 'node:fs';
import {join} from 'node:path';
import {preserve} from './preserve.js';

const base = process.argv[2];
const load = name => readFileSync(join(base, name));
const src = load('old'), dest = load('new');
const module = readFileSync(new URL('./preserve.wasm', import.meta.url));
globalThis.fetch = async url => {
  assert.equal(url.href, new URL('./preserve.wasm', import.meta.url).href);
  return new Response(module);
};

const empty = await preserve(src, dest);
assert.equal(empty.showSize, 0);
assert.deepEqual(Buffer.from(empty.filesystem), dest);
if (existsSync(join(base, 'small'))) {
  for (const name of ['small', 'large']) {
    const old = load(name);
    const {showSize, filesystem} = await preserve(old, dest);
    assert.ok(showSize > 512);
    assert.deepEqual(old, load(name));
    writeFileSync(join(base, name + '.migrated'), filesystem);
  }
  await assert.rejects(preserve(load('damaged'), dest), /damaged/);
  await assert.rejects(preserve(load('large'), load('full')), /insufficient/);
}
await assert.rejects(preserve(load('extra'), dest), /unexpected/);
await assert.rejects(preserve(load('modified'), dest), /modified/);
await assert.rejects(preserve(load('pending'), dest), /incomplete/);
await assert.rejects(preserve(dest, dest), /already/);
await assert.rejects(preserve(src, src), /clean/);
await assert.rejects(preserve(src, dest.subarray(1)), /complete/);
await assert.rejects(preserve(new Uint8Array(src.length), dest), /Could not read/);
globalThis.fetch = async () => new Response(module.subarray(1));
await assert.rejects(preserve(src, dest), /checksum/);
assert.deepEqual(src, load('old'));
assert.deepEqual(dest, load('new'));
