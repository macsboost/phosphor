# Phosphor VFD/IP v1

Phosphor's LAN protocol carries an ordered UART byte stream over a WebSocket. It is a project specification for interoperable clients and bridges. The sender chooses the display model, geometry, command set and timing. The bridge sets serial framing and transmits the bytes it receives. In live mode a successful packet acknowledgment confirms UART transmission. It cannot confirm that the display understood the commands.

## Quick start

1. [Install the bridge on a new board](https://macsboost.github.io/phosphor/install.html) and finish USB setup. For existing boards follow the [preserving upgrade path](bridge/README.md#upgrading-a-saved-show). Record the ESP32's LAN address and keep its pairing token private.
2. Connect the display through the appropriate interface for its electrical levels. Check the [bridge instructions](bridge/README.md) and the display's own manual.
3. Use the browser controller on the ESP32, or disconnect that controller before running another client. Only one controller can send at a time.

For an IEE 036X2 in native mode at 19,200 baud, run the following commands from the repository root in a Python 3.11+ environment. Replace the example IP with your bridge address. The [reference sender](examples/send.py) prompts for the token without displaying it. Unattended clients can supply the `PHOSPHOR_TOKEN` environment variable through a secret manager.

```sh
python -m pip install 'websockets==16.0'
python examples/send.py 192.168.1.42 "DAVES GARAGE" "MACSBOOST"
```

The text command sends cursor off (`0E`), home (`16`), then two space-padded 20-character rows of printable ASCII. A missing second row is cleared with spaces. See the [IEE Century manual, section 4.2](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf).

For another model, generate a binary command file for that model first. This example sends its exact bytes at 9,600 baud with eight data bits, no parity and one stop bit.

```sh
python examples/send.py 192.168.1.42 --raw commands.bin --baud 9600 --format 8N1
```

Only send trusted command streams intended for that specific display. Some commands can persistently reconfigure a device. The raw uploader divides long files into packets without interpreting commands. For displays that require delays or cannot tolerate gaps within commands, write a client that groups and times the commands accordingly.

## Connection and trust boundary

Use a trusted, isolated LAN. The embedded controller uses HTTP and the command channel uses unencrypted WebSockets. Anyone able to inspect that traffic can read the token and display data. Keep the device off public networks and avoid internet port forwarding. For another site, use a private VPN or a trusted authenticated gateway. Do not put the token in a WebSocket URL or logs.

| Setting | v1 value |
| --- | --- |
| Controller | `http://<device-IPv4>/` |
| WebSocket endpoint | `ws://<device-IPv4>:81/` |
| Upgrade | RFC 6455 version 13, path `/`, no negotiated extensions or subprotocol |
| HTTP Host | `<device-IPv4>:81` |
| Browser Origin | `http://<device-IPv4>`. Non-browser clients may omit Origin. |
| Client messages | Masked, unfragmented. Use UTF-8 JSON text for setup and binary frames for VFD bytes. |
| Application replies | UTF-8 JSON text, one object per message, except the binary playlist metadata reply |

Open the controller served by the device for browser playback. GitHub Pages hosts the USB installer. A page hosted elsewhere has a different Origin and cannot act as the direct browser controller for v1.

## Session sequence

### 1. Configure and authenticate

After the WebSocket upgrade, send one text message containing up to 512 UTF-8 bytes within five seconds. Replace the token placeholder with the 32 lowercase hex characters obtained through USB setup.

```json
{"v":1,"token":"<device-token>","baud":19200,"format":"8N1"}
```

| Field | Requirement |
| --- | --- |
| `v` | Integer protocol version, currently 1 |
| `token` | Per-device USB pairing token |
| `baud` | Integer from 300 through 230400, matching the actual display |
| `format` | Three characters. Data bits 7 or 8, parity N/E/O, stop bits 1 or 2. Use eight data bits for binary commands that need the high bit. |

Wait for the bridge to confirm the settings. Verify all fields before sending data.

```json
{"v":1,"ok":true,"baud":19200,"format":"8N1"}
```

To change framing or baud, close the session and start a new one. No serial control pins or display readback are part of v1.

### 2. Send commands

Each binary WebSocket message contains 1–512 raw bytes. There is no inner header, encoding or terminator. For example, the two bytes `0E 16` sent as binary turn off the cursor and home an IEE display. The bridge replies after transmitting the bytes.

```json
{"ack":2}
```

Wait for the integer `ack` to equal the number of bytes in this message before sending the next. Never pipeline messages. Acknowledgments are per packet. They are not cumulative. WebSocket ping, pong and close are transport control frames and do not carry display data. The bridge sends periodic pings to idle clients. Reply with a pong carrying the same payload. Browsers and most WebSocket libraries handle this automatically. The bridge times out after 120 seconds without an incoming frame.

Allow enough time for the serial line to drain. At 19,200 baud and 8N1 the theoretical maximum is 1,920 bytes per second. A 512-byte packet takes about 267 ms on the serial wire, plus Wi-Fi and processing time. At 300 baud the same packet needs over 17 seconds. Keep at most one update in flight and render the latest desired state after its acknowledgment.

### 3. Close or recover

Close the WebSocket when finished. If the bridge detects an error it may send a text object with an `error` field before closing. Examples include `{"error":"pairing failed"}` and `{"error":"bridge busy"}`. Treat any error, timeout, disconnection or mismatched acknowledgment as a failed session. Do not blindly replay the last packet. The UART may already have transmitted some or all of it. After reconnecting, initialize the display for its actual model and send a complete frame, including any needed custom glyphs.

## Standalone playback extension (bridge 1.1.0)

The existing hello defaults to `"mode":"live"`. Live sessions pause a saved show before opening the UART. When they end, the ESP32 restarts that show at the beginning. All modes accept an optional integer `epoch` in UTC Unix seconds to set the real-time clock. The player can also sync its clock over NTP.

To manage flash, add `"mode":"playlist"` to the authenticated hello. Keep the same baud, format and token fields. Validate that the response echoes the mode before sending any other messages. Earlier live-only firmware may ignore an unknown field and forward binary data to the display.

```json
{"v":1,"ok":true,"mode":"playlist","size":0,"free":1949692,"fault":""}
```

`size` is the saved PFP1 byte count. `free` is the budget for a complete new upload, excluding the existing save and filesystem reserve. Bridge 1.3.0 also reserves 256 KiB for future updates. Use the actual `free` value from the current session. A nonempty `fault` describes a playback error. Reading status or settings does not pause autonomous playback. The client still owns the one network session until it disconnects.

| Client request | Response and behavior |
| --- | --- |
| `{"cmd":"load"}` | Single binary WebSocket message containing only the UTF-8 JSON metadata, up to 32,768 bytes. Fails if empty. |
| `{"cmd":"begin","size":n,"crc32":c}` | Pauses playback and creates a staging file. Wait for `{"ready":true}`. Supply the total PFP1 byte count and unsigned CRC-32/ISO-HDLC, equivalent to Python `binascii.crc32(data)`. |
| Binary message of 1–512 bytes | Append to staging only. Wait for `{"received":n}` with the cumulative byte count before continuing. Record boundaries can cross messages. |
| `{"cmd":"finish"}` | May include `epoch`. Checks size, CRC, record boundaries and metadata, then atomically replaces the show. Returns `{"saved":n}` and starts playback. |
| `{"cmd":"clear"}` | Stops playback, forgets the show and returns `{"cleared":true}`. Keeps network settings. |

A close before commit aborts staging and releases the player. If the final acknowledgment is lost, inspect status and load the metadata to determine which show is active. Never send pairing credentials inside playlist metadata.

### Wi-Fi and device feeds (bridge 1.2.0)

A playlist hello also returns a `feeds` object with short `weather` and `news` state strings. Send `{"cmd":"wifi"}` in a playlist session to request the saved display’s status screen. A response of `{"showing":true}` means the request is queued. It requires a working saved show. The current scene restarts when the overlay ends.

In a live session the controller can opt into status events by including `wifi` in its hello. This object contains the same `output` as the editor and `prefs` with `wifiButton`, `customGlyphs` and `cursor` booleans. With `wifiButton` enabled, a short press causes the server to send `{"event":"wifi"}`. Stop submitting new frames and send the text command `{"cmd":"wifi"}`. A client can also initiate this command directly. The bridge drains and acknowledges any preceding write, displays Wi-Fi status, then sends `{"event":"resume"}`. Reinitialize the display with a complete frame including any custom glyphs. Clients omitting `wifi` retain exclusive UART output with no status events.

### PFP1 file

All integers in the binary layout are unsigned little-endian. Start with ASCII `PFP1`, a 32-bit byte count and that many bytes of UTF-8 JSON. The version 1 editor stores `v`, `baud`, `format`, `timezone` (minutes east of UTC), `epoch` (save time), `queue` (ordered scene IDs), `output` (driver and geometry), `prefs` (global controls), `settings` (scene ID strings mapped to overrides) and `render` (duration, clip count and frame limit). The [controller](Phosphor.html) defines the editor fields. The stored timestamp is descriptive and is never used to reset the clock on boot.

Each record begins with a 16-bit duration in milliseconds and a 16-bit length or opcode.

| Length or opcode | Contents |
| --- | --- |
| 0–512 | Exactly this many UART bytes. Zero means a timed hold. Duration is positive and includes transmission time. |
| 65533 | Bridge 1.2.0 or later. Single weather (9) or news (10) scene ID byte. The minimum duration is positive. Finish the current item before advancing. |
| 65534 | Single scene ID byte with duration zero. Applies per-scene brightness limits to subsequent frames. |
| 65535 | Single clock ID byte (5 or 56). Render live for the positive duration using the saved profile and clock settings. |

Bridge 1.2.0 stores `prefs.wifiBoot` and `prefs.wifiButton` for the startup display and short BOOT presses. The device only starts scheduled fetches when `deviceFeeds` and `prefs.online` are true and the feed ID is in the queue. The board uses the saved `wxlat`, `wxlon`, `place`, `units` and `source` controls. Select a source ID from `us`, `world`, `tech`, `science` or `hn`. A playlist with `independentClips` true must fully initialize the panel at each scene marker. This allows a status page to return to the current scene. Older playlists restart from the beginning after a status page.

Bridge 1.3.0 keeps the existing scene IDs and adds Nuclear Orbit (58), Depth Bounce (59) and Dolphin (60). Encode these as ordinary scene markers followed by timed frames. Their depth controls use `settings["58"].depth`, `settings["59"].depth` and `settings["60"].depth` in the range 0–175, with a default of 100. The editor excludes Dot test (4) and Text board (57) from playlists. Bridges earlier than 1.3.0 reject IDs above 56.

Bridge 1.3.1 adds Shark (61) and Goldfish (62). Both use ordinary scene markers and timed frames. Swim depth is stored in `settings["61"].depth` and `settings["62"].depth`, from 0 to 175 with a default of 100. Update a 1.3.0 bridge before saving a show with either fish.

The first frame must initialize the display, including any custom glyphs, so playback can start from an unknown state. Commands after a clock or feed must initialize their own glyphs as well. At EOF the player returns to the first record. The board stores a separate four-byte CRC trailer for validation on cold boot. Do not include this trailer in the upload.

Bridge 1.3.2 adds nine scenes. Each uses normal PFP1 markers and timed UART frames. The motion control uses `settings["<id>"].depth` from 0 to 175 with a default of 100. A saved Cursor Eyes clip uses the automatic gaze path. During live playback the browser renders the pointer locally and sends the same display packets as other scenes.

| IDs | Scenes in order | Motion control |
| --- | --- | --- |
| 63–65 | Cruiser, Cybertruck, Race Car | Road depth |
| 66 | Horse | Stride |
| 67 | Dancing Baby | Dance moves |
| 68 | Cursor Eyes | Sensitivity |
| 69 | Googly Eyes | Spin height |
| 70–71 | Night Watch, Eye Wall | Gaze range |

### Animation packs (bridge 1.4.0)

Use a show-local ID from **128–255** for each pack. IDs 72–127 remain reserved. The same pack may have different numbers in separate shows. A pack uses a zero-duration marker (65534) followed by ordinary timed UART frames. Only native scene IDs can use clock and feed opcodes.

Add a `packs` object to the PFP1 header. Each key is the decimal marker ID without padding. The example shows the relevant fields for one native scene and a pack, with an illustrative digest.

```json
{
  "queue": [61, 128],
  "packs": {
    "128": {
      "id": "macsboost.breakbeat",
      "version": "1.0.0",
      "digest": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    }
  },
  "settings": {"128": {"limit": 6, "tempo": 100}}
}
```

The bridge accepts a nonempty ID up to 96 characters, a nonempty version up to 32 characters and a SHA-256 digest of 64 lowercase hexadecimal digits. Each queued pack must have an identity and every pack marker in the frame stream must be queued. Validation takes place before the old show is replaced. The 32 KiB header and 512-byte record limits still apply. Keep the pack files with the editable copy of the show. The ESP32 stores frame commands and pack references and never executes downloaded scene code.

Existing PFP1 shows without packs continue to play. Upgrade older bridges before uploading a show that uses these marker IDs.

## Wi-Fi firmware updates (bridge 1.3.0)

For the original 1.0.0–1.2.0 releases, use [Keep settings over USB](https://macsboost.github.io/phosphor/install.html?upgrade) once to install the update mechanism. Fresh installation erases the existing configuration and playlist. The [bridge guide](bridge/README.md#upgrading-a-saved-show) covers backup and recovery.

### Session and version selection

Disconnect live control first. Open a new authenticated v1 WebSocket for each check, installation or post-boot observation. Keep the standard token, baud and format fields. Add `"mode":"firmware"` and preferably the current UTC Unix `epoch` for TLS validation. Confirm the returned mode before sending any commands. An example response follows.

```json
{"v":1,"ok":true,"mode":"firmware","current":"1.3.0","trial":false,"size":0}
```

`current` identifies the running application. `size` is the saved PFP1 size before the local four-byte checksum. While `trial` is true, close the socket and poll again later. The bridge rejects live and playlist sessions during the startup check.

For a check or install, send the first JSON command within 12 seconds. The examples below use a hypothetical next version and byte count.

| Client message | Bridge behavior |
| --- | --- |
| `{"cmd":"check"}` | Fetches and validates the current release manifest while playback continues. Returns a response such as `{"current":"1.3.0","latest":"1.3.1","bytes":110000,"available":true}` and closes the session. |
| `{"cmd":"install","version":"1.3.1"}` | In a new session, rechecks the manifest and requires a strictly newer compatible release matching the requested version. A changed offer or a saved playback error stops the request. Pauses the player during download and verification. |
| No message during staging | The device may send `{"event":"download","received":4096}` with a cumulative byte count. Wait for `{"staged":"1.3.1"}` before applying. |
| `{"cmd":"apply","version":"1.3.1"}` | Send exactly this command with the staged version in the **same** install session within 15 seconds of staging. The bridge marks that application for a trial boot, replies `{"rebooting":true}` and resets. |

Allow up to 85 seconds for the manifest check and another 100 seconds for download and verification. Before `apply`, a disconnect or timeout leaves the prior boot selection in place. After sending `apply`, a reset may arrive before the acknowledgment. Reconnect to inspect the running version, trial state and saved size before deciding whether to retry.

### Release package and rollback

The ESP32 downloads the [release manifest](https://macsboost.github.io/phosphor/firmware/update.json) and `/phosphor/firmware/phosphor.pfw?v=<version>` over certificate-verified HTTPS from `macsboost.github.io`. A client selects a version only. The protocol has no command for submitting program bytes or choosing a URL. The local control session still uses plain WebSocket and belongs on a trusted, private network.

The manifest must fit in 1,024 bytes. It declares `product` as `phosphor-esp32-mpy1261`, `format` as 1, `playlist` as `PFP1`, a `chips` list including the target, a three-part numeric `version`, package `bytes` from 256 to 196,608 and a lowercase hexadecimal `sha256`. The device compares versions numerically. The HTTPS origin supplies both the release and its integrity digest.

The package begins with ASCII `PWF1`. Each entry has a 32-bit little-endian length followed by exactly that many bytes. Entry names are implicit, in the order defined by [`ota.FILES`](bridge/ota.py). The device streams files into the inactive application directory, verifies the total length, SHA-256 and embedded version, then rehashes the files read from flash. The boot selector, runtime, partition table, NVS settings and `show.pfp` stay in place. A large existing show can leave too little staging space. The updater refuses that installation and keeps the show.

The selector consumes the pending marker before running the trial. The device confirms only after at least five seconds, once it has a network address and any saved show has passed its checksum and started playback. A playback error or failure to qualify within 60 seconds triggers a reset. A reset before confirmation boots the previously active version. Once confirmed, the application can boot offline. The previous directory may then be reclaimed.

## Reference tests

Run `python -m unittest discover -s examples` to test text encoding, packet splitting, configuration checks and rejected acknowledgments against a local mock WebSocket bridge. A loopback test also runs the firmware protocol handler with a simulated UART and a temporary port. These tests require no physical display or Wi-Fi credentials.
