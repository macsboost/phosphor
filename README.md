# Phosphor 3.1

[Open the controller](https://macsboost.github.io/phosphor/) · [Program an ESP32](https://macsboost.github.io/phosphor/install.html) · [VFD/IP v1 specification](PROTOCOL.md)

Phosphor turns a serial VFD into an animation and text display. Use desktop Chrome or Edge for a direct USB serial connection or for installing the ESP32 bridge. The controller starts in preview with no hardware writes. No software installation is needed on the PC.

## Connect directly

1. Open **Display & connection**, or click the display badge above the preview. Choose the display family, physical layout, speed and framing. Settings must match the module's jumpers, switches or existing configuration. Phosphor changes the sender's UART settings. It does not reprogram the panel or identify it automatically.
2. For IEE, keep **IEE 036X2 · native**, choose the matching suffix, and use the European font. The default is 19,200 baud and 8N1. Start at 10 fps with **Originals → Dot test**. Check for a diagonal in each cell before using animation. For other panels, choose **Text board** and enter one line per physical row. Input beyond the selected layout is clipped. Reversed row order swaps the rows without changing character direction.
3. Choose **USB / Serial → Connect** and select the VFD's serial port. Disconnect before changing output settings. **Resync** sends a fresh frame. Close other serial apps and keep the controller tab visible. There is no display readback or hardware flow control.

| Driver | Supported layouts | Serial settings |
| --- | --- | --- |
| [IEE 036X2](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf), glyph maps A and B | 20×2 | 1,200 / 9,600 / 19,200, 8N1 |
| [Epson DM-D110 and DM-D210](https://files.support.epson.com/pdf/pos/bulk/dm-d110_d210_trg_en_revd.pdf), standalone [ESC/POS customer display](https://download4.epson.biz/sec_pubs/pos/reference_en/escpos_dm/commands.html) | 20×2 | 2,400 to 115,200, 8N1 or 8E1 |
| [Matrix Orbital VK162-12, VK202-25 and VK204-25](https://www.matrixorbital.ca/manuals/vk-series) | 16×2 / 20×2 / 20×4 | 9,600 to 115,200, 8N1 |
| [Noritake CU40026-TW200A](https://highnessmicro.com/datasheets/CU40026-TW200A.pdf), Quick Write | 40×2 | 1,200 to 19,200, 8E1 or 8N1 |
| [Generic ANSI / VT](https://invisible-island.net/xterm/ctlseqs/ctlseqs.html), requires CUP positioning and DEC wrap and cursor controls | 16×1 / 16×2 / 20×1 / 20×2 / 20×4 / 24×2 / 40×2 / 40×4 | 1,200 to 115,200, 8N1 |

The selectors offer discrete rates for each driver. Verify your hardware revision, electrical interface and command set before connecting. The generic ANSI option requires a compatible terminal emulator in the module. Epson setups requiring active DTR/DSR handshaking may need a different adapter or host.

**Display capabilities.** IEE uses ten custom glyphs, native brightness and cursor control, and pixel-level motion. The additional drivers send printable text and device-specific positioning commands. They use the whole physical grid for Text board, show the time as ordinary digits, scroll tickers by character, and approximate pixel scenes with ASCII shapes. Brightness settings only affect the preview on these drivers. Layout, speed and row order are saved in the current browser origin. The transmission scheduler accounts for start, data, parity and stop bits.

## Connect over IP

1. With display power off, check the [wiring guide](bridge/README.md). The default UART1 TX pin is GPIO4. **For RS-232, use a 3.3 V compatible [MAX3232](https://www.ti.com/product/MAX3232) transmitter** between ESP TX and VFD RX. Connect the signal grounds and use the VFD's rated power supply. Never apply RS-232 or 5 V directly to ESP GPIO.
2. Use the [browser installer](https://macsboost.github.io/phosphor/install.html) over USB on a supported C3 (revision 0.3+) or S3 board with at least 4 MiB of standard SPI flash. Back up existing data first. The merged image replaces the firmware and settings. Choose **Configure Wi-Fi** after installing to set the 2.4 GHz network and TX pin.
3. Click **Open controller** after pairing. Alternatively choose **ESP32 / Wi-Fi** on the main site, enter the private IPv4 address and use the USB setup token on the device page. This second route passes display settings to the ESP page. Check **Also transfer playlist** to bring the browser’s current show with you. Use **Go live** for interactive control, or save the playlist as described below. The board's local HTTP page may lack microphone, location and browser audio capture permissions.
4. Use only on a trusted, isolated LAN. HTTP and WebSocket traffic, including the pairing token, are unencrypted. Keep the device off the public internet. Only one controller can send at once. USB setup can recover the IP or reset the pairing token.

For custom clients see the [VFD/IP v1 protocol](PROTOCOL.md) and [Python sender](examples/send.py). The bridge acknowledges transmission of each binary packet after the UART drains. It cannot detect whether the panel rendered it. The [firmware build instructions](bridge/README.md#rebuild-and-test) cover both bundled images and the embedded controller.

## Play automatically on power-up

1. Install **bridge 1.1.0** or newer on your C3 or S3 and finish USB setup. Updating an older board replaces its firmware, Wi-Fi configuration and any saved show. Keep a copy of settings you need before flashing.
2. On the ESP32’s own controller page, open **Display & connection** and verify the display model, IEE suffix if applicable, baud, framing and row order. Use **Playlist & display** to check the scenes you want. Customize text, speed, duration, depth, brightness, transitions and clock options as usual.
3. Choose **Save to ESP32** under **Standalone playback**. Wait for the saved confirmation. The show starts immediately. Close the browser and leave the ESP32 and VFD powered. After a power cycle, playback starts at the first checked scene without waiting for Wi-Fi.
4. To edit later, use **Load settings**. Browser edits only replace the saved show when you save again. **Go live** takes temporary control. Disconnect to restart the saved show. **Storage** checks available space. **Clear saved show** disables automatic playback and preserves pairing.

The browser calculates timed serial commands for all selected animations. The board loops them directly from flash and keeps the editable configuration, including per-scene settings and both MACSBOOST messages. No audio recording, pairing token or Wi-Fi password is included in the playlist. It can include feed locations and messages. Keep the board and its LAN private.

| Scene or setting | What runs on the ESP32 |
| --- | --- |
| Animation, marquee and transitions | The saved sequence repeats. Tickers finish their current item. The browser lowers the frame limit if needed to fit. |
| Clocks and IEE night mode | The board uses its own clock and the UTC offset at save time. It syncs via NTP or an authenticated controller session. After power loss, clocks show a sync notice until time is available. Save again after a daylight saving change. |
| Weather and news | Labeled snapshots from the time of saving. If unavailable, you can cancel or save an unavailable message. Save again to refresh. |
| Audio and aircraft scenes | Demo data. Use browser playback for live inputs. |
| Text board and Dot test | Manual tools outside the playlist. |

During an upload the previous file stays in flash until the new one passes length, record and checksum checks. If space is tight, shorten the show or reduce the frame limit. Clear the old show first only if you are willing to lose that copy. The [bridge guide](bridge/README.md) covers hardware and recovery.

## Playing Phosphor 3.1

Use the online version or open a local copy of Phosphor.html. The preview starts immediately with Vector Cube. Chrome or Edge is needed for Web Serial. Click **Play this group** on Premiere to see all ten featured scenes. The arrows step through the current group. **Originals** contains Flip Clock and all eleven earlier scenes and tools, including Dot test. The browser preview is drawn from the same cell assignments as the serial stream.

There are 58 selectable modes, including eight interludes, a manual text board and one calibration pattern. Some scenes appear in more than one group.

| Collection | Scenes |
| --- | --- |
| Premiere | Warp Drive, Vector Cube, Double Helix, Night Drive, PHOS, Turbo, Orbit, Liquid, Invasion, Afterburner |
| Additional 3D scenes | Hyperspace, Torus, Terrain, MACSBOOST, Sound City, Wormhole, Chessboard |
| MACSBOOST | MACSBOOST, Barrel Roll, Domino, Swing Doors, Ripple, Vortex |
| Additional characters | Shades, Robot, Reef, Rocket, Skull, Visitor, Dino, Pulse, Saucer, Cat |
| Additional effects | Plasma, Digital Rain, Radar, Scatter, Scope |
| Interludes | Jet Banner, Heat Theft, Clockwork, Lunch Break, Bass Ball, Storm Front, Burnout, World Report |

**Scene controls** appear below the preview. Changes are saved for each scene in this browser. Speed scales movement while playlist time sets the real seconds per scene. Move playlist time fully left to follow the global setting. Brightness cap can lower the global or nighttime level. Reset scene restores just the current scene. Dot test has no motion controls. Clock speed adjusts digit roll, and Spectrum speed affects its demo input. Automatic interludes follow their animation speed and finish before switching.

**MACSBOOST** groups the original flip with five new versions. Choose Play this group to loop them. Enter up to 20 printable ASCII characters each in **Line 1** and **Line 2**. The original MACSBOOST effect starts at the upper left, turns edge-on at the center, lands at the lower right and retraces the same path. At normal speed the round trip takes 6.4 seconds including a pause at each end. Select **Transition → Vertical flip** on the original effect to fold the centered first message down into the second and back. Cascade limits the moving letters to six at a time so the others can use built-in lettering. Disable Cascade for a simultaneous whole-line flip. Dense text can lose detail in simultaneous mode. The other five effects center both messages. Leave Line 2 empty for single-message playback. **Apply to all** copies both lines to all six MACSBOOST animations once, including an empty Line 2. You can then edit any one independently. The button preserves scene sliders and leaves Scatter and the marquee alone. Mixed case, numbers, punctuation and internal spaces are supported. The preview updates while you type. Press Enter or leave the field to resume playlist changes. Clear Line 1 to restore MACSBOOST without changing the sliders. Text is saved per scene in this browser. Letter placement, rotation centers and flip timing adapt to the length. Longer signs use smaller groups of turning letters in Barrel Roll, Domino and Ripple. Vortex spirals inward for wide text. Scatter under Effects also has its own text. Perspective adjusts depth independently for each version. The new flips use built-in lettering when facing forward to leave slots free for moving letters.

**PHOS** follows the pointer within the page, tracks a ball, watches a snippet of the marquee and falls asleep after 45 seconds without page input. Move or click to wake him. He responds to active audio and available weather or feed errors. This is a local animation with scripted behavior. Select PHOS manually with Playlist off to see the entire routine.

**Audio** uses the Spectrum audio controls. Open Spectrum • audio input and choose a microphone or shared sound. After starting capture, return to your preferred scene. Turbo, Afterburner, Robot, PHOS, Sound City, Bass Ball and Scope use live sound when available. A demo drives effects without an input.

**Playback** saves group selections in this browser. Play this group replaces the saved queue. All scenes excludes Dot test and Text board. Animated transitions add short sequences before the clock, news, weather, spectrum and marquee. Disable transitions to use direct cuts. The interludes can also be selected independently. News and weather animations use available data and fall back to marquee text or generic labels while data is unavailable.

**IEE rendering** uses perspective projection, face culling for the cube, a depth buffer for the torus, spherical mapping with stylized coastlines, particle motion, sprite mirroring and repeated masks. The preview has 100 × 14 addressable dots across two rows with physical gaps. The animation pack starts with eight custom slots, shares repeated patterns, and allocates detail where it reduces dot error most. Dense images are simplified. If a slot conflict would require temporarily blanking a cell, the renderer retries the frame at lower detail before sending bytes. Actual refresh rate depends on the scene and serial bandwidth. The controller has no frame synchronization or serial readback.

The [stable-1.2 branch](https://github.com/macsboost/phosphor/tree/stable-1.2) preserves the hardware-tested release. The new drivers and bridge have been tested in software only. Physical boards and panel variants need on-device verification.

## IEE tickers

Weather and News are included in Playlist. Select a scene to play it immediately. Marquee, Weather and News move from the far right to the far left across all 100 dots of the bottom row. The top row shows the source and temperature, item count or time. Each step shifts by one dot. The layout checks all five alignments of each word and tries combinations of standard and narrow letters. At most nine cells need programmable glyphs at once, leaving one spare slot. More cells can carry exact matches from the built-in character set. Long tokens can split with a hyphen. The 20 cells cannot all display independent moving glyphs simultaneously. The glass has fixed gaps between character cells. Set the crawl to 8–20 pixels per second and leave the frame limit at 30 or higher. When bandwidth is tight, the crawl slows instead of jumping columns.

Weather and News finish the item in progress before rotating. Marquee resumes on the next visit. Choose Weather, news & scrolling for settings. Live feeds start automatically when shown and can be disabled. Refresh both fetches immediately.

- Weather uses [Open-Meteo](https://open-meteo.com/) with a 10-minute refresh while active. The default is Rock Hill, South Carolina. Coordinates control the forecast and reset after reload. Use my location requires permission. Only coordinates rounded to two decimals go to Open-Meteo.
- News checks every five minutes while active. Choose BBC US & Canada, World, Technology or Science via [RSS2JSON](https://rss2json.com/), or Hacker News via [Algolia](https://hn.algolia.com/). Headlines are limited to 220 characters each. Provider caching can affect freshness.
- On failure, the display marks previously fetched items CACHE and retries after one minute while active. Cached items expire after 30 minutes.

## Controls

- **Flip Clock** shows local hours, minutes and seconds with six large digits. Each changing digit folds down across the row gap. Cascade starts with the seconds and flips one changed digit at a time. Turn it off for simultaneous flips. Flip speed changes the animation length, and even a midnight rollover finishes within 900 ms.
- **Clock** shows local 24-hour time and seconds. Minute changes roll in from the rightmost digit.
- **Spectrum** uses 20 logarithmic bands from 45 Hz to 16 kHz, one per character column. Peak indicators default to on and the setting is saved locally. Each peak holds for 220 ms and then drops one internal level every 90 ms. Markers snap to the available rows and appear when separated from the bar. With peaks enabled the bars use stepped heights to leave room for the markers. Disable peaks for all 14 pixel heights. Click Microphone or Share audio and include a tab or system audio track. The browser may ask to share video as well. Phosphor uses only the audio track for analysis and never uploads it. Stop audio ends capture. The original Equalizer remains a synthetic animation.
- **Aquarium** uses two animated fish and two bubble streams.
- **Aircraft** starts with a labeled demo. Enter coordinates or use location, then click Start live. Requests go to [ADSB.lol](https://api.adsb.lol/docs) with the coordinates rounded to two decimals and the radius in nautical miles. The feed refreshes every 30 seconds and cycles through aircraft every six seconds. Distance is approximate. Coverage, browser cross-origin support and service availability vary. Stop feed returns to demo. For entertainment only.
- **Playlist** rotates the selected scenes at the chosen interval. Dot test and Text board stop rotation. Pause freezes animation while audio capture, flight refresh and scheduled brightness remain active.
- **Playlist & display** controls brightness and optional night hours in local time. Equal start and end times disable the night interval. Preferences are stored locally when supported. Audio, location, feed and serial access require explicit action each session.

## Font matching

The ticker uses the ASCII dot shapes and the two single-column vertical strokes from figure 3–4 of the [IEE Century specifications](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf#page=13). Each byte records one column with bit zero at the top. A built-in code replaces a custom pattern only when all 35 dots match. The same chart drives the browser preview. Other animation scenes retain their original encoding. A display with different ROM glyphs can show differences during a substitution.

The built-in count under the display shows how many moving cells currently use nonblank ROM patterns. Zero is normal between matches. Extra word spacing is sometimes necessary because a pattern that fits a ROM glyph at one alignment can require a custom slot one step later.

## Design and tests

The IEE 100 × 14 framebuffer uses ten custom patterns shared across forty cells. The 1.2 allocator releases visible cells before reprogramming their slots. Transfers are limited by the selected wire rate (1,920 bytes per second at 19,200 baud and 8N1). Physical character gaps remain.

See the [IEE Century manual](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf) sections 4.3, 4.5 and 4.6. Brightness uses 19h 30h FFh followed by 00h through 07h, sent only on change or resync.

Run the controller tests with Node.js 22 or later. For the bridge and example tests, use an isolated Python 3.11+ environment.

```sh
node test.cjs
node profiles.test.cjs
node output.test.cjs
node render.test.cjs
python -m unittest discover -s bridge
python -m pip install websockets==16.0
python -m unittest discover -s examples
```

Tests cover both IEE glyph mappings, serial updates, clock transitions, text positioning, row order, all scene sizes, protocol matching and loopback communication with a simulated UART. USB programming, Wi-Fi association and physical display behavior require hardware.
