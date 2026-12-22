#!/usr/bin/env node
'use strict';
// node tools/bake-motion.cjs          Regenerate the seven data-only packs.
// node tools/bake-motion.cjs --check  Verify installed files without writing.
const assert = require('node:assert/strict');
const {readFileSync, mkdirSync, writeFileSync} = require('node:fs');
const {join} = require('node:path');
const {gzipSync, gunzipSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const source = require('./motion-source.js');

const destination = join(__dirname, '..', 'packs');
const check = process.argv.includes('--check');
const fps = 16, seconds = 8;
const definitions = [
  ['breakbeat', 'Breakbeat', source.breakbeat, 'Kick width',
    'A stick dancer drops into a leg sweep, spins upside down and holds a one-arm freeze to a 120 BPM beat.'],
  ['midnight-run', 'Midnight Run', source.ninja, 'Scarf length',
    'A stick ninja sprints, flips, throws a star and races back across the display.'],
  ['street-duel', 'Street Duel', source.fighters, 'Impact',
    'Two stick fighters trade jabs, duck a high kick and land a rising counter. Health bars reset each round.'],
  ['fan-wall', 'Fan Wall', source.fans, 'Blades',
    'Five synchronized cooling fans spin up and coast back to idle. Choose three to six blades.'],
  ['cross-breeze', 'Cross Breeze', source.breeze, 'Airflow',
    'A desk fan pivots on its stand. Ribbons trace the airflow moving from one side to the other.'],
  ['seek-spin', 'Seek & Spin', source.drive, 'Seek range',
    'A hard drive spins up, seeks, reads and parks. The head follows simulated block addresses.'],
  ['inline-four', 'Inline Four', source.engine, 'Crank throw',
    'Watch four pistons and connecting rods move in slow motion. Sparks mark the 1-3-4-2 firing order.']
];

// One frame starts with 40 printable ROM cells. The following 175 bytes
// hold 1,400 dots, row-major and MSB first, without padding at row breaks.
function encode({cells, pixels}) {
  assert.equal(cells.length, 40);
  assert.equal(pixels.length, 1400);
  assert(cells.every(c => Number.isInteger(c) && c >= 32 && c <= 126));
  const frame = Buffer.alloc(215);
  frame.set(cells);
  for (let i = 0; i < pixels.length; i++) {
    assert(pixels[i] === 0 || pixels[i] === 1);
    frame[40 + (i >> 3)] |= pixels[i] << (7 - (i & 7));
  }
  return frame;
}

function tileCount(pixels) {
  const masks = new Set();
  for (let y = 0; y < 14; y += 7) {
    for (let x = 0; x < 100; x += 5) {
      let mask = 0;
      for (let row = 0; row < 7; row++)
        for (let col = 0; col < 5; col++)
          mask = mask * 2 + pixels[(y + row) * 100 + x + col];
      if (mask) masks.add(mask);
    }
  }
  return masks.size;
}

const json = obj => JSON.stringify(obj, null, 2) + '\n';
function bake([slug, name, draw, label, description]) {
  const id = 'macsboost.' + slug, file = slug + '.vfdpack', version = '1.0.0';
  const control = {label, min: 0.5, max: 1.5, step: 0.25, default: 1};
  const metadata = {format: 'vfdpack', api: 1, id, name, version, author: 'MACSBOOST',
    description, kind: 'frames', control, fps, seconds};
  let maxTiles = 0;
  const frames = [];
  for (let level = control.min; level <= control.max; level += control.step) {
    const distinct = new Set();
    for (let i = 0; i < fps * seconds; i++) {
      const surface = source.surface();
      draw(surface, i / fps, level);
      const n = tileCount(surface.pixels);
      assert(n > 0 && n <= 9, name + ' level ' + level + ' frame ' + i + ' uses ' + n + ' tiles');
      maxTiles = Math.max(maxTiles, n);
      const frame = encode(surface);
      frames.push(frame);
      distinct.add(frame.toString('base64'));
    }
    assert(distinct.size > 1, name + ' has no motion at level ' + level);
  }
  const plain = Buffer.concat(frames);
  const path = join(destination, file);
  if (!check) {
    const data = gzipSync(plain, {level: 9}).toString('base64');
    writeFileSync(path, json({...metadata, data}));
  }
  // Check the decoded bytes, as DEFLATE streams can differ across Node releases.
  const bytes = readFileSync(path);
  const {data, ...fields} = JSON.parse(bytes);
  assert.deepEqual(fields, metadata);
  const decoded = gunzipSync(Buffer.from(data, 'base64'), {maxOutputLength: plain.length});
  assert(decoded.equals(plain), name + ' does not match the motion source');
  const sha256 = createHash('sha256').update(bytes).digest('hex');
  console.log(file, frames.length, 'frames,', maxTiles, 'tiles max,', bytes.length, 'bytes');
  return {id, name, version, description, file, sha256};
}

if (!check) mkdirSync(destination, {recursive: true});
const catalog = {format: 'vfdcatalog', api: 1, packs: definitions.map(bake)};
const index = join(destination, 'catalog.json');
if (!check) writeFileSync(index, json(catalog));
assert.deepEqual(JSON.parse(readFileSync(index)), catalog);
