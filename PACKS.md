# Phosphor pack API 1

A pack is a UTF-8 JSON file ending in `.vfdpack`. Install it from disk, a raw GitHub URL or an index. No new player build is needed for a compatible pack. The controller stores installations locally and pins the exact selected source in a portable show. Clearing browser data can remove edits. Keep a backup.

## Script pack

Save this example as `sunrise.vfdpack` and select **Packs → Import pack**.

```json
{
  "format": "vfdpack",
  "api": 1,
  "kind": "script",
  "id": "example.sunrise",
  "version": "1.0.0",
  "author": "Example",
  "name": "Sunrise",
  "description": "A small sun drifts across the glass.",
  "control": {"label": "Height", "min": 0, "max": 5, "step": 1, "default": 3},
  "fps": 16,
  "seconds": 8,
  "script": "let x = t * 14 - 6\nlet y = 10 - k * sin(t * pi / 8)\ndisk(x,y,2.5)"
}
```

Use a permanent namespaced ID such as `author.scene-name` with lowercase letters, numbers and hyphens. Each segment starts with a letter. Include a three-part numeric version. The name, author, description and slider label are limited to 48, 64, 400 and 28 characters. Level count includes both endpoints and must be between 2 and 16. The default is on a step. Use whole frame rates of 1–30 and whole seconds of 1–60. The total number of frames across settings is limited to 1,536. Files must fit in 500 KB.

The [language](SCRIPTING.md) is interpreted in a disposable worker and rendered ahead of playback. It supports bounded math and drawing operations. Every frame is checked for valid printable characters and at most nine unique nonblank custom tiles. The controller selects the character map, stages slot changes, applies cursor settings, enforces wire timing and handles alternate panel formats. First frames and low baud rates may take longer than the nominal interval.

## Frame pack

Set kind to `frames` and replace script with `data`, a base64 string of gzip-compressed binary frames. Order by slider level from minimum to maximum, then by frame number within the loop. Each frame has exactly 215 bytes.

| Offset | Bytes | Encoding |
| --- | --- | --- |
| 0 | 40 | Two rows of 20 printable ASCII codes, 32–126 |
| 40 | 175 | 100 × 14 monochrome pixels, row-major, most significant bit first, with no row padding |

A nonempty 5 × 7 custom tile overrides the corresponding character. Blank tiles show the text layer. The per-frame limit counts identical bitmaps only once. Repeating the same six tiles across five fans illustrates this technique.

## Distributing updates

Host a file on GitHub Pages or raw.githubusercontent.com. For a collection, follow [catalog.json](packs/catalog.json). Use the same directory for the index and pack files, and a plain filename in each file field. Set sha256 to the lowercase SHA-256 digest of the exact UTF-8 bytes. A checksum checks consistency with the supplied index. Publisher identity depends on the selected GitHub host and repository. Review the source before installing.

To add an independent pack, publish only the new file and catalog entry. To regenerate the seven launch animations or embed a revised starter set into a new copy of Studio, use the following commands from the repository root.

```sh
node tools/bake-motion.cjs
python tools/assemble.py
node tools/bake-motion.cjs --check
node packs.test.cjs
node tools/script.test.cjs
python tools/build-offline.py
python portable/test_offline.py
```

The motion generator rewrites the launch catalog. Keep any separately contributed catalog entries in their own index. The assembler refreshes the marked blocks in Phosphor.html from tools and the launch packs. The rest of the HTML remains the controller source. The embedded controller uses [js-sha256](tools/vendor/sha256.LICENSE) for identical checksum support on file, HTTPS and local device origins. Follow the [bridge build procedure](bridge/README.md#rebuild-and-test) when releasing updated firmware. PFP1 stores pack identity and timed frames. It never executes drawing scripts on the device.
