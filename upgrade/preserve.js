// In-memory LittleFS migration for the original, pre-Wi-Fi-update builds.
// Inputs and attached hardware are never modified by this module.
const SIZE = 2 * 1024 * 1024;
const WASM_SHA256 = '758975d9e44ba41be6326a04dad4db215de077fca1da795bfb93d7a4c8434ed5';
const failures = {
  '-1': 'Could not read the original Phosphor filesystem.',
  '-2': 'The original filesystem contains unexpected or modified files. Keep your backup and use the matching official release.',
  '-3': 'The saved playlist is damaged or incompatible. Save it again with the original controller first.',
  '-4': 'The selected firmware does not contain a clean Wi-Fi-updatable Phosphor filesystem.',
  '-5': 'The playlist could not be copied and verified in the new filesystem. Free space may be insufficient.',
  '-6': 'This board already has Wi-Fi updates. Use its device controller.',
  '-7': 'An incomplete playlist upload was found. Restart the board and check the saved playlist before upgrading.'
};

function check(result) {
  if (result < 0) throw new Error(failures[result] || 'Filesystem verification failed.');
  return result;
}

// Check the unmodified file. Its checksum, signature and full byte length
// were checked during extraction in the WebAssembly module.
function validateShow(data) {
  const end = data.byteLength - 4;
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const n = view.getUint32(4, true);
  if (n < 2 || n > 32768 || n + 8 >= end) check(-3);
  let meta;
  try {
    meta = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(data.subarray(8, 8 + n)));
  } catch {
    check(-3);
  }
  const scene = id => Number.isInteger(id) && id >= 0 && id <= 56;
  const object = o => o && typeof o === 'object' && !Array.isArray(o);
  if (meta?.v !== 1 || !Number.isInteger(meta.baud) || meta.baud < 300 ||
      meta.baud > 230400 || !/^[78][NEO][12]$/.test(meta.format) ||
      ![meta.output, meta.prefs, meta.settings].every(object) ||
      !Array.isArray(meta.queue) || !meta.queue.length || !meta.queue.every(scene)) check(-3);

  let pos = 8 + n, playable = false;
  while (pos < end) {
    if (pos + 4 > end) check(-3);
    const delay = view.getUint16(pos, true);
    const count = view.getUint16(pos + 2, true);
    pos += 4;
    if (count >= 65533) {
      if (pos >= end) check(-3);
      const id = data[pos++];
      if (count === 65534) {
        if (delay || !scene(id)) check(-3);
      } else {
        if (!delay || !(count === 65533 ? [9, 10] : [5, 56]).includes(id)) check(-3);
        playable = true;
      }
    } else {
      if (!delay || count > 512 || pos + count > end) check(-3);
      if (count) playable = true;
      pos += count;
    }
  }
  if (!playable) check(-3);
}

async function load() {
  const res = await fetch(new URL('./preserve.wasm', import.meta.url), {cache: 'no-store'});
  if (!res.ok) throw new Error('Could not load the filesystem migration helper.');
  const wasm = await res.arrayBuffer();
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', wasm));
  if (Array.from(digest, b => b.toString(16).padStart(2, '0')).join('') !== WASM_SHA256) {
    throw new Error('Migration helper checksum mismatch. Reload the installer.');
  }
  const {instance} = await WebAssembly.instantiate(wasm, {
    wasi_snapshot_preview1: {
      random_get(ptr, len) {
        crypto.getRandomValues(new Uint8Array(instance.exports.memory.buffer, ptr, len));
        return 0;
      }
    }
  });
  instance.exports._initialize();
  return instance.exports;
}

export async function preserve(oldFsUint8, newFsUint8) {
  if (![oldFsUint8, newFsUint8].every(a => a instanceof Uint8Array && a.byteLength === SIZE)) {
    throw new Error('Expected two complete 2 MiB Phosphor partitions.');
  }
  const api = await load();
  const disk = new Uint8Array(api.memory.buffer, api.volume(), SIZE);
  disk.set(oldFsUint8);
  const showSize = check(api.extract());
  if (showSize) validateShow(new Uint8Array(api.memory.buffer, api.contents(), showSize));
  disk.set(newFsUint8);
  if (check(api.install(showSize)) !== showSize) check(-5);
  return {filesystem: disk.slice(), showSize};
}
